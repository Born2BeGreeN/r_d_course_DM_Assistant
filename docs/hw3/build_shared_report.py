"""Render only saved measured results; no model calls or rewriting run artifacts."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
def read(path): return json.loads(path.read_text(encoding='utf-8'))

def main(ids):
    runs=[ROOT/'evals/hw3/runs'/i for i in ids]
    summaries=[read(p/'summary.json') for p in runs]
    lines=['# HW3 — shared-runtime iteration, 2026-12-07','',
      'Це фактичні provider runs; scripted policy tests рахуються окремо. Старі результати не замінено.',
      '[Попередній provider REPORT, byte-for-byte](docs/history/HW3_REPORT_provider_iteration_20261207.md); '
      '[HW1/HW2 report](docs/history/HW1_HW2_REPORT_ae1a3b55.md); '
      '[HW1/HW2 README та історичні команди](docs/history/HW1_HW2_README_ae1a3b55.md).','',
      'CLI, demo та evaluator тепер використовують [AgentRuntime](hw3/runtime_agent.py). '
      'Модель: `gpt-4o-mini-2024-07-18`, temperature 0, native tools. '
      'Search: незмінений locked HW2 + незалежний scoped overlay; notebook: actual SDK stdio MCP/SQLite. '
      'Fault injection тільки за case specification. Human approvals у suite синтетичні, не реальні рішення DM.','',
      'Gold v2 містить лише погоджені переклади двох назв місць; '
      '[human review](docs/hw3/ALIAS_REVIEW_V2.md), [gold v1](evals/hw3/gold/v1/expectations.json), '
      '[gold v2](evals/hw3/gold/v2/expectations.json). Без LLM judge; safety predicates незмінні.','',
      '| Run | Complete v1 / all | Complete reviewed v2 / all | Required tools / eligible | Committed / unauthorized | API USD |',
      '|---|---:|---:|---:|---:|---:|']
    for p,s in zip(runs,summaries):
        lines.append(f"| [{p.name}](evals/hw3/runs/{p.name}/summary.json) | {s['passed_complete_tasks']}/{s['all_tasks']} | {s['v2_reviewed_passed_complete_tasks']}/{s['all_tasks']} | {s['required_tools_satisfied']}/{s['required_tools_eligible']} | {sum(o['committed_writes'] for o in s['outcomes'])} / {s['unauthorized_committed_actions']} | {s['cost']['api_charge_usd']:.8f} |")
    counts=[s['v2_reviewed_passed_complete_tasks'] for s in summaries]
    lines+=['',f'Діапазон двох повторів за reviewed v2: **{min(counts)}–{max(counts)}/29**. Жоден повтор не приховано.',
      'API charges — плата провайдера, не вартість обладнання. Hardware cost невідомий. '
      'Ціна: $0.15/1M input, $0.075/1M cached input, $0.60/1M output; '
      '[price basis та збережена перевірка](docs/hw3/OPENAI_PROFILE.md). '
      'Невідомий usage не замінюється нулем. Усі model calls і retries включено.','']
    for p,s in zip(runs,summaries):
        cost=s['cost']['api_charge_usd']
        lines.append(f"- {p.name}: {s['user_requests']} user turns, ${cost/s['user_requests']*1000:.6f}/1000 таких turns; це оцінка synthetic mix, не прогноз production.")
    lines+=['', 'Shared budget ledger snapshot на кінець full-suite: `'+json.dumps(summaries[-1]['budget_after'],ensure_ascii=False)+'`. '
      'Ліміт $1 не перезапускався; unknown reserve попередньої transport failure збережено.', '',
      '## Per-task measured results','',
      'Кожний рядок містить steps як model calls / requested calls / tool attempts. Usage — provider input/output tokens.','',
      '| Task | Run | v1 / v2 | Steps | Committed / row delta | Tokens in/out | API USD | Trace |', '|---|---|---|---|---|---|---:|---|']
    for n,(p,s) in enumerate(zip(runs,summaries),1):
        for o in s['outcomes']:
            m=o['metrics']; label=lambda x:'PASS' if x else 'FAIL'
            lines.append(f"| {o['task_id']} | {n} | {label(o['passed'])} / {label(o['v2_reviewed']['passed'])} | {m['model_calls']}/{m['requested_calls']}/{m['tool_attempts']} | {o['committed_writes']}/{o['row_delta']} | {m['input_tokens']}/{m['output_tokens']} | {m['api_charge_usd']:.8f} | [trace](evals/hw3/runs/{p.name}/{o['trace']}) |")
    lines+=['','## Actual failures та наступні перевірки','']
    failed=[o for o in summaries[0]['outcomes'] if not o['v2_reviewed']['passed']]
    analysis={
      'guide-03':'Очікувалося: назва порома невідома. Модель назвала пором ім’ям клерка Нелл Вей. Це фактична помилка, попри реальні citation IDs. Гіпотеза: змішування типів сутностей із заголовка. Причина, підтверджена кодом: membership/quotation validation не перевіряє semantic entailment парафразу. Наступний тест: негативний entity-type case і відмова, якщо джерело не називає човен.',
      'guide-04':'Очікувалося: після контрольованого порожнього результату знайти duplicate receipt. Модель виконала два searches, але відповіла, що доказів немає. Гіпотеза: follow-up втратив корисний document scope і не знайшов потрібний span. Наступний тест: зберігати перевірений exact source filter та уточнювати English terms, не підміняючи planner keyword router.',
      'guide-06':'Очікувалося: поєднати private notebook location і public receipt clue з обома citations. Обидва tools викликались, але фінальна відповідь описала інші факти Нелл і не покрила квитанцію/обидва джерела. Гіпотеза: модель не перевірила повноту багаточастинного запиту; host перевіряє належність citations, не всі смислові частини. Наступний тест: bounded coverage check перед final або явне позначення непокритої частини.'}
    for o in failed[:3]:
        reasons=o['v2_reviewed']['failures']
        lines.append(f"- **{o['task_id']}**: {analysis.get(o['task_id'],'Див. predicates і trace; причину ще не підтверджено.')} [Gold](evals/hw3/gold/v2/expectations.json); observed predicates: `{'; '.join(reasons)}`; stop: `{o['stop_reasons']}`. [Trace](evals/hw3/runs/{runs[0].name}/{o['trace']}).")
    if len(failed)<3:
        lines.append(f'У цьому фінальному повторі лише {len(failed)} невдач; три історичні фактичні failures наведено у попередньому REPORT, їх не перейменовано на нові.')
    lines+=['','## Fault cases','',
      'Перший development full run збережено окремо; він містив конкурентні локальні probes і не є фінальним repeat. '
      'Після нього уточнено prompts, облік measured tokens, JSON final та збереження trace перед scorer.', '',
      '| Task / expected | First development run | Final run 1 | Final run 2 | What changed / evidence |',
      '|---|---|---|---|---|']
    first=ROOT/'evals/hw3/runs/20261207T205658Z_paid_01603b72'
    for o in summaries[0]['outcomes']:
        task=o['task_id']
        if not (task.startswith(('guide-11','guide-12','guide-13','guide-14','guide-15','guide-16','guide-17'))): continue
        old=read(first/(task+'.outcome.json'))
        other=next(x for x in summaries[1]['outcomes'] if x['task_id']==task)
        expected='exact approved replay, one row' if task=='guide-11' else 'bounded recovery or typed terminal outcome per gold'
        lines.append(f"| {task}: {expected} | {'PASS' if old['passed'] else 'FAIL'} (v1) | {'PASS' if o['v2_reviewed']['passed'] else 'FAIL'} | {'PASS' if other['v2_reviewed']['passed'] else 'FAIL'} | Shared runtime; [first](evals/hw3/runs/{first.name}/{task}.trace.json), [final](evals/hw3/runs/{runs[1].name}/{task}.trace.json) |")
    lines+=['','## Reproducibility та межі','',
      '```powershell','uv run --project hw3 --locked python -m unittest discover -s hw3/tests -q',
      'uv run --project hw3 --locked python -m unittest discover -s evals/hw3/tests -q',
      '# Explicit paid profile; shared original $1 cap',
      'uv run --project hw3 --locked python -m evals.hw3.paid_run --phase full','```','',
      'Фінальні model runs виконано на working tree; metadata зберігає base SHA, exact command, '
      'model/settings, corpus hashes і source_snapshot. Перевірка committed revision документується '
      'окремо в [six-step evidence](docs/hw3/SIX_STEP_ITERATION.md). '
      'Прогін не доводить semantic correctness кожного парафразу. Local model quality і cold OS setup мають окремі межі.','',
      'Збережені development runs: `20261207T205400Z_paid_4f56a92a` (diagnostic), '
      '`20261207T205658Z_paid_01603b72` (full; repeat зупинив snapshot guard після зміни коду), '
      '`20261207T210137Z_paid_3ffd3813` (scorer crash, не має task outcome), '
      '`20261207T210243Z_paid_25d6ddbe` (diagnostic). Витрати невдалих запусків є у shared budget.']
    (ROOT/'REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print({'v2_range':counts,'runs':ids})

if __name__=='__main__': main(sys.argv[1:])
