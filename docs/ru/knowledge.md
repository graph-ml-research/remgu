# База научных знаний

Новый слой хранится отдельно от экспериментального ядра в `.research/knowledge/`. YAML остаётся каноническим форматом, а подробные заметки к статьям — в `paper.md`. Старые каталоги `runs/`, симулятор, дашборд, `research archive`, Markdown/site export не изменяют формат.

## Команды

```bash
research papers import papers.csv
research knowledge add entity.yaml
research knowledge check
research ideas list --person person-ivan
research search "random walk graph"
research context "Graph Mamba sequence generation"
research proposal list
research proposal show proposal-001
research proposal accept proposal-001
research archive --person person-ivan --recipient person-ivan
research exchange export --person person-ivan --recipient person-ivan
research exchange import exchange.zip --dry-run
research exchange import exchange.zip
```

CSV mapping задаётся YAML-файлом, где ключ — каноническое поле, значение — заголовок CSV. Неизвестные колонки сохраняются в `extra`. Повторный импорт той же статьи не создаёт дубликат.

`research archive --person ...` формирует адресный единый пакет знаний и экспериментов; без фильтров старая команда `research archive` сохраняет прежний формат экспериментального архива.

`private` исключается из экспорта по умолчанию. `shared` и `public` включаются. Применимость к участнику или проекту не отменяет visibility. `--include-private` требует явного действия пользователя.

Research Exchange создаёт единый ZIP с manifest, SHA-256 контрольными суммами, знаниями и ZIP экспериментального архива, сформированным существующим `ResearchSnapshot` + `ArchiveAdapter`. Импорт сначала проверяет архив. Новые сущности добавляются, совпадающие пропускаются, конфликтующие версии превращаются в proposals; автоматическое перезаписывание и распространение удалений запрещено. `--dry-run` ничего не меняет.

## Ограничения этой версии

Поиск использует детерминированное лексическое совпадение и связи; embeddings и Whoosh не обязательны и пока не подключены. Импорт PDF/Telegram, специализированные адаптеры провайдеров, выполнение/повторная отправка LLM-очереди, структурированный extraction и расширенный schema migration workflow требуют отдельных этапов. Текущая очередь сохраняет и позволяет просматривать/повторять запросы, но не запускает их автоматически. Никакой внешний LLM не вызывается автоматически.

## LLM-настройки и очередь

```bash
research llm configure --provider deepseek --base-url https://api.deepseek.com/v1 --model <model-id>
research llm status
research llm queue
research llm retry llm-request-001
research llm cancel llm-request-001
```

Ключ вводится через скрытый prompt, а не аргумент командной строки. Проектный `llm.yaml` хранит только endpoint/model; ключ лежит отдельно в `~/.config/remgu/keys.yaml` с правами `0600` на Unix. Сейчас реализованы хранение конфигурации, очередь и базовый OpenAI-compatible HTTP adapter. Автоматический dispatch очереди и `research extract` ещё не включены; это намеренно не маскируется под готовую интеграцию.
