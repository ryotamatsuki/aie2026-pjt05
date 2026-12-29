"""Bounded live search smoke test: metadata only, no direct GET or Gemini."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from pjt05.core import write_json

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',choices=['keyless','keyed'],required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for topic in ('git','agents'):
        d=a.out/topic
        cmd=[sys.executable,'-m','pjt05','research',topic,'--live',
             '--max-search-calls','4','--max-source-fetches','0','--output',str(d)]
        if a.mode=='keyless':cmd.append('--keyless')
        proc=subprocess.run(cmd,capture_output=True,text=True,timeout=170)
        if not (d/'research-audit.json').exists():
            rows.append({'topic':topic,'returncode':proc.returncode,'state':'no report'})
            continue
        r=json.loads((d/'research-audit.json').read_text())
        attempts=r['attempts']
        rows.append({'topic':topic,'returncode':proc.returncode,'claims':len(r['claims']),
                     'search_attempts':r['search_calls'],'successful_searches':sum(x['state']=='ok' for x in attempts),
                     'errors':dict(Counter(x.get('reason','search failed') for x in attempts if x['state']=='search-error')),
                     'initial_success':sum(x['state']=='ok' and x['stage']=='initial' for x in attempts),
                     'additional_success':sum(x['state']=='ok' and x['stage']=='additional' for x in attempts),
                     'candidate_urls':len(r['sources']),'permission_pending':sum(x['state']=='permission-pending' for x in r['sources'].values()),
                     'fetches':r['source_fetches'],'llm_calls':r['llm_calls'],
                     'status_changes':sum(x['baseline_status']!=x['proposed_status'] for x in r['claims']),
                     'audit_sha256':r['audit_sha256']})
    result={'mode':a.mode,'scope':'live Tavily discovery metadata only; no publisher permission or semantic evaluation',
            'topics':rows}
    write_json(a.out/'summary.json',result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if len(rows)==2 and all(r.get('successful_searches',0)==4 and r.get('initial_success',0)>0 and r.get('additional_success',0)>0 for r in rows) else 2
if __name__=='__main__':sys.exit(main())
