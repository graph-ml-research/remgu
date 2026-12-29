# ReMgu

[English](README.md) | **Русский**

**ReMgu помогает делать ML-эксперименты прослеживаемыми и воспроизводимыми.** Он связывает исследовательский вопрос с запуском, его параметрами, метриками и диагностическими примерами, а затем позволяет зафиксировать вывод и следующий шаг. Данные исследования хранятся в обычных файлах `.research/` — отдельный сервер трекинга или база данных не нужны.

## Попробовать за пять минут

Требуется Python 3.10 или новее.

Установите ReMgu в текущее Python-окружение:

```bash
pip install remgu
```

Или установите команду `research` в изолированное окружение с помощью [pipx](https://pipx.pypa.io/):

```bash
pipx install remgu
```

Перейдите в каталог, который будет рабочим пространством исследования, и создайте запуск:

```bash
research new \
  --hypothesis "Увеличение hidden_dim улучшает NDCG@20" \
  --motivation-type new
```

Команда выведет ID запуска и создаст `.research/` в текущем каталоге. Записывайте результаты из своего кода обучения:

```python
from remgu import Experiment

experiment = Experiment("my-experiment")
with experiment.run() as run:
    run.log_params({"hidden_dim": 512, "learning_rate": 1e-3})

    # Здесь выполняются обучение и оценка модели.
    run.log_metric("ndcg_at_20", 0.428, step=1)
    run.collect({"example_id": "item-104", "score": 0.12})
```

После проверки результата зафиксируйте интерпретацию, указав фактический ID запуска:

```bash
research finish RUN_ID \
  --conclusion "NDCG@20 улучшилась на validation-выборке" \
  --next-step "Повторить эксперимент с тремя random seed"
```

Готовый CLI-сценарий находится в [`examples/getting_started/quickstart.sh`](examples/getting_started/quickstart.sh). Минимальный пример Python API — `python examples/hello_remgu.py` из корня репозитория.

## Основные сценарии

| Задача | Командная строка | Python API | Руководство |
|---|---|---|---|
| Учёт ML-эксперимента | `research new` → `research finish` | `Experiment`, `Run` | [CLI](docs/ru/cli.md) · [Python API](docs/ru/python-api.md) |
| Добавление и анализ статьи | `research add URL` → `research extract PAPER_ID` | `ResearchMaterialManager`, `ExtractionService` | [База научных знаний](docs/ru/knowledge.md) · [Research Discovery](docs/ru/research-discovery.md) |
| Проверка proposal и принятие знаний | `research proposal show` → `research proposal accept` | `ProposalManager` | [База научных знаний](docs/ru/knowledge.md) |
| Сопоставление концептов с онтологией | `research match PROPOSAL_ID` | `ResearchMatcher` | [База научных знаний](docs/ru/knowledge.md) |
| Поиск связанных публикаций | `research literature PAPER_ID` | `LocalLiteratureRanker` | [База научных знаний](docs/ru/knowledge.md) |
| Просмотр исследовательского пространства | `research show` | `ResearchUIServer` | [CLI](docs/ru/cli.md) |
| Запуск контролируемой симуляции | `research simulation run` | `SimulationRunner` | [Симулятор](docs/ru/simulation.md) |

## Возможности ReMgu

### Core — основа

- **Жизненный цикл эксперимента и запуска** — гипотеза, мотивация, статус исполнения и научный разбор.
- **Записи исследования** — параметры, метрики и диагностические примеры.
- **Файловое хранение** — читаемые YAML, CSV и JSONL в `.research/`.
- **Проверка согласованности и snapshot** — анализ записей без изменения исходных данных.

### Дополнительные модули

- **Симуляция и визуализация** — контролируемые графовые эксперименты, HTML-отчёты и локальный live-дашборд.
- **Research Discovery** — статьи, заметки и обсуждения; поиск научных источников; подготовка черновиков ответов.
- **Работа с базой знаний** — онтология, извлечение с помощью LLM, proposals и экспертная проверка.
- **Публикация результатов** — архивы, Markdown-отчёты и статические сайты.

Эти модули дополняют основную функциональность. Для обычного учёта ML-экспериментов симулятор и Research Discovery не нужны.

## Как это работает

```text
исследовательский вопрос
         |
      гипотеза
         |
       запуск ---- параметры, метрики, диагностические примеры
         |
   результат исполнения
         |
   вывод + следующий шаг
         |
   новая гипотеза
```

ReMgu дополняет существующий код обучения, а не заменяет ML-фреймворк. Файлы в `.research/` можно просматривать и версионировать вместе с проектом. Статус исполнения и научная интерпретация разделены: успешное завершение программы само по себе ещё не означает, что результат содержателен.

## Документация

Выберите руководство по нужной задаче:

| Руководство | Содержание |
|---|---|
| [Сценарии CLI](docs/ru/cli.md) | Создание, просмотр, возобновление и разбор запусков; экспорт данных; Research UI |
| [Python API](docs/ru/python-api.md) | Интеграция ReMgu в код обучения |
| [Примеры](docs/ru/examples.md) | Пошаговые CLI- и Python-сценарии, мотивация и ожидаемый результат |
| [Формат данных](docs/ru/data-format.md) | Структура YAML, CSV и JSONL на диске |
| [Проверка согласованности](docs/ru/consistency-check.md) | Поиск неполных и противоречивых записей |
| [Research Snapshot](docs/ru/research-snapshot.md) | Построение производного представления рабочего пространства |
| [Симулятор](docs/ru/simulation.md) | Контролируемые эксперименты, отчёты и дашборд |
| [Research Discovery](docs/ru/research-discovery.md) | Статьи, заметки, обсуждения и черновики ответов |
| [Расширенный Research Discovery](docs/ru/research-discovery-advanced.md) | Датасеты, OpenReview, цитирования и оценка результатов поиска |
| [База научных знаний](docs/ru/knowledge.md) | Онтология, LLM extraction, proposals и экспертная проверка |
| [Research archive](docs/ru/archive.md) | Создание переносимого ZIP-архива |
| [Экспорт в Markdown](docs/ru/markdown-export.md) | Формирование самостоятельного Markdown-отчёта |
| [Экспорт статического сайта](docs/ru/static-site.md) | Публикация статического HTML-представления |
| [Архитектура](docs/ru/architecture.md) | Компоненты, границы и принципы проектирования |

Обзор команд: `research --help`. Параметры конкретной команды: `research COMMAND --help`.

## Примеры

- [`quickstart.sh`](examples/getting_started/quickstart.sh) — CLI-сценарий, создающий исследовательский запуск.
- [`hello_remgu.py`](examples/hello_remgu.py) — минимальный пример Python API.
- [`research_review_demo.sh`](examples/research_review_demo.sh) — добавление статьи, единый анализ, проверка proposal и открытие UI.
- [`critical_bridge_experiment.py`](examples/critical_bridge_experiment.py) — пример симуляции.

## Проект

ReMgu развивается как независимый исследовательский программный проект. Изначально он был создан для поддержки научной работы студентов в Лаборатории открытых информационных технологий факультета вычислительной математики и кибернетики МГУ имени М. В. Ломоносова.

Copyright 2026 Мстислав Масленников. Лицензия — [Apache License 2.0](LICENSE).
