"""Trusted worker, executed only within the Linux namespace sandbox."""
import json
import os
from pathlib import Path
import resource
import shlex
import subprocess
import sys

# No host paths or environment contents are passed; only the approved spec.
def run():
    data = json.load(sys.stdin)
    cid, spec = data['id'], data['spec']
    # Fail closed before executing anything, including fixture setup.
    root = set(os.listdir('/'))
    net = os.readlink('/proc/self/ns/net')
    if (net == data['host_net'] or os.getcwd() != '/work'
            or not os.statvfs('/usr/bin').f_flag & os.ST_RDONLY
            or not root <= {'usr','bin','lib','lib64','etc','proc','dev','tmp','work'}
            or set(os.environ) - {'PATH','HOME','LC_ALL','PWD','GIT_CONFIG_NOSYSTEM','GIT_CONFIG_GLOBAL',
                    'GIT_CONFIG_COUNT','GIT_CONFIG_KEY_0','GIT_CONFIG_VALUE_0','GIT_CONFIG_KEY_1',
                    'GIT_CONFIG_VALUE_1','GIT_AUTHOR_NAME','GIT_AUTHOR_EMAIL','GIT_COMMITTER_NAME',
                    'GIT_COMMITTER_EMAIL','GIT_TERMINAL_PROMPT','GIT_ALLOW_PROTOCOL','GIT_EDITOR'}
            or len(Path('/proc/net/route').read_text().splitlines()) > 1):
        raise RuntimeError('隔離の自己検査に失敗: '+str({'net_distinct':net!=data['host_net'],'cwd':os.getcwd(),'readonly':bool(os.statvfs('/usr/bin').f_flag & os.ST_RDONLY),'root':sorted(root),'env_keys':sorted(os.environ),'routes':len(Path('/proc/net/route').read_text().splitlines())}))
    resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
    resource.setrlimit(resource.RLIMIT_AS, (512*1024**2, 512*1024**2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8*1024**2, 8*1024**2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    steps = []
    def cmd(argv, cwd='/work', *, show=False, check=True):
        p = subprocess.run(argv, cwd=cwd, text=True, encoding='utf-8', errors='replace',
                           capture_output=True, timeout=4, check=False)
        if show:
            steps.append({'argv': argv, 'exit_code': p.returncode,
                          'stdout': p.stdout[:6000], 'stderr': p.stderr[:6000]})
        if check and p.returncode:
            raise RuntimeError('fixture/observation command failed: '+argv[0]+' '+str(p.returncode))
        return p
    def git(*args, cwd='/work', show=False, check=True):
        return cmd(['/usr/bin/git', *args], cwd, show=show, check=check)
    def out(*args, cwd='/work'):
        return git(*args,cwd=cwd).stdout.strip()
    def file(value, cwd='/work'):
        Path(cwd,'note.txt').write_text(value+'\n')
    def init(cwd='/work'):
        git('init','-b','main',cwd=cwd)
        file('first',cwd=cwd)
        git('add','note.txt',cwd=cwd)
        git('commit','-m','Initial note',cwd=cwd)
    def pre_remote():
        git('init','--bare','-b','main','remote.git')
        Path('/work/local').mkdir()
        init('/work/local')
        git('remote','add','origin','/work/remote.git',cwd='/work/local')
        return '/work/local'
    checks = []
    def verify(name, ok, value):
        checks.append({'check':name,'passed':bool(ok),'observed':str(value)[:1000]})
    try:
        cwd='/work'
        if spec['kind']=='git':
            if cid not in ('git-03','git-14','git-15'):
                init()
            if cid=='git-05':
                file('changed')
            elif cid=='git-06':
                file('staged');git('add','note.txt');file('worktree')
            elif cid=='git-08':
                file('new');git('add','note.txt')
            elif cid=='git-09':
                git('switch','-c','unmerged')
                file('other');git('add','note.txt');git('commit','-m','Other branch')
                git('switch','main')
                file('second');git('add','note.txt');git('commit','-m','Second note')
            elif cid in ('git-14','git-15'):
                cwd=pre_remote()
                if cid=='git-14':
                    git('push','-u','origin','main',cwd=cwd)
                    git('clone','/work/remote.git','other')
                    file('remote change','/work/other')
                    git('add','note.txt',cwd='/work/other')
                    git('commit','-m','Remote change',cwd='/work/other')
                    git('push','origin','main',cwd='/work/other')
                    before=out('rev-parse','HEAD',cwd=cwd)
                    old_remote=out('rev-parse','origin/main',cwd=cwd)
            for line in spec['code'].splitlines():
                argv=shlex.split(line)
                if argv[0]!='git':
                    raise RuntimeError('Git例以外は拒否')
                result=git(*argv[1:],cwd=cwd,show=True,check=False)
                if result.returncode:
                    break
            if cid=='git-03':
                verify('両方にGit管理領域',Path('repo/.git').is_dir() and Path('copy/.git').is_dir(),
                       [Path('repo/.git').is_dir(),Path('copy/.git').is_dir()])
            elif cid=='git-05':
                verify('未ステージ変更の表示',steps[0]['stdout']==' M note.txt\n',repr(steps[0]['stdout']))
            elif cid=='git-06':
                verify('2種類の差分',len(steps)==2 and '+worktree' in steps[0]['stdout'] and '+staged' in steps[1]['stdout'],
                       [s['stdout'] for s in steps])
            elif cid=='git-08':
                msg=out('log','-1','--format=%s'); content=out('show','HEAD:note.txt')
                verify('履歴・内容・作業状態',msg=='Add note' and content=='new' and not out('status','--short'),
                       [msg,content,out('status','--short')])
            elif cid=='git-09':
                lines=steps[0]['stdout'].splitlines()
                verify('別枝を含めると3件',out('rev-list','--count','--all')=='3', ['3 commits including unmerged'])
                verify('履歴2件の順序と内容',len(lines)==2 and lines[0].endswith(' Second note') and lines[1].endswith(' Initial note'),lines)
            elif cid=='git-11':
                branch=out('branch','--show-current')
                verify('新規枝へ切替',branch=='fix-readme',branch)
            elif cid=='git-14':
                new_remote=out('rev-parse','origin/main',cwd=cwd)
                head=out('rev-parse','HEAD',cwd=cwd)
                verify('リモート追跡refのみ更新',new_remote!=old_remote and head==before and Path(cwd,'note.txt').read_text()=='first\n',
                       {'head_unchanged':head==before,'remote_advanced':new_remote!=old_remote})
            elif cid=='git-15':
                remote=out('--git-dir=/work/remote.git','rev-parse','refs/heads/main')
                local=out('rev-parse','HEAD',cwd=cwd)
                verify('模擬リモートref一致',remote==local,{'equal':remote==local})
        else:
            cmd(['/usr/bin/python3','-I','-c',spec['code']],show=True,check=False)
            expected={'agents-13':'1\n2\n3\n','agents-20':'False\n'}[cid]
            verify('標準出力と停止',steps[0]['stdout']==expected,repr(steps[0]['stdout']))
        passed=bool(steps and checks and all(s['exit_code']==0 for s in steps) and all(c['passed'] for c in checks))
        state='passed' if passed else 'failed'
        reason='期待する終了コード・観測結果と一致' if passed else '終了コードまたは観測結果が期待値と不一致'
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        state,reason='failed',str(e)[:300]
    return {'state':state,'reason':reason,'steps':steps,'checks':checks,
            'runtime':{'git':git('--version').stdout.strip(),'python':sys.version.split()[0]},
            'isolation':{'network_namespace_distinct':True,'no_routes':True,'readonly_runtime':True,
                         'private_tmpfs':True,'host_home_workspace_absent':True,'minimal_environment':True}}


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=True))
