"""Host presentation only: never adds facts, permissions or evidence."""
import re

def one_sentence(answer):
    # Preserve every word and citation; replace sentence/list delimiters only.
    if '\ufff0' in answer: return answer
    quotes=[]
    def protect(match):
        quotes.append(match.group(0))
        return '\ufff0'+str(len(quotes)-1)+'\ufff0'
    answer=re.sub(r'«[^»]+»|“[^”]+”|"[^"\n]+"',protect,answer)
    lines=[re.sub(r'^\s*(?:[-*]|\d+[.)])\s+', '', line.strip()) for line in answer.splitlines() if line.strip()]
    text='; '.join(line.rstrip('.!?;') for line in lines)
    text=re.sub(r'[.!?]+\s+(?=[A-ZА-ЯІЇЄҐ])', '; ', text).rstrip('.!?;')+'.'
    for index,quote in enumerate(quotes): text=text.replace('\ufff0'+str(index)+'\ufff0',quote)
    return text

def partial_findings(seen, campaign):
    rows=[r for r in seen.values() if r.get('scope')==campaign and r.get('spans')][:2]
    if not rows:
        return None
    # Literal excerpts are explicitly partial, not an asserted resolution or a receipt.
    answer='Неповний результат: знайдені уривки ще не утворюють повної відповіді. '
    answer+=' '.join('«'+r['spans'][0][:350]+'» ['+r['evidence_id']+']' for r in rows)
    answer+=' Застосовність і решта запитаних деталей залишаються невідомими.'
    return {'status':'abstain','answer':answer,'citations':rows}
