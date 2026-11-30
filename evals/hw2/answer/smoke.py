"""Real local development smoke; no held-out quality claim."""
import json
from hw2.answer import run

cases = [
    ('no_evidence', 'Яка точна дата народження Nell Vey?', {'document_id': 'dm_redwater_nell_vey'}, 'insufficient_evidence'),
    ('wrong_adventure', 'Що означає квадратна позначка в журналі Nell Vey?', {'document_id': 'dm_witchlight_borrowed_echo_booth'}, 'insufficient_evidence'),
]
if __name__ == '__main__':
    for name, question, filters, expected in cases:
        result, path = run(question, filters)
        print(json.dumps(dict(case=name, decision=result['decision'], expected=expected, log=str(path)), ensure_ascii=False), flush=True)
        if result['decision'] != expected or result.get('execution_error'):
            raise SystemExit(1)
