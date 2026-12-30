"""Local-only reference ingestion. A correspondence is not a fact verdict."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from . import core


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def inspect_pdf(path):
    import fitz
    path = Path(path)
    pages = []
    with fitz.open(path) as doc:
        if doc.needs_pass:
            raise ValueError('encrypted PDF: authorization required')
        for n, page in enumerate(doc, 1):
            text = page.get_text(sort=True)
            pages.append(dict(page=n, text_sha256=sha256(text.encode()).hexdigest(),
                              text_chars=len(text.strip()), images=len(page.get_image_info()),
                              drawings=len(page.get_drawings()),
                              code_indicators=len(re.findall(r'(?m)^\s*\$ |\bgit [a-z]+\b|\b(?:JSON|Python)\b', text)),
                              needs_visual_review=bool(page.get_image_info() or page.get_drawings()) or not text.strip()))
    return dict(schema_version=1, pdf_sha256=digest(path), pages=pages,
                extraction='PyMuPDF local text and graphic inventory; no OCR or semantic judgment')


def bind(inventory, mapping, record):
    if mapping.get('pdf_sha256') != inventory['pdf_sha256'] or mapping.get('topic') != record['topic']:
        raise ValueError('reference hash or topic mismatch')
    rows = mapping['pages']
    ids = {c['id'] for c in record['cards']}
    expected = {p['page'] for p in inventory['pages']}
    if len(rows) != len(expected) or {r['page'] for r in rows} != expected:
        raise ValueError('each reference page requires exactly one disposition')
    seen = set()
    for row in rows:
        targets = row.get('cards', [])
        state = row.get('state')
        if not isinstance(targets, list) or len(set(targets)) != len(targets) or not set(targets)<=ids:
            raise ValueError('unknown or duplicate target')
        if state not in ('mapped','partial','gap','context') or not str(row.get('reason','')).strip():
            raise ValueError('invalid disposition')
        if (state in ('mapped','partial')) != bool(targets):
            raise ValueError('mapped page needs targets; gaps must stay explicit')
        seen.update(targets)
    extra = mapping.get('supplemental_cards', {})
    if set(extra) != ids-seen or any(not str(x).strip() for x in extra.values()):
        raise ValueError('every card must have a reference or supplemental rationale')
    # No evidence is inferred from the mapping itself. Preserve existing checks.
    return dict(schema_version=1, pdf_sha256=inventory['pdf_sha256'], topic=record['topic'],
                dispositions=dict(Counter(r['state'] for r in rows)),
                unmapped_cards=sorted(extra), pages=rows,
                visual_review_pages=[p['page'] for p in inventory['pages'] if p['needs_visual_review']],
                distribution_ready=False)


def cli(argv):
    p=ArgumentParser(description='Local reference PDF inventory / correspondence audit')
    p.add_argument('pdf',type=Path); p.add_argument('--mapping',type=Path)
    p.add_argument('--record',type=Path); p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(argv)
    root=Path(__file__).resolve().parents[1]
    if a.pdf.resolve().is_relative_to(root) or a.output.resolve().is_relative_to(root):
        p.error('private reference and output must be outside repository')
    inventory=inspect_pdf(a.pdf)
    if bool(a.mapping)!=bool(a.record):p.error('mapping and record must be supplied together')
    if a.mapping:
        record=core.read_json(a.record); core.validate_record(record,record['topic'])
        inventory['correspondence']=bind(inventory,core.read_json(a.mapping),record)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    core.write_json(a.output,inventory)
