"""Run once after development. The evaluator never passes labels/IDs to the verifier."""
import argparse
import csv
import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path
from time import perf_counter
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pjt05 import core
from pjt05.semantic import judge

LABELS = core.STATUSES

def read(path):
    with path.open(encoding='utf-8') as stream:
        groups = list(csv.reader(stream, delimiter='|'))[1:]
    assert all(len(g)==10 for g in groups) and all(g[0] in core.TOPICS for g in groups)
    rows = []
    for i, (topic, url, section, premise, *claims) in enumerate(groups, 1):
        for j, claim in enumerate(claims):
            rows.append(dict(id=f'{topic}-{i:02d}-{j+1}',topic=topic,url=url,section=section,
                             premise=premise,claim=claim,gold=LABELS[j//2]))
    assert len(set(x['claim'] for x in rows))==len(rows)
    return rows

def freeze():
    for line in (ROOT/'evaluation/frozen.sha256').read_text().splitlines():
        expected, path = line.split()
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==expected, path
    dev = read(ROOT/'evaluation/development.tsv')
    test = read(ROOT/'evaluation/holdout.tsv')
    assert len(test)==120 and len(dev)==24
    assert not {r['url'] for r in test}&{r['url'] for r in dev}
    assert not {r['claim'] for r in test}&{r['claim'] for r in dev}
    for t in core.TOPICS:
        assert Counter(r['gold'] for r in test if r['topic']==t)==dict.fromkeys(LABELS,20)
    return dev,test

def load_baseline(path):
    spec = importlib.util.spec_from_file_location('historic_core',path/'pjt05/core.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod

def evaluate(rows, baseline):
    predictions=[]
    for r in rows:
        source=dict(notes=[r['premise']],url=r['url'],locator=r['section'])
        # No evaluation metadata, labels or URLs as classification features.
        card=dict(id='claim',slide=1,claim=r['claim'],source_id='evidence')
        rec={'sources':{'evidence':source}}
        t=perf_counter(); before=baseline.check_card(card,rec); before_ms=(perf_counter()-t)*1000
        t=perf_counter(); after=core.check_card(card,rec); after_ms=(perf_counter()-t)*1000
        d=judge(card['claim'],source)
        predictions.append(dict(**r,source_only=LABELS[2],p0=before['status'],p1=after['status'],
                                p0_ms=before_ms,p1_ms=after_ms,method=d.method,reason=after['reason'],
                                matched_note=d.note_index,locator_present=bool(after['locator'] and after['url'])))
    return predictions

def metrics(rows, key):
    m=[[sum(x['gold']==a and x[key]==b for x in rows) for b in LABELS] for a in LABELS]
    correct=sum(m[i][i] for i in range(3))
    return dict(confusion=m,accuracy=correct/len(rows),correct=correct,
                false_support=m[1][0]+m[2][0],contradiction_as_support=m[1][0],
                support_recall=m[0][0]/sum(m[0]),support_precision=m[0][0]/sum(row[0] for row in m) if sum(row[0] for row in m) else None,
                correct_claim_review=(m[0][1]+m[0][2])/sum(m[0]),refutation_recall=m[1][1]/sum(m[1]),
                unknown_recall=m[2][2]/sum(m[2]),
                total_ms=sum(x.get(key+'_ms',0) for x in rows),
                matched_note_rate=(sum(x['matched_note'] is not None for x in rows if x[key]!=LABELS[2])/sum(x[key]!=LABELS[2] for x in rows) if key=='p1' and any(x[key]!=LABELS[2] for x in rows) else None))
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--baseline-root',type=Path,required=True)
    p.add_argument('--split',choices=['development','holdout'],required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    dev,test=freeze()
    rows=evaluate(dev if a.split=='development' else test,load_baseline(a.baseline_root))
    out=dict(split=a.split,labels=LABELS,n=len(rows),baseline_core_sha256=hashlib.sha256((a.baseline_root/'pjt05/core.py').read_bytes()).hexdigest(),
             semantic_sha256=hashlib.sha256((ROOT/'pjt05/semantic.py').read_bytes()).hexdigest(),
             locator_present=sum(x['locator_present'] for x in rows),
             groups={t:{k:metrics([r for r in rows if t=='all' or t==r['topic']],k) for k in ('source_only','p0','p1')} for t in ('all',*core.TOPICS)},predictions=rows)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    core.write_json(a.output,out)
    print(json.dumps(out['groups']['all'],ensure_ascii=False,indent=2))
if __name__=='__main__':main()
