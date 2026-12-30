"""Offline replay. Use only course-authorized files. No network or keys."""
import sys,subprocess,argparse,hashlib
from pathlib import Path
from pjt05 import core,compare
from evaluation.rc6_followup.browser import generate
ROOT=Path(__file__).resolve().parents[2]
def validate(paths,manifest):
    if set(paths)!=set(manifest): raise ValueError('入力一覧不一致')
    for k,v in paths.items():
        if compare.digest(v)!=manifest[k]: raise ValueError('入力ハッシュ不一致: '+k)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('bundle','out','template','git-original','agents-original'):
        p.add_argument('--'+name,required=True,type=Path)
    a=p.parse_args();d=a.bundle.resolve();o=compare.safe_out(a.out)
    files={n:d/n for n in ('agents.json','git.json','visuals.json','git-mapping.json','agents-mapping.json','live.json')}
    files.update(template=a.template.resolve(),git_original=a.git_original.resolve(),agents_original=a.agents_original.resolve())
    validate(files,core.read_json(ROOT/'evidence/rc7/inputs.json'))
    o.mkdir(parents=True)
    g,gm=generate(core.read_json(files['git.json']),o/'git',files['template'],files['visuals.json'])
    b,bm=generate(core.read_json(files['agents.json']),o/'before',files['template'],files['visuals.json'])
    opts=dict(base=b,base_map=bm,record=files['agents.json'],git=g,git_map=gm,template=files['template'],visuals=files['visuals.json'],live=files['live.json'],out=o/'change',git_original=files['git_original'],agents_original=files['agents_original'],git_correspondence=files['git-mapping.json'],agents_correspondence=files['agents-mapping.json'])
    subprocess.run([sys.executable,'-m','evaluation.rc6_final.verify',*[s for k,v in opts.items() for s in ('--'+k.replace('_','-'),str(v))]],cwd=ROOT,check=True)
    r=core.read_json(o/'change/verification.json')
    if r['state']!='verified' or not r['stale_rejected'] or r['rendered_candidate_matches_package_except'] not in ([],['docProps/core.xml']):raise ValueError('差分不一致')
    print(r['state'],r['same_input_review'])
if __name__=='__main__':main()
