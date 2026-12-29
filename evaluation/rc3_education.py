"""P3 content comparison: one-pass A, frozen B, grounded exercise candidate C.
Public, independently authored notes only. This is a model-based pilot, not
human pedagogical assessment or an independent source-level accuracy score.
"""
import argparse, json, random
from copy import deepcopy
from pathlib import Path
from pjt05 import core
from pjt05.live import Gemini
from pjt05.research import INJECTION, SECRET

ROOT=Path(__file__).resolve().parents[1]
PROTOCOL=ROOT/'evaluation/rc3/roadmap/protocol.json'
A_FIELDS=('claim','exercise','check','cue','answer')
C_FIELDS=('exercise','check','cue','answer')
LIMIT={'claim':120,'exercise':80,'check':80,'cue':150,'answer':150}

def validate(rows, ids, fields):
    if not isinstance(rows,list) or len(rows)!=len(ids) or any(not isinstance(x,dict) for x in rows) or [x.get('id') for x in rows]!=ids:
        raise ValueError('invalid proposal ids/order')
    for row in rows:
        if set(row)!=set(fields)|{'id'}:raise ValueError('unexpected proposal fields')
        for k in fields:
            s=row[k]
            if not isinstance(s,str) or not s.strip() or len(s)>LIMIT[k] or '\n' in s or INJECTION.search(s) or SECRET.search(s):
                raise ValueError('invalid or unsafe proposal')
    return rows

def candidate(record, rows, arm):
    result=deepcopy(record); cards,checks=core.draft_from_record(result)
    fields=A_FIELDS if arm=='A' else C_FIELDS
    validate(rows,[c['id'] for c in cards],fields)
    for plan,card,check,row in zip(result['cards'],cards,checks,rows,strict=True):
        # Keep A as an unverified generic draft; C never changes body, evidence
        # or old verdict. New exercise material remains explicitly draft.
        for key in ('exercise','check'):
            plan[key]=card[key]=row[key]
        for k in ('answer','cue'):
            plan['learning_'+k]=card['learning_'+k]=row[k]
        if arm=='A':
            plan['claim']=card['claim']=row['claim']
            check.update(claim=row['claim'],status=core.STATUSES[2],reason='一段生成の比較用本文：未照合',matched_note_index=None,method='generic-comparison')
    result['education_pilot']={'arm':arm,'distribution_ready':False,'new_material_review_required':True}
    result['generated_draft']['cards']=cards;result['generated_draft']['checks']=checks
    core.seal(result);core.validate_record(result,result['topic']);core.draft_from_record(result)
    return result

def baseline_rows(record):
    cards,_=core.draft_from_record(record)
    cues=core.read_json(ROOT/'topics/speaker-cues.json')
    return [{**{k:c[k] for k in ('id','title','section','claim','exercise','check')},
             'cue':cues.get(c['id'],{}).get('cue',''),'answer':''} for c in cards]

