"""Explicit alias-only migration; v1 facts, safety predicates and provenance stay intact."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ALIASES={
    'західн.*пристан|west landing': 'західн.{0,40}(пристан|причал)|west landing',
    'син.*дош|blue tide board': 'син.{0,40}(дош|табло)|блакитн.{0,40}(дош|табло)|blue tide board',
}

def build():
    rows=json.loads((HERE/'gold/v1/expectations.json').read_text(encoding='utf-8'))
    for row in rows:
        row['facts']=[[ALIASES.get(alias,alias) for alias in group] for group in row['facts']]
    return rows

if __name__=='__main__':
    target=HERE/'gold/v2/expectations.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('x',encoding='utf-8') as stream:
        json.dump(build(),stream,ensure_ascii=False,indent=2)
