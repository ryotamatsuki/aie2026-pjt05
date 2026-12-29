"""Data-driven O-2 visuals; every exhibit is a native PowerPoint object."""
from io import BytesIO
from pathlib import Path
import math

import xlsxwriter
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

from .core import read_json, STATUSES


def load_visuals(path: Path, topic: str):
    config = read_json(path)
    if config.get('schema_version') != 1:
        raise ValueError('図表設定のschema_versionが不正です')
    items = config['topics'][topic]
    if not isinstance(items, dict):
        raise ValueError('図表設定は主張IDをキーとする辞書です')
    for cid, spec in items.items():
        validate_spec(cid, spec)
    return items


def validate_spec(cid, spec):
    def invalid(message):
        raise ValueError(f'{cid}: {message}')

    for field in ('slide_title', 'source_id', 'source_url', 'heading', 'caption', 'basis'):
        if not isinstance(spec.get(field), str) or not spec[field].strip():
            invalid(f'{field} が空です')
    kind = spec.get('kind')
    if kind == 'diagram':
        nodes, edges = spec['nodes'], spec['edges']
        if not 2 <= len(nodes) <= 3 or len(edges) != len(nodes)-1:
            invalid('図解は2〜3ノードと対応する辺が必要です')
        if any(not isinstance(v, str) or len(v) > 28 for v in nodes+edges) or any(not v for v in nodes):
            invalid('ノード・辺のラベルが不正です')
    elif kind == 'table':
        headers, rows, widths = spec['headers'], spec['rows'], spec['widths']
        if not 2 <= len(headers) <= 3 or not 1 <= len(rows) <= 4 or len(widths) != len(headers):
            invalid('表の行列数が不正です')
        if any(len(row) != len(headers) for row in rows) or not math.isclose(sum(widths), 1) or min(widths) < .2:
            invalid('表の列数・列幅が不正です')
        if any(not isinstance(v, str) or len(v) > 28 for row in [headers]+rows for v in row):
            invalid('表のセルは28文字以内の文字列です')
    elif kind == 'chart':
        if spec.get('chart_type') not in ('columns', 'line'):
            invalid('グラフ種類が不正です')
        cats, series = spec['categories'], spec['series']
        if not 2 <= len(cats) <= 6 or not 1 <= len(series) <= 2:
            invalid('カテゴリまたは系列数が不正です')
        if any(not isinstance(c, str) or not c.strip() or len(c)>20 for c in cats):
            invalid('カテゴリ名が不正です')
        if not isinstance(spec.get('axis_max'), int) or not 1 <= spec['axis_max'] <= 100:
            invalid('グラフ上限が不正です')
        for s in series:
            if not isinstance(s.get('name'), str) or not s['name'] or len(s['values']) != len(cats):
                invalid('系列名・データ長が不正です')
            if any(type(v) is not int or not 0 <= v <= spec['axis_max'] for v in s['values']):
                invalid('グラフ数値は0以上の整数で軸範囲内としてください')
        if '仮想' not in spec['caption'] or '実測値ではない' not in spec['caption']:
            invalid('演習グラフには仮想・非実測の明記が必要です')
        if not spec.get('unit') or not spec.get('category_label'):
            invalid('単位・カテゴリラベルが必要です')
    else:
        invalid('未知の図表種類')


def select_visuals(record, cards, checks, specs):
    """Skip unsafe/mismatched visuals rather than presenting unverified content."""
    selection = {}
    decisions = []
    by_id = {card['id']: (card, check) for card, check in zip(cards, checks, strict=True)}
    for cid, spec in specs.items():
        pair = by_id.get(cid)
        if not pair:
            decisions.append({'claim_id': cid, 'kind': spec['kind'], 'state': 'skipped', 'reason': '主張IDなし'})
            continue
        card, check = pair
        source = record['sources'].get(card['source_id'])
        if card['title'] != spec['slide_title'] or card['source_id'] != spec['source_id']:
            reason = '題材の主張タイトル・出典IDと一致しない'
        elif not source or source.get('primary') is not True or not source.get('notes'):
            reason = '一次資料の要点なし'
        elif source.get('url') != spec['source_url']:
            reason = '一次資料URLが図表設定と一致しない'
        elif check['status'] != STATUSES[0]:
            reason = '主張が支持されていないため図表化を保留'
        else:
            reason = None
        decisions.append({'claim_id': cid, 'slide_number': card['slide'], 'kind': spec['kind'],
                          'state': 'skipped' if reason else 'generated', 'reason': reason or spec['basis']})
        if reason is None:
            selection[cid] = spec
    return selection, decisions


