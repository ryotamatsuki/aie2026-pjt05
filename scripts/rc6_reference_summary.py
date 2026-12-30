"""Aggregate private source inventory and regenerated review without exposing text."""
import argparse,json
from pathlib import Path

def summary(out):
    result={}
    for topic in ('git','agents'):
        inv=json.loads((out/f'{topic}-inventory.json').read_text())
        cov=json.loads((out/topic/f'{topic}-coverage.json').read_text())
        run=json.loads((out/topic/f'{topic}-run.json').read_text())
        mp=json.loads((out/topic/f'{topic}-claim-map.json').read_text())
        rc5=out/'rc5-demo'/('candidate/claim-map.json' if topic=='git' else 'sources/agents-claim-map.json')
        base=json.loads(rc5.read_text())
        assert set(mp['claims'])==set(base['claims'])
        body_diff=[cid for cid,x in mp['claims'].items() if x['claim']!=base['claims'][cid]['claim']]
        verdict_diff=[cid for cid,x in mp['claims'].items() if x['verdict']['status']!=base['claims'][cid]['verdict']['status']]
        result[topic]={'reference_page_count':len(inv['pages']),
            'dispositions':inv['correspondence']['dispositions'],
            'visual_review':len(inv['correspondence']['visual_review_pages']),
            'empty_text_pages':sum(p['text_chars']==0 for p in inv['pages']),
            'generated_slides':run['slides'],'body_changed':body_diff,'verdict_changed':verdict_diff,
            'review_raw':cov['priority_counts'],'review_grouped':cov['display_counts'],
            'execution':run['execution_results'],'speaker_notes':run['speaker_notes'],
            'api_calls':run['api_calls'],'distribution_ready':False}
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('private_dir',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.write_text(json.dumps(summary(a.private_dir),ensure_ascii=False,indent=2)+'\n')