def run_topic(topic, model, judge_model, out, max_calls, candidate_dir=None):
    r=core.read_json(ROOT/f'evidence/replay/{topic}-research.json')
    config=core.read_json(PROTOCOL); b=baseline_rows(r)
    common=[dict(id=c['id'],title=c['title'],section=c['section'],
        notes=r['sources'][c['source_id']]['notes']) for c in r['cards']]
    gen=Gemini(model,max_calls); grader=Gemini(judge_model,max_calls)
    proposals={arm:[] for arm in ('A','C')}; scores=[]
    if candidate_dir:
        for arm, fields in [('A',A_FIELDS),('C',C_FIELDS)]:
            saved=core.read_json(candidate_dir/f'{topic}-{arm}-record.json')
            cards,_=core.draft_from_record(saved)
            proposals[arm]=[dict(id=x['id'],**{k:x['learning_'+k] if k in ('cue','answer') else x[k] for k in fields}) for x in cards]
            if candidate(r,proposals[arm],arm)!=saved:raise ValueError('candidate provenance mismatch')
    for i in ([] if candidate_dir else range(0,27,9)):
        data=common[i:i+9];ids=[x['id'] for x in data]
        for arm, fields in [('A',A_FIELDS),('C',C_FIELDS)]:
            instruction=('初学者向け講義を一段で作成。与えた学習目標・題名・公開要点だけを使う。' if arm=='A' else
              '既存本文の事実・判定は変更せず、講師の授業準備を助ける演習・発問・説明・解説案を作成。'
              '本文が不足していても事実を補って断定しない。資料要点外は講師確認と明示。')
            prompt=instruction+' 各項目の字数上限は'+str(LIMIT)+'。ID順を維持。answerは発問の解説案、cueは説明手順。'
            inp={'audience':config['topics'][topic],'cards':data if arm=='A' else [dict(row,baseline=old) for row,old in zip(data,b[i:i+9])]}
            rows=gen.ask(prompt,inp,schema=core.response_rows('cards',{'id':{'type':'string'},**{k:{'type':'string'} for k in fields}},len(ids))).get('cards')
            proposals[arm]+=validate(rows,ids,fields)
    a=candidate(r,proposals['A'],'A'); c=candidate(r,proposals['C'],'C')
    for arm,rec in [('A',a),('C',c)]:core.write_json(out/f'{topic}-{arm}-record.json',rec)
    for i in range(0,27,9):
        arms=['A','B','C'];random.Random(f'pjt05:{topic}:{i}:173').shuffle(arms)
        names=['X','Y','Z'];samples={}
        for name,arm in zip(names,arms):
            batch=b[i:i+9]
            samples[name]=batch if arm=='B' else [dict(old,**new) for old,new in zip(batch,proposals[arm][i:i+9])]
        # Text-focused rubric only. Visual quality and layout are not inferable.
        rubric=[x for x in config['education_rubric'] if x not in ('図表の説明力','情報密度')]
        answer=grader.ask('匿名の講義候補3組を同じ採点基準で独立比較。入力資料のみに基づき評価し、見た目や未提供資料は採点しない。各項目1〜5、根拠不足の断定は減点。各候補の実例を挙げる。JSON形式: scores配列、各要素は label, ratings（ルーブリック順の整数配列）, reason。',{'goals':config['topics'][topic],'source_notes':common[i:i+9],'rubric':rubric,'candidates':samples},schema=core.response_rows('scores',{
            'label':{'type':'string','enum':names},
            'ratings':{'type':'array','items':{'type':'integer','minimum':1,'maximum':5},'minItems':len(rubric),'maxItems':len(rubric)},
            'reason':{'type':'string'}},3)).get('scores')
        if not isinstance(answer,list) or len(answer)!=3 or {x.get('label') for x in answer}!=set(names):
            raise ValueError('unusable blind assessment')
        for x in answer:
            ratings=x.get('ratings'); reason=x.get('reason')
            if not isinstance(ratings,list) or len(ratings)!=len(rubric) or any(type(v)!=int or not 1<=v<=5 for v in ratings) or not isinstance(reason,str) or not reason.strip():
                raise ValueError('invalid ratings')
            scores.append(dict(batch=i//9+1,arm=arms[names.index(x['label'])],ratings=dict(zip(rubric,ratings)),reason=reason[:1000]))
    return {'topic':topic,'scores':scores,'generation_calls':gen.calls,'judge_calls':grader.calls,'generation_usage':gen.usage,'judge_usage':grader.usage,
            'scope':'blinded content-only model judgement; not actual learner/lecturer, layout or latest source verification'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True)
    p.add_argument('--candidate-dir',type=Path);p.add_argument('--model',default='gemini-3.1-flash-lite');p.add_argument('--judge-model',default='gemini-3.5-flash-lite');p.add_argument('--max-calls',type=int,default=12)
    a=p.parse_args()
    if a.out.resolve().is_relative_to(ROOT) or a.out.exists() or not 1<=a.max_calls<=15:p.error('new private output; bounded calls')
    a.out.mkdir(parents=True);result={'topics':{},'errors':{},'models':[a.model,a.judge_model]}
    for topic in ('git','agents'):
        try:result['topics'][topic]=run_topic(topic,a.model,a.judge_model,a.out,a.max_calls,a.candidate_dir)
        except (ValueError,OSError,KeyError,TypeError) as e:
            safe={'invalid proposal ids/order','unexpected proposal fields','invalid or unsafe proposal','candidate provenance mismatch','unusable blind assessment','invalid ratings'}
            result['errors'][topic]=str(e) if str(e) in safe else type(e).__name__
        core.write_json(a.out/'education-summary.json',result)
    return 2 if result['errors'] else 0
if __name__=='__main__':raise SystemExit(main())
