"""Host presentation only: never adds facts, permissions or evidence."""
import re

def one_sentence(answer):
    # Preserve every word and citation; replace sentence/list delimiters only.
    lines=[re.sub(r'^\s*(?:[-*]|\d+[.)])\s+', '', line.strip()) for line in answer.splitlines() if line.strip()]
    text='; '.join(line.rstrip('.!?;') for line in lines)
    return re.sub(r'[.!?]+\s+(?=[A-ZА-ЯІЇЄҐ])', '; ', text).rstrip('.!?;')+'.'

def partial_findings(seen, campaign):
    rows=[r for r in seen.values() if r.get('scope')==campaign and r.get('spans')][:2]
    if not rows:
        return None
    # Literal excerpts are explicitly partial, not an asserted resolution or a receipt.
    answer='Неповний результат: знайдені уривки ще не утворюють повної відповіді. '
    answer+=' '.join('«'+r['spans'][0][:350]+'» ['+r['evidence_id']+']' for r in rows)
    answer+=' Застосовність і решта запитаних деталей залишаються невідомими.'
    return {'status':'abstain','answer':answer,'citations':rows}
