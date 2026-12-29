"""Build the self-contained lecturer review report from the claim map."""
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from .core import STATUSES


STYLES = """
:root {
  color-scheme: light;
  font-family: system-ui, 'Noto Sans CJK JP', 'Yu Gothic', sans-serif;
  color: #172d3d;
  background: #f2f6f7;
}
* { box-sizing: border-box; }
body { margin: 0; line-height: 1.65; overflow-wrap: anywhere; }
main { max-width: 70rem; margin: 0 auto; padding: 2.8rem 1.25rem 4rem; }
header { border-top: .35rem solid #005d66; padding-top: 1.25rem; }
h1, h2, h3 { line-height: 1.4; }
h1 { font-size: clamp(1.55rem, 4.7vw, 2.4rem); margin: .25em 0; }
h2 { font-size: 1.4rem; margin: 2rem 0 .7rem; }
h3 { font-size: 1.05rem; margin: 0 0 .8rem; }
p { margin: .4em 0; }
a { color: #005963; text-underline-offset: .15em; }
a:focus-visible { outline: 2px solid #005963; outline-offset: 3px; }
nav { border-bottom: 1px solid #cad8dc; padding: .85rem 0 1rem; }
nav a { margin-right: 1rem; }
.eyebrow, .muted { color: #3e5b67; }
.counts, .priority, .slides { margin: 0; padding: 0; list-style: none; }
.counts { display: flex; flex-wrap: wrap; gap: .45rem 1rem; margin: 1rem 0; }
.priority, article { background: #fff; border: 1px solid #cad8dc; border-radius: .55rem; }
.priority { padding: .45rem 1.15rem; }
.priority li { padding: .55rem 0; }
.priority li + li { border-top: 1px solid #e1e8eb; }
article { margin: 0 0 .65rem; padding: .8rem 1.05rem; }
article:target { outline: 2px solid #005d66; }
li[id*="-evidence-"]:target { background: #fff0ce; outline: 2px solid #6b4700; }
.badge { display: inline-block; padding: .1rem .6rem; border-radius: 1em; font-size: .87rem; }
.supported { background: #e8f4ee; color: #175438; }
.unsupported { background: #fbe9e6; color: #8b3022; }
.unverified { background: #fff0ce; color: #6b4700; }
dl { margin: .65rem 0 0; display: grid; grid-template-columns: 7.2em 1fr; gap: .42rem .8rem; }
dt { font-weight: 650; }
dd { margin: 0; }
code { font-size: .95em; }
pre { white-space: pre-wrap; background: #f2f6f7; padding: .5rem; }
@media (max-width: 540px) { dl { grid-template-columns: 1fr; gap: .2rem; } dd { margin-bottom: .35rem; } }
@media print {
  :root { background: white; }
  main { padding: 0; }
  article, .priority li { break-inside: avoid; }
}
"""

BADGE_CLASSES = dict(zip(STATUSES, ('supported', 'unsupported', 'unverified'), strict=True))


def badge(status: str) -> str:
    return f'<span class="badge {BADGE_CLASSES[status]}">{escape(status)}</span>'


def source_link(source: dict) -> str:
    url = source['url']
    try:
        parsed = urlsplit(url)
    except ValueError:
        parsed = None
    if parsed and parsed.scheme == 'https' and parsed.hostname and parsed.username is None:
        return f'<a href="{escape(url, quote=True)}">{escape(source["title"])}</a>'
    return escape(source['title'])


def section_link(source):
    from .source_navigation import section

    match = section(source)
    if not match:
        return ''
    url, heading = match
    return f'<br><a href="{escape(url, quote=True)}">原資料の節を開く：{escape(heading)}</a>'


def passage_links(number, ids, available):
    return ', '.join(
        f'<a href="#slide-{number}-evidence-{escape(key, quote=True)}">{escape(key)}</a>'
        if key in available else escape(key)
        for key in ids
    )


