"""Private local RC5/RC6 comparison UI, actual Chromium selection/download check."""
from pathlib import Path
from argparse import ArgumentParser
import json
from playwright.sync_api import sync_playwright

def main():
    p=ArgumentParser();p.add_argument('html',type=Path);p.add_argument('out',type=Path);p.add_argument('--chromium',default='/usr/bin/chromium');a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chromium,headless=True,args=['--no-sandbox'])
        page=browser.new_page(accept_downloads=True,viewport={'width':1440,'height':1000})
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(a.html.resolve().as_uri());page.locator('#save').wait_for()
        assert page.locator('#save').is_disabled()
        page.locator('#filter').select_option('ready')
        choices=page.locator('input[type=checkbox]:visible')
        assert choices.count()>=1
        cid=choices.first.get_attribute('value')
        choices.first.check();assert not page.locator('#save').is_disabled()
        with page.expect_download() as d:page.locator('#save').click()
        d.value.save_as(str(a.out/'approval.json'))
        receipt=json.loads((a.out/'approval.json').read_text());assert receipt['selected']==[cid]
        assert all(receipt.get(k) for k in ('deck_sha256','map_sha256','evidence_sha256','plan_sha256'))
        page.screenshot(path=str(a.out/'comparison.png'),full_page=False)
        choices.first.uncheck(); assert page.locator('#save').is_disabled()
        page.locator('#filter').select_option('review')
        assert page.locator('article[data-state=ready]:visible').count()==0
        assert not errors
        browser.close()
    (a.out/'browser-verification.json').write_text(json.dumps({'actual_chromium':True,'selection_download':True,'selection_removed':True,'filter':True,'page_errors':errors,'selected':cid,'approval_by':'automated test, not lecturer'},indent=2))
if __name__=='__main__':main()
