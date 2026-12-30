"""O-3: exact-match, explicitly requested execution of curated slide examples."""
from hashlib import sha256
from pathlib import Path
import json
import os
import signal
import subprocess
from time import perf_counter
from argparse import ArgumentParser

from pptx import Presentation
from .core import read_json, write_json, STATUSES
from .update import open_deck, locate
from .review import write_review

ROOT=Path(__file__).resolve().parents[1]


def catalog():
    return read_json(ROOT/'topics/execution.json')


def alternatives(cid):
    return [x for x in (catalog().get(cid), read_json(ROOT/'topics/execution-rc6.json').get(cid)) if x]


def matching(card, source, status, spec):
    return (card['title']==spec['title'] and card['claim']==spec['claim']
            and card['source_id']==spec['source_id'] and source['url']==spec['source_url']
            and source['primary'] is True and status!=STATUSES[1])


def select_examples(record,cards,checks):
    result={}
    for c,k in zip(cards,checks,strict=True):
        for spec in alternatives(c['id']):
            if matching(c,record['sources'][c['source_id']],k['status'],spec):
                result[c['id']]=spec;break
    return result


def _isolated_run(cid,spec,timeout=15):
    """Only callers using the trusted code catalog may call this function.
    No shell, host repository mounts, credentials, or network fallback.
    """
    if os.name!='posix' or not all(Path(p).is_file() for p in ('/usr/bin/unshare','/usr/bin/bwrap','/usr/bin/python3','/usr/bin/git')):
        return {'state':'unavailable','reason':'Linux隔離環境または必要な実行ファイルがありません','steps':[],'checks':[]}
    start=perf_counter()
    command=['/usr/bin/unshare','-Urn','/usr/bin/bwrap',
             '--unshare-user','--unshare-pid','--unshare-ipc','--unshare-uts','--unshare-cgroup-try',
             '--share-net','--disable-userns','--cap-drop','ALL','--die-with-parent','--new-session','--clearenv']
    for p in ('/usr/bin','/usr/lib','/usr/lib64','/usr/share'):
        if Path(p).is_dir():
            command+=['--ro-bind',p,p]
    command+=['--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
              '--symlink','usr/lib64','/lib64','--dir','/etc','--proc','/proc','--dev','/dev',
              '--size','67108864','--tmpfs','/tmp','--size','67108864','--tmpfs','/work','--chdir','/work']
    env={'PATH':'/usr/bin:/bin','HOME':'/work','LC_ALL':'C','GIT_CONFIG_NOSYSTEM':'1',
         'GIT_CONFIG_GLOBAL':'/dev/null','GIT_CONFIG_COUNT':'2','GIT_CONFIG_KEY_0':'core.hooksPath',
         'GIT_CONFIG_VALUE_0':'/dev/null','GIT_CONFIG_KEY_1':'init.defaultBranch','GIT_CONFIG_VALUE_1':'main',
         'GIT_AUTHOR_NAME':'PJT05 demo','GIT_AUTHOR_EMAIL':'demo@example.invalid',
         'GIT_COMMITTER_NAME':'PJT05 demo','GIT_COMMITTER_EMAIL':'demo@example.invalid',
         'GIT_TERMINAL_PROMPT':'0','GIT_ALLOW_PROTOCOL':'file','GIT_EDITOR':'true'}
    for k,v in env.items():
        command+=['--setenv',k,v]
    command+=['/usr/bin/python3','-I','-c',Path(__file__).with_name('execution_worker.py').read_text()]
    payload=json.dumps({'id':cid,'spec':spec,'host_net':os.readlink('/proc/self/ns/net')},ensure_ascii=True)
    p=None
    try:
        p=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                           text=True,encoding='utf-8',env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},start_new_session=True)
        stdout,stderr=p.communicate(payload,timeout=timeout)
        if p.returncode:
            result={'state':'unavailable','reason':'隔離の起動・自己検査またはワーカーが失敗: '+stderr[-1200:],
                    'steps':[],'checks':[]}
        else:
            result=json.loads(stdout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid,signal.SIGKILL)
        p.communicate()
        result={'state':'failed','reason':'実行時間上限を超えました','steps':[],'checks':[]}
    except (OSError,ValueError) as error:
        result={'state':'unavailable','reason':str(error)[:300],'steps':[],'checks':[]}
    return dict(result,seconds=round(perf_counter()-start,3))


