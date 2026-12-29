"""Blind content-only comparison of RC2, full C and selective D."""
import argparse,random
from pathlib import Path
from pjt05 import core
from pjt05.live import Gemini
from evaluation.rc3_education import baseline_rows,ROOT,PROTOCOL
from evaluation.rc3_selective_education import selective
def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    protocol=core.read_json(PROTOCOL);rubric=[x for x in protocol['education_rubric'] if x not in ('図表の説明力','情報密度')]
    results={};llm=Gemini('gemini-3.5-flash-lite',12)
    for t in ('git','agents'):
        base=core.read_json(ROOT/f'evidence/replay/{t}-research.json');b=baseline_rows(base)
        c,_=core.draft_from_record(core.read_json(ROOT/f'evaluation/rc3/roadmap/education/{t}-C-record.json'))
        d,_=core.draft_from_record(selective(t))
        rows=[]
        for start in range(0,27,9):
            arms=['B','C','D'];random.Random(f'rc3-selective:{t}:{start}:96').shuffle(arms)
            labels=['X','Y','Z']; candidates={}
            for label,arm in zip(labels,arms):
                if arm=='B':candidates[label]=b[start:start+9];continue
                source=c if arm=='C' else d
                candidates[label]=[dict(old,exercise=x['exercise'],check=x['check'],cue=old['cue']+' '+x.get('learning_cue',''),answer=x.get('learning_answer','')) for old,x in zip(b[start:start+9],source[start:start+9])]
            notes=[{'id':x['id'],'notes':base['sources'][x['source_id']]['notes']} for x in base['cards'][start:start+9]]
            try:
                ans=llm.ask('匿名の講義候補を同一基準で評価。事実の裏付けの不足、冗長さ、講師の確認が必要な新規断定は減点。与えた要点以外から事実を補わない。各項目1〜5。',
                {'goals':protocol['topics'][t],'source_notes':notes,'rubric':rubric,'candidates':candidates},
                schema=core.response_rows('scores',{'label':{'type':'string','enum':labels},'ratings':{'type':'array','items':{'type':'integer','minimum':1,'maximum':5},'minItems':len(rubric),'maxItems':len(rubric)},'reason':{'type':'string'}},3))['scores']
                if {x['label'] for x in ans}!=set(labels) or len(ans)!=3:raise ValueError('labels')
                for x in ans:
                    if len(x['ratings'])!=len(rubric) or any(type(v)!=int or not 1<=v<=5 for v in x['ratings']):raise ValueError('ratings')
                    rows.append(dict(batch=start//9+1,arm=arms[labels.index(x['label'])],ratings=dict(zip(rubric,x['ratings'])),reason=x['reason'][:240]))
            except (ValueError,OSError,TypeError,KeyError):
                rows.append({'batch':start//9+1,'state':'unadjudicated'})
        results[t]=rows
    core.write_json(a.out/'grade.json',{'topics':results,'calls':llm.calls,'rubric':rubric,'limits':'model-only subjective content assessment; no actual teacher or learner, no visual scoring'})
    return 0 if all(len(v)==9 for v in results.values()) else 2
if __name__=='__main__':raise SystemExit(main())
