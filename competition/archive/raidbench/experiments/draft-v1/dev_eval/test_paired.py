"""Local regression tests; no model calls, downloads or held-out layouts."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from paired_drafts import run, obj_hash

BUNDLE=Path(os.environ.get('RAIDBENCH_DEV_BUNDLE', Path(__file__).with_name('bundle')))
BOARDS=json.loads((BUNDLE/'dev.json').read_text()) if (BUNDLE/'dev.json').is_file() else []
SCOUTS={b['public_prompt_sha256']:b['map_seed'] for b in BOARDS}
ANSWER=dict(army={'dragon':1},cc_spells={},cc_troops={},heroes={},siege=None,spells={},squads={})
LEGAL=json.dumps(ANSWER)
LOOK='{"type":"inspect","group":"troops","id":"super_witch"}'
# Simplify index lookup even when canonical corrections have appended a new turn.
def kind(chat):
    return SCOUTS[obj_hash(chat[:2])]-900000

def answers(arm,seed,chats):
    assert arm in ('base','tuned') and seed in (17,29,53)
    out=[]
    for c in chats:
        i=kind(c); n=(len(c)-2)//2
        if i==0: text=LOOK if n==0 else LEGAL
        elif i==1: text='{}'
        elif i==2: text=LEGAL if n>0 else '{"army":{},"army":{}}'
        elif i==3: text=LOOK # 6 inspections followed by 3 rejected visits
        elif i==4: text=LOOK if n in (1,2) else ('wat' if n==0 else LEGAL)
        elif i==5: text='{"type":"inspect","group":"bad","id":"bad"}' if n==0 else LEGAL
        else: text=LEGAL
        out.append(text)
    return out

@unittest.skipUnless(BOARDS, "Set RAIDBENCH_DEV_BUNDLE to run the generated-data integration tests")
class TestRun(unittest.TestCase):
    def test_resume_contract_validation_and_parity(self):
        import sys
        sys.path.insert(0,str(BUNDLE)); from competition.raidbench.draft_contract import run_draft,InvalidReply
        cache={}
        with tempfile.TemporaryDirectory() as tmp,contextlib.redirect_stdout(io.StringIO()):
            tmp=Path(tmp); calls=[]
            class ServiceError(Exception): pass
            def interrupt(arm,seed,chats):
                ids=[obj_hash(c) for c in chats]
                calls.append(ids)
                if len(calls)==2: raise ServiceError()
                return answers(arm,seed,chats)
            commits=[]
            with self.assertRaises(ServiceError): run(BUNDLE,tmp,interrupt,after_save=lambda:commits.append(True))
            self.assertEqual(len(commits),1)
            self.assertFalse((tmp/'drafts.json').exists())
            def restored(arm,seed,chats):
                if not cache: self.assertEqual([obj_hash(c) for c in chats],calls[1])
                cache['called']=True
                return answers(arm,seed,chats)
            result=run(BUNDLE,tmp,restored)
            rows=result['rows']
            self.assertEqual(len(rows),72); self.assertEqual(sum(r['valid'] for r in rows),60)
            self.assertEqual(len(set((r['arm'],r['decoding_seed'],r['map_seed']) for r in rows)),72)
            for row in rows:
                b=BOARDS[row['map_seed']-900000]; tr=[]
                try:
                    draft=run_draft(b['observation'],lambda c: answers(row['arm'],row['decoding_seed'],[c])[0],trace=tr)
                except InvalidReply as e:
                    self.assertFalse(row['valid']); self.assertEqual(str(e),row['error'])
                else: self.assertEqual(draft,row['draft']); self.assertTrue(row['valid'])
                self.assertEqual(tr,row['trace'])
            self.assertEqual(result,run(BUNDLE,tmp,lambda *a:self.fail('completed resume called inference')))
            self.assertEqual(result,json.loads((tmp/'drafts.json').read_text()))
            self.assertEqual(len(rows[3]['trace']),9)
            saved=json.loads((tmp/'turns.json').read_text())
            saved['turns']['base/17/900000'][0]['request_sha256']='invalid'
            (tmp/'turns.json').write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError,'saved request'): run(BUNDLE,tmp,answers)
    def test_wrong_output_count_is_transport_error(self):
        with tempfile.TemporaryDirectory() as tmp,contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(TypeError): run(BUNDLE,tmp,lambda *a:['missing entries'])
            self.assertFalse((Path(tmp)/'turns.json').exists())

if __name__=='__main__': unittest.main()
