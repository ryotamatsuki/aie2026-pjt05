"""Render-editable decks and check visible layout against a reviewed reference."""
from argparse import ArgumentParser
from dataclasses import dataclass
from hashlib import sha256
from html import escape
from itertools import combinations
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
import unicodedata

from pptx import Presentation

from .core import write_json


KINDS = {
    'overflow': '文字のはみ出し・欠落',
    'overlap': '文字要素の重なり',
    'blank_space': '予定領域の空白',
    'template_deviation': '基準レイアウトからの逸脱',
    'off_slide': 'スライド範囲外',
}
GEOMETRY = ('left', 'top', 'width', 'height')


def geometry(shape):
    return tuple(getattr(shape, attr) for attr in GEOMETRY)


def fonts(shape):
    return tuple(run.font.size for paragraph in shape.text_frame.paragraphs for run in paragraph.runs)


def text_shapes(slide):
    return {s.shape_id: s for s in slide.shapes if s.has_text_frame and s.text.strip()}


def normalized(text):
    return ''.join(unicodedata.normalize('NFKC', text).split())


@dataclass
class Page:
    png: Path
    words: list
    width: float
    height: float

    def text_in(self, rectangle):
        x0, y0, x1, y1 = rectangle
        return normalized(''.join(w[4] for w in self.words
                                  if x0 <= (w[0] + w[2]) / 2 <= x1
                                  and y0 <= (w[1] + w[3]) / 2 <= y1))


def render(path, destination):
    """Render PNGs and retain words with positions from the same PDF output."""
    import fitz

    executable = shutil.which('soffice') or shutil.which('libreoffice')
    if not executable:
        raise ValueError('LibreOffice (soffice) が必要です')
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='pjt05-layout-') as directory:
        stage = Path(directory)
        result = subprocess.run(
            [executable, f'-env:UserInstallation={(stage / "profile").as_uri()}',
             '--headless', '--convert-to', 'pdf', '--outdir', str(stage), str(path.resolve())],
            capture_output=True, text=True, timeout=180, check=False,
        )
        pdf = stage / (path.stem + '.pdf')
        if result.returncode or not pdf.is_file():
            raise ValueError('LibreOfficeでPPTXを描画できませんでした')
        with fitz.open(pdf) as document:
            pages = []
            for number, page in enumerate(document, 1):
                target = destination / f'slide-{number:02d}.png'
                page.get_pixmap(matrix=fitz.Matrix(1, 1), alpha=False).save(target)
                pages.append(Page(target, page.get_text('words'), page.rect.width, page.rect.height))
            return pages


def rect(shape, margin=0):
    left, top, width, height = (n.pt for n in geometry(shape))
    return (left - margin, top - margin, left + width + margin, top + height + margin)


def overlap(a, b):
    x = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    y = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    smaller = min((a[2]-a[0])*(a[3]-a[1]), (b[2]-b[0])*(b[3]-b[1]))
    return x >= 7 and y >= 6 and x*y >= .12*smaller


def raster_difference(a, b):
    from PIL import Image, ImageChops

    with Image.open(a.png) as left, Image.open(b.png) as right:
        if left.size != right.size:
            raise ValueError('描画後のページサイズが一致しません')
        delta = ImageChops.difference(left, right).convert('L')
        return sum(delta.histogram()[13:]) / (delta.width * delta.height)


def compatible(presentation, reference):
    def identity(deck):
        slides = [
            (slide.slide_id, tuple(s.name for s in slide.shapes if s.name.startswith('claim:')))
            for slide in deck.slides
        ]
        return deck.slide_width, deck.slide_height, slides

    return identity(presentation) == identity(reference)


def matching(shape, other):
    return other is not None and shape.name == other.name and shape.text == other.text


