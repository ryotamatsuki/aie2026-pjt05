from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


INK = RGBColor.from_string('142333')
MUTED = RGBColor.from_string('345064')
ACCENT = RGBColor.from_string('00656E')
PALE = RGBColor.from_string('ECF6F5')
GRAY = RGBColor.from_string('EFF3F6')
WARN = RGBColor.from_string('9B361F')
FONT = 'Noto Sans CJK JP'


def load_template(path: Path | None):
    if path is None:
        return Presentation()
    presentation = Presentation(path)
    if presentation.slide_width < Inches(12) or len(presentation.slide_layouts) < 4:
        raise ValueError('PJT05配布テンプレートのレイアウトを確認してください')
    # Remove the sample slides while retaining the supplied master and layouts.
    slide_ids = presentation.slides._sldIdLst
    for entry in list(slide_ids):
        presentation.part.drop_rel(entry.rId)
        slide_ids.remove(entry)
    return presentation


def raw_box(slide, x, y, width, height):
    return slide.shapes.add_textbox(*map(Inches, (x, y, width, height)))


def fill_text(shape, value, size, *, color=INK, bold=False, url=None):
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_left = frame.margin_right = Inches(.025)
    frame.margin_top = frame.margin_bottom = Inches(.025)
    p = frame.paragraphs[0]
    run = p.add_run()
    run.text = value
    if url:
        run.hyperlink.address = url
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return shape


def text(slide, x, y, width, height, value, size, **style):
    return fill_text(raw_box(slide, x, y, width, height), value, size, **style)


def panel(slide, x, y, width, height, fill):
    shape = slide.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.RECTANGLE, *map(Inches, (x, y, width, height)))
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    return shape


def clear_placeholders(slide, keep=None):
    for shape in list(slide.placeholders):
        if shape.placeholder_format.idx != keep:
            shape._element.getparent().remove(shape._element)


def cover(presentation, record, course):
    slide = presentation.slides.add_slide(presentation.slide_layouts[0 if course else 6])
    clear_placeholders(slide)
    text(slide, .75, 1.95, 11.2, .42, 'AIエンジニアリング実践講座 2026', 16, color=ACCENT)
    text(slide, .75, 2.55, 11.5, .66, record['title'], 34, bold=True)
    text(slide, .75, 3.28, 11.5, .48, record['audience'], 18, color=MUTED)
    text(slide, .75, 5.40, 10.8, .45, '講師確認用ドラフト', 14, color=MUTED)


def content_slide(presentation, title, number, course):
    slide = presentation.slides.add_slide(presentation.slide_layouts[3 if course else 6])
    title_shape = slide.shapes.title
    clear_placeholders(slide, title_shape.placeholder_format.idx if title_shape is not None else None)
    if title_shape is not None:
        fill_text(title_shape, title, 23, bold=True)
    else:
        text(slide, .72, .17, 11.9, .53, title, 23, bold=True)
    if not course:
        text(slide, 11.94, 6.86, .54, .30, str(number), 10, color=MUTED)
    return slide


