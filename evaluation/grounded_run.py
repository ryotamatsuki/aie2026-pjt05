"""Compare frozen evaluation cases and real lecture claims with Gemini.

Inference inputs exclude labels and historical verdicts. No external calls
unless 'live' is explicitly requested. All sources are the public repository's
saved summaries, not course distribution materials.
"""
import argparse
import collections
import json
import random
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pjt05 import core, grounded
from pjt05.live import Gemini
from evaluation.run import freeze, metrics


def cases():
    _, test = freeze()
    rows = []
    for r in test:
        source = dict(notes=[r['premise']], url=r['url'], locator=r['section'])
        c = dict(id=r['id'], slide=1, claim=r['claim'], source_id='evidence')
        rows.append((r, c, {'sources': {'evidence': source}}))
    for t in core.TOPICS:
        record = core.read_json(ROOT/'evidence/replay'/f'{t}-research.json')
        core.validate_record(record, t)
        cards, checks = core.draft_from_record(record)
        for c, h in zip(cards, checks, strict=True):
            rows.append((dict(id=c['id'], topic=t, historical=h['status'],
                              split='lecture'), c, record))
    random.Random(20261229).shuffle(rows)
    out = []
    for i, (meta, c, record) in enumerate(rows, 1):
        c = dict(c, id=f'q{i:03}')
        out.append((meta, grounded.prepare(c, record), c, record))
    return out


def summarize(rows, predictions=None, prior=None):
    reports = []
    for i, (meta, r, _, _) in enumerate(rows):
        report = {**meta, 'session_id': r['id'], 'p1': r['base']['status'],
                  'claim': r['claim'], 'matched_note': r['base'].get('matched_note_index')}
        if predictions is not None:
            p = predictions[i]
            report.update(grounded=p['status'], reason=p['reason'], grounding=p['grounded'])
        if prior is not None:
            report['p1_model'] = prior[i]['status']
        reports.append(report)
    eval_rows = [r for r in reports if 'gold' in r]
    lecture = [r for r in reports if r.get('split') == 'lecture']
    def count(items, key):
        return dict(collections.Counter(r[key] for r in items))
    keys = ['p1'] + (['grounded'] if predictions is not None else []) + (['p1_model'] if prior is not None else [])
    groups = {t: {k: metrics([r for r in eval_rows if t == 'all' or r['topic'] == t], k)
                  for k in keys} for t in ('all', *core.TOPICS)}
    for t, g in groups.items():
        q = [r for r in eval_rows if t == 'all' or r['topic'] == t]
        for k in g:
            g[k].pop('total_ms', None)
        if predictions is not None:
            decided = [r for r in q if r['grounded'] != core.STATUSES[2]]
            g['grounded']['anchored_decisions'] = sum(bool(r['grounding']['passages']) for r in decided)
            g['grounded']['decisions'] = len(decided)
            g['grounded']['anchored_decision_rate'] = (g['grounded']['anchored_decisions']/len(decided) if decided else None)
    return {'policy': grounded.POLICY,
            'input_sha256': grounded.digest([grounded.locator_input(r) for _,r,_,_ in rows]),
            'n_evaluation': len(eval_rows), 'n_lecture': len(lecture), 'results': groups,
            'lecture': {t: {k:count([r for r in lecture if r['topic']==t],k)
                            for k in ['historical', *keys]} for t in core.TOPICS},
            'rows': reports}


def write_lecture_records(out, rows, predictions, model):
    for t in core.TOPICS:
        record = core.read_json(ROOT/'evidence/replay'/f'{t}-research.json')
        cards, old = core.draft_from_record(record)
        by_claim = {meta['id']:p for (meta,_,_,_),p in zip(rows,predictions,strict=True)
                    if meta.get('split')=='lecture' and meta['topic']==t}
        checks = []
        for card in cards:
            check = dict(by_claim[card['id']], claim_id=card['id'], source_id=card['source_id'],
                         slide=card['slide'])
            # Remap session IDs to persistent claim IDs. The transcript preserves
            # the original session input; the record hashes the persistent input.
            row = grounded.prepare(card,record)
            g = dict(check['grounded'])
            g['input_sha256'] = grounded.digest(grounded.locator_input(row))
            if g['state'] != 'protected':
                g['verifier_input_sha256'] = grounded.digest(grounded.verifier_input(row,g['selected_ids']))
            check['grounded'] = g
            grounded.validate_saved(card,record,check)
            checks.append(check)
        record['generated_draft'] = {'cards':cards,'checks':checks,'model':model}
        record['semantic_policy'] = core.SEMANTIC_POLICY
        record['grounded_policy'] = grounded.POLICY
        core.seal(record)
        core.write_json(out/f'{t}-grounded-record.json',record)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['baseline','live'])
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--model')
    p.add_argument('--max-calls', type=int, default=100)
    p.add_argument('--compare-model', action='store_true',
                   help='追加で同一Geminiモデルの旧P1方式も実行')
    a = p.parse_args()
    out = a.out
    out.mkdir(parents=True,exist_ok=True)
    rows = cases()
    baseline = summarize(rows)
    baseline['mode'] = 'P1 offline / historical lecture replay'
    core.write_json(out/'baseline.json',baseline)
    if a.stage == 'baseline':
        print(json.dumps({k:v for k,v in baseline.items() if k!='rows'},ensure_ascii=False,indent=2))
        return
    if not a.model or a.max_calls < 1:
        p.error('live requires --model and positive --max-calls')
    llm = Gemini(a.model,a.max_calls)
    trace = []
    combined = {'sources':{}}
    cards = []
    for _,_,c,rec in rows:
        sid = c['id']
        combined['sources'][sid] = rec['sources'][c['source_id']]
        cards.append(dict(c,source_id=sid))
    start = perf_counter()
    try:
        pred = grounded.run(cards,combined,llm,transcript=trace)
        grounded_calls = llm.calls
        grounded_usage = dict(llm.usage)
        prior = core.check_cards(cards,combined,llm) if a.compare_model else None
        if prior is not None:
            core.write_json(out/'p1-model-result.json',{'model':llm.model,
                'rows':[{'id':p['claim_id'],'status':p['status'],'reason':p['reason'],
                         'note_index':p['matched_note_index']} for p in prior]})
        result = summarize(rows,pred,prior)
        result.update(mode='Gemini live', model=llm.model, calls=llm.calls,
                      grounded_calls=grounded_calls, grounded_tokens=grounded_usage,
                      tokens=llm.usage, seconds=round(perf_counter()-start,3),
                      api_cost_usd=None)
        write_lecture_records(out,rows,pred,llm.model)
        core.write_json(out/'live-result.json',result)
        print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False,indent=2))
    finally:
        # Retain partial traces on a failed run without reporting partial accuracy.
        core.write_json(out/'live-transcript.json',{'model':llm.model,'calls':llm.calls,
                        'usage':llm.usage,'batches':trace})

if __name__ == '__main__':
    main()
