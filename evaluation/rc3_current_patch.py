"""Explicit evidence refresh for an unchanged, independently reviewed RC2 body.
No generated assertion is promoted; candidate must be selected separately.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from hashlib import sha256
from zipfile import ZipFile
import argparse,sys,subprocess
from pptx import Presentation
from pjt05 import core,update
from evaluation.rc3_current import BASE,ROOT,match,S

def run(acq,result,out,template=None,cid="git-12"):
    rules=core.read_json(BASE/'sources.json')
    if result['sources_sha256']!=sha256((BASE/'sources.json').read_bytes()).hexdigest():raise ValueError('source ledger changed')
    rec=core.read_json(ROOT/'evidence/replay/git-research.json');cards,checks=core.draft_from_record(rec)
    # Directly read switch L18-30: the unchanged claim is full semantic support.
    # This separate operator review is not a note supplied to either model.
    reviewed={'git-12':('switch','Git switch official manual description L18–30'),'git-16':('merge','Git merge official manual L46–53')}
    key,basis=reviewed[cid];claim=next(c['claim'] for c in cards if c['id']==cid)
    rule=rules[key];e=deepcopy(acq['sources'].get(key,{}))
    judged=next(x for x in result['lecture'] if x['id']==cid)
    if not (judged['claim']==claim and judged['adjudicated'] and judged['agreement']==S and
        e.get('retrieved_text_sha256')==rule['content_sha256'] and e.get('blob_sha')==rule['blob_sha'] and
        e.get('url')==rule['url'] and match(e.get('discovered_url',''),rule)):
        return {'state':'blocked','reason':'actual source or independent agreement missing'}
    e['operator_reviewed_claim']=claim;e['notes'].append(claim)
    e['operator_review_basis']=basis+'; independently read before adding exact approved claim. This exact text is not model evaluation input.'
    opts=['--template',str(template.resolve())] if template else ['--public-demo']
    subprocess.run([sys.executable,'-m','pjt05','git',*opts,'--record',str(ROOT/'evidence/replay/git-research.json'),'--speaker-notes','--verify-execution','--output',str(out/'before')],check=True,capture_output=True,cwd=ROOT)
    ppt=out/'before/git.pptx';m=core.read_json(out/'before/git-claim-map.json');d=Presentation(ppt)
    changes={'schema_version':1,'topic':'git','research_mode':'live','claims':{cid:{'claim':claim,'evidence':e,'refresh_evidence':True}}}
    core.write_json(out/'update-evidence.json',changes)
    plan=update.plan(d,m,changes);core.write_json(out/'plan.json',plan)
    if plan['candidates'][0]['state']!='ready':return {'state':plan['candidates'][0]['state']}
    revised,parts,diffs=update.apply(d,m,plan,[cid])
    new=out/'after.pptx';update.patch_archive(ppt,new,parts)
    with ZipFile(ppt) as a,ZipFile(new) as b:
        changed=[k for k in a.namelist() if a.read(k)!=b.read(k)]
    n=m['claims'][cid]['pptx']['slide_number'];conflict=Presentation(ppt)
    next(s for s in conflict.slides[n-1].shapes if s.name=='claim:'+cid).text='講師が編集'
    conflict_state=update.plan(conflict,m,changes)['candidates'][0]['state']
    unrelated=sum(m['claims'][k]!=revised['claims'][k] for k in m['claims'] if k!=cid)
    assert not unrelated and set(changed)<=set(parts) and conflict_state=='conflict'
    return {'state':'applied-to-copy','id':cid,'claim':claim,'source':e['url'],'selected_explicitly':True,
     'old_verdict':m['claims'][cid]['verdict']['status'],'new_verdict':revised['claims'][cid]['verdict']['status'],
     'body_unchanged':m['claims'][cid]['claim']==revised['claims'][cid]['claim'],
     'changed_parts':changed,'other_claims_changed':unrelated,'manual_edit':conflict_state,'distribution_ready':False}
def main():
    p=argparse.ArgumentParser();p.add_argument('--input',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--template',type=Path);p.add_argument('--claim-id',choices=('git-12','git-16'),default='git-12');a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    value=run(core.read_json(a.input/'acquisition.json'),core.read_json(a.input/'result.json'),a.out,a.template,a.claim_id)
    core.write_json(a.out/'patch-result.json',value);print(value)
    return 0 if value['state']=='applied-to-copy' else 2
if __name__=='__main__':raise SystemExit(main())
