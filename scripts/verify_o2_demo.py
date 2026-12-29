"""Offline O-2 demonstration with the actual saved records and optional PDF rendering."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from zipfile import ZipFile
import subprocess
import sys

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pjt05.core import read_json, write_json


def verify(directory, template, render):
    directory = directory.resolve()
    if directory.exists() or directory.is_relative_to(ROOT):
        raise ValueError('リポジトリ外の存在しないディレクトリを指定してください')
    directory.mkdir(parents=True)
    option = ['--template', str(template.resolve())] if template else ['--public-demo']
    result = {'mode': 'saved-record replay; no new API calls',
              'template': 'course' if template else 'public-demo', 'topics': {}}
    for topic in ('git', 'agents'):
        for name, extra in [('visuals', []), ('baseline', ['--no-visuals'])]:
            dest = directory / name
            dest.mkdir(exist_ok=True)
            cmd = [sys.executable, '-m', 'pjt05', topic, '--record',
                   str(ROOT / f'evidence/replay/{topic}-research.json'),
                   *option, *extra, '--output', str(dest)]
            run = subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True)
            (dest / f'{topic}-generation.log').write_text(run.stdout + run.stderr)
        on, off = (directory / name for name in ('visuals', 'baseline'))
        report = read_json(on / f'{topic}-visual-report.json')
        m1, m0 = (read_json(p / f'{topic}-claim-map.json') for p in (on, off))
        counts = Counter(v['kind'] for v in report['visuals'].values())
        assert counts == {'diagram': 2, 'table': 1, 'chart': 1}
        assert len(m1['claims']) == len(m0['claims']) == 27
        p1, p0 = (p / f'{topic}.pptx' for p in (on, off))
        assert len(Presentation(p1).slides) == len(Presentation(p0).slides) == 30
        changed = [m1['claims'][cid]['pptx']['slide_number'] for cid in report['visuals']]
        for cid, c in m1['claims'].items():
            assert all(c[k] == m0['claims'][cid][k] for k in ('claim', 'evidence', 'verdict', 'slide_title'))
        for suffix in ('factcheck', 'sources', 'research'):
            assert read_json(on / f'{topic}-{suffix}.json') == read_json(off / f'{topic}-{suffix}.json')
        with ZipFile(p1) as a, ZipFile(p0) as b:
            actual_changed = [i for i in range(1, 31) if a.read(f'ppt/slides/slide{i}.xml') != b.read(f'ppt/slides/slide{i}.xml')]
            assert sorted(changed) == actual_changed
        run = read_json(on / f'{topic}-run.json')
        assert run['api_calls'] == 0 and run['visuals_generated'] == 4 and run['visuals_skipped'] == 0
        row = {'slides': 30, 'unchanged_slide_xml': 26, 'changed_slides': sorted(changed),
               'claims_unchanged': 27, 'factcheck_sources_research_equal': True,
               'native_exhibits': dict(counts), 'api_calls': 0}
        if render:
            # Optional display regression: needs LibreOffice and PyMuPDF installed separately.
            import fitz
            import numpy as np
            for p in (on, off):
                out = p / 'render'
                out.mkdir(exist_ok=True)
                log = subprocess.run(['soffice', '-env:UserInstallation=file://' + str(directory / 'lo-profile'),
                                      '--headless', '--convert-to', 'pdf', '--outdir', str(out), str(p / f'{topic}.pptx')],
                                     check=True, capture_output=True, text=True)
                (out / f'{topic}-render.log').write_text(log.stdout + log.stderr)
            with fitz.open(on / 'render' / f'{topic}.pdf') as a, fitz.open(off / 'render' / f'{topic}.pdf') as b:
                assert len(a) == len(b) == 30
                differences = []
                small_differences = {}
                exact = 0
                for i in range(30):
                    p = a[i].get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                    q = b[i].get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                    if i+1 not in changed:
                        assert a[i].get_text() == b[i].get_text(), i+1
                        if p.samples == q.samples:
                            exact += 1
                        else:
                            assert (p.width, p.height) == (q.width, q.height)
                            u = np.frombuffer(p.samples, dtype='uint8').reshape(p.height,p.width,3)
                            v = np.frombuffer(q.samples, dtype='uint8').reshape(q.height,q.width,3)
                            ratio = float(np.any(u != v, axis=2).mean())
                            assert ratio < .002, (i+1, ratio)
                            small_differences[str(i+1)] = ratio
                    elif p.samples != q.samples:
                        differences.append(i+1)
                    if i+1 in changed:
                        p.save(on / 'render' / f'{topic}-{i+1}.png')
                assert differences == sorted(changed), differences
                row['rendered_pages'] = 30
                row['unchanged_page_pixels_exact'] = exact
                row['unchanged_page_text_equal'] = 26
                row['unchanged_page_small_pixel_difference_fractions'] = small_differences
        result['topics'][topic] = row
    write_json(directory / 'verification.json', result)
    print(result)


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('directory', type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--template', type=Path)
    group.add_argument('--public-demo', action='store_true')
    parser.add_argument('--render', action='store_true', help='LibreOffice＋PyMuPDF＋NumPyで全ページ表示差分を確認')
    args = parser.parse_args()
    verify(args.directory, args.template, args.render)
