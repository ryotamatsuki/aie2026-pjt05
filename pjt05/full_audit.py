"""Content-bound, separate human/primary-source audit; never changes coverage verdicts."""
from collections import Counter
from hashlib import sha256
import json
from .core import read_json,write_json

DECISIONS={'supported','held','refuted','instruction','structure','duplicate','executed','concept'}
def fingerprint(row):
    return sha256(json.dumps(row,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def bind(coverage, decisions):
    if set(decisions)!=set(r['id'] for r in coverage['items']) or len(decisions)!=len(coverage['items']):
        raise ValueError('全要素IDに一対一の裁定が必要')
    rows=[]
    for row in coverage['items']:
        d=decisions[row['id']]
        if d.get('fingerprint')!=fingerprint(row) or d.get('decision') not in DECISIONS or not d.get('reason'):
            raise ValueError('要素の変更・裁定不足: '+row['id'])
        if d['decision'] in {'supported','refuted','executed','concept'} and not d.get('evidence'):
            raise ValueError('根拠不足: '+row['id'])
        rows.append({'original':row,**d})
    return {'deck_sha256':coverage['deck_sha256'],'distribution_ready':False,'counts':dict(Counter(r['decision'] for r in rows)), 'rows':rows}

def main():
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('coverage','decisions','output'):p.add_argument('--'+name,required=True,type=Path)
    a=p.parse_args();c=read_json(a.coverage);d=read_json(a.decisions)
    if d['deck_sha256']!=c['deck_sha256']:raise ValueError('資料のハッシュ不一致')
    write_json(a.output,bind(c,d['decisions']))
if __name__=='__main__':main()
