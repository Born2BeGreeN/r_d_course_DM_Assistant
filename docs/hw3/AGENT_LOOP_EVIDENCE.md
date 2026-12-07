# Single-agent loop · 2026-12-05

Реалізація у `hw3/agent.py`, `model.py`, `ollama_transport.py` та
`capability_smoke.py`. Англомовний prompt — `prompts/hw3/agent_v1.txt`,
native tool description — `search_native_v1.txt`; версія 1.0.0,
історія — `AGENT_CHANGELOG.md`. Нових залежностей або змін locks немає.

Один агент сам обирає native tool call, повторний пошук зі зміненим запитом,
відповідь, уточнення або відмову. Keyword routing, завантаження benchmark labels
та обов'язкового retrieval перед кожним повідомленням немає. Доступний тільки
read tool search_adventure. Session read/write tools не оголошені моделі;
спроби їх викликати повертають TOOL_DISABLED і витрачають attempt.

## Контроль виконання

Defaults: 6 model turns, 6 total tool attempts, 65 536 aggregate token reservation,
768 reserved output tokens/turn, context 32 768, model timeout 90 s, tool timeout
30 s, overall deadline 180 s, один model retry, максимум 4000 символів відповіді.
Усі параметри доступні через CLI. Кожен повтор моделі витрачає turn і повний
token reservation; кожен tool call, включно з invalid/disabled і кількома calls
в одному turn, витрачає attempt. Автоматичного tool retry немає: новий виклик
обирає модель, з тим самим загальним лімітом. Час очікування обмежено залишком deadline.

Вхідний token estimate — UTF-8 bytes серіалізованого запиту плюс 4096 для template.
Це консервативна оцінка, не вимірювання tokenizer. До inference резервується також
повний output cap; використаний reservation не повертається навіть після помилки.
Фактичні prompt_eval_count/eval_count, якщо отримані, записуються окремо; якщо їх
сума перевищує reservation, списується більша величина і перевіряється ceiling.
Це ліміт за обліковою оцінкою: без pinned tokenizer adapter не доводить абсолютний
верхній bound фактичних внутрішніх tokens для довільної іншої моделі.
Ollama отримує num_predict і num_ctx; length finish відхиляється.

Model HTTP transport працює в окремому subprocess із timeout/kill, тільки через
127.0.0.1:11434, без proxy/redirect, без платного provider fallback. Перед chat
потрібен local model inspection; cloud tags/remote metadata та model stubs відхиляються.
Read tool використовує попередній окремий HW2 worker; timeout тепер kill/reap
асинхронно, без додаткових 5 секунд grace. Зовнішній watchdog повертає керування
при deadline, відкидаючи пізній результат. Injected test callbacks не можна
примусово зупинити в Python thread; production adapters мають власні subprocess
timeouts. Коротке очищення handles/OS scheduling може завершитися після deadline;
нові model/tool requests після нього не запускаються.

При вичерпанні ліміту фінальний текст будує код із literal prefixes уже валідованих
excerpts і локаторів; додає явне повідомлення про неповноту. Модельний незавершений
текст не використовується. Звичайні final citations перевіряються на належність до
отриманих IDs, але це не semantic entailment verifier. Мова й фактичність звичайних
модельних відповідей потребують подальших evals; prompt вимагає української.

Логи — `hw3/runtime/events/*.jsonl`, ignored, exclusive create. Поля: run/turn,
model tag/digest, call/attempt IDs, tool, duration, outcome, evidence IDs, measured
usage або labelled estimate, charged tokens, stop_reason. Немає request text,
tool arguments/results, model content, exception text або hidden reasoning.
Поле thinking відкидається transport-ом і не зберігається. Синтетичний scripted
adapter існує лише у `hw3/tests/test_agent.py`.

## Фактичний capability smoke

[Незмінний JSON результат](evidence/capability_20261205_fab839d8.json).
Ollama **0.40.13**, model **qwen2.5:3b**, фактичний `/api/tags` digest:
`357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`.
Запит був окремим smoke про square ledger mark Nell Vey з заданим document_id,
не запуском benchmark набору. Моделі надіслано native tool schema.

Спостережено:

1. Turn 1: структурований native search_adventure call, input schema прийнята;
   реальний read-only tool повернув валідний порожній `results`.
2. Результат передано назад як `role=tool`, `tool_name=search_adventure`.
3. Turn 2: модель відповіла, але final JSON contract не пройдено.
   Stop reason **invalid_final**, повний smoke **failed**.

Отже, native call і tool-result feedback спостерігались; придатної фінальної
відповіді не отримано. Це не доказ відсутності native tool support загалом і не
доказ придатності кандидата до production agent loop. Raw final/arguments не
збережено відповідно до політики sanitized logs, тому причину порожнього scope
або конкретне порушення final не приписано моделі без доказів.

Виміряно два model calls: prompt tokens 653 + 809, output tokens 69 + 95,
разом 1626. Облікове списання з reserve — 16 475. Один tool attempt, близько
15,86 s до stop. На першому виконанні smoke CLI надрукував status=failed із
exit 0; надалі виправлено exit 1 для failure і додано окремі stage flags.
Старий JSON не переписували, повторний live run заради цих полів не робили.

Локальний наступний кандидат: [qwen3:4b](https://ollama.com/library/qwen3:4b),
який каталог Ollama позначає tools; [офіційний native tool flow](https://docs.ollama.com/capabilities/tool-calling)
демонструє Qwen3. Це сумісний за документацією варіант, **не локально перевірений**.
Його не завантажували й не запускали; автоматичної або платної заміни немає.

## Перевірки й наступна дія

28 offline unit tests пройшли, включно з no-tool, one-tool roundtrip, repeated
search, token/context/turn/tool limits, multiple calls, retry accounting,
late model/tool response, output cap, citations, disabled write та log redaction.
`python -m hw3`: усі 20 inherited hashes збігаються. `git diff --exit-code HEAD`
порожній: HW2, frozen labels, corpus, workflows і old locks не змінені.
Раніше заповнені human fields журналу збережено.

Наступна ручна дія: переглянути failure evidence та prompt; вирішити, чи
окремим кроком тестувати qwen3:4b або поліпшувати протокол для поточного кандидата.
MCP і real session writes залишаються наступними кроками.
