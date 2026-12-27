# ReMgu

[English](README.md) | **Русский**

Управление жизненным циклом ML-экспериментов для воспроизводимых исследований.

ReMgu связывает исследовательскую гипотезу с конкретным запуском, его метриками и диагностическими примерами, а затем — с выводом и следующим шагом. История хранится в обычных файлах внутри `.research/`: её можно читать, версионировать и проверять без отдельного сервера трекинга.

> **Текущие возможности:** жизненный цикл запусков, параметры, метрики, диагностические примеры, read-only проверка согласованности, графовые симуляции, автономные HTML-отчёты, локальный live-дашборд и дополнительный файловый workflow научных знаний: типизированная онтология, импорт статей, LLM extraction в proposals, human review, идеи/гипотезы, лексический и графовый retrieval, адресный Research Exchange. Прикрепление PDF и импорт Telegram Desktop JSON — необязательные возможности. Существующие snapshot, архивы, Markdown-отчёты и статические сайты сохранены.

## С чего начать

| Задача | Интерфейс | Руководство |
|---|---|---|
| Создать запуск перед обучением | CLI | [Сценарий CLI](docs/ru/cli.md#1-создать-запуск) |
| Запустить существующий код обучения и записать результаты | Python API | [Python API](docs/ru/python-api.md#минимальный-пример-обучения) |
| Сохранить параметры, метрики и диагностические примеры | Python API | [Артефакты запуска](docs/ru/python-api.md#запись-параметров-метрик-и-примеров) |
| Зафиксировать вывод по завершённому запуску | CLI | [Сценарий CLI](docs/ru/cli.md#2-разобрать-завершённый-запуск) |
| Посмотреть историю и активный запуск | CLI | [Сценарий CLI](docs/ru/cli.md#3-посмотреть-историю-запусков) |
| Найти неполные или противоречивые записи | CLI / API | [Проверка согласованности](docs/ru/consistency-check.md) |
| Построить производный research snapshot | CLI / API | [Research Snapshot](docs/ru/research-snapshot.md) |
| Создать самодостаточный ZIP для руководителя | CLI | [Research archive](docs/ru/archive.md) |
| Опубликовать статический HTML-сайт | CLI | [Экспорт статического сайта](docs/ru/static-site.md) |
| Провести контролируемый эксперимент и создать отчёт | CLI / Python API | [API симулятора](docs/ru/simulation.md) |
| Разобраться в структуре файлов | Справочник | [Формат данных](docs/ru/data-format.md) |
| Собирать статьи, заметки и обсуждения; искать публикации; готовить ответ на обсуждение | CLI / Python API | [Руководство Research Discovery](docs/ru/research-discovery.md) |
| Искать датасеты и OpenReview; изучать цитирования; объяснять ранжирование | CLI / Python API | [Расширенные сценарии Research Discovery](docs/ru/research-discovery-advanced.md) |
| Управлять проверкой статей, онтологией, LLM extraction, proposals и обменом со студентами | CLI | [База научных знаний](docs/ru/knowledge.md) |

## Research Discovery: основные сценарии

Эти сценарии полезны при подготовке обзора литературы и обсуждении исследования:

| Цель | Пример команды | Точка входа Python |
|---|---|---|
| Сохранить источник или заметку семинара | `research discovery add` | `ResearchMaterialManager` |
| Искать по научным каталогам | `research discovery search-papers` | `PublicationSearch` |
| Импортировать BibTeX / RIS | `research discovery import-bibliography` | `BibliographyImporter` |
| Подготовить (не отправить) ответ | `research draft reply` | `DraftReplyService` |
| Искать датасеты | `research discovery search-datasets` | `DatasetSearch` |
| Искать конференционные заявки | `research discovery search-openreview` | `OpenReviewAdapter` |
| Записать экспертную оценку / решение по кандидату | `research discovery assess` / `discovery decide` | `ExpertAssessmentManager` / `SearchSessionManager` |
| Сформировать гипотезу по статьям и заметкам и отправить на проверку | Python API | `MultiMaterialHypothesisBuilder` + `ProposalManager` |
| Семантически проверить старое рабочее пространство | Python API | `WorkspaceCompatibilityChecker` |

В [пошаговом руководстве](docs/ru/research-discovery.md) и [расширенном руководстве](docs/ru/research-discovery-advanced.md) приведены мотивация, полные примеры и ожидаемые файлы. Основные классы Research Discovery доступны напрямую через `from remgu import ...`.

## Выберите сценарий

У ReMgu два независимых сценария. Для обычного трекинга результатов симулятор не нужен:

```text
Реальный эксперимент (ваши данные и обучение)
Experiment + Run  →  .research/  →  разбор и передача результатов

Дополнительная синтетическая песочница
SimulationExperiment + операторы  →  result.json  →  HTML-отчёт
```

- **Только знакомитесь с ReMgu?** Начните с [быстрого старта](#быстрый-старт), затем запустите пример [hello_remgu.py](examples/hello_remgu.py).
- **Хотите проверить контролируемую гипотезу?** Откройте [руководство по симулятору](docs/ru/simulation.md).
- **Хотите посмотреть графики и примеры в браузере?** Перейдите к разделу [«Симулятор, отчёты и дашборд»](#симулятор-отчёты-и-дашборд).

Симулятор — необязательная песочница. `Experiment` и `Run` можно использовать для реальных данных, текстов, изображений, таблиц и других ML-задач: графы не являются обязательным форматом данных ReMgu.

## Исследовательский цикл

```text
вопрос / наблюдение
        ↓
  гипотеза + мотивация
        ↓
      run-001
        ├── params.yaml
        ├── metrics.csv
        └── samples.jsonl
        ↓
исполнение: completed / failed / aborted
        ↓
    вывод + следующий шаг
        ↓
   следующая гипотеза
```

**Run** — конкретное исполнение эксперимента. Гипотеза и мотивация объясняют, зачем оно проводится; метаданные исполнения фиксируют, что произошло; review — что удалось узнать и что делать дальше.

## Установка

ReMgu требует Python 3.10 или новее.

### Вариант 1: Использовать ReMgu в коде проекта

Если вы хотите импортировать ReMgu в своём коде (`from remgu import Experiment`),
установите пакет в окружение проекта:

```bash
pip install remgu
```

После этого команда `research` будет работать, пока вы находитесь в этом окружении:

```bash
research --help
```

### Вариант 2: Использовать команду `research` во всей системе

Если ReMgu нужен только как команда `research` (без импорта в коде),
установите его через [pipx](https://pipx.pypa.io):

```bash
pipx install remgu
```

Pipx создаёт отдельное окружение для `remgu` и добавляет команду `research` в `PATH`.
Команда будет доступна из любого каталога, без активации какого-либо окружения.

```bash
research --help
```

Обновление: `pipx upgrade remgu`.

## Быстрый старт

Создайте запуск перед обучением:

```bash
research new \
  --hypothesis "Увеличение hidden_dim до 512 улучшит NDCG@20" \
  --motivation-type previous_run \
  --reference run-001
```

Команда выведет идентификатор запуска. По умолчанию данные создаются в `.research/` текущего каталога; другой путь задаётся через `--base-path`. `run-001` здесь — пример: укажите реально существующий запуск либо используйте `--motivation-type new` без `--reference`.

В коде обучения:

```python
from remgu import Experiment

experiment = Experiment("graph-mamba")
with experiment.run() as run:
    run.log_params({"hidden_dim": 512, "learning_rate": 1e-3})

    # Здесь должен быть ваш код обучения и оценки.
    run.log_metric("ndcg_at_20", 0.428, step=1)
    run.collect({"example_id": "user-104", "score": 0.12, "reason": "large_regression"})
```

Вызов `experiment.run()` без аргументов продолжает активный запуск, созданный CLI. При нормальном выходе из `with` всё ещё выполняющийся запуск получает статус `completed`; необработанное исключение переводит его в `failed` и сохраняет тип и сообщение ошибки.

После проверки результата зафиксируйте вывод:

```bash
research finish run-001 \
  --conclusion "NDCG@20 вырос с 0.401 до 0.428 на фиксированной validation-выборке" \
  --next-step "Повторить с тремя random seed"
```

Используйте фактический ID из вывода `research new`; `run-001` — иллюстрация. Подробные сценарии: [CLI](docs/ru/cli.md) · [Python API](docs/ru/python-api.md).


## Интерфейсы

### Командная строка

```bash
research --help
research new --help
research status
research previous --limit 10
research resume run-001
research finish run-001 --conclusion "..." --next-step "..."
research check
research update
research archive
research export markdown
research export site
```

CLI использует `.research/` по умолчанию. Чтобы выбрать другой каталог, перед подкомандой укажите `--base-path /path/to/research-data`.

### Python API

```python
from remgu import Experiment, Motivation, Run, ExampleProvider, TopKSelector
from remgu import SimulationExperiment, SimulationConfig, RemoveEdgeOperator
```

- `Experiment` открывает активный запуск или программно создаёт новый.
- `Run` управляет состоянием исполнения и записывает параметры, метрики и диагностические записи.
- `Motivation` описывает, почему проверяется гипотеза.
- `TopKSelector` выбирает лучшие или худшие по заданной оценке диагностические записи, сохраняя ограниченный объём данных в памяти.
- `ExampleSelector` объединяет несколько критериев отбора и отмечает, почему выбран каждый пример.
- `ExampleProvider` задаёт интерфейс для получения исходного объекта и его текстового описания по ID.
- `SimulationExperiment` запускает контролируемый синтетический эксперимент; `SimulationConfig` фиксирует параметры и seed, а графовые операторы задают явные вмешательства.

Подробности и полные примеры — в [руководстве по API](docs/ru/python-api.md).

## Первый успешный запуск

Чтобы увидеть результат до адаптации собственного кода обучения, запустите из корня репозитория:

```bash
python examples/hello_remgu.py
```

Пример имитирует пять шагов обучения и создаёт запуск в `.research/`. Откройте напечатанный каталог: `run.yaml` содержит гипотезу и статус, `params.yaml` — настройки, `metrics.csv` — историю loss, а `samples.jsonl` — диагностические примеры, если вы их записывали. Это обычные текстовые файлы: их можно открыть в редакторе, а `metrics.csv` — в табличном редакторе. Пример не обучает настоящую модель.

### Короткий словарь

- **Гипотеза:** утверждение, которое вы хотите проверить.
- **Метрика:** число, описывающее результат, например loss или accuracy.
- **Baseline:** простой метод для сравнения, показывающий, даёт ли сложная модель преимущество.
- **Seed:** число, позволяющее повторить случайные решения в следующем запуске.
- **Инвариант:** свойство, которое должно сохраняться при контролируемом изменении, например предсказания не меняются при добавлении несущественных вершин.
- **Аугментация:** контролируемое изменение или дополнение обучающих примеров.

## Принципы

- **Контекст исследования хранится вместе с запуском.** Run содержит гипотезу и мотивацию, а не только набор метрик.
- **Обычный training script остаётся обычным.** ReMgu оборачивает существующий код, а не требует перехода на новый фреймворк обучения.
- **Источник истины — файлы.** YAML, CSV и JSONL можно читать, проверять и версионировать.
- **Исполнение и научный разбор разделены.** Успешный процесс ещё не означает, что результат осмыслен и проверен.
- **Исследовательский анализ не изменяет данные.** `research check`, `research update`, `research archive`, `research export markdown` и `research export site` не переписывают source of truth в `.research`.


## Симулятор, отчёты и дашборд

Эти инструменты нужны, чтобы проверить исследовательскую гипотезу, сохранить результат, изучить примеры или наблюдать за обучением в браузере. Выберите сценарий под свою задачу:

- **Провести воспроизводимый эксперимент на графе:** `research simulation run --seed 7 --nodes-per-community 8 --output result.json`
- **Открыть отчёт:** `research simulation report result.json --output report.html` — получится автономный HTML-файл.
- **Посмотреть сохранённый результат:** `research simulation dashboard result.json --port 8765`, затем откройте локальный адрес из вывода команды. Эта команда показывает данные из `result.json`, но не подключается к работающему обучению.
- **Наблюдать за обучением в реальном времени:** используйте `DashboardServer` с `with dashboard.run():` или декоратор `@dashboard.track()`. Сервер и мониторинг ресурсов запускаются и останавливаются автоматически. Чтобы видеть loss и accuracy по эпохам, передавайте функцию, возвращающую текущие метрики, либо вызывайте `dashboard.log_metrics(loss=..., accuracy=...)` после эпохи.

На дашборде можно увидеть историю метрик, доступные измерения CPU/RAM/GPU, отобранные примеры, граф и схему модели, а также сообщения обучения. Ползунок появляется только для параметра, который код эксперимента заранее разрешил менять во время обучения.

```python
from remgu import DashboardServer

dashboard = DashboardServer()

@dashboard.track()
def train():
    for epoch in range(num_epochs):
        train_one_epoch()
        dashboard.log_metrics(loss=loss, accuracy=validation_accuracy)

train()  # откроет дашборд на время обучения и закроет его после завершения
```

Для мониторинга CPU/RAM/GPU установите дополнительные зависимости: `pip install "remgu[monitor]"`. Если измерение недоступно на данной машине, оно будет показано как недоступное, а не как ноль. По умолчанию дашборд доступен только локально. Полные примеры и пояснения приведены в [руководстве по симуляции и визуализации](docs/ru/simulation.md).

## Документация

- [Сценарии CLI](docs/ru/cli.md)
- [Python API](docs/ru/python-api.md)
- [Проверка согласованности](docs/ru/consistency-check.md)
- [Research Snapshot](docs/ru/research-snapshot.md)
- [Research archive](docs/ru/archive.md)
- [База научных знаний](docs/ru/knowledge.md)
- [Экспорт в Markdown](docs/ru/markdown-export.md)
- [Экспорт статического сайта](docs/ru/static-site.md)
- [Формат данных на диске](docs/ru/data-format.md)
- [Архитектура и границы](docs/ru/architecture.md)
- [API контролируемого симулятора](docs/ru/simulation.md)

## Статус разработки

ReMgu развивается как исследовательский инструмент. Текущая реализация намеренно небольшая и основана на файлах. Пакет симуляции без обязательных ML-зависимостей поддерживает базовый сценарий графовой зависимости, вмешательства в граф, воспроизводимые преобразования и необязательные диагностические контракты. Доступны браузерная визуализация, автономные HTML-отчёты, live-дашборд, отбор примеров, опциональный мониторинг ресурсов и схемы моделей для поддерживаемых ML-фреймворков. DOT-рендерер намеренно поддерживает безопасное подмножество Graphviz.

## Авторство и лицензия

Copyright 2026 Mstislav Maslennikov. Разработчик и сопровождающий — Мстислав Масленников. Лицензия — [Apache License 2.0](LICENSE). 

Проект изначально разработан для поддержки научной работы студентов в Лаборатории открытых информационных технологий факультета вычислительной математики и кибернетики МГУ имени М. В. Ломоносова. Поддерживается как независимый исследовательский программный проект.


### Черновик ответа по Discussion

Можно подготовить редактируемый черновик ответа с учётом обсуждения и выбранных публикаций:

```bash
research draft reply --from discussion-001 --with-papers paper-001,paper-002 \
  --format email --language Russian --style "нейтрально и аргументированно"
```

Черновики сохраняются в `.research/discovery/drafts/` в Markdown и YAML. Команда не отправляет сообщения автоматически. Приватные материалы нельзя передавать внешнему LLM без явного `--allow-private-external`; локальный Ollama допускается без этого флага.

## Research Discovery (дополнительный модуль)

Research Discovery хранит материалы отдельно от экспериментального контура в `.research/discovery/`.
Это файловое хранилище YAML: оно не требует отдельной БД и не меняет формат существующих Run.

```bash
# Версия установленного пакета
research --version
research -v

# Регистрация исследовательских материалов
research add https://arxiv.org/html/2501.00663
research add https://arxiv.org/pdf/2501.00663
research add https://doi.org/10.1234/example
research add paper https://link.springer.com/article/...
research add --arxiv 2501.00663
research discovery add paper --title "Graph neural networks" --doi 10.1234/example --year 2024
research discovery add discussion --title "Семинар по гипотезе" --text "Обсуждение..."
research discovery add note --title "Моя заметка" --text "Наблюдение..."

# Несколько представлений одной публикации
research discovery attach 10.1234-example ./paper.pdf --type pdf
research discovery attach 10.1234-example https://example.org/paper.html --type html
research discovery list --type paper

# Импорт библиографических файлов
research discovery import-bibliography references.bib
research discovery import-bibliography references.ris

# Внешний поиск (OpenAlex, Crossref, Semantic Scholar; результаты — кандидаты)
research discovery search-papers "graph neural networks for traffic prediction"
```

Короткая команда `research add` принимает URL или идентификатор напрямую. Она распознаёт
arXiv, DOI, прямые PDF-ссылки и ссылки распространённых научных репозиториев и издательств.
Ссылки arXiv `/abs/`, `/html/` и `/pdf/` приводят к одной публикации: сначала проверяется
полный HTML-текст, затем PDF. Старый синтаксис `research discovery add` и флаги `--arxiv`,
`--doi`, `--url` сохранены. Неизвестный тип ссылки отклоняется с пояснением.

Внешний поиск выполняется параллельно; ошибки отдельных провайдеров фиксируются отдельно.
Результаты сохраняются как SearchSession и не регистрируются автоматически в канонической
базе знаний. Сеть нужна только для команд, обращающихся к внешним источникам.

Базовая установка: `pip install remgu`. Дополнительные группы: `pip install "remgu[search]"`,
`pip install "remgu[monitor]"`, `pip install "remgu[all]"`. В текущей реализации сетевой поиск
использует стандартную библиотеку Python, поэтому группа `search` не добавляет обязательных
зависимостей.

