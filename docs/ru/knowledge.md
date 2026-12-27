# База научных знаний

Слой знаний хранится в `.research/knowledge/`. YAML — канонический формат структурированных сущностей и отношений; для каждой статьи используется `paper.md` с заметками исследователя и необязательный каталог `attachments/`. Слой добавлен отдельно: он не меняет модель экспериментов и запусков и не заменяет существующий жизненный цикл run.

## Модель данных

Поддерживаются типы: `paper`, `concept`, `instance`, `method`, `algorithm`, `architecture`, `operator`, `formula`, `dataset`, `metric`, `result`, `claim`, `comment`, `idea`, `hypothesis`, `project`, `person`, `experiment`, `relation`, `proposal`.

Принципиальные различия:

- `Concept` — абстрактное понятие; `Instance` — конкретный представитель концепта.
- `Claim` фиксирует утверждение авторов статьи. Оно не считается автоматически независимо установленным фактом.
- `Result` хранит измеренный результат отдельно от утверждения и интерпретации.
- `Comment` — наблюдение исследователя; `Idea` — конкретное направление исследования; `Hypothesis` — проверяемое предположение с собственным жизненным циклом.
- `visibility` (`private`, `shared`, `public`) не смешивается с `applies_to` (люди/проекты).

У канонической сущности есть устойчивый ID, тип, `created_at`, `updated_at`, `schema_version` и provenance, если он применим. Неизвестные поля статьи сохраняются в `extra`. Формулы хранятся как LaTeX с описанием символов; ReMgu не выполняет символьные преобразования и доказательства.

## Импорт статей

```bash
research papers import papers.csv
research papers import papers.csv --mapping papers-mapping.yaml
```

Mapping задаёт соответствие канонических полей реальным заголовкам CSV. Обязателен `title`, остальные колонки необязательны. Пример `papers-mapping.yaml`:

```yaml
title: Paper title
authors: Authors
year: Year
doi: DOI
url: Link
abstract: Abstract
comments: My notes
```

Для Google Sheets скачайте таблицу в CSV и используйте тот же mapping; прямое подключение к Google API не требуется. Неизвестные колонки сохраняются в `extra`. Колонка `comments` превращается в отдельную приватную сущность `Comment`, связанную со статьёй. Повторный импорт идемпотентен и не перезаписывает существующие записи. Исходный CSV не изменяется.

Метаданные статьи находятся в `knowledge/paper/<paper-id>.yaml`, заметки исследователя — в соседнем `paper.md`. Заметки по умолчанию приватные (`notes_visibility: private`).

### PDF-вложения

```bash
research papers attach-pdf paper-2410.05779 paper.pdf
research papers attach-pdf paper-2410.05779 paper.pdf --extract-text
```

Прикрепление PDF работает без дополнительных пакетов. Извлечение текста с нумерацией страниц требует необязательной зависимости:

```bash
pip install 'remgu[pdf]'
```

Извлечённый текст сохраняется в `attachments/source.txt` и может попасть в prompt для extraction статьи. PDF-парсер не входит в базовую установку. Для автоматического получения названия и текста при добавлении прямой PDF-ссылки установите `remgu[pdf]`; без этого ссылка всё равно сохраняется, а метаданные заполняются из доступной HTML/DOI/arXiv-страницы.

## LLM-провайдеры и устойчивая очередь

