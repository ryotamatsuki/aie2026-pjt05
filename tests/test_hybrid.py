import unittest
from unittest.mock import Mock
from pjt05 import hybrid as h, grounded as g, core
from evaluation.hybrid_run import CheckpointGemini, dataset, blind_audit
from pathlib import Path
import tempfile

S,R,U=core.STATUSES
def fixture(claim='対象Aは記録を保存し、対象Bは削除する。'):
    c={'id':'x','source_id':'x','claim':claim,'slide':1}
    rec={'sources':{'x':{'notes':['対象Aは記録を保存する。','対象Bは記録を削除する。'],'url':'https://example.invalid','locator':'section'}}}
    return c,rec,g.prepare(c,rec)
def atom(part,relation,ids,kind='none',counter=''):
    return dict(part=part,relation=relation,passage_ids=ids,type=kind,counterfact=counter,reason='test')
class HybridTests(unittest.TestCase):
    def test_checkpoint_splits_unavailable_batch(self):
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory)
            client = Mock(model='model-a')
            client.ask.side_effect = [
                ValueError('Gemini APIがHTTP 503を返しました'),
                {'verdicts': [{'id': 'a'}]},
                {'verdicts': [{'id': 'b'}]},
            ]
            schema = core.response_rows('verdicts', {'id': {'type': 'string'}}, 2)
            smaller = core.response_rows('verdicts', {'id': {'type': 'string'}}, 1)
            checkpoint = CheckpointGemini(client, location)
            expected = {'verdicts': [{'id': 'a'}, {'id': 'b'}]}
            self.assertEqual(checkpoint.ask('audit', ['a', 'b'], schema=schema), expected)
            self.assertEqual(checkpoint.splits, 1)
            self.assertEqual(client.ask.call_args_list[1].kwargs['schema'], smaller)
            self.assertEqual(client.ask.call_args_list[2].kwargs['schema'], smaller)
            self.assertEqual(checkpoint.ask('audit', ['a', 'b'], schema=schema), expected)
            self.assertEqual(client.ask.call_count, 3)

    def test_checkpoint_reuses_only_successful_identical_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            location = Path(directory)
            interrupted = Mock(model='model-a')
            interrupted.ask.side_effect = [{'verdicts': []}, ValueError('HTTP 503')]
            first = CheckpointGemini(interrupted, location)
            first.ask('audit', ['first'])
            with self.assertRaises(ValueError):
                first.ask('audit', ['second'])

            resumed = Mock(model='model-a')
            resumed.ask.return_value = {'verdicts': ['new answer']}
            second = CheckpointGemini(resumed, location)
            self.assertEqual(second.ask('audit', ['first']), {'verdicts': []})
            self.assertEqual(second.ask('audit', ['second']), {'verdicts': ['new answer']})
            self.assertEqual(second.reused, 1)
            resumed.ask.assert_called_once_with('audit', ['second'], schema=None)

            changed_model = Mock(model='model-b')
            changed_model.ask.return_value = {'verdicts': []}
            CheckpointGemini(changed_model, location).ask('audit', ['first'])
            changed_model.ask.assert_called_once()

    def test_full_coverage_and_agreement(self):
        c,rec,row=fixture()
        atoms=[atom('対象Aは記録を保存し、','supported',['n1']),atom('対象Bは削除する。','supported',['n2'])]
        r=h.combine(row,{'status':S},{'atoms':atoms})
        self.assertEqual(r['status'],S);self.assertEqual(len(r['grounded']['passages']),2)
        h.validate_saved(c,rec,r)
        self.assertEqual(h.combine(row,{'status':U},{'atoms':atoms})['status'],U)
        self.assertEqual(h.combine(row,{'status':S},{'atoms':atoms[:1]})['status'],U)
    def test_missing_not_refutation(self):
        _,_,row=fixture()
        atoms=[atom(row['claim'],'missing',['n1'])]
        self.assertEqual(h.combine(row,{'status':R},{'atoms':atoms})['status'],U)
        forged=atom(row['claim'],'contradicted',['n1'],'exclusive_value','not in note')
        self.assertEqual(h.combine(row,{'status':R},{'atoms':[forged]})['status'],U)
    def test_explicit_opposition(self):
        _,_,row=fixture('対象Aは記録を削除する。')
        a=atom(row['claim'],'contradicted',['n1'],'incompatible_condition','記録を保存する')
        self.assertEqual(h.combine(row,{'status':R},{'atoms':[a]})['status'],R)
        self.assertEqual(h.combine(row,{'status':S},{'atoms':[a]})['status'],U)
    def test_invalid_ids_gap_and_punctuation(self):
        c,rec,row=fixture('git status --shortを使う。')
        for a in [atom(row['claim'],'supported',['n99']),atom('git status','supported',['n1']),atom('shortを使う。','supported',['n1'])]:
            self.assertEqual(h.combine(row,{'status':S},{'atoms':[a]})['status'],U)
    def test_guard_and_tamper(self):
        c,rec,row=fixture()
        a=atom(row['claim'],'supported',['n1','n2'])
        r=h.combine(row,{'status':S},{'atoms':[a]})
        r['hybrid']['atoms'][0]['relation']='missing'
        with self.assertRaises(ValueError):h.validate_saved(c,rec,r)
        c,rec,row=fixture('状態を表示する。')
        rec['sources']['x']['notes']=['状態を表示しない。']
        row=g.prepare(c,rec)
        self.assertEqual(h.combine(row,{'status':R},None)['status'],R)
    def test_blind_payload(self):
        rows=dataset()
        self.assertEqual(len(rows),174)
        self.assertEqual(sum('gold' in m for m,*_ in rows),120)
        m=Mock()
        def response(prompt,payload,**kw):
            for p in payload:
                self.assertEqual(set(p),{'id','claim','passages'})
                self.assertTrue(p['id'].startswith('a'))
            return {'verdicts':[dict(id=p['id'],status=U,reason='mock',passage_ids=[]) for p in payload]}
        m.ask.side_effect=response
        r=blind_audit(rows,m);self.assertEqual(len(r),174)
        self.assertTrue(all(x['status']==U for x in r))
    def test_replay_full_population(self):
        from evaluation.hybrid_run import write_hybrid_records
        rows=dataset();cards=[];combined={'sources':{}}
        for _,_,c,r in rows:
            combined['sources'][c['id']]=r['sources'][c['source_id']]
            cards.append(dict(c,source_id=c['id']))
        prior=core.check_cards(cards,combined)
        model=Mock()
        def response(prompt,payload,**kw):
            self.assertNotIn('prior',payload[0])
            return {'analyses':[dict(id=p['id'],atoms=[atom(p['claim'],'missing',[])]) for p in payload]}
        model.ask.side_effect=response
        pred=h.run(cards,combined,model,prior=prior)
        self.assertEqual(len(pred),174)
        with tempfile.TemporaryDirectory() as d:
            write_hybrid_records(Path(d),rows,pred,'mock-only')
            for t in core.TOPICS:
                r=core.read_json(Path(d)/f'{t}-hybrid-record.json')
                self.assertEqual(len(core.draft_from_record(r)[1]),27)