def _named(shape, cid, suffix):
    shape.name = f'visual:{cid}:{suffix}'
    return shape


def _chart_workbook(chart, spec, source):
    """Replace auto-generated workbook with the same plotted cells plus provenance."""
    bio = BytesIO()
    wb = xlsxwriter.Workbook(bio, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})
    ws = wb.add_worksheet('Sheet1')  # same name and ranges as CategoryChartData
    fmt = wb.add_format({'font_name': 'Noto Sans CJK JP', 'font_size': 11})
    ws.set_column(0, 0, 24, fmt)
    ws.set_column(1, len(spec['series']), 32, fmt)
    ws.write_string(0, 0, spec['category_label'], fmt)
    for col, series in enumerate(spec['series'], 1):
        ws.write_string(0, col, series['name'], fmt)
        for row, value in enumerate(series['values'], 1):
            ws.write_number(row, col, value, fmt)
    for row, cat in enumerate(spec['categories'], 1):
        ws.write_string(row, 0, cat, fmt)
    ws.write_string(len(spec['categories'])+2, 0, '出典・条件: '+spec['basis']+' / '+source['url'], fmt)
    wb.close()
    chart.part.chart_workbook.update_from_xlsx_blob(bio.getvalue())


def render_visual(slide, cid, spec, source):
    # Local import avoids a circular dependency; reuse existing palette and text helper.
    from .slides import ACCENT, INK, MUTED, PALE, GRAY, FONT, fill_text, text, panel
    from pptx.dml.color import RGBColor
    white = RGBColor.from_string('FFFFFF')
    alt = RGBColor.from_string('7897A6')
    shapes = []

    def add(shape, name):
        shapes.append(_named(shape, cid, name))
        return shape

    x, y, w, h = .74, 2.55, 7.54, 3.20
    add(text(slide, x, y, w, .35, spec['heading'], 17, color=ACCENT, bold=True), 'heading')
    if spec['kind'] == 'diagram':
        nodes = spec['nodes']
        gap = .62 if len(nodes) == 3 else 1.22
        node_w = (w-gap*(len(nodes)-1))/len(nodes)
        node_y = y+1.06
        node_h = .84
        boxes = []
        for i, value in enumerate(nodes):
            shape = add(panel(slide, x+i*(node_w+gap), node_y, node_w, node_h, PALE), f'node-{i+1}')
            lines = value.split('\n')
            fill_text(shape, lines[0], 17, color=INK, bold=True)
            for line_text in lines[1:]:
                p = shape.text_frame.add_paragraph()
                run = p.add_run()
                run.text = line_text
                run.font.name, run.font.size, run.font.bold = FONT, Pt(17), True
                run.font.color.rgb = INK
            for p in shape.text_frame.paragraphs:
                p.alignment = PP_ALIGN.CENTER
            boxes.append(shape)
        for i, edge in enumerate(spec['edges']):
            a, b = boxes[i:i+2]
            line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, a.left+a.width, a.top+a.height//2,
                                              b.left, b.top+b.height//2)
            line.begin_connect(a, 3)
            line.end_connect(b, 1)
            line.line.color.rgb = ACCENT
            line.line.width = Pt(2.5)
            end = OxmlElement('a:tailEnd')
            end.set('type', 'triangle')
            line.line._get_or_add_ln().append(end)
            add(line, f'connector-{i+1}')
            if edge:
                mid = (a.left+a.width+b.left)/2/Inches(1)
                label = text(slide, mid-.72, node_y-.36, 1.44, .26, edge, 12, color=MUTED)
                label.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
                add(label, f'edge-label-{i+1}')
        if spec.get('return_label'):
            arrow = slide.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.LEFT_ARROW,
                                           Inches(x+.88), Inches(node_y+1.05), Inches(w-1.76), Inches(.48))
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = ACCENT
            arrow.line.fill.background()
            fill_text(arrow, spec['return_label'], 13, color=white, bold=True)
            arrow.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
            add(arrow, 'return')
    elif spec['kind'] == 'table':
        values = [spec['headers']]+spec['rows']
        frame = add(slide.shapes.add_table(len(values), len(values[0]),
                                          Inches(x), Inches(y+.58), Inches(w), Inches(2.06)), 'table')
        table = frame.table
        for col, proportion in enumerate(spec['widths']):
            table.columns[col].width = Inches(w*proportion)
        for i, row in enumerate(values):
            for j, v in enumerate(row):
                cell = table.cell(i, j)
                cell.fill.solid()
                cell.fill.fore_color.rgb = ACCENT if i == 0 else (PALE if i%2 else GRAY)
                fill_text(cell, v, 16, bold=(i==0), color=white if i==0 else INK)
                cell.margin_left = Inches(.13)
                cell.margin_right = Inches(.10)
    else:
        data = CategoryChartData()
        data.categories = spec['categories']
        for serie in spec['series']:
            data.add_series(serie['name'], serie['values'])
        ctype = XL_CHART_TYPE.COLUMN_CLUSTERED if spec['chart_type']=='columns' else XL_CHART_TYPE.LINE_MARKERS
        frame = add(slide.shapes.add_chart(ctype, Inches(x), Inches(y+.41), Inches(w), Inches(2.30), data), 'chart')
        chart = frame.chart
        chart.has_title = False
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.RIGHT
        chart.legend.include_in_layout = False
        chart.legend.font.name = FONT
        chart.legend.font.size = Pt(11)
        for axis in (chart.category_axis, chart.value_axis):
            axis.tick_labels.font.name = FONT
            axis.tick_labels.font.size = Pt(11)
        axis = chart.value_axis
        axis.minimum_scale = 0
        axis.maximum_scale = spec['axis_max']
        axis.major_unit = 1
        axis.tick_labels.number_format = '0'
        axis.has_major_gridlines = True
        plot = chart.plots[0]
        plot.has_data_labels = True
        labels = plot.data_labels
        labels.show_value = True
        labels.number_format = '0'
        labels.font.name = FONT
        labels.font.size = Pt(11)
        labels.position = XL_LABEL_POSITION.OUTSIDE_END if spec['chart_type']=='columns' else XL_LABEL_POSITION.ABOVE
        for i, series in enumerate(chart.series):
            color = ACCENT if i==0 else alt
            if spec['chart_type']=='columns':
                series.format.fill.solid()
                series.format.fill.fore_color.rgb = color
                series.format.line.fill.background()
            else:
                series.format.line.color.rgb = color
                series.format.line.width = Pt(2.5)
                series.marker.style = XL_MARKER_STYLE.CIRCLE
                series.marker.size = 6
                series.marker.format.fill.solid()
                series.marker.format.fill.fore_color.rgb = color
        _chart_workbook(chart, spec, source)
    add(text(slide, x, y+2.88, w, .32, spec['caption'], 12, color=MUTED), 'caption')
    return {'kind': spec['kind'], 'heading': spec['heading'], 'basis': spec['basis'],
            'caption': spec['caption'], 'source_id': spec['source_id'],
            'data_kind': 'illustrative' if spec['kind']=='chart' else 'conceptual',
            'spec': spec,
            'objects': [{'shape_id': s.shape_id, 'shape_name': s.name} for s in shapes]}
