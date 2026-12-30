"""Lecturer entry point: prepare a draft/review or a partial-update preview.
All writes go to a new directory. Applying a proposal remains a separate
explicit action; this command never overwrites or approves distribution.
"""
from argparse import ArgumentParser
from datetime import date,datetime,timezone,timedelta
from hashlib import sha256
from html import escape
from pathlib import Path
import subprocess,sys
from .core import read_json,write_json
from .maintenance import select_route
from .research import freshness

ROOT=Path(__file__).resolve().parents[1]

def digest(path):return sha256(path.read_bytes()).hexdigest()

def cli(argv):
    p=ArgumentParser(description='講師用：生成・調査・更新候補の確認を一つの入口に集約')
    p.add_argument('topic',choices=('git','agents'))
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--record',type=Path)
    p.add_argument('--template',type=Path)
    p.add_argument('--public-demo',action='store_true')
    p.add_argument('--pptx',type=Path);p.add_argument('--claim-map',type=Path)
    p.add_argument('--evidence',type=Path)
    p.add_argument('--research',action='store_true',help='Tavilyで外部調査する（明示選択）')
    p.add_argument('--public-input',action='store_true')
    p.add_argument('--approved-sources',type=Path)
    p.add_argument('--model')
    a=p.parse_args(argv)
    if a.output.exists() or a.output.resolve().is_relative_to(ROOT):p.error('新規のリポジトリ外出力先を指定')
    update=bool(a.pptx or a.claim_map)
    if update and (not a.pptx or not a.claim_map or a.template or a.public_demo):p.error('更新は元PPTXと対応表の組を指定')
    if not update and bool(a.template)==a.public_demo:p.error('新規生成はテンプレート又は公開デモの一方を指定')
    if a.evidence and (not update or a.research):p.error('保存根拠は既存資料の更新候補専用; ネット調査とは排他')
    if not a.research and (a.approved_sources or a.model or a.public_input):p.error('外部調査設定は --research 専用')
    if update and not (a.research or a.evidence):p.error('更新候補には保存済み根拠または明示的な調査が必要')
    if update and read_json(a.claim_map).get('topic')!=a.topic:p.error('題材と対応表が一致しません')
    originals={str(x.resolve()):digest(x) for x in (a.pptx,a.claim_map,a.record,a.evidence,a.template) if x}
    out=a.output.resolve();out.mkdir(parents=True)
    record=(a.record or ROOT/'evidence/replay'/f'{a.topic}-research.json').resolve()
    state={'topic':a.topic,'mode':'update-preview' if update else 'new-draft',
           'distribution_ready':False,'auto_apply':False,'originals':originals,'stages':{},'links':{}}
    def run(name,*args,allowed=(0,)):
        r=subprocess.run([sys.executable,'-m','pjt05',*map(str,args)],cwd=ROOT,capture_output=True,text=True)
        state['stages'][name]={'exit':r.returncode}
        if r.returncode not in allowed:raise ValueError(name+' failed; run individual command for diagnostics')
        return r.returncode
    try:
        proposal=a.evidence.resolve() if a.evidence else None
        if a.research:
            opts=['research',a.topic,'--live','--record',record,'--output',out/'research',
                  '--max-search-calls','12','--max-source-fetches','8']
            if a.public_input:opts+=['--public-input']
            if a.approved_sources:opts+=['--approved-sources',a.approved_sources.resolve()]
            if a.model:opts+=['--model',a.model]
            code=run('research',*opts,allowed=(0,2))
            state['links']['追加調査・鮮度・許可']='research/research-audit.html'
            proposal=out/'research'/'update-evidence.json'
            if not update and (out/'research'/'candidate-research.json').exists():
                record=out/'research'/'candidate-research.json'
            if code:state['research_incomplete']=True
        if update:
            args=['update-plan','--pptx',a.pptx.resolve(),'--claim-map',a.claim_map.resolve(),
                  '--new-evidence',proposal,'--output',out/'update-plan.json']
            run('plan',*args)
            candidates=read_json(out/'update-plan.json')['candidates']
            state['candidates']=[{k:r[k] for k in ('claim_id','state','reason')} for r in candidates]
            state['links']['部分更新候補（未適用）']='update-plan.json'
            detail=[]
            for r in candidates:
                before,after=r['before'],r['after'];ev=after['evidence']
                detail.append('<section><h2>'+escape(r['claim_id'])+'｜'+escape(r['state'])+'</h2><p>'+escape(r['reason'])+'</p><p>旧本文：'+escape(before['claim'])+'</p><p>新本文：'+escape(after['claim'])+'</p><p><a href="'+escape(ev['url'],quote=True)+'">新しい一次資料</a> — '+escape(ev['locator'])+'</p></section>')
            (out/'changes.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><title>更新候補</title><h1>更新候補（未適用）</h1>'+''.join(detail)+'<p>配布保留。元資料は未変更です。</p></html>',encoding='utf-8')
            state['links']['旧本文・新本文・根拠の比較']='changes.html'
            state['apply_guidance']='候補と元資料を講師が確認後、update-apply を --claim-id とともに別途実行する。'
        else:
            opts=['--template',a.template.resolve()] if a.template else ['--public-demo']
            run('generate',a.topic,'--record',record,*opts,'--speaker-notes','--verify-execution','--output',out/'draft',allowed=(0,2))
            state['links']['講師の必須確認']=f'draft/{a.topic}-review.html'
            state['links']['講義PPTX（配布保留）']=f'draft/{a.topic}.pptx'
            state['links']['監査JSON']=f'draft/{a.topic}-coverage.json'
            # A route is advisory, never changes the existing three-way verdict.
            today=datetime.now(timezone(timedelta(hours=9))).date()
            mapped=read_json(out/'draft'/f'{a.topic}-claim-map.json')
            route_rows=[]
            for cid,item in mapped['claims'].items():
                verdict=item['verdict']['status'];evidence=item['evidence']
                fresh=freshness(evidence.get('retrieved_at'),today,90)
                route_rows.append({'id':cid,'status':verdict,'freshness':fresh,'route':select_route(verdict,fresh=fresh['state']=='recent',critical=bool(item['pptx'].get('execution')))})
            state['routes']=route_rows
            write_json(out/'routes.json',{'mode':'advisory; 90-day review threshold, not proof of latest version','rows':route_rows})
            state['links']['調査・鮮度確認の推奨経路']='routes.json'
        state['state']='review-required'
    except (ValueError,OSError,KeyError,TypeError) as e:
        state['state']='incomplete';state['error']=str(e)[:180]
    state['originals_unchanged']=all(digest(Path(path))==value for path,value in originals.items())
    if not state['originals_unchanged']:state['state']='incomplete'
    write_json(out/'workflow.json',state)
    items=''.join(f'<li><a href="{escape(v,quote=True)}">{escape(k)}</a></li>' for k,v in state['links'].items())
    rows=''.join(f'<li>{escape(r["claim_id"])}：{escape(r["state"])} — {escape(r["reason"])}</li>' for r in state.get('candidates',[]))
    (out/'index.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><title>講師確認</title><style>body{font-family:sans-serif;max-width:900px;margin:2rem auto;padding:1rem}li{margin:.7rem 0}</style>'
        '<h1>講義資料の確認（配布保留）</h1><p>元資料は上書きしません。確認後に講師が更新対象を選択してください。</p><ul>'+items+'</ul><ul>'+rows+'</ul><p><a href="workflow.json">処理記録</a></p></html>',encoding='utf-8')
    print(out/'index.html')
    return 2 if state['state']=='incomplete' or state.get('research_incomplete') or state['stages'].get('generate',{}).get('exit')==2 else 0
