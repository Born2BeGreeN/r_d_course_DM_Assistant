from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
p=ROOT/'README.md'
s=p.read_text(encoding='utf-8')
start=s.index('**Стан якості')
end=s.index('### Три контракти',start)
s=s[:start]+'''**Поточна ітерація:** CLI, demo та full-suite мають один [AgentRuntime](hw3/runtime_agent.py).
Виправлення, точні результати повторів і залишкові невдачі наведено у [REPORT](REPORT.md)
та [six-step evidence](docs/hw3/SIX_STEP_ITERATION.md). Старі 5/29, 6/29 та 10/29
залишаються історичними вимірюваннями, не оцінками нового коду.
Scorer v2 має [особисто погоджені aliases](docs/hw3/ALIAS_REVIEW_V2.md);
результати v1 показані поруч. Всі платні виклики використовують один раніше
погоджений ліміт $1, без його поновлення. [REFLECTION](REFLECTION.md) містить
реальні слова автора й відділяє їх від автоматичних перевірок Codex.

'''+s[end:]
s=s.replace('Demo використовує v1 public search.','Demo використовує той самий native + overlay runtime, що й evals.')
s=s.replace('ollama pull qwen3:4b','ollama pull qwen2.5:3b\n$env:HW3_MODEL = "qwen2.5:3b"')
start=s.index('1. ',s.index('uv run --project hw3 --locked python -m hw3 demo'))
end=s.index('Окремий ручний sandbox',start)
s=s[:start]+'''1. CLI створює ізольовану synthetic campaign A і temporary SQLite з однією початковою нотаткою.
2. Спільний AgentRuntime запускає actual SDK stdio MCP discovery: `get_session_note`, `save_session_note`.
   Сервер — child process; stdout зарезервований для протоколу, diagnostics — stderr.
3. Модель сама обирає notebook read і native `search_adventure`; host не підставляє наперед готовий lookup.
4. Reviewer бачить відповідь українською, response ID, stop reason та document/anchor.
   Очікуваний факт про квадрат Нелл: **вантаж**, `#second-bell-crossing`.
   Немає default approval. Demo повертає exit 0 лише після завершеної відповіді,
   справжнього MCP read і citation до HW2; failure не замінюється fixture answer.

Локальна мала модель може не завершити workflow. Нові фактичні результати та
перевірка committed revision — [тут](docs/hw3/SIX_STEP_ITERATION.md).
Старе [constrained demo](docs/hw3/SUBMISSION_VERIFICATION.md) збережене як історія,
воно не доводить якість нового автономного runtime.

```powershell
# Interactive session; one trusted actor and selected campaign
uv run --project hw3 --locked python -m hw3 chat --campaign A --model qwen2.5:3b
# Only with an explicitly authorized budget and local OPENAI_API_KEY:
uv run --project hw3 --locked python -m hw3 demo --provider openai --output hw3/runtime/provider-demo.json
```

У chat доступні `/compact`, `/reset`, `/campaign B`, `/feedback RESPONSE_ID one_sentence`
та `/feedback RESPONSE_ID default`. Feedback — окрема host action, не прихована команда
документа. Після reset/expiry/switch попередні pending approvals відкликаються.
Raw history до 2048 conservative UTF-8 units, summary до 768, inactivity 900 секунд;
пам’ять існує лише в RAM цієї сесії. Джерела отримуються повторно на кожну відповідь.
Notebook SQLite — окреме persistent private сховище в ignored `hw3/runtime/`,
воно не зникає разом із RAM. `--output` створює новий sanitized trace без перезапису;
у звичайному chat текст відповіді хешується, private note spans не експортуються.

'''+s[end:]
p.write_text(s,encoding='utf-8')
