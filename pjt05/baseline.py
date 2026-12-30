"""Capture only at generation. Never trust a lecturer-edited deck as baseline."""
from hashlib import sha256
from zipfile import ZipFile
from pptx import Presentation
from .coverage import fragments

def fingerprint(archive, names):
    return {n:sha256(archive.read(n)).hexdigest() for n in sorted(names)}

def capture(path):
    from .modules import parts_for
    result={}
    with ZipFile(path) as z:
        for i,s in enumerate(Presentation(path).slides,1):
            rows=list(fragments(s.shapes))
            if s.has_notes_slide:
                rows.extend(fragments(s.notes_slide.shapes,'notes/'))
            result[str(i)]={'parts':fingerprint(z,parts_for(s)),
                            'text':{k:sha256(v.encode()).hexdigest() for k,v in rows}}
    return result

def check(z,m,n,names):
    expected=m.get('generated_baseline',{}).get(str(n),{}).get('parts')
    if not expected or expected!=fingerprint(z,names):
        raise ValueError('講師編集または生成時の基準なし。対象スライド・ノートの交換を停止')