def run_approved(cid,spec):
    if spec not in alternatives(cid):
        return {'state':'blocked','reason':'未承認の実行定義','steps':[],'checks':[]}
    return _isolated_run(cid,spec)


def verify(path,mapping,runner=run_approved):
    deck=open_deck(path,mapping)
    rows=[]
    for cid,item in mapping['claims'].items():
        meta=item['pptx'].get('execution')
        choices=alternatives(cid)
        spec=next((s for s in choices if matching({'title':item['slide_title'],'claim':item['claim'],'source_id':item['evidence']['source_id']},item['evidence'],item['verdict']['status'],s)),None)
        row={'claim_id':cid,'slide_number':item['pptx']['slide_number']}
        if not meta:
            rows.append(dict(row,state='not_applicable' if not choices else 'not_requested',
                             reason='登録実行例なし' if not choices else '実行例なし・照合対象外'))
            continue
        row.update(code=meta.get('code'),fixture=meta.get('fixture'),expected=meta.get('expected'),
                   shape_name=meta.get('shape_name'))
        try:
            slide,_=locate(deck,item,cid)
            if not spec or not matching({'title':item['slide_title'],'claim':item['claim'],
                                          'source_id':item['evidence']['source_id']},
                                         item['evidence'],item['verdict']['status'],spec):
                raise ValueError('承認済み主張・出典と一致しません')
            shapes=[s for s in slide.shapes if s.name==meta['shape_name']]
            if len(shapes)!=1 or shapes[0].shape_id!=meta['shape_id'] or not shapes[0].has_text_frame:
                raise ValueError('実行例の要素が見つからない・競合')
            actual=shapes[0].text
            # PPTX text and map are both untrusted. Only exact built-in code is executed.
            if (meta['shape_name']!=f'execution:{cid}' or meta['kind']!=spec['kind']
                    or actual!=spec['code'] or actual!=meta['code']
                    or sha256(actual.encode()).hexdigest()!=meta['text_sha256']
                    or meta['fixture']!=spec['fixture'] or meta['expected']!=spec['expected']):
                raise ValueError('実行例が承認済みコード・対応表と一致しません')
            for role,value in [('fixture',spec['fixture']),('expected','期待する結果：'+spec['expected'])]:
                ref=meta['context'][role]
                matches=[s for s in slide.shapes if s.name==f'execution-{role}:{cid}']
                if (len(matches)!=1 or not matches[0].has_text_frame or matches[0].text!=value
                        or matches[0].shape_id!=ref['shape_id'] or matches[0].name!=ref['shape_name']
                        or sha256(value.encode()).hexdigest()!=ref['text_sha256']):
                    raise ValueError('前提条件・期待結果の表示が承認内容と一致しません')
            row.update(runner(cid,spec))
        except (ValueError,KeyError,TypeError) as error:
            row.update(state='blocked',reason=str(error),steps=[],checks=[])
        rows.append(row)
    return {'schema_version':1,'topic':mapping['topic'],'deck_id':mapping['deck_id'],
            'pptx_sha256':sha256(path.read_bytes()).hexdigest(),'mode':'isolated-local-no-api',
            'rows':rows,'counts':{s:sum(r['state']==s for r in rows) for s in
                                  ('passed','failed','blocked','unavailable','not_requested','not_applicable')}}


def cli(argv):
    parser=ArgumentParser(description='PPTXの承認済み実行例を隔離環境で検証')
    parser.add_argument('--pptx',required=True,type=Path)
    parser.add_argument('--claim-map',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args(argv)
    try:
        if args.output.exists() or args.output.resolve().is_relative_to(ROOT):
            raise ValueError('リポジトリ外の存在しない出力ディレクトリを指定してください')
        mapping=read_json(args.claim_map)
        report=verify(args.pptx,mapping)
        args.output.mkdir(parents=True)
        write_json(args.output/'execution-report.json',report)
        write_review(args.output/'review.html',mapping['title'],mapping,report)
    except (ValueError,KeyError,TypeError,OSError) as error:
        parser.exit(1,f'検証できませんでした。{error}\n')
    print(report['counts'])
    return 2 if report['counts']['passed']==0 or any(report['counts'][s] for s in ('failed','blocked','unavailable')) else 0
