# Research Discovery: руководство для студентов

Research Discovery помогает собирать исследовательские материалы, находить публикации по теме и готовить редактируемый ответ на обсуждение с опорой на источники. Данные хранятся в `.research/discovery/`; существующие запуски экспериментов не изменяются.

## Выберите задачу

| Что нужно сделать | CLI | Python API | Что получится |
|---|---|---|---|
| Сохранить статью, заметку или обсуждение | `research discovery add` | `ResearchMaterialManager.register()` | YAML-запись со стабильным ID и сведениями об источнике |
| Найти статьи по теме | `research discovery search-papers` | `PublicationSearch.search()` | Сохранённая сессия поиска с объединёнными результатами |
| Импортировать библиографию | `research discovery import-bibliography` | `BibliographyImporter.parse()` | Нормализованные записи BibTeX/RIS/CSV |
| Прикрепить PDF или URL | `research discovery attach` | `ResearchMaterialManager.add_representation()` | Представление, связанное с материалом |
| Подготовить ответ на обсуждение | `research draft reply` | `DraftReplyService.create()` | Markdown-черновик и YAML-метаданные; ничего не отправляется |

## 1. Сохранить исследовательские материалы

**Зачем:** хранить статьи, заметки семинаров и обсуждения в одном исследовательском пространстве. У материала появляется постоянный ID, на который ссылаются другие команды.

```bash
research discovery add discussion \
  --title "Обсуждение: графовый поиск" \
  --id graph-retrieval-meeting \
  --text "Обсудили, улучшает ли графовый контекст поиск." \
  --visibility private

# По DOI: название, авторы, год и аннотация заполняются из Crossref/DataCite
research discovery add paper --doi "10.1234/example"

# По URL или идентификатору: тип источника определяется автоматически
research add https://arxiv.org/html/2501.00663
research add https://arxiv.org/pdf/2501.00663
research add 2501.00663

# Длинный совместимый синтаксис и явные флаги провайдера также поддерживаются
research discovery add paper --arxiv 2501.00663
research discovery add paper --url "https://arxiv.org/abs/2501.00663"

# По странице издателя или прямой ссылке на PDF (в том числе eLIBRARY)
research discovery add paper --url "https://www.elibrary.ru/download/elibrary_30469378_36682717.pdf"

# Ручной ввод остаётся доступен и без внешних API
research discovery add paper --title "Graph retrieval for scientific literature" --year 2024 --author "Jane Doe"

research discovery list
research discovery attach graph-retrieval-meeting ./meeting-notes.pdf --type pdf
```

**Результат:** записи появятся в `.research/discovery/materials/`. У одного материала может быть несколько представлений: например, PDF и URL. По умолчанию видимость — `private`; меняйте её только при наличии права делиться материалом.

То же через Python:

```python
from remgu import ResearchMaterialManager

materials = ResearchMaterialManager(".research")
meeting = materials.register(
    "discussion",
    "Обсуждение: графовый поиск",
    material_id="graph-retrieval-meeting",
    text="Обсудили, улучшает ли графовый контекст поиск.",
    visibility="private",
)
materials.add_representation(meeting["id"], "./meeting-notes.pdf", "pdf")
```

## 2. Найти публикации

**Зачем:** изучать тему сразу по нескольким научным индексам, а не полагаться на один каталог.

```bash
research discovery search-papers "graph retrieval scientific literature"
```

По умолчанию запрос отправляется в OpenAlex, Crossref и Semantic Scholar. Можно ограничить список источников повторяющимися параметрами `--provider` и изменить тайм-аут:

```bash
research discovery search-papers "retrieval augmented generation" \
  --provider openalex --provider crossref --timeout 20
```

**Результат:** сессия поиска сохраняется в `.research/discovery/sessions/`. Записи объединяются по идентификаторам публикаций, если они доступны. Статус каждого провайдера сохраняется отдельно: сбой одного источника не скрывает результаты остальных.

То же через Python:

```python
from remgu import PublicationSearch

session = PublicationSearch(".research").search(
    "graph retrieval scientific literature",
    providers=["openalex", "crossref", "semantic_scholar"],
)
for paper in session["results"]:
    print(paper.get("title"), paper.get("doi"), paper.get("sources"))
```

## 3. Импортировать готовую библиографию

**Зачем:** использовать список литературы, собранный в менеджере ссылок или переданный научным руководителем.