Базовая установка использует стандартную библиотеку Python для HTTP-запросов. Сначала ReMgu проверяет переменные окружения провайдера (например, `DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `MISTRAL_API_KEY`, `PERPLEXITY_API_KEY`, `GIGACHAT_CREDENTIALS`, `GEMINI_API_KEY`). Ключ из переменной окружения имеет приоритет над сохранённым ключом и не копируется в файл. Если ключа нет ни в окружении, ни в пользовательском хранилище, CLI запрашивает его через скрытый prompt и сохраняет вне проекта в `~/.config/remgu/keys.yaml`; в Unix ReMgu пытается выставить права `0600` и сообщает, если не может подтвердить доступ только владельцу. Это обычный файл, а не системное хранилище секретов. В `llm.yaml` проекта хранятся только имена провайдеров, модели, endpoint, параметры генерации и маршрутизация задач.

Примеры:

```bash
# DeepSeek
research llm configure --provider deepseek --provider-type deepseek --model <model-id>

# OpenAI
research llm configure --provider openai --provider-type openai --model <model-id>

# Mistral или Perplexity
research llm configure --provider mistral --provider-type mistral --model <model-id>
research llm configure --provider perplexity --provider-type perplexity --model <model-id>

# GigaChat (Authorization Key вводится через скрытый prompt)
research llm configure --provider gigachat --provider-type gigachat --model <model-id> --scope GIGACHAT_API_PERS

# Локальный Ollama
research llm configure --provider local --provider-type ollama --base-url http://localhost:11434 --model <model-id>

# Явно настроенный OpenAI-совместимый endpoint
research llm configure --provider gateway --provider-type openai_compatible --base-url https://example.invalid/v1 --model <model-id>
```

Для GigaChat проверка TLS-сертификатов остаётся включённой. Если серверу требуется отдельный доверенный CA bundle, передайте `--ca-bundle /path/to/ca.pem`; отключать проверку сертификатов не нужно.

Провайдера можно назначить конкретной задаче, повторяя `--task`:

```bash
research llm configure --provider local --provider-type ollama --model <model-id> --task relation_analysis
```

Ограничения объёма запросов:

```bash
research llm pricing --provider deepseek --model <model-id> --input-per-million 0.28 --output-per-million 0.42 --currency USD
research llm limits --max-requests-per-day 30 --max-tokens-per-request 6000 --max-cost-per-day 5.00 --currency USD
research llm limits --clear
```

Цены задаёт оператор отдельно для провайдера и модели; ReMgu не загружает тарифы автоматически и не предполагает их актуальность. Фактические usage-счётчики записываются, если провайдер их возвращает. Дневной лимит стоимости работает fail-closed, если цена не задана или у завершённого запроса неизвестен usage. Это порог остановки следующих запросов, а не жёсткий потолок одной операции: фактическая стоимость известна только после ответа. Дневные лимиты числа запросов и стоимости считаются по UTC.

Запрос сохраняется до отправки. После перезапуска запросы, оставшиеся в статусе `running`, возвращаются в `pending`. Ошибки сохраняются и доступны для повторного выполнения:

```bash
research llm status
research llm queue
research llm dispatch --limit 10
research llm run llm-request-001
research llm retry llm-request-001
research llm cancel llm-request-001
```

HTTP 429/ошибки квоты и превышение заданных ограничений переводят запрос в `waiting_for_quota`. Fallback по умолчанию выключен; включать его нужно явно с allow-list провайдеров:

```bash
research llm fallback --enable --providers local
research llm fallback --disable
```

Fallback отключён для запросов с приватными материалами. Приватная статья или приватные заметки не отправляются внешнему провайдеру без явного флага `--allow-private-external`. Локальным считается только Ollama на loopback-адресе; удалённый Ollama считается внешним.

## Extraction и ручная проверка

Извлечение из статьи и извлечение исследовательских заметок — разные операции:

```bash
research extract papers/paper-2410.05779/
research extract --comments papers/paper-2410.05779/
```

Extraction статьи предлагает концепты, экземпляры, методы, алгоритмы, архитектуры, операторы, формулы, датасеты, метрики, утверждения авторов, результаты и типизированные отношения. Extraction заметок предлагает отдельно сущности `Comment` и `Idea`; комментарий нельзя автоматически превращать в гипотезу.

Ответ разбирается как JSON и проверяется. Исходный ответ модели сохраняется в `.research/knowledge/llm/responses/`, если разбор или проверка завершились ошибкой. Успешный extraction создаёт `proposal`; каноническая онтология не меняется.

```bash
research proposal list
research proposal show proposal-001

# Принять весь proposal после проверки
research proposal accept proposal-001 --reviewer person-mas

# Принять или отклонить только выбранные элементы; --select можно повторять
research proposal accept proposal-001 --select candidate-concept-abc123 --reviewer person-mas
research proposal reject proposal-001 --select relation-xyz789 --reviewer person-mas
```

Перед принятием ReMgu проверяет схемы сущностей, ID, ссылки и предикаты отношений. Выбранные элементы проверяются как единый batch до первой записи в каноническое хранилище. Частичную проверку можно продолжить позднее. История решений, принятые/отклонённые сущности, reviewer, timestamp и признак ручного редактирования хранятся в `knowledge/history/`.

## Идеи, гипотезы и эксперименты

```bash
research ideas create --text "Compare random walk and degree sorting" --visibility private \
  --paper paper-001 --concept concept-014 --method method-003 --experiment run-021
research ideas list --person person-ivan
research ideas list --project graph-mamba-experiments
research ideas list --related-to idea-017

research hypothesis create --from idea-017 --text "Degree sorting improves robustness"
research hypothesis link-run hypothesis-001 run-021
research hypothesis link-result hypothesis-001 result-004
research hypothesis status hypothesis-001 testing
research hypothesis status hypothesis-001 supported --interpretation "The pre-defined robustness criterion was met."
```

Идеи могут ссылаться на статьи, концепты, методы, гипотезы, эксперименты (ReMgu run ID), людей, проекты и другие идеи. Идеи, комментарии, гипотезы и записи о людях по умолчанию приватные; перед включением в студенческий архив явно задайте `--visibility shared`.

Жизненный цикл гипотезы: `proposed`, `active`, `testing`, `supported`, `rejected`, `inconclusive`, `archived`. Переход в `supported`, `rejected` или `inconclusive` требует явной интерпретации. Завершение run само по себе не подтверждает гипотезу. Слой знаний хранит ID запусков и необязательные короткие аннотации, но не копирует метрики и артефакты.

## Поиск и межстатейный анализ

```bash
research search "random walk graph"
research search "Graph Mamba" --type paper
research context "Graph Mamba sequence generation" --limit 20 --max-chars 12000
research analyze papers paper-graph-mamba paper-neuralwalker
```

Встроенный поиск — детерминированное лексическое сопоставление названий, заголовков, aliases, метаданных, Markdown-заметок и выбранных текстовых полей. Retrieval контекста добавляет непосредственно связанные отношения и соблюдает ограничение по символам. Это **не семантический поиск**: embeddings и vector DB не обязательны и не входят в реализацию. Межстатейный анализ создаёт только proposal.

## Research Exchange и приватность

```bash
research exchange export --person person-ivan --project graph-mamba-experiments --recipient person-ivan --output ivan-exchange.zip
research exchange import ivan-exchange.zip --dry-run
research exchange import ivan-exchange.zip
```

Пакет содержит manifest, SHA-256 checksums, разрешённые сущности знаний и релевантный архив экспериментов. Для адресного экспорта эксперименты фильтруются по ID запусков, явно связанных с включёнными идеями и гипотезами; посторонние запуски и сводки по всем запускам не включаются. Необходимые связанные сущности включаются транзитивно, если это разрешено их visibility.

- `private` по умолчанию исключается.
- `shared` идеи/комментарии/гипотезы включаются только при адресной применимости к выбранному человеку/проекту.
- Записи о людях по умолчанию приватные; ID получателя может остаться в фильтре архива без экспорта метаданных человека.
- `public` может включаться в соответствии с фильтрами.
- Применимость идеи не отменяет её visibility.
- Ссылки на исключённые приватные сущности опускаются, содержимое не раскрывается.
- API-ключи, `llm.yaml`, очередь и raw LLM responses не включаются.
- Конфликты становятся proposals; существующие записи не перезаписываются, удаления не распространяются.
- Перед импортом проверяются пути ZIP, checksums, схемы и ссылки во внешнем и вложенном архиве.

`research archive` без фильтров person/project/paper сохраняет прежний формат архива только экспериментов. Фильтрованный `research archive --person ...` формирует Research Exchange bundle. Markdown- и static-site-экспорты остаются отдельными односторонними форматами представления.

## Telegram Desktop export

```bash
research telegram import result.json --chat "Research group"
```

Поддерживаются JSON-экспорты Telegram Desktop. Сообщения становятся приватными `Comment` proposals с provenance и извлечёнными ссылками. Каноническая база напрямую не изменяется; подключение к аккаунту или Telegram API не выполняется.

## Проверка схем и миграции

```bash
research knowledge check
research knowledge migrate
research knowledge migrate --apply
```

`knowledge migrate` по умолчанию только показывает план. `--apply` явно записывает миграции. Проверка указывает путь YAML-файла, отсутствующие поля, неверные visibility/provenance, дублирующиеся ID, неразрешённые или типизированно несовместимые ссылки, неизвестные предикаты и возможные дубликаты. Совпадение названий и aliases — предупреждение, а не автоматическое слияние.

## Объём и ограничения

- Нет БД, сервера, обязательного внешнего сервиса, embedding-модели или дополнительных зависимостей в базовой установке.
- Whoosh и embeddings остаются необязательными будущими расширениями; базовый лексический поиск всегда доступен.
- Google Sheets поддерживается через CSV export и mapping колонок, не через прямой Sheets API.
- PDF text extraction необязателен и требует `pypdf`.
- Telegram поддерживает экспорт JSON, а не синхронизацию живых сообщений.
- Формулы хранятся; ReMgu не является системой компьютерной алгебры.
- Тесты не вызывают реальные API: для LLM используются deterministic stubs/mocks.