def inspection(presentation, pages, reference=None, reference_pages=None):
    findings, differences = [], []
    if len(pages) != len(presentation.slides) or reference is not None and len(pages) != len(reference_pages):
        raise ValueError('PPTXと画像のページ数が一致しません')
    for index, (slide, page) in enumerate(zip(presentation.slides, pages, strict=True)):
        source = reference.slides[index] if reference is not None else None
        reference_page = reference_pages[index] if reference_pages else None
        delta = raster_difference(page, reference_page) if reference_page else None
        differences.append(delta)
        baseline = text_shapes(source) if source is not None else {}
        actual = text_shapes(slide)

        def add(kind, shapes, detail):
            findings.append({'slide': index + 1, 'kind': kind,
                             'shape_ids': [s.shape_id for s in shapes],
                             'elements': [s.name for s in shapes], 'detail': detail})

        if source is not None and slide.slide_layout.part.blob != source.slide_layout.part.blob:
            add('template_deviation', (), 'スライドレイアウト定義が異なります')
        for key, shape in actual.items():
            region = rect(shape)
            old = baseline.get(key)
            known = matching(shape, old)
            if (region[0] < -3 or region[1] < -3 or region[2] > page.width + 3 or region[3] > page.height + 3):
                add('off_slide', (shape,), 'テキスト枠がページ外に出ています')

            label = normalized(shape.text)
            baseline_text = reference_page.text_in(rect(old, 8)) if known else ''
            baseline_visible = known and label in baseline_text
            visible = label in page.text_in(rect(shape, 6))
            if baseline_visible and not visible and delta:
                add('overflow', (shape,), '基準画像で読める本文が、現画像のテキスト枠内で一致しません')
            if known and delta:
                shifted = max(abs(p.pt - q.pt) for p, q in zip(geometry(shape), geometry(old), strict=True))
                if shifted > 7 or fonts(shape) != fonts(old):
                    add('template_deviation', (shape,), '本文が一致する要素の位置・寸法・文字サイズが基準と異なります')
                vacant = len(baseline_text) >= 4 and len(page.text_in(rect(old, 5))) <= len(baseline_text) / 4
                if vacant and abs(shape.top.pt - old.top.pt) > 42:
                    add('blank_space', (shape,), '基準画像の本文領域が、要素の移動で空いています')

        for left, right in combinations(actual.values(), 2):
            if not overlap(rect(left), rect(right)):
                continue
            left_old, right_old = baseline.get(left.shape_id), baseline.get(right.shape_id)
            if left_old is not None and right_old is not None and overlap(rect(left_old), rect(right_old)):
                continue
            add('overlap', (left, right), '文字枠の有意な交差があります')

        if source is not None and delta and delta > .002 and not any(f['slide'] == index + 1 for f in findings):
            add('template_deviation', (), '基準画像と表示差があります。編集内容を確認してください')
    return findings, differences


def restore(presentation, reference, findings):
    repaired = []
    for number, keys in _affected_shapes(findings).items():
        slide, source = presentation.slides[number-1], reference.slides[number-1]
        if slide.slide_layout.part.blob != source.slide_layout.part.blob:
            continue
        originals = text_shapes(source)
        for key, shape in text_shapes(slide).items():
            original = originals.get(key)
            if (key not in keys or not matching(shape, original)
                    or shape.rotation != original.rotation or len(fonts(shape)) != len(fonts(original))):
                continue
            if geometry(shape) == geometry(original) and fonts(shape) == fonts(original):
                continue
            for attr in GEOMETRY:
                if getattr(shape, attr) != getattr(original, attr):
                    setattr(shape, attr, getattr(original, attr))
            runs = (r for p in shape.text_frame.paragraphs for r in p.runs)
            for run, size in zip(runs, fonts(original), strict=True):
                if run.font.size != size:
                    run.font.size = size
            repaired.append({'slide': number, 'shape_id': key, 'name': shape.name})
    return repaired


def _affected_shapes(findings):
    affected = {}
    for finding in findings:
        affected.setdefault(finding['slide'], set()).update(finding['shape_ids'])
    return affected