```bash
research discovery import-bibliography ./references.bib
research discovery import-bibliography ./references.ris
```

**Результат:** импортёр разбирает BibTeX (`.bib`, `.bibtex`), RIS (`.ris`) или CSV (`.csv`) и регистрирует записи как материалы типа paper. Команда сообщает, сколько записей импортировано или сопоставлено с уже существующими. Перед использованием проверьте метаданные и provenance источника.

То же через Python:

```python
from remgu import BibliographyImporter

records = BibliographyImporter.parse("./references.bib")
for record in records:
    print(record["title"], record["authors"], record["year"])
```

## 4. Подготовить ответ на обсуждение

**Зачем:** подготовить содержательный ответ с учётом обсуждения на семинаре и выбранных статей, сохранив за человеком окончательное решение о формулировках.

```bash
research draft reply \
  --from graph-retrieval-meeting \
  --with-papers paper-001,paper-002 \
  --format email \
  --language Russian \
  --style "кратко, доброжелательно, с опорой на источники"
```

Используйте ID, которые уже существуют в вашем пространстве. Если LLM-провайдер ещё не настроен, сначала выполните `research llm configure`.

**Результат:** ReMgu сохранит Markdown-черновик и YAML-метаданные в `.research/discovery/drafts/`. Сообщение не отправляется. Приватные материалы не передаются внешнему провайдеру без явного флага `--allow-private-external`; локальный Ollama разрешён без него.

То же через Python:

```python
from remgu import DraftReplyService

record = DraftReplyService(".research").create(
    "graph-retrieval-meeting",
    paper_ids=["paper-001", "paper-002"],
    output_format="email",
    language="Russian",
    style="кратко, доброжелательно, с опорой на источники",
)
print(record["markdown_path"])
print(record["sent"])  # False: это только черновик
```

## Публичные импорты Python

Классы, предназначенные для использования студентами, доступны из корневого пакета:

```python
from remgu import (
    ResearchMaterialManager,
    PublicationSearch,
    BibliographyImporter,
    DraftReplyService,
    ExtractionService,
    HypothesisManager,
)
```

Не нужно импортировать эти классы из внутренних модулей вроде `remgu.knowledge`.

## Файлы и приватность

- Материалы: `.research/discovery/materials/*.yaml`
- Сессии поиска: `.research/discovery/sessions/*.yaml`
- Черновики ответов: `.research/discovery/drafts/*.md` и `*.yaml`
- Сохраняйте приватные заметки и неопубликованные рукописи как private. Внешняя LLM может получить текст источника только при явном разрешении такой передачи.

Сейчас Research Discovery ищет метаданные научных публикаций; это не полнотекстовый поисковик и доступ к PDF издателей не гарантируется. Про проверку статей, extraction и онтологию читайте в разделе [База научных знаний](knowledge.md).


## Расширенные сценарии

Поиск датасетов, OpenReview, графы цитирования, экспертные оценки, предложения гипотез из нескольких материалов, решения по результатам поиска и безопасное получение URL описаны в [расширенном руководстве](research-discovery-advanced.md).


## Извлечение полного текста

Для DOI ReMgu также переходит по перенаправлению на страницу публикации и пытается извлечь HTML-текст.

При добавлении публикации по arXiv ID или URL ReMgu сначала получает библиографические метаданные через Atom API, затем пробует `https://arxiv.org/html/{id}` — даже если пользователь передал PDF-ссылку. Если HTML недоступен или из него не удалось извлечь текст статьи, используется резервный вариант `https://arxiv.org/pdf/{id}`. DOI определяется по метаданным источника, затем проверяется канонический DOI arXiv в DataCite, а после этого выполняется библиографический поиск в Crossref/OpenAlex. Слабые совпадения по названию, авторам или году отклоняются. Этапы обработки CLI выводит в stderr, а ID материала оставляет в stdout. Для страниц издательств ReMgu извлекает видимый текст HTML и может перейти по объявленным ссылкам на полную HTML-версию или PDF, если на исходной странице почти нет текста статьи.

Для извлечения текста PDF требуется дополнительная группа `pdf` (`pip install remgu[pdf]`). Извлечение HTML работает на стандартной библиотеке Python. Аннотация хранится отдельно и не подменяет полный текст. URL использованного представления и ошибки загрузки сохраняются в provenance. Ограничения доступа, paywall, anti-bot страницы и сканированные PDF без текстового слоя могут препятствовать извлечению.
