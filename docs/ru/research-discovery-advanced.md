# Research Discovery: расширенный поиск литературы и датасетов

Это руководство описывает дополнительные инструменты ReMgu. Адаптеры провайдеров независимы: ошибка одного источника фиксируется отдельно и не удаляет результаты остальных. В тестах используются имитированные ответы API; они не доказывают, что внешний сервис был доступен во время тестирования.

## Поиск датасетов

Используйте этот сценарий, когда статья предлагает эксперимент, но ещё нужно найти датасет с проверяемым источником, лицензией, версией и размером.

```bash
research discovery search-datasets "graph benchmark"
research discovery search-datasets "citation network" --provider huggingface --provider zenodo
```

```python
from remgu import DatasetSearch

result = DatasetSearch().search("graph benchmark")
for dataset in result["results"]:
    print(dataset["title"], dataset["provider"], dataset["license"], dataset["size_bytes"])
```

Поддерживаются Hugging Face Datasets, Zenodo, OpenML, Kaggle и DataCite. Для Kaggle нужны API-учётные данные, переданные в `DatasetSearch(kaggle_username=..., kaggle_key=...)`. Если каталог не сообщает лицензию, split, размер или версию, ReMgu оставляет значение `None`, а не придумывает его. Сведения о split добавляются, если они присутствуют в ответе провайдера.

## Поиск OpenReview

Используйте его для поиска конференционных заявок и рецензируемых материалов, которые ещё могут не быть опубликованы как журнальные статьи.

```bash
research discovery search-openreview "graph retrieval" --venue ICLR --year 2025
```

```python
from remgu import OpenReviewAdapter

submissions = OpenReviewAdapter().search(
    "graph retrieval", venue="ICLR", year=2025, status="accept"
)
```

Адаптер фильтрует записи, возвращённые OpenReview. Доступность и смысл полей venue/status зависят от ответа публичного API.

## Точный поиск и несколько запросов

```python
from remgu import PublicationSearch

session = PublicationSearch(".research").search(
    "graph learning improves retrieval",
    concepts=["knowledge graph", "scientific literature"],
    methods=["contrastive learning"],
    author="Ada Lovelace",
    year_from=2020,
    year_to=2025,
)
```

Планировщик формирует несколько вариантов запроса и сохраняет их в `planned_queries`. Фильтры DOI, автора, точного года и диапазона лет применяются к нормализованным результатам. Это поиск по метаданным, а не гарантия полнотекстового покрытия.

## Цитирования и объяснимое ранжирование

```python
from remgu import CitationSearch, CitationService, ExplainableRanker

citations = CitationSearch().citations("DOI:10.1234/example")
references = CitationSearch().references("DOI:10.1234/example")
graph = CitationService().build_graph("paper-root", citations, references)

ranked = ExplainableRanker().rank(
    candidates, ["graph", "retrieval"], origin_ids={"paper-root"}
)
print(ranked[0]["ranking_factors"])
```

Цитирования извлекаются через публичный API Semantic Scholar. Ранжирование возвращает оценку и разложение по факторам: совпадения в заголовке и аннотации, доступность полного текста, связь с исходными статьями и пользовательская оценка. Это прозрачная эвристика, а не проверенная оценка научного качества.

## Экспертные оценки и гипотезы из нескольких материалов

```python
from remgu import ExpertAssessmentManager, MultiMaterialHypothesisBuilder

assessment = ExpertAssessmentManager().create(
    "paper-001", author="student@example.edu", rating=4,
    rationale="Метод и оценка описаны достаточно ясно.",
    context="Обзор литературы для семинарского проекта.",
    evidence=[{"source_id": "paper-001", "quote": "точный подтверждающий фрагмент",
              "pdf_page": 4, "char_start": 120, "char_end": 165}],
)

proposal = MultiMaterialHypothesisBuilder().build(
    "Графовый контекст повышает устойчивость поиска",
    [
        {"id": "paper-001", "type": "paper"},
        {"id": "meeting-001", "type": "discussion"},
        {"id": "dataset-001", "type": "note", "role": "наблюдение о датасете"},
    ],
    reasoning="Статья мотивирует метод, обсуждение выявляет пробел, заметка фиксирует ограничение датасета.",
    limitations=["Эффект ещё нужно проверить контролируемым экспериментом."],
)

from remgu import KnowledgeStore, ProposalManager
proposal_id = MultiMaterialHypothesisBuilder().persist(
    proposal, ProposalManager(KnowledgeStore(".research"))
)
# Позже, после проверки человеком:
# ProposalManager(KnowledgeStore(".research")).review(proposal_id, "accept", reviewer="student")
```

