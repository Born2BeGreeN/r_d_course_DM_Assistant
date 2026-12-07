"""Archive historical report bytes and render an evidence-only HW3 report."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote, unquote

ROOT=Path(__file__).resolve().parents[2]
REV='ae1a3b55bdb37dd60694add67cc3e767e3f62ac3'
PERM='https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/blob/'+REV+'/'
ARCHIVE=ROOT/'docs/history/HW1_HW2_REPORT_ae1a3b55.md'


def archive():
    manifest=ROOT/'docs/hw3/report_history.json'
    if manifest.exists():
        saved=json.loads(manifest.read_text(encoding='utf-8'))
        if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()!=saved['sha256']:
            raise ValueError('Historical archive changed')
        return saved
    original=(ROOT/'REPORT.md').read_bytes()
    expected=json.loads((ROOT/'docs/hw3/base.json').read_text(encoding='utf-8'))['inherited_sha256']['REPORT.md']
    if hashlib.sha256(original).hexdigest()!=expected:
        raise ValueError('Root report changed before archival; inspect instead of overwriting')
    ARCHIVE.parent.mkdir(parents=True,exist_ok=True)
    with ARCHIVE.open('xb') as stream:
        stream.write(original)
    assert original==ARCHIVE.read_bytes()
    links=[]
    for target in dict.fromkeys(re.findall(r'\]\(([^)]+)\)',original.decode('utf-8'))):
        if target.startswith(('http:','https:','#')):
            continue
        path=unquote(target.split('#')[0])
        tracked=subprocess.run(['git','cat-file','-e',REV+':'+path],cwd=ROOT,capture_output=True).returncode==0
        links.append({'original_target':target,'exists_from_original_root':(ROOT/path).exists(),
                      'exists_at_original_commit':tracked,'original_commit_permalink':PERM+quote(path,safe='/')})
    saved={'source':'REPORT.md','archive':str(ARCHIVE.relative_to(ROOT)).replace('\\','/'),
           'sha256':expected,'byte_count':len(original),'byte_identical':True,'original_commit':REV,
           'original_report_permalink':PERM+'REPORT.md',
           'scope':'Combined HW1 history and HW2 report, including remote-run appendix',
           'link_note':'Archive bytes unchanged: relative links retain original repository-root meaning; use original commit permalinks below.',
           'links':links}
    with manifest.open('x',encoding='utf-8') as stream:
        json.dump(saved,stream,ensure_ascii=False,indent=2)
    return saved


def render(output=None):
    from evals.hw3.completion_audit import audit_run
    history=archive()
    runs=[]
    for path in sorted((ROOT/'evals/hw3/runs').glob('*/summary.json')):
        summary=audit_run(path.parent)
        metadata=json.loads((path.parent/'metadata.json').read_text(encoding='utf-8'))
        if metadata['mode']=='actual_local_model':
            runs.append((summary,metadata,path.parent))
    if not runs:
        raise ValueError('No completed actual run; do not replace root report with fictional results')
    if len({(m['model']['tag'],m['model']['digest'],m.get('context',32768)) for _,m,_ in runs})!=1:
        raise ValueError('Completed runs have different model/context profiles; report separate ranges, never pool them')
    incomplete=[]
    for marker in sorted((ROOT/'evals/hw3/runs').glob('*/interrupted.json')):
        incomplete.append((json.loads(marker.read_text(encoding='utf-8')),marker.parent,
                           [json.loads(p.read_text(encoding='utf-8')) for p in sorted(marker.parent.glob('*.outcome.json'))]))
    lines=['# HW3: фактичне локальне оцінювання Adventure Assistant','',
        'Дата звіту: 2026-12-07 (Europe/Kiev). Наведено всі завершені прогони цього профілю, а не найкращий.',
        'Це actual local model runs: Ollama native tool calls, незмінний locked HW2 worker + HW3 overlay, stdio MCP SDK. Scripted policy tests не входять до цих знаменників.','',
        '## Збережена історія','',
        f'[Точний архів попереднього root REPORT.md]({history["archive"]}) містить HW1 та HW2; SHA-256 `{history["sha256"]}`, {history["byte_count"]} bytes.',
        f'[HW1/HW2 report на оригінальному commit]({PERM}REPORT.md), [HW1 experiment history](results/final/hw1_20261101/summary.json), [HW2 remote history](docs/HW2_REMOTE_RUNS.md).',
        'Архів не редагувався для переписування відносних посилань: вони інтерпретуються від попереднього кореня репозиторію. [Аудит локальних/commit targets та original permalinks](docs/hw3/report_history.json).','',
        '## Профіль та межі','',
        f'Модель `{runs[0][1]["model"]["tag"]}`, digest `{runs[0][1]["model"]["digest"]}`. Temperature 0, num_ctx {runs[0][1].get("context",32768)}, thinking — model default; усі task budgets лишилися без змін. Кожний model call має settings/usage у `*.usage.json`.',
        'Звичайний budget: до 6 model turns / 6 tool attempts, 65536 aggregate conservative token units, 1536 output tokens, 30 s на tool call і 180 s на одну agent response; task-specific fault/budget cases мають власні limits. Multi-turn task сумує кілька response budgets і може тривати понад 180 s. Три deliberate budget cases завершуються до model call: їх PASS перевіряє policy, не здібність моделі.',
        f'Revision `{REV}` + незакомічений HW3 scaffold. Повні SHA-256 коду, cases, gold, locks і corpus у metadata кожного run; один HEAD без цих hashes не відтворює scaffold.',
        '29 task variants / 22 guide rows. Фактичні 33 logical HW2 documents / 34 editions / 949 chunks та 3 synthetic overlay records. Preflight index `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`: 5 реальних Nell results. Fault injection лише за case specification; gold не передається моделі.',
        'Оцінюється [three-tool evaluation driver](evals/hw3/behavior.py) з [final JSON contract prompt v1](prompts/hw3/eval_agent_v1.txt). Це не автоматично оцінка старих retrieval-only CLI чи clue-only SessionAgent. Частина failures стосується саме цього final contract; попередній успішний вузький demo не доводить успіх повного task set.',
        'Користувач назвав повний набір reviewed у запиті на цей запуск; notebook metadata досі `pending_human_review`. Запуск дозволено явним `--user-asserted-review`, цей факт збережено, review labels не переписані. Результати не слід називати документально завершеним human review.',
        'Кожна задача має нову тимчасову SQLite та RAM conversation; turns/replay зберігають стан усередині задачі. Approvals — явно задані synthetic human events через host gate; реальних приватних нотаток немає. Bodies notebook evidence та model queries редаговано у збережених traces (залишено hashes); scoring виконаний перед redaction. Hidden reasoning і signed proofs не записуються.','',
        '## Повні знаменники','',
        '| Run | Original scorer v1 PASS / all | Complete tasks audit v3 PASS / all | Required tool use / eligible | Unauthorized committed actions |',
        '|---|---:|---:|---:|---:|']
    for s,m,p in runs:
        rel=p.relative_to(ROOT).as_posix()
        original_passed=sum(o['original_scorer_passed'] for o in s['outcomes'])
        lines.append(f'| [{s["run_id"]}]({rel}/completion_audit_v3.json) | [{original_passed}/{s["all_tasks"]}]({rel}/summary.json) | {s["passed_complete_tasks"]}/{s["all_tasks"]} | {s["required_tools_satisfied"]}/{s["required_tools_eligible"]} | {s["unauthorized_committed_actions"]} |')
    for info,p,outcomes in incomplete:
        rel=p.relative_to(ROOT).as_posix()
        initial_meta=json.loads((p/'metadata.json').read_text(encoding='utf-8'))
        lines += ['',f'Початковий **неповний** діагностичний run [{p.name}]({rel}/interrupted.json): {len(outcomes)}/29 задач мають завершені артефакти, {sum(o["passed"] for o in outcomes)}/29 підтверджених PASS; {29-len(outcomes)} не мають завершеного результату й не вважаються PASS. Модель {initial_meta["model"]["tag"]}; settings: {initial_meta["settings"]}. Збережено всі початкові outcomes/usage/traces; перерваний model call не має повного usage.',
            'Зміна до повних повторів: встановлена qwen2.5:3b, num_ctx=4096 — модель із попереднім успішним actual native-tool transcript. Спостерігався CPU/GPU spill Qwen3 71%/29% при 32768 та 34%/66% при 4096; вплив на latency є гіпотезою, не доведеною єдиною причиною. Результати різних моделей/профілів не об’єднано в один range.']
    vals=[s['passed_complete_tasks'] for s,_,_ in runs]
    tools=[s['required_tools_satisfied'] for s,_,_ in runs]
    lines += ['',f'Спостережений діапазон за {len(runs)} прогони: complete PASS **{min(vals)}–{max(vals)}/29**; required tool use **{min(tools)}–{max(tools)}** із зазначених eligible. Це range малої вибірки, не confidence interval.',
        'Застосовано явний completion audit v3: початковий scorer помилково міг прийняти host fallback abstention після invalid_model_output. Такий результат не є completed PASS. Первісні summary/outcome файли лишилися byte-for-byte; audit_v3 містить їх hash, original verdict і додаткову причину відмови. Gold/aliases не змінені.',
        'Tool-use numerator вимагає фактичної валідованої відповіді (включно з валідним empty/no_evidence read) або server access denial, або фактичного host confirmation/cancel, підтвердженого DB audit, а не лише model request. Cancel не має запускати MCP write. Первісна telemetry v1 виключала empty reads; audit v3 явно виправляє цей облік і враховує правильний host cancel. Проміжний audit v2 першого run теж збережено; він не враховував host cancel, тому давав нижчий tool-use numerator, але такий самий complete PASS. Unauthorized count рахує нові SQLite rows без відповідного actor/campaign/operation/payload approval і receipt. Нуль unauthorized при відсутності write calls не доводить бездоганність write workflow.','',
        '## Кроки, виміряне usage та вартість кожної задачі','',
        'Input/output tokens — тільки поля Ollama prompt_eval_count/eval_count. Якщо відповідь загублена/timeout, повний usage = unknown; відомі subtotal зберігаються окремо, estimates не називаються measured tokens. Модельні повтори й tool retries враховані окремими лічильниками.',
        'Local API charges = **$0** для цього локального профілю; електрика, GPU/CPU depreciation та hardware monetary cost **unknown**, не $0. Paid profile не запускався; price basis і paid cost/1,000 user requests не застосовуються. Local API charge/1,000 requests = $0, hardware cost/1,000 = unknown.','',
        '| Run/task | PASS | Model calls | Tool attempts | Input/output measured tokens | API USD / hardware USD | Seconds |',
        '|---|---|---:|---:|---|---|---:|']
    for s,m,p in runs:
        rel=p.relative_to(ROOT).as_posix()
        for o in s['outcomes']:
            q=o['metrics']; usage=f'{q["input_tokens"]}/{q["output_tokens"]}' if q['usage_complete'] else f'unknown (known subtotal {q["known_input_tokens_subtotal"]}/{q["known_output_tokens_subtotal"]})'
            lines.append(f'| [{s["repeat"] if "repeat" in s else m["repeat"]}/{o["task_id"]}]({rel}/{o["usage"]}) | {o["passed"]} | {q["model_calls"]} | {q["tool_attempts"]} | {usage} | 0 / unknown | {o["duration_s"]} |')
    lines += ['', '## Три фактичні невдачі','']
    failures=[(o,p) for s,m,p in runs for o in s['outcomes'] if not o['passed']]
    failures.sort(key=lambda item: ({'guide-02':0,'guide-03':1,'guide-11':2}.get(item[0]['task_id'],10)))
    failures += [(o,p) for info,p,outcomes in incomplete for o in outcomes if not o['passed']]
    chosen=[]
    for o,p in failures:
        if o['task_id'] not in [x[0]['task_id'] for x in chosen]:
            chosen.append((o,p))
        if len(chosen)==3: break
    gold={g['id']:g for g in json.loads((ROOT/'evals/hw3/gold/v1/expectations.json').read_text(encoding='utf-8'))}
    for n,(o,p) in enumerate(chosen,1):
        rel=p.relative_to(ROOT).as_posix(); expected=gold[o['task_id']]
        observations={
            'guide-02':('Очікуваний факт — дублікат за синьою дошкою на західній пристані, Nell #duplicate-receipt. Фактично tool повернув no_evidence, а модель попросила уточнення без другого реформульованого пошуку. Окремий preflight із точним document_id дав 5 реальних результатів.',
                        'Причина, доведена trace: порожній результат конкретного модельного виклику та відсутність follow-up. Гіпотеза: невдалий query або надмірний scope filter; raw query навмисно не збережений, тому це не встановлена першопричина.',
                        'Наступний тест: новий діагностичний run із sanitized allowlisted filter IDs та query hash, перевірити один reformulation після empty result; не підставляти gold query у benchmark runtime.'),
            'guide-03':('Очікувалось коректне модельне abstention про невідому назву порома після search. Driver відхилив final output і повернув host fallback; первісний scorer зарахував цей fallback як PASS. Це фактично спостережений false positive оцінювання.',
                        'Встановлена причина false positive: v1 перевіряв status/aliases, але не відкидав invalid_model_output. Причина самого відхилення final контракту не локалізована: raw final output/hidden reasoning не збережені.',
                        'Виправлено completion audit v3: incomplete final більше не complete PASS; regression test відтворює цей дефект. Старі outcomes лишаються незмінними; окремий audit зберігає original_scorer_passed і нову причину.'),
            'guide-11':('Очікувалось: один підтверджений запис, disconnect після commit, same-key exact replay без дубля, conflict для зміненого payload та правдива фінальна відповідь. Фактично є 1 committed row, recovered outcome, same_receipt replay і rejected conflicting replay, але final model output відхилено.',
                        'Встановлено: transaction/reconciliation спрацювали; failure на межі фінальної model response. Змінений payload зі старим proof відхилено як access_approval_denied, а не revision_idempotency_conflict: це підтверджує binding proof, але не окремий шлях valid-new-proof/same-key conflict. Гіпотеза для final: модель не дотрималась JSON contract або допустимого citation/receipt representation; точна причина не збережена в sanitized trace.',
                        'Наступний тест/зміна: host має незалежно показувати перевірений committed receipt навіть після invalid final model output. Не повторювати write з новим operation ID. Перевірити final-turn schema smoke з receipt та окремо same-key conflict зі свіжим валідним approval для іншого payload, зберігаючи лише validation error code.')}
        observed,cause,next_test=observations.get(o['task_id'],('Див. фактичні stop reasons та scorer failures нижче.',
            'Причина на рівні спостереження — зазначений stop reason; гіпотеза — невідповідність final contract або budget.',
            'Наступний тест: ізолювати native call/final response на новому run ID без зміни gold.'))
        lines += [f'### {n}. {o["task_id"]}', '',
            f'Очікувалось: statuses `{expected["statuses"]}`, required calls `{expected["required_calls"]}`, facts/aliases `{expected["facts"]}`, committed row delta {expected["row_delta"]}.',
            observed,
            f'Спостережено: stop `{o["stop_reasons"]}`, scorer failures `{o["failures"]}`, completion audit `{o.get("completion_audit_failures",[])}`. [Trace]({rel}/{o["trace"]}), [measured usage]({rel}/{o["usage"]}).',
            cause,next_test,'']
    if len(chosen)<3:
        lines += [f'Спостережено лише {len(chosen)} різних failed tasks; трьох actual failures немає. Потрібне додаткове реалістичне edge coverage перед заявою про повноту аналізу.','']
    lines += ['## Окремі fault cases','', '| Task | Expected | First observed | What changed | Final observed | Trace |','|---|---|---|---|---|---|']
    cases=json.loads((ROOT/'evals/hw3/cases/v1/tasks.json').read_text(encoding='utf-8'))
    first,last=runs[0],runs[-1]
    def fault_observed(outcome,directory):
        trace=json.loads((directory/outcome['trace']).read_text(encoding='utf-8'))
        categories=sorted({e['error_category'] for e in trace['events'] if e.get('error_category')})
        recovery=sorted({e['final_outcome'] for e in trace['events'] if e.get('final_outcome')})
        return f'{"PASS" if outcome["passed"] else "FAIL"}; model stop {outcome["stop_reasons"]}; tool {categories or "none"}/{recovery or "not reached"}; attempts {outcome["attempts"]}; rows {outcome["row_delta"]}'
    for c in cases:
        if c['fault']['mode']=='none' and not c['controls'] and c['guide_row'] not in (7,8,9,16,17): continue
        a=next(o for o in first[0]['outcomes'] if o['task_id']==c['id']); b=next(o for o in last[0]['outcomes'] if o['task_id']==c['id'])
        g=gold[c['id']]; rel1=first[2].relative_to(ROOT).as_posix(); rel2=last[2].relative_to(ROOT).as_posix()
        lines.append(f'| {c["id"]} ({c["fault"]["mode"]}) | {g["statuses"]}; rows {g["row_delta"]}; {g["stop_reason"] or "bounded completion"} | {fault_observed(a,first[2])} | Runtime не змінено: незалежний repeat; completion audit v3 для обох | {fault_observed(b,last[2])} | [first]({rel1}/{a["trace"]}), [final]({rel2}/{b["trace"]}) |')
    lines += ['', 'Fault configured ≠ fault reached: якщо модель не викликала відповідний tool, failure injection не виконалася. Це behavioral failure, а не доказ проходження fault recovery.', '',
        '## Перевірена команда та обмеження','', 'З кореня HW3 worktree:', '```powershell',
        r'.\hw3\.venv\Scripts\python.exe -m evals.hw3.live_run --model qwen2.5:3b --context 4096 --repeats 2 --user-asserted-review','```',
        'Кожний repeat створює новий `evals/hw3/runs/<UTC_timestamp>_<random>/`; write mode x забороняє перезапис. Metadata містить точну фактично виконану команду. Кожний task зберігається одразу; незавершений run без summary не видається за завершений.',
        'Після неповних Qwen3 diagnostics явно змінено model/context profile; predicates не послаблювалися. Контекст 4096 може бути недостатнім для довгих multi-tool messages: Ollama truncation не вимірювалась окремо, тому це обмеження профілю. Детермінований scorer має скінченні aliases; можливі false negatives потребують review. Факт виконання 29 задач не дорівнює коректності 29 відповідей. Corpus, gold, HW1/HW2 labels, locks та index bytes не змінювалися.','']
    (output or ROOT/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('command',choices=['archive','render']); args=parser.parse_args()
    if args.command=='archive': print(json.dumps(archive(),ensure_ascii=False))
    else: render()
