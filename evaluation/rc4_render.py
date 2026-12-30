"""Read back the actually patched body/source from the rendered slide region."""
import argparse
from pathlib import Path
from pptx import Presentation
from pjt05 import core,layout,update

def main():
    p=argparse.ArgumentParser();p.add_argument('demo',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    results=[]
    for topic in ('git','agents'):
        d=a.demo/topic/'applied'
        mp=core.read_json(d/'claim-map.json');df=core.read_json(d/'diff.json')
        target=d/'lecturer-edited-updated.pptx';deck=Presentation(target)
        pages=layout.render(target,a.out/topic)
        for c in df['changes']:
            cid=c['claim_id'];item=mp['claims'][cid];slide,shapes=update.locate(deck,item,cid);page=pages[item['pptx']['slide_number']-1]
            source_text=page.text_in(layout.rect(shapes['source'],6))
            # Some PDF exporters omit the decorative vertical separator in
            # hyperlink text extraction. Check source title and locator
            # independently, preserving all identifying text.
            def source_norm(x):return layout.normalized(x).replace('–','-').replace('−','-')
            checks={'claim':layout.normalized(shapes['claim'].text) in page.text_in(layout.rect(shapes['claim'],6)),
                    'source_title':source_norm(item['evidence']['title']) in source_norm(source_text),
                    'source_locator':source_norm(item['evidence']['locator']) in source_norm(source_text)}
            assert all(checks.values()),(topic,cid,checks,source_text)
            results.append({'topic':topic,'id':cid,'slide':item['pptx']['slide_number'],'checks':checks})
    core.write_json(a.out/'verification.json',{'patched_slides':results,'passed':True})
if __name__=='__main__':main()