def overview(presentation, record, cards, course):
    slide = content_slide(presentation, 'この講義の進め方', 2, course)
    text(slide, .74, 1.02, 11.85, .55, '到達目標', 17, color=ACCENT, bold=True)
    text(slide, .74, 1.60, 11.85, .62, record['objectives'], 20, bold=True)
    chapters = {}
    for card in cards:
        chapters.setdefault(card['section'], []).append(card['slide'])
    table = slide.shapes.add_table(len(chapters) + 1, 2, Inches(.74), Inches(2.5), Inches(11.8), Inches(3)).table
    table.columns[0].width = Inches(2.05)
    table.columns[1].width = Inches(9.75)
    for i, row in enumerate([('スライド', '内容'), *[(f'{v[0]}–{v[-1]}', k) for k, v in chapters.items()]]):
        for j, value in enumerate(row):
            cell = table.cell(i, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = PALE if i == 0 else GRAY
            fill_text(cell, value, 19, color=ACCENT if i == 0 else INK, bold=i == 0)
    text(slide, .74, 5.88, 11.7, .45, '各スライドの問いで、同じ操作や考え方を自分の例に当てはめます。', 15, color=MUTED)


def lesson(presentation, card, check, source, course, visual=None, execution=None):
    slide = content_slide(presentation, card['title'], card['slide'], course)
    text(slide, .74, .86, 11.8, .34, card['section'], 13, color=ACCENT, bold=True)
    execution_meta = None
    if execution:
        # O-3 examples get their own editable textbox; no overlap with O-2 visuals.
        visual_meta = None
        panel(slide, .72, 1.33, 11.85, 1.10, PALE)
        text(slide, .95, 1.40, 11.34, .25, '要点', 13, color=ACCENT, bold=True)
        claim = text(slide, .95, 1.68, 11.32, .63, card['claim'], 22 if len(card['claim']) < 76 else 19, bold=True)
        text(slide, .74, 2.56, 7.54, .35, '実行例（練習用）', 17, color=ACCENT, bold=True)
        fixture = text(slide, .74, 2.99, 7.54, .37, execution['fixture'], 15, color=MUTED)
        fixture.name = f'execution-fixture:{card["id"]}'
        code = panel(slide, .74, 3.43, 7.54, 1.48, GRAY)
        frame = code.text_frame
        frame.clear()
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        frame.margin_left = Inches(.18)
        frame.margin_right = Inches(.12)
        frame.word_wrap = False
        for i, line in enumerate(execution['code'].splitlines()):
            para = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
            para.alignment = PP_ALIGN.LEFT
            run = para.add_run()
            run.text = line
            run.font.name = FONT
            run.font.size = Pt(18)
            run.font.color.rgb = INK
        code.name = f'execution:{card["id"]}'
        expected = text(slide, .74, 5.03, 7.54, .65, '期待する結果：'+execution['expected'], 15, color=MUTED)
        expected.name = f'execution-expected:{card["id"]}'
        execution_meta = {'kind': execution['kind'], 'code': execution['code'],
                          'fixture': execution['fixture'], 'expected': execution['expected'],
                          'shape_id': code.shape_id, 'shape_name': code.name,
                          'text_sha256': sha256(code.text.encode('utf-8')).hexdigest(),
                          'context': {role: {'shape_id': shape.shape_id, 'shape_name': shape.name,
                                             'text_sha256': sha256(shape.text.encode()).hexdigest()}
                                      for role,shape in [('fixture',fixture),('expected',expected)]}}
        panel(slide, 8.54, 2.56, 4.03, 3.18, GRAY)
        for y, label, value in ((2.72, '試してみる', card['exercise']), (4.20, '考えてみる', card['check'])):
            text(slide, 8.75, y, 3.60, .29, label, 14, color=ACCENT, bold=True)
            text(slide, 8.75, y+.37, 3.60, .82, value, 16)
    elif visual:
        from .visuals import render_visual
        panel(slide, .72, 1.33, 11.85, 1.10, PALE)
        text(slide, .95, 1.40, 11.34, .25, '要点', 13, color=ACCENT, bold=True)
        claim = text(slide, .95, 1.68, 11.32, .63, card['claim'], 22 if len(card['claim']) < 76 else 19, bold=True)
        # The visual and two exercise prompts occupy separate areas below the claim.
        visual_meta = render_visual(slide, card['id'], visual, source)
        panel(slide, 8.54, 2.56, 4.03, 3.18, GRAY)
        for y, label, value in ((2.72, '試してみる', card['exercise']), (4.20, '考えてみる', card['check'])):
            text(slide, 8.75, y, 3.60, .29, label, 14, color=ACCENT, bold=True)
            text(slide, 8.75, y+.37, 3.60, .82, value, 16)
    else:
        visual_meta = None
        panel(slide, .72, 1.33, 11.85, 1.64, PALE)
        text(slide, .95, 1.52, 11.34, .30, '要点', 13, color=ACCENT, bold=True)
        claim = text(slide, .95, 1.94, 11.32, .72, card['claim'], 24 if len(card['claim']) < 76 else 20, bold=True)
        for x, label, value in ((.72, '試してみる', card['exercise']), (6.77, '考えてみる', card['check'])):
            panel(slide, x, 3.18, 5.80, 2.55, GRAY)
            text(slide, x + .23, 3.42, 5.35, .36, label, 15, color=ACCENT, bold=True)
            text(slide, x + .23, 4.04, 5.35, 1.10, value, 19)
    claim.name = f'claim:{card["id"]}'
    elements = {'claim': claim}
    if check['status'] != '支持される':
        warning = text(slide, .74, 5.92, 11.8, .54,
                       f'講師確認　{check["status"]}　{check["reason"][:95]}', 11, color=WARN)
        warning.name = f'review:{card["id"]}'
        elements['review'] = warning
    citation = text(slide, .74, 6.64, 11.15, .44, f'出典　{source["title"]}　｜　{source["locator"]}', 10,
                    color=MUTED, url=source['url'])
    citation.name = f'source:{card["id"]}'
    elements['source'] = citation
    return {
        'slide_id': slide.slide_id,
        'slide_number': card['slide'],
        **({'visual': visual_meta} if visual_meta else {}),
        **({'execution': execution_meta} if execution_meta else {}),
        'elements': {
            role: {'shape_id': shape.shape_id, 'shape_name': shape.name,
                   'text_sha256': sha256(shape.text.encode('utf-8')).hexdigest()}
            for role, shape in elements.items()
        },
    }


def conclusion(presentation, record, course):
    slide = content_slide(presentation, 'まとめと確認', 30, course)
    panel(slide, .72, 1.28, 11.85, 1.34, PALE)
    text(slide, .95, 1.55, 11.30, .77, record['objectives'], 21, bold=True)
    for i, line in enumerate((
        '講義の主要な用語を、自分の例と結び付けて説明できるか。',
        '途中の状態と、作業の完了をどう区別するか説明できるか。',
        '不明な点があれば、一次資料と講座の案内で確認できるか。',
    )):
        text(slide, .97, 3.10 + .77 * i, 11.33, .58, f'{i+1}　{line}', 18)


def render_deck(record: dict, cards: list[dict], checks: list[dict], template: Path | None, target: Path, visuals=None, examples=None, notes_manifest=None):
    presentation = load_template(template)
    if template is None:
        presentation.slide_width, presentation.slide_height = Inches(13.333), Inches(7.5)
    cover(presentation, record, template is not None)
    overview(presentation, record, cards, template is not None)
    locations = [
        lesson(presentation, card, check, record['sources'][card['source_id']], template is not None, (visuals or {}).get(card['id']), (examples or {}).get(card['id']))
        for card, check in zip(cards, checks, strict=True)
    ]
    conclusion(presentation, record, template is not None)
    if notes_manifest is not None:
        from .notes import generate
        notes_manifest.update(generate(presentation, record, cards, checks, locations))
    presentation.core_properties.identifier = str(uuid4())
    presentation.core_properties.title = record['title']
    presentation.core_properties.subject = '講師確認用ドラフト'
    presentation.save(target)
    return locations
