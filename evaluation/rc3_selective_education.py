"""Select instructional prompts only, not unverified factual answers.
Selection is explicit, based on pedagogical relevance; never changes audit priority."""
from copy import deepcopy
from pathlib import Path
import argparse,subprocess,sys
from pjt05 import core
ROOT=Path(__file__).resolve().parents[1]
SELECT={'git':(1,2,4,5,7,9,13,14,16,17),'agents':(9,12,15,17,20,21,23,24,25,26)}
def selective(topic):
    base=core.read_json(ROOT/f'evidence/replay/{topic}-research.json')
    c=core.read_json(ROOT/f'evaluation/rc3/roadmap/education/{topic}-C-record.json')
    cards,checks=core.draft_from_record(base);proposals,_=core.draft_from_record(c)
    result=deepcopy(base)
    chosen={f'{topic}-{i:02}' for i in SELECT[topic]};by={x['id']:x for x in proposals}
    for row,plan in zip(cards,result['cards'],strict=True):
        if row['id'] in chosen:
            row['learning_cue']=plan['learning_cue']=by[row['id']]['learning_cue']
    result['generated_draft']['cards']=cards
    result['generated_draft']['checks']=checks
    result['education_pilot']={'arm':'D','distribution_ready':False,'new_material_review_required':True,'selected_ids':sorted(chosen),'policy':'instructional prompts only; no new factual answers'}
    core.seal(result);core.validate_record(result,topic);core.draft_from_record(result)
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--template',type=Path);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False);summary={}
    for topic in SELECT:
        r=selective(topic);f=a.out/f'{topic}-D-record.json';core.write_json(f,r)
        opts=['--template',str(a.template.resolve())] if a.template else ['--public-demo']
        subprocess.run([sys.executable,'-m','pjt05',topic,*opts,'--record',str(f.resolve()),'--speaker-notes','--verify-execution','--output',str(a.out.resolve())],check=True,cwd=ROOT,capture_output=True)
        audit=core.read_json(a.out/f'{topic}-coverage.json')
        summary[topic]={'selected':r['education_pilot']['selected_ids'],'mandatory':sum(audit['display_counts'].get(k,0) for k in ('body_required','other_required'))+len(audit['events']),'body_required':audit['display_counts']['body_required'],'elements':len(audit['items']),'distribution_ready':audit['distribution_ready']}
    core.write_json(a.out/'summary.json',summary); print(summary)
if __name__=='__main__':main()