Экспертная оценка сохраняет автора, рейтинг, аргументацию, контекст и координаты фрагментов (`page`/`pdf_page`, а также необязательный диапазон символов с нулевой индексацией). Создание оценки и изменение её статуса добавляются в JSONL-журнал с цепочкой хешей. Переданная подпись сохраняется как метаданные; ReMgu не выпускает и не проверяет криптографические подписи экспертов.

Чтобы передать предложение в обычный процесс проверки, сохраните его через `persist()` и `ProposalManager`, а затем явно примите или отклоните:

## Решения по результатам поиска

```bash
research discovery decide search-123 10.1234/example save --note "Подходит для раздела методов"
research discovery decide search-123 10.1234/other reject --note "Другая задача"
```

```python
from remgu import SearchSessionManager
SearchSessionManager().decide("search-123", "10.1234/example", "register")
# Для создания связи укажите ID существующего материала:
# SearchSessionManager().decide("search-123", "10.1234/example", "link",
#                               target_material_id="seminar-notes")
```

Допустимые решения: `open`, `save`, `register`, `link`, `reject`. `open` открывает URL в браузере по умолчанию; `register` создаёт или находит локальный Paper; `link` регистрирует/находит Paper и добавляет типизированную связь с существующим материалом. `save` фиксирует решение в сессии.

## Импорт ResearchRabbit, Google Scholar и eLibrary

Используйте экспорт CSV, BibTeX или RIS вместо автоматического сбора данных с сайтов, требующих входа:

```bash
research discovery import-bibliography ./researchrabbit-export.csv
research discovery import-bibliography ./scholar-export.ris
```

CSV-импортёр распознаёт распространённые названия столбцов для заголовка, авторов, года, DOI, URL и аннотации. Форматы Scholar и eLibrary различаются; проверяйте импортированные записи до использования в качестве достоверных источников.

## Безопасное получение URL и старые рабочие пространства

`SafeURLFetcher` принимает HTTP(S), блокирует private/reserved/local DNS-ответы и закрепляет проверенный публичный IP для TCP-соединения, сохраняя исходное имя хоста для TLS SNI и проверки сертификата. Каждый редирект заново разрешается и проверяется. Действуют ограничения времени, числа редиректов и размера ответа. Это предотвращает подмену DNS-ответа между проверкой и соединением в стандартном транспорте, но не заменяет egress firewall и сетевую песочницу; для враждебной среды используйте сетевой прокси.

`WorkspaceCompatibilityChecker().inspect(path)` в режиме read-only проверяет известные каталоги, синтаксис YAML, текущие схемы базы знаний, типизированные ссылки и связи между материалами Research Discovery. Он не выполняет миграцию и не может доказать совместимость со всеми историческими релизами без fixture-файлов каждого релиза. Перед миграцией или изменением старого рабочего пространства сделайте резервную копию.

## Ограничения и проверка

- Внешние адаптеры тестируются на имитированных ответах; модульные тесты не гарантируют доступность API и неизменность схем провайдеров.
- Для Kaggle нужны учётные данные. Ограничения частоты и Retry-After обрабатываются там, где HTTP-ответы предоставляют соответствующие сведения.
- Отмена поиска прекращает ожидающие задачи и возвращает управление, не дожидаясь завершения потоков; уже выполняющийся HTTP-запрос может продолжаться до сетевого тайм-аута.
- URL-загрузчик закрепляет проверенный DNS-адрес на уровне сокета, но не обеспечивает сетевую изоляцию и не заменяет egress-политику.
- Резервные провайдеры цитирований задаются callback-функциями в `CitationSearch(fallback_providers={...})`; callback должен возвращать нормализованные записи. Доступность API не предполагается.
- Цепочка хешей журнала оценок обнаруживает случайные или простые изменения, но не является цифровой подписью и не обеспечивает неоспоримость авторства.
- Экспертные оценки и предложения гипотез не заменяют проверку научным руководителем или экспериментальную валидацию.