def render_slide(number: int, title: str, item: tuple[str, dict] | None, conflict=None, execution=None, note=None, note_result=None) -> str:
    heading = f'<h3>スライド {number}　{escape(title)}</h3>'
    if item is None:
        detail = '<p class="muted">このページのファクトチェック対象はありません。</p>'
    else:
        claim_id, claim = item
        source = claim['evidence']
        pptx = claim['pptx']
        verdict = claim['verdict']
        visual = pptx.get('visual')
        visual_detail = ''
        if visual:
            objects = ', '.join(obj['shape_name'] for obj in visual['objects'])
            visual_detail = f'<dt>編集可能な図表</dt><dd>{escape(visual["heading"])}<br>{escape(visual["basis"])}<br>図表は独立した意味照合の対象外です。講師が確認してください。<br><code>{escape(objects)}</code></dd>'
        execution_detail = ''
        meta = pptx.get('execution')
        if meta:
            result = execution or {'state':'not_requested','reason':'未実行。O-3検証コマンドで再確認してください。'}
            if conflict:
                result = {'state':'blocked','reason':'講師編集との競合。以前の実行結果は無効です。'}
            labels = {'passed':'一致','failed':'不一致・実行失敗','blocked':'実行拒否',
                      'unavailable':'隔離環境なし','not_requested':'未実行'}
            obs = ''.join(f'<li>{escape(c["check"])}：{escape(c["observed"])}</li>' for c in result.get('checks',[]))
            logs = ''.join(f'<li>終了コード {s["exit_code"]}<pre>{escape(s["stdout"]+s["stderr"])}</pre></li>' for s in result.get('steps',[]))
            execution_detail = (f'<dt>O-3実行検証</dt><dd><strong>{escape(labels.get(result["state"],result["state"]))}</strong>：'
                                f'{escape(result["reason"])}<br>{escape(meta["fixture"])}<pre>{escape(meta["code"])}</pre>'
                                f'期待：{escape(meta["expected"])}<ul>{obs}{logs}</ul>'
                                '指定の実行例に限った検証であり、主張全体の照合とは別です。</dd>')
        grounded_detail = ''
        available = set()
        if 'grounded' in claim:
            anchors = claim['grounded']['passages']
            available = {p['id'] for p in anchors}
            items = ''.join(f'<li id="slide-{number}-evidence-{escape(p["id"], quote=True)}">保存要点 {p["note_index"]}（文字位置 {p["start"]}–{p["end"]}）: {escape(p["text"])}</li>' for p in anchors)
            grounded_detail = f'<dt>根拠箇所（保存要点）</dt><dd><ul>{items}</ul>原資料の逐語引用・ページ内位置ではありません。出典リンクで原資料を確認してください。</dd>'
        hybrid_detail = ''
        if 'hybrid' in claim:
            h = claim['hybrid']
            labels = {'supported':'支持','contradicted':'明示反証','missing':'根拠不足'}
            items = ''.join(f'<li>{escape(a["part"])} — {escape(labels[a["relation"]])}：{escape(a["reason"])}（{passage_links(number, a["passage_ids"], available)}）</li>' for a in h['atoms'])
            hybrid_detail = f'<dt>主張要素別の照合</dt><dd>単段判定：{escape(h["prior"])}<ul>{items}</ul></dd>'
        detail = f"""
        {badge(STATUSES[2] if conflict else verdict['status'])}
        {('<p>講師編集後の本文・出典は未照合です。以下は以前の記録です。</p>' if conflict else '')}
        <dl>
          <dt>主張</dt><dd>{escape(claim['claim'])}</dd>
          <dt>根拠・確認理由</dt><dd>{escape(verdict['reason'])}</dd>
          <dt>出典</dt><dd>{source_link(source)}<br>
            {escape(source['locator'])} <span class="muted">取得 {escape(source['retrieved_at'])}</span>{section_link(source)}</dd>
          <dt>PPTXでの位置</dt><dd>主張ID <code>{escape(claim_id)}</code> ／
            選択ウィンドウ <code>{escape(pptx['elements']['claim']['shape_name'])}</code></dd>
          {grounded_detail}
          {hybrid_detail}
          {visual_detail}
          {execution_detail}
        </dl>"""
    if note:
        state = (note_result or {}).get('state')
        if conflict or state == 'conflict':
            note_state = '要確認：ノートまたは関連要素に講師編集との競合'
        elif state == 'matched':
            note_state = 'PPTX再読込で一致'
        else:
            note_state = '生成時の記録（編集後はverify-notesで再確認）'
        cues = []
        for e in note['paragraphs']:
            if e['kind']=='heading' and e['text']!='話す要点':
                break
            if e['kind']=='bullet':
                cues.append(e['text'])
        refs = ''.join(f'<li>{source_link(src)} / {escape(src["locator"])}</li>' for src in note['sources'])
        detail += ('<details><summary>O-4 講師ノート：'+escape(note_state)+'</summary><ul>'
                   + ''.join('<li>'+escape(c)+'</li>' for c in cues)
                   + '</ul><p>出典</p><ul>'+refs+'</ul></details>')
    return f'<li><article id="slide-{number}">{heading}{detail}</article></li>'


