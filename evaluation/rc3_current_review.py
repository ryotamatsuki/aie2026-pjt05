"""Post-prediction source-scope audit of actual RC2 holds.
This manual research review is distinct from the blind 30-case experiment.
A matching model vote is never sufficient to remove a lecturer warning.
"""
from pathlib import Path
from hashlib import sha256
import argparse
from pjt05 import core
from evaluation.rc3_current import BASE,ROOT,S,U
REVIEW={
'git-03':(S,'初期化と複製を独立に確認。init 19–26、clone 24–32。'),
'git-06':(S,'無指定時の作業ツリーとステージの差、--stagedの意味を確認。diff 29–58。'),
'git-10':(U,'branch 59–69は先端がコミットを指すことを支持。独立した作業という説明全体には補足が必要。'),
'git-12':(S,'switch 18–30で指定済みブランチへの切替を確認。'),
'git-13':(U,'remote 26–32は追跡対象の管理を支持。共同開発でのデータ交換という用途の説明は当該要点だけでは不十分。'),
'git-14':(S,'fetch 19–31は参照・オブジェクトの取得とリモート追跡参照の更新を記述。通常の取得と統合を区別できる。'),
'git-16':(S,'merge 46–53は自動解決不能な競合で停止し、解決後に続行することを説明。'),
'git-20':(U,'今回の取得範囲にGitHub PRの公式資料がない。'),
'git-24':(U,'今回の取得範囲にGitHubの画面・提出操作の公式資料がない。'),
'agents-03':(U,'Anthropicの設計指針を今回取得していない。'),
'agents-05':(U,'running 27–45はSDKの既定のツール結果返却を支持するが、一般的なカスタム関数とアプリ側の準備の主張全体までは確認できない。'),
'agents-19':(U,'構造化出力の必須項目・列挙制約を明示する資料が今回ない。'),
'agents-20':(U,'値の意味・妥当性の検証を明示する一次資料が今回ない。'),
'agents-24':(U,'tracing 1–11、31–39はSDKのイベント記録を支持するが、環境の変化の追跡と評価上の有効性の全体までは確認できない。'),
'agents-27':(U,'SDKのループと構成は確認できるが、一般的なエージェントの構成要素の網羅的定義とは異なる。')
}
def adjudicate(acq,result):
    if result['sources_sha256']!=sha256((BASE/'sources.json').read_bytes()).hexdigest():raise ValueError('source ledger changed')
    rules=core.read_json(BASE/'sources.json');rows=[]
    for x in result['lecture']:
        status,reason=REVIEW[x['id']]
        valid=bool(x['sources']) and all(k in acq['sources'] and acq['sources'][k]['retrieved_text_sha256']==rules[k]['content_sha256'] for k in x['sources'])
        # The operator's semantic review is tied to the frozen actual RC2 body.
        topic=x['id'].split('-')[0]
        cards,_=core.draft_from_record(core.read_json(ROOT/f'evidence/replay/{topic}-research.json'))
        exact=next(c['claim'] for c in cards if c['id']==x['id'])==x['claim']
        candidate=S if valid and exact and status==S and x['adjudicated'] and x['agreement']==S else U
        rows.append({'id':x['id'],'claim':x['claim'],'model_agreement':x['agreement'],'source_scope_review':status if valid else U,'reason':reason,'candidate_status':candidate,'source_urls':[acq['sources'][k]['url'] for k in x['sources'] if k in acq['sources']],'baseline_unchanged':True})
    return {'rows':rows,'supported_candidates':sum(x['candidate_status']==S for x in rows),'distribution_ready':False,'scope':'post-prediction researcher source review; not blind or human consensus; no original labels overwritten'}
def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    core.write_json(a.out,adjudicate(core.read_json(a.input/'acquisition.json'),core.read_json(a.input/'result.json')))
if __name__=='__main__':main()
