"""Public-only replay of the build-scoped change; no course files or API keys."""
from pathlib import Path
import sys
from evaluation.rc6_followup.browser import revise,generate,browser_check,ROOT,CID
from evaluation.rc6_final.verify import propose,body_inventory
from pjt05 import core,modules,compare

def main(out):
    out.mkdir(parents=True)
    record=revise(core.read_json(ROOT/'evidence/replay/agents-research.json'),'new')
    b,bm=generate(record,out/'before')
    m,claims=body_inventory(b,bm)
    _,r=propose(record,m,claims,core.read_json(ROOT/'evidence/rc6-final/live-result.json'))
    c,cm=generate(r,out/'after')
    rows=modules.preview(b,bm,c,cm,out/'preview')
    assert len(rows)==1 and rows[0]['state']=='candidate'
    receipt=core.read_json(browser_check(out/'preview',out/'browser',[CID]))
    updated,res=modules.apply(b,bm,c,cm,receipt,out/'updated.pptx')
    assert res['nonselected_parts_identical'] and updated['claims'][CID]['claim']==r['cards'][9]['claim']
    core.write_json(out/'browser/result.json',res)
    print(core.read_json(out/'browser/browser-result.json'),res)
if __name__=='__main__':main(Path(sys.argv[1]).resolve())
