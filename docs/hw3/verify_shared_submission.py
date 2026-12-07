"""Read-only audit of intended deliverables. No model or network calls."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote
from hw3.__main__ import validate

ROOT=Path(__file__).resolve().parents[2]
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def audit():
    checked=[];broken=[]
    for relative in ['README.md','REPORT.md','REFLECTION.md','docs/hw3/SUBMISSION_CHECKLIST.md',
                     'docs/hw3/SIX_STEP_ITERATION.md','docs/hw3/ALIAS_REVIEW_V2.md']:
        path=ROOT/relative
        content=re.sub(r'```.*?```','',path.read_text(encoding='utf-8-sig'),flags=re.S)
        for target in re.findall(r'\]\(([^)]+)\)',content):
            if re.match(r'\w+://|mailto:',target): continue
            target=unquote(target.strip('<>'))
            file,_,anchor=target.partition('#')
            dest=(path.parent/file).resolve() if file else path
            item={'from':relative,'target':target,'exists':dest.exists()}
            if dest.is_file() and anchor and dest.suffix in ('.md','.html'):
                text=dest.read_text(encoding='utf-8-sig')
                anchors=set(re.findall(r'(?:id|name)=[\"\x27]([^\"\x27]+)',text))
                for heading in re.findall(r'^#+\s+(.+)$',text,re.M):
                    anchors.add(re.sub(r'[^\w\- ]','',heading.lower().replace('`','')).replace(' ','-'))
                item['anchor_exists']=anchor in anchors
            checked.append(item)
            if not item['exists'] or item.get('anchor_exists') is False: broken.append(item)
    files=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard'],cwd=ROOT,text=True).splitlines()
    new=[p for p in set(files) if p.startswith(('hw3/','evals/hw3/','prompts/hw3/','docs/hw3/','docs/history/'))]
    forbidden=[p for p in new if any(x in Path(p).parts for x in ('.venv','runtime','__pycache__'))
               or Path(p).name=='.env' or Path(p).suffix in ('.sqlite3','.onnx','.gguf')]
    return {'bootstrap':validate(),'local_links_checked':len(checked),'broken_links':broken,
            'forbidden_submission_files':forbidden,'hw3_file_count':len(new),
            'locks':{p:sha(ROOT/p) for p in ['uv.lock','hw2/uv.lock','hw3/uv.lock']},
            'human_journal_sha256':sha(ROOT/'docs/hw3/REFLECTION_JOURNAL.md'),
            'provider_report_archive_sha256':sha(ROOT/'docs/history/HW3_REPORT_provider_iteration_20261207.md')}

if __name__=='__main__':
    result=audit();print(json.dumps(result,ensure_ascii=True,indent=2))
    raise SystemExit(bool(result['broken_links'] or result['forbidden_submission_files']))
