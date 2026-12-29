# Python API: использование ReMgu в коде обучения

[English](../en/python-api.md) | [Русский](../../README.ru.md)

API намеренно тонкий: существующий training loop остаётся на месте, а `Experiment` предоставляет объект `Run`. Метаданные запуска хранятся отдельно от параметров, метрик и выбранных диагностических примеров.

## Минимальный пример обучения

Сначала создайте запуск через CLI:

```bash
research new --hypothesis "hidden_dim=512 improves NDCG@20" --motivation-type new
```

Затем используйте активный запуск в скрипте обучения:

```python
from remgu import Experiment

experiment = Experiment("graph-mamba")
with experiment.run() as run:
    run.log_params({
        "hidden_dim": 512,
        "learning_rate": 1e-3,
        "seed": 42,
    })

    for epoch in range(10):
        # Замените на реальное обучение и оценку.
        ndcg_at_20 = train_and_evaluate(epoch)
        run.log_metric("ndcg_at_20", ndcg_at_20, step=epoch)
```

`train_and_evaluate` — функция вашего проекта, а не функция ReMgu. Пример показывает, куда добавить инструментирование.

### Создание запуска напрямую через API

Используйте этот вариант, если запуском должен управлять Python, а не CLI:

```python
from remgu import Experiment, Motivation

experiment = Experiment("graph-mamba", base_path=".research")
with experiment.run(
    hypothesis="Random-walk ordering improves graph sequence quality",
    motivation=Motivation(type="literature_citation", reference="paper-2402.00789"),
) as run:
    run.log_metric("validation_auc", 0.8263, step=1)
```

`hypothesis` и `motivation` должны передаваться вместе. Вызов `experiment.run()` без аргументов открывает активный запуск и не создаёт новый. Если активного запуска нет, возникает `RuntimeError` с указанием сначала выполнить `research new`.

## Запись параметров, метрик и примеров

### Параметры

```python
run.log_params({"hidden_dim": 512, "dropout": 0.1})
run.log_params({"dropout": 0.2})  # заменяет сохранённое значение dropout
```

Параметры сохраняются в `params.yaml`. Повторные вызовы объединяют переданные ключи с существующим словарём; повторно переданный ключ перезаписывается. Записывайте фактическую конфигурацию запуска, а не только те значения, которые планировали передать.

### Метрики

```python
run.log_metric("loss", 0.42, step=10)
run.log_metrics({"auc": 0.8263, "f1": 0.74}, step=10)
```

Каждый вызов добавляет строки в `metrics.csv`. Столбцы: `step`, `metric_name`, `metric_value`; шаг необязателен. Повторение имён метрик допустимо: это временной ряд, а не словарь.

### Диагностические примеры

```python
run.collect({
    "example_id": "node-104",
    "prediction": 0.12,
    "baseline_prediction": 0.83,
    "diagnostic": "large_regression",
})
```

Каждый вызов добавляет один JSON-объект в `samples.jsonl`. Сохраняйте компактные ссылки и диагностические признаки, а не полную копию датасета. Приложение может позднее восстановить исходные данные по `example_id`.

## Отбор примеров через TopKSelector

`TopKSelector` хранит не более `k` записей, поэтому не требуется держать в памяти весь validation set.

```python
from remgu import TopKSelector

largest_regressions = TopKSelector(
    k=20,
    key=lambda row: row["baseline_score"] - row["score"],
    name="largest_regression",
)

for row in validation_records:
    largest_regressions.consider(row)

for row in largest_regressions.records():
    run.collect(row)
```

Функция `key` вычисляет оценку отбора. По умолчанию сохраняются наибольшие значения; `largest=False` переключает отбор на наименьшие. Вместо `key` можно передавать оценку в `consider(record, priority)` или `consider(record, score=...)`.

## Объединение критериев через ExampleSelector

```python
from remgu import ExampleSelector, TopKSelector

selectors = ExampleSelector([
    TopKSelector(k=10, key=lambda row: row["score"], largest=False, name="lowest_score"),
    TopKSelector(k=10, key=lambda row: row["regression"], name="largest_regression"),
])

for row in validation_records:
    selectors.consider(row)

for row in selectors.records():
    run.collect(row)
```

В результате каждый `example_id` присутствует один раз. В `selection.reasons` перечислены все селекторы, выбравшие пример; в `selection.scores` записаны оценки для селекторов, настроенных через `key`.

## Получение данных по ID через ExampleProvider

`ExampleProvider` — `Protocol` для доступа к данным конкретного проекта. Реализуйте `get(example_id)` для загрузки исходного примера или облегчённого контекста и `describe(example_id)` для человекочитаемого описания. ReMgu не навязывает датасет, базу данных или способ хранения.

```python
from typing import Any

from remgu import ExampleProvider

class MyExampleProvider:
    def get(self, example_id: str) -> Any:
        return dataset.lookup(example_id)

    def describe(self, example_id: str) -> str:
        row = dataset.lookup(example_id)
        return f"label={row['label']}, source={row['source']}"
```

`dataset.lookup` — условный метод вашего проекта. ReMgu не навязывает и не сохраняет provider. Описания включены по умолчанию: передайте настроенный экземпляр в `ResearchSnapshotBuilder`. Если описания не нужны (например, для изображений, которые отображаются отдельным viewer), укажите `describe_examples=False`. Адаптеры публикации по-прежнему работают только со snapshot:

```python
from remgu import ResearchSnapshotBuilder, StaticSiteAdapter

provider = MyExampleProvider()  # настроен вашим приложением
snapshot = ResearchSnapshotBuilder(
    ".research", example_provider=provider
).build()
StaticSiteAdapter().export(snapshot, "site")
```

Описания добавляются только в snapshot в памяти и не записываются обратно в `samples.jsonl`. Метод `describe()` должен формировать компактное представление для понимания решения модели: центральный объект, выбранные соседние вершины и только релевантные свойства. Не сериализуйте весь объект, не загружайте большой пример целиком и не запускайте инференс модели.

## Жизненный цикл и исключения

```python
with experiment.run() as run:
    run.log_metric("loss", 0.42)
```

- При нормальном выходе всё ещё выполняющийся запуск получает статус `completed`, а указатель активного запуска удаляется.
- Если из блока выходит исключение, запуск получает статус `failed`; тип и сообщение исключения сохраняются, само исключение продолжает распространяться.
- Для явной отмены вызовите `run.abort()`.
- Методы записи артефактов запрещают изменения после выхода запуска из состояния `running`.
- `research finish` — отдельный этап разбора, сохраняющий `conclusion` и `next_step`.

## Сводка публичного API

```python
from remgu import (
    Experiment,
    Motivation,
    Run,
    ExampleProvider,
    TopKSelector,
    ExampleSelector,
)
```

Эти символы экспортируются пакетом. Низкоуровневый `FileStorage` и типы отчёта о согласованности можно импортировать из соответствующих модулей, но они не входят в верхнеуровневый публичный API.


## Read-only анализ исследования

Важные классы research-слоя экспортируются непосредственно из `remgu`:

```python
from remgu import ResearchChecker, ResearchSnapshotBuilder

report = ResearchChecker(".research").check()
snapshot = ResearchSnapshotBuilder(".research", describe_examples=False).build()
```

`FileStorage` здесь является внутренней деталью реализации; пользовательскому коду студентов не нужно создавать его вручную только ради проверки согласованности.

## Markdown publication adapter

```python
from remgu import MarkdownAdapter, ResearchSnapshotBuilder

snapshot = ResearchSnapshotBuilder(".research", describe_examples=False).build()
report_path = MarkdownAdapter().export(snapshot, "research.md")
```

`MarkdownAdapter` только отображает snapshot в памяти. Он не читает research store, не изменяет runs, не запускает ML и не придумывает выводы. Существующие файлы не перезаписываются.


## Публикация статического сайта

```python
from remgu import ResearchSnapshotBuilder, StaticSiteAdapter

snapshot = ResearchSnapshotBuilder(".research", describe_examples=False).build()
site_path = StaticSiteAdapter().export(snapshot, "site")
```

`StaticSiteAdapter` принимает только `ResearchSnapshot`; он не читает `.research` и не обращается к объектам `Run`. Генерируется статический сайт без JavaScript и backend. Уже существующий каталог назначения не перезаписывается.

## Какие файлы сохраняет ReMgu

Запуск хранится в обычных файлах `.research/<run-id>/`: `run.yaml` содержит гипотезу, мотивацию, статус и вывод; `params.yaml` — параметры; `metrics.csv` — значения метрик по шагам; `samples.jsonl` — короткие диагностические записи. Файлы можно открывать напрямую, в том числе `metrics.csv` в табличном редакторе. Чтобы попробовать сценарий без настоящей модели, выполните из корня репозитория `python examples/hello_remgu.py`.

## Анализ статей и сопоставление концептов с онтологией

Сервис анализа статей использует существующую очередь LLM-запросов и создаёт proposal для проверки человеком. Обычный анализ одной статьи выполняет один обязательный LLM-запрос; сопоставление — отдельная локальная операция.

```python
from remgu import ExtractionService, KnowledgeStore, ResearchMatcher

store = KnowledgeStore(".research")
proposal_id = ExtractionService(store).extract_paper("paper-001")
proposal = store.get("proposal", proposal_id)
candidates = ResearchMatcher(store).match_proposal(proposal)

for concept_id, matches in candidates.items():
    print(concept_id, matches[:3])
```

Перед извлечением настройте LLM-провайдера через `research llm configure`. Приватный материал не отправляется внешнему провайдеру без явного согласия. Сопоставление выполняется локально и не меняет канонические концепты: оно возвращает кандидатов для проверки исследователем.

## Открыть локальный Research UI

```python
from remgu import ResearchUIServer

ResearchUIServer(".research", host="127.0.0.1", port=8765).serve()
```

Сервер показывает локальный обзор статей, proposals и гипотез. По умолчанию он доступен только через loopback-интерфейс. Остановите его сочетанием Ctrl+C.

## Ранжировать связанные локальные статьи

```python
from remgu import KnowledgeStore, LocalLiteratureRanker

ranker = LocalLiteratureRanker(KnowledgeStore(".research"))
for item in ranker.rank("paper-001", limit=10):
    print(item["title"], item["score"], item["components"])
```

Ранжирование воспроизводимо и использует только явно сохранённые в рабочем пространстве связи. Версия формулы включается в каждый результат. Если набор признаков отсутствует, он исключается из взвешенной оценки, а не считается нулевым.