def write_review(path: Path, title: str, claim_map: dict, execution_report=None, notes_report=None, coverage=False) -> None:
    claims = claim_map['claims']
    executions = {r['claim_id']:r for r in (execution_report or {}).get('rows',[])}
    failures = [r for r in executions.values() if r['state'] in ('failed','blocked','unavailable')]
    execution_notice = ('<section><h2>O-3 実行検証の要確認</h2><ul>' + ''.join(
        f'<li><a href="#slide-{r["slide_number"]}">スライド {r["slide_number"]}</a> {escape(r["state"])}: {escape(r["reason"])}</li>'
        for r in failures) + '</ul></section>') if failures else ''
    if execution_report:
        counts_o3 = execution_report['counts']
        execution_notice = ('<section><h2>O-3 実行検証（ファクトチェックとは別）</h2>'
                            f'<p>一致 {counts_o3["passed"]} ／ 不一致 {counts_o3["failed"]} ／ 拒否 {counts_o3["blocked"]} ／ '
                            f'環境なし {counts_o3["unavailable"]} ／ 未実行 {counts_o3["not_requested"]} ／ 対象外 {counts_o3["not_applicable"]}</p></section>') + execution_notice

    notes = claim_map.get('speaker_notes', {}).get('slides', {})
    note_results = {str(r['slide_number']):r for r in (notes_report or {}).get('rows',[])}
    notes_notice = ''
    if notes:
        notes_notice = f'<section><h2>O-4 講師ノート</h2><p>生成時の記録：{len(notes)} 枚。PowerPointのノート欄に話す要点・演習・発問・出典を収録しています。要確認の主張は判定を維持します。</p>'
        if notes_report:
            notes_notice += f'<p>再読込一致 {notes_report["counts"]["matched"]} ／ 競合 {notes_report["counts"]["conflict"]}</p>'
            notes_notice += ''.join(f'<p><a href="#slide-{r["slide_number"]}">スライド {r["slide_number"]}</a>：{escape(r["reason"])}</p>'
                                    for r in note_results.values() if r['state']=='conflict')
        notes_notice += '</section>'
    def note_args(number):
        return {'note':notes.get(str(number)),'note_result':note_results.get(str(number))}
    by_slide = {item['pptx']['slide_number']: (claim_id, item) for claim_id, item in claims.items()}
    conflicts = claim_map.get('manual_conflicts', {})
    needs_review = sorted(
        (item for item in claims.values() if item['verdict']['status'] != STATUSES[0] and item not in [claims[cid] for cid in conflicts]),
        key=lambda item: (item['verdict']['status'] != STATUSES[1], item['pptx']['slide_number']),
    )
    if needs_review:
        priority = '<ul class="priority">' + ''.join(
            f'<li><a href="#slide-{item["pptx"]["slide_number"]}">スライド {item["pptx"]["slide_number"]}'
            f'　{escape(item["slide_title"])}</a> {badge(item["verdict"]["status"])}'
            f'<p>{escape(item["verdict"]["reason"])}</p></li>'
            for item in needs_review
        ) + '</ul>'
    else:
        priority = '<p>今回の自動照合で要確認に分類された主張はありません。</p>'

    conflict_notice = ('<section><h2>講師編集との競合（以前の判定は未確認）</h2><ul>' + ''.join(
        f'<li>{escape(cid)}: {escape(reason)}</li>' for cid, reason in conflicts.items()) + '</ul></section>') if conflicts else ''
    counts = ''.join(
        f'<li>{badge(status)} {sum((STATUSES[2] if cid in conflicts else c["verdict"]["status"]) == status for cid, c in claims.items())} 件</li>'
        for status in STATUSES
    )
    slides = [
        render_slide(1, '表紙', None, **note_args(1)),
        render_slide(2, 'この講義の進め方', None, **note_args(2)),
        *(render_slide(number, item[1]['slide_title'], item, conflicts.get(item[0]), executions.get(item[0]), **note_args(number)) for number, item in sorted(by_slide.items())),
        render_slide(max(by_slide) + 1, 'まとめと確認', None, **note_args(max(by_slide)+1)),
    ]
    report = f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}｜講師向け確認レポート</title>
<style>{STYLES}</style>
</head>
<body>
<main>
  <header>
    <p class="eyebrow">講師向け確認レポート</p>
    <h1>{escape(title)}</h1>
    <p>{len(slides)} スライド・{len(claims)} 主張を収録。講義に使う前に、要確認の箇所を元資料と照らしてください。</p>
    <ul class="counts">{counts}</ul>
  </header>
  <nav aria-label="レポート内の移動"><a href="#{"coverage" if coverage else "needs-review"}">{"確認の優先順位" if coverage else f"要確認 {len(needs_review)} 件"}</a>
    <a href="#slides">全スライド</a></nav>
  {'<!--RC2-PRIORITY-->' if coverage else '<section id="needs-review"><h2>要確認の箇所</h2>'+priority+'</section>'}
  {'' if coverage else conflict_notice}
  {execution_notice}
  {notes_notice}
  <section id="slides">
    <h2>スライド別の照合結果と出典</h2>
    <ol class="slides">{''.join(slides)}</ol>
  </section>
</main>
</body>
</html>
"""
    path.write_text(report, encoding='utf-8')