def report_html(report, output):
    highlights = {f['slide'] for f in report['before']} | {f['slide'] for f in report['remaining']}
    rows = []
    for i in sorted(highlights):
        before = ''.join(f'<li>{KINDS[f["kind"]]} · {escape("、".join(f["elements"]))} · {escape(f["detail"])}</li>'
                         for f in report['before'] if f['slide'] == i)
        remaining = ''.join(f'<li>{KINDS[f["kind"]]} · {escape("、".join(f["elements"]))}</li>'
                            for f in report['remaining'] if f['slide'] == i)
        after = f'<img alt="修正案" src="after/slide-{i:02d}.png">' if report['repair_saved'] else ''
        rows.append(f'<article id="slide-{i}"><h2>スライド {i}</h2><ul>{before}</ul>'
                    f'<div><img alt="検査時" src="before/slide-{i:02d}.png">{after}</div>'
                    f'<p>残りの指摘</p><ul>{remaining or "<li>なし</li>"}</ul></article>')
    output.write_text('<!doctype html><html lang="ja"><meta charset="utf-8">'
                      '<title>スライドの見た目の確認</title><style>body{font:1rem system-ui;max-width:1050px;'
                      'margin:2em auto;padding:0 1em}article{border-top:1px solid #ccc}article div{display:flex;'
                      'gap:1em;flex-wrap:wrap}img{width:min(46%,460px);border:1px solid #999}</style>'
                      '<h1>スライドの見た目の確認</h1>'
                      f'<p>検査 {report["slides"]} 枚、検出 {len(report["before"])} 件、'
                      f'残り {len(report["remaining"])} 件。</p>'
                      '<p>画像と位置から検出した候補です。対象外の要素や意図された差は目視で確認してください。</p>'
                      + (''.join(rows) or '<p>今回の検査で指摘はありません。</p>') + '</html>', encoding='utf-8')


def run(path, output, reference=None, repair=False):
    start = perf_counter()
    if repair and reference is None:
        raise ValueError('修正には確認済みの --reference が必要です')
    path, output = Path(path).resolve(), Path(output).resolve()
    reference = Path(reference).resolve() if reference else None
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError('出力先は新規か空のディレクトリを指定してください')
    deck = Presentation(path)
    approved = Presentation(reference) if reference else None
    if approved is not None and not compatible(deck, approved):
        raise ValueError('基準PPTXとページ数・サイズ・スライドIDが一致しません')
    checked = render(path, output / 'before')
    approved_pages = render(reference, output / 'reference') if reference else None
    findings, raster = inspection(deck, checked, approved, approved_pages)
    remaining, actions, after_raster = findings, [], raster
    repair_saved = False
    if repair and findings:
        actions = restore(deck, approved, findings)
        if actions:
            candidate = output / '.repair-candidate.pptx'
            try:
                deck.save(candidate)
                after = render(candidate, output / 'after')
                pending, pixels = inspection(Presentation(candidate), after, approved, approved_pages)
                previous_keys = finding_keys(findings)
                visually_improved = all(b <= a + .0001 for a, b in zip(raster, pixels, strict=True))
                if finding_keys(pending) < previous_keys and visually_improved:
                    candidate.replace(output / 'repaired.pptx')
                    repair_saved, remaining, after_raster = True, pending, pixels
                else:
                    actions = []
            finally:
                candidate.unlink(missing_ok=True)
    report = {
        'schema_version': 1, 'slides': len(checked), 'input_sha256': sha256(path.read_bytes()).hexdigest(),
        'reference_sha256': sha256(reference.read_bytes()).hexdigest() if reference else None,
        'before': findings, 'remaining': remaining, 'repairs': actions, 'repair_saved': repair_saved,
        'pages': [{'slide': i, 'changed_pixel_fraction_before': a, 'changed_pixel_fraction_after': b}
                  for i, (a, b) in enumerate(zip(raster, after_raster, strict=True), 1)],
        'seconds': round(perf_counter() - start, 3),
    }
    write_json(output / 'layout-report.json', report)
    report_html(report, output / 'layout-review.html')
    return report


def finding_keys(findings):
    return {(f['slide'], f['kind'], tuple(f['shape_ids'])) for f in findings}


def cli(argv):
    parser = ArgumentParser(prog='pjt05 layout-check', description='PPTXを画像化して見た目を確認')
    parser.add_argument('deck', type=Path)
    parser.add_argument('--reference', type=Path, help='同一構成で見た目を確認済みのPPTX')
    parser.add_argument('--repair', action='store_true', help='位置と文字サイズの修正案を検査し、別ファイルで保存')
    parser.add_argument('--output', type=Path, required=True)
    options = parser.parse_args(argv)
    try:
        report = run(options.deck, options.output, options.reference, options.repair)
    except (OSError, ValueError, subprocess.TimeoutExpired, ImportError) as error:
        parser.exit(1, f'見た目を確認できませんでした。{error}\n')
    print(options.output / 'layout-review.html')
    return 2 if report['remaining'] else 0
