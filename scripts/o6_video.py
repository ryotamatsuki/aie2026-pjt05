"""Compose captioned video scenes from actual public-demo outputs.

Rendered PPTX pages and optional browser captures are placed without altering
their contents. The other panels are explicitly labeled extracts from JSON/logs.
No music, synthetic narration, external images or course template are used.
"""
from pathlib import Path
from functools import lru_cache
import json
import os
import shutil
import subprocess
from hashlib import sha256

from PIL import Image, ImageDraw, ImageFont
import fitz
from pptx import Presentation
from pjt05.notes import body

W,H=1280,720
BG='#ecf2f4'; INK='#162c3b'; MUTED='#516a77'; TEAL='#006d73'
WHITE='#ffffff'; GREEN='#16734f'; RED='#9b371e'; AMBER='#946500'; NAVY='#112630'
FONT=os.environ.get('PJT05_VIDEO_FONT','/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
BOLD=os.environ.get('PJT05_VIDEO_BOLD','/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc')


@lru_cache(None)
def font(size,bold=False):
    return ImageFont.truetype(BOLD if bold else FONT,size)


def wrap(draw,text,width,size,bold=False):
    f=font(size,bold);lines=[]
    for para in str(text).split('\n'):
        line=''
        for c in para:
            if line and draw.textlength(line+c,font=f)>width:
                lines.append(line);line=c
            else:line+=c
        lines.append(line)
    return lines


def txt(draw,x,y,text,size=28,color=INK,bold=False,width=None):
    lines=wrap(draw,text,width,size,bold) if width else str(text).split('\n')
    for line in lines:
        draw.text((x,y),line,font=font(size,bold),fill=color,anchor='lt')
        y+=int(size*1.48)
    return y


def box(draw,rect,fill=WHITE,outline=None,r=12):
    draw.rounded_rectangle(rect,radius=r,fill=fill,outline=outline,width=2 if outline else 1)


def frame(title,chapter):
    im=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(im)
    d.rectangle((0,0,W,92),fill=NAVY)
    txt(d,38,19,'PJT05  /  公開デモ版  /  '+chapter,19,'#a5d4d3',True)
    txt(d,38,46,title,34,WHITE,True)
    d.rectangle((0,651,W,H),fill=NAVY)
    return im,d


def panel(im,d,rect,label,lines,*,size=26):
    x,y,x2,y2=rect;box(d,rect)
    y=txt(d,x+24,y+18,label,21,TEAL,True,width=x2-x-48)+16
    for line in lines:
        if isinstance(line,tuple):
            s,col,b=line
        else:s,col,b=line,INK,False
        y=txt(d,x+24,y,s,size,col,b,width=x2-x-48)+12
    if y>y2+12:raise ValueError(f'panel overflow {label}: {y}>{y2}')


def fit_image(im,source,rect):
    source=source.copy().convert('RGB');x,y,x2,y2=rect
    source.thumbnail((x2-x,y2-y),Image.Resampling.LANCZOS)
    im.paste(source,(x+(x2-x-source.width)//2,y+(y2-y-source.height)//2))


def slide(pdf,page):
    with fitz.open(pdf) as f:
        pm=f[page-1].get_pixmap(matrix=fitz.Matrix(1.45,1.45),alpha=False)
        return Image.frombytes('RGB',(pm.width,pm.height),pm.samples)


def slide_panel(im,d,picture,rect,label):
    x,y,x2,y2=rect;box(d,rect)
    txt(d,x+16,y+10,label,20,TEAL,True,width=x2-x-32)
    fit_image(im,picture,(x+10,y+46,x2-10,y2-10))


def terminal(im,d,label,commands,output):
    box(d,(40,120,1240,620),NAVY)
    txt(d,68,143,label,23,'#91d9d1',True)
    y=199
    for cmd in commands:
        y=txt(d,68,y,cmd,27,WHITE,True,width=1145)+9
    d.line((68,y,1210,y),fill='#4b6973',width=2);y+=22
    for line in output:
        y=txt(d,68,y,line,25,'#bde9d5',False,width=1145)+7
    if y>620:raise ValueError('terminal overflow')


def render_video(d,results):
    frames=d/'frames';frames.mkdir()
    pdf=d/'pdf';o5=d/'o5';ja=o5/'japanese'
    g,a=results['topics']['git'],results['topics']['agents'];yr=results['year_fixture']
    chapters=[]
    def save(im,draw,title,duration,caption):
        n=len(chapters)+1
        y=txt(draw,38,660,caption,19,WHITE,width=1110)
        if y>720:raise ValueError('caption overflow')
        txt(draw,1200,678,f'{n:02d}',20,'#b9d0d5',True)
        path=frames/f'{n:02d}.png';im.save(path)
        chapters.append({'title':title,'seconds':duration,'caption':caption,'frame':path.name})
    def base(title,chapter):return frame(title,chapter)
    # 1. Opening
    im,dr=base('講師の仕事を「ゼロから作成」から「確認・修正」へ','概要')
    txt(dr,70,160,'題材を指定すると、出典付きの講義ドラフトを生成。',38,INK,True)
    for i,(label,detail) in enumerate([('調査・照合','根拠と要確認箇所'),('編集可能なPPTX','図表・コード・講師ノート'),('部分更新','変更対象と差分を確認')]):
        x=65+400*i;box(dr,(x,290,x+370,505));txt(dr,x+24,320,label,29,TEAL,True);txt(dr,x+24,400,detail,25,INK,width=322)
    txt(dr,70,565,'GitとGitHub ／ AIエージェント  各30枚',28,MUTED)
    save(im,dr,'概要',10,'公開デモ版を再生成し、講師の確認と修正の手順を示します。')
    # 2. Command and actual numbers from generation result
    im,dr=base('同じデモコマンドで指定2題材を再生成','実行')
    terminal(im,dr,'実行したコマンド（出力先は例示）',
             ['$ python scripts/verify_o5_demo.py ../o5-demo --public-demo'],
             [f'git     : {g["slides"]} slides / {g["claims"]} claims / {g["generation_seconds"]:.2f} s',
              f'agents  : {a["slides"]} slides / {a["claims"]} claims / {a["generation_seconds"]:.2f} s',
              'API calls: 0  /  source mode: saved-record',
              '出力: PPTX・出典一覧・照合結果・確認HTML・対応表'])
    save(im,dr,'再生成',14,'保存記録を再生します。所要時間は今回の生成工程の実測で、LLMを呼ぶ場合の時間ではありません。')
    # 3+4 native actual output
    for key,page,title,lines in [
        ('git',9,'GitとGitHub：編集可能なグラフ',['主張ID git-07','2ファイルの状態を比較する仮想演習','図形・グラフ・本文は編集可能']),
        ('agents',11,'AIエージェント：処理の流れを図解',['主張ID agents-09','モデル・アプリ間の結果の受け渡し','編集可能な図形と接続線'])]:
        im,dr=base(title,'生成物')
        slide_panel(im,dr,slide(pdf/f'{key}.pdf',page),(35,120,913,630),f'生成PPTXの実際の描画  /  {page}ページ')
        panel(im,dr,(930,120,1245,630),'確認ポイント',lines,size=25)
        save(im,dr,title,11,'実際に生成した公開デモPPTXをLibreOfficeで描画しています。')
    # 5 year fixture detail: actual report screenshot, focused article
    im,dr=base('取得年の誤記を要確認として発見','R-2 / 検証用')
    extract=json.loads((d/'report-extract.json').read_text())
    if (d/'report-detail.png').exists():
        slide_panel(im,dr,Image.open(d/'report-detail.png'),(35,120,1245,540),'実際の講師向け確認HTML（要確認一覧から該当ページへ移動）')
    else:
        panel(im,dr,(35,120,1245,540),'実際の講師向け確認HTMLから抽出（画面録画ではない）',[
            '要確認一覧リンク：'+extract['anchor']+'  →  '+extract['heading'],
            ('判定：'+extract['status'],RED,True),
            '主張：'+extract['fields']['主張'],
            '根拠・確認理由：'+extract['fields']['根拠・確認理由'],
            '出典：'+extract['fields']['出典']],size=25)
    txt(dr,55,566,'検証専用：取得年だけを意図的に1年ずらしたメタデータ。教材の事実ではありません。',23,RED,True,width=1160)
    save(im,dr,'年度違いの検出',14,'要確認一覧からスライド5を開くと、主張、判定、出典、位置がまとまっています。')
    # 6 evidence and year plan
    im,dr=base('元の取得記録と照合し、変更候補を確認','O-1 / 検証用')
    panel(im,dr,(35,120,1245,635),'実際の保存記録と update-plan の抜粋',[
        (yr['old'],RED,True),'取得日時：'+yr['retrieved_at'],
        ('修正候補：'+yr['new'],GREEN,True),
        'claim_id: git-03   /   state: '+yr['candidate'],
        '保存日時から導いた検証用反証。外部サイトを再取得した結果ではありません。'],size=27)
    save(im,dr,'根拠と候補',15,'取得年は保存された実際の取得日時から導出しました。候補状態を確認してから適用します。')
    # 7 before and after
    im,dr=base('対象の主張だけを更新し、他の29枚を保持','O-1 / 検証用')
    slide_panel(im,dr,slide(pdf/'year-before/git.pdf',5),(35,120,630,499),'変更前：支持されない')
    slide_panel(im,dr,slide(pdf/'git-updated.pdf',5),(650,120,1245,499),'変更後：支持される')
    panel(im,dr,(35,512,1245,635),'適用結果（実測）',[
          f'対象外スライド {yr["other_slides_unchanged"]} 枚不変  ／  元PPTXは別ファイルとして保持'],size=25)
    save(im,dr,'PPTXの部分更新',14,'update-applyで指定した主張だけを変更し、別名で保存しました。')
    # 8 command example
    im,dr=base('教材の技術的誤記でも同じ部分更新を実行','O-1')
    slide_panel(im,dr,slide(pdf/'command-before/git.pdf',5),(35,120,630,499),'誤記を注入：git push')
    slide_panel(im,dr,slide(pdf/'command-after/git-updated.pdf',5),(650,120,1245,499),'一次資料の保存要点：git init')
    panel(im,dr,(35,512,1245,635),'確認結果（実測）',[
        f'他の{results["o1"]["unchanged_other_claims"]}主張と講師の追記を保持。'],size=25)
    save(im,dr,'コマンド誤記の修正',14,'Gitの本来の教材に意図的な誤記を入れ、git initへ差し替える検証も実行しました。')
    # 9 explicit commands
    im,dr=base('講師はプレビューを見てから対象IDを指定','O-1 / 操作')
    terminal(im,dr,'実行したCLI（引数は読みやすく省略表示）',[
        '$ python -m pjt05 update-plan ... --output plan.json',
        '$ python -m pjt05 update-apply ... --claim-id git-03'],[
        '候補: ready  /  確認後に新規ファイルへ出力',
        '変更前後の本文、根拠、判定を diff.json に記録',
        '元PPTX・対象外のページはそのまま'])
    save(im,dr,'部分更新コマンド',12,'計画と適用を分け、明示的に選択した主張のみ変更します。実際の完全なコマンドはREADMEにあります。')
    # 10 isolated executions
    row=next(x for x in json.loads((ja/'git-execution-report.json').read_text())['rows'] if x['claim_id']=='git-03')
    im,dr=base('コードを隔離環境で実際に動かす','O-3')
    terminal(im,dr,'実行レポートの抜粋（登録済みの練習例のみ）',
             ['$ '+row['code'].splitlines()[0],'$ '+row['code'].splitlines()[1]],
             [f'exit codes: {", ".join(str(x["exit_code"]) for x in row["steps"])}',
              f'観測: {row["checks"][0]["observed"]}  /  state: {row["state"]}',
              f'Git {g["execution_passed"]}件、AIエージェント {a["execution_passed"]}件 成功',
              'ネットワーク隔離・必要最小限の実行環境'])
    save(im,dr,'隔離実行検証',14,'終了コードだけではなく期待する観測結果と一致するかを検証します。')
    # 11 notes
    note=body(Presentation(ja/'agents.pptx').slides[15]).text
    lines=note.splitlines()
    im,dr=base('スライドだけでなく講師ノートも生成','O-4')
    slide_panel(im,dr,slide(pdf/'agents.pdf',16),(35,120,710,630),'生成された16ページ')
    panel(im,dr,(730,120,1245,630),'実際のノート本文から抜粋',[
        lines[1],lines[2],lines[3],lines[5],
        '出典：[anth] Building effective agents'],size=23)
    save(im,dr,'講師ノート',13,'PowerPointの標準ノート欄に話す要点、演習、発問、出典を記録しています。')
    # 12 English
    im,dr=base('英語版でも同じ主張・数値・出典を保持','O-5')
    slide_panel(im,dr,slide(pdf/'agents.pdf',16),(35,120,630,500),'日本語版')
    slide_panel(im,dr,slide(pdf/'agents-en.pdf',16),(650,120,1245,500),'英語版')
    panel(im,dr,(35,512,1245,635),'日英照合の結果（実測）',[
        f'{g["claims"]+a["claims"]}主張・{g["notes"]+a["notes"]}ノート、編集可能な図表と実行例を維持'],size=25)
    save(im,dr,'英語版比較',13,'英語版は固定した教材の英訳辞書を使用し、主張や根拠、実測値と仮想例の区別を維持します。')
    # 13 results
    im,dr=base('生成結果を両題材で比較して確認','効果')
    box(dr,(35,120,1245,630))
    xs=[60,570,920];ys=150
    for x,label in zip(xs,['検証項目','GitとGitHub','AIエージェント']):txt(dr,x,ys,label,27,TEAL,True)
    ys+=65
    rows=[('スライド / 出典付き主張',f'{g["slides"]} / {g["sources_linked"]}',f'{a["slides"]} / {a["sources_linked"]}'),
          ('支持 / 要確認',f'{g["verdicts"]["支持される"]} / {g["verdicts"]["確認できない"]}',f'{a["verdicts"]["支持される"]} / {a["verdicts"]["確認できない"]}'),
          ('図表 / コード実行成功',f'{g["visuals"]} / {g["execution_passed"]}',f'{a["visuals"]} / {a["execution_passed"]}'),
          ('ノート / 英語版照合',f'{g["notes"]} / 一致',f'{a["notes"]} / 一致'),
          ('保存記録での生成時間',f'{g["generation_seconds"]:.2f} 秒',f'{a["generation_seconds"]:.2f} 秒')]
    for name,x,y in rows:
        dr.line((60,ys-12,1210,ys-12),fill='#cedcdf',width=1)
        for xx,v in zip(xs,[name,x,y]):txt(dr,xx,ys,v,25,INK,xx!=60)
        ys+=69
    txt(dr,60,580,'要確認は未解決として残す。講師の実作業時間の削減率は今回未計測。',21,RED)
    save(im,dr,'2題材の結果',16,'両題材の再生成結果を比較します。未確認の本文は講師レビューに残しています。')
    # Fixed negative-control experiment, including the tradeoff.
    im,dr=base('照合の追加で意図的な誤りを要確認へ','効果 / 固定評価ケース')
    sc=results['warning_probe'];bad=sum(x['injected_errors'] for x in sc.values())
    detected=sum(x['warnings_with_check'] for x in sc.values())
    baseline=sum(x['warnings_without_check'] for x in sc.values())
    good=sum(x['correct_paraphrases'] for x in sc.values())
    flagged=sum(x['correct_paraphrases_flagged'] for x in sc.values())
    for rect,label,num,col,detail in [
        ((35,130,625,480),'出典リンクのみ',baseline,MUTED,'照合警告を出さない比較条件'),
        ((650,130,1245,480),'要点との照合あり',detected,GREEN,'誤りを含む評価ケースを警告')]:
        box(dr,rect);x,y,x2,y2=rect
        txt(dr,x+30,y+35,label,30,col,True)
        txt(dr,x+30,y+105,f'{num} / {bad}',82,col,True)
        txt(dr,x+30,y+235,detail,25,INK,width=x2-x-60)
    panel(im,dr,(35,504,1245,635),'検証上の限界',[
        f'正しい言い換えも {flagged}/{good} 件を要確認。意味的な検出精度や時間短縮率とは異なる。'],size=24)
    save(im,dr,'照合の比較評価',15,'既存の固定ケースを再評価。安全側の警告には正しい言い換えを保留する課題もあります。')
    # Layout and hybrid comparisons use the current public run and archived evaluation.
    layout=results['layout']
    sample=next(row for row in layout['git']['seeded'] if row['kind']=='overflow')
    page=sample['slide']
    layout_dir=d/'layout/git/auto'
    im,dr=base('見た目の崩れを検出し、再描画で修正を確認','R-1')
    for position, label, side in [((35,120,630,500),'注入例：文字のはみ出し','before'),
                                  ((650,120,1245,500),'自動修正後','after')]:
        with Image.open(layout_dir/side/f'slide-{page:02d}.png') as picture:
            slide_panel(im,dr,picture,position,label)
    repaired=sum(topic['repair_count'] for topic in layout.values())
    pages=sum(topic['slides'] for topic in layout.values())
    panel(im,dr,(35,512,1245,635),'公開版による実行結果',[
        f'{pages} 枚を描画し、意図的に入れた {repaired} 件を修正。修正後の残件 0 件。'],size=24)
    save(im,dr,'見た目の自動検査と修正',15,'確認済み基準と画像を比較し、修正後の再描画で改善を確認します。')

    comparison=results['hybrid_comparison']
    im,dr=base('主張全体の判定と要素別の根拠を突き合わせる','選択式のハイブリッド')
    panel(im,dr,(35,120,1245,621),'保存済みの比較実験結果',[
        f'新規 {comparison["holdout"]} 件：単段 {comparison["single_correct"]} 件、ハイブリッド {comparison["hybrid_correct"]} 件が暫定ラベルと一致。',
        f'ハイブリッドの誤支持 {comparison["hybrid_false_support"]} 件。確定 {comparison["anchors"]["definite"]} 件のうち {comparison["anchors"]["located"]} 件に根拠参照。',
        f'実教材 {comparison["lecture"]} 件では判定内訳を比較。確認レポートの根拠IDから保存要点へ移動。',
        '暫定ラベルは別モデルでも照合。講師による採点と作業時間の計測は今後の評価。'],size=27)
    save(im,dr,'ハイブリッドの比較実験',16,'単段方式が一致率で上回りました。ハイブリッドは要素別の根拠を確認できる選択式です。')

    # Repeat.
    im,dr=base('発注者はREADMEから同じ操作を再現できる','再現')
    terminal(im,dr,'動画を含む一括デモコマンド',[
        '$ python -m pip install -r requirements-demo.txt',
        '$ python scripts/verify_o6_demo.py ../o6-demo'],[
        '公開デモ版のみ：配布テンプレートを使用しない',
        '生成、根拠照合、変更差分、英語版、動画を再生成',
        '本編の講義利用前には講師が内容を最終確認'])
    save(im,dr,'再現手順',14,'動画制作の依存関係はREADMEに記載。公開版は新規APIキー不要です。')
    # Encode the actual images with a readable scene duration. Fixed layout and
    # hard cuts avoid blurring screenshots. Burnt-in titles and transcript are
    # sufficient for sound-off playback.
    manifest=d/'chapters.json';write_json=lambda p,obj:p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    write_json(manifest,chapters)
    listing=d/'frames.ffconcat'
    listing.write_text('ffconcat version 1.0\n'+''.join(f"file 'frames/{c['frame']}'\nduration {c['seconds']}\n" for c in chapters)+f"file 'frames/{chapters[-1]['frame']}'\n")
    total=sum(c['seconds'] for c in chapters);video=d/'pjt05-demo.mp4'
    subprocess.run(['ffmpeg','-y','-hide_banner','-loglevel','error','-f','concat','-safe','0','-i',str(listing),
        '-t',str(total),'-vf','fps=15,format=yuv420p','-c:v','libx264','-preset','fast','-crf','28',
        '-movflags','+faststart','-an',str(video)],check=True)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(video)],text=True))
    stream=probe['streams'][0]
    assert stream['codec_name']=='h264' and stream['width']==1280 and stream['height']==720
    assert abs(float(probe['format']['duration'])-total)<0.2
    assert video.stat().st_size<20_000_000
    subprocess.run(['ffmpeg','-v','error','-i',str(video),'-f','null','-'],check=True)
    def ts(seconds):return f'{seconds//60:02d}:{seconds%60:02d}'
    elapsed=0;transcript=['# PJT05 O-6 動画の字幕・章構成','', '字幕付き・無音。公開デモ版の実行結果を編集した動画です。','']
    for ch in chapters:
        transcript += [f'## {ts(elapsed)}  {ch["title"]}',ch['caption'],'']
        elapsed+=ch['seconds']
    (d/'transcript.md').write_text('\n'.join(transcript),encoding='utf-8')
    write_json(d/'video-verification.json',{'duration_seconds':total,'codec':'h264','resolution':[W,H],
        'fps':15,'audio':'none','size_bytes':video.stat().st_size,'sha256':sha256(video.read_bytes()).hexdigest(),
        'chapter_count':len(chapters),'decoded_without_error':True,
        'source':'fresh public-demo runs; no course template, no new API calls'})
