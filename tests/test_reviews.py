"""Lifecycle and race checks. No installed logins or model calls are used."""
import unittest
from pathlib import Path
from unittest.mock import patch
from observe import Transcript,key
from state import Board,Store


class RoleRefresh(unittest.TestCase):
    def setUp(self):
        self.t=1000
        self.db=Store(':memory:')
        self.board=Board(self.db,'project',describe=True)
        self.r=Transcript(Path('example.jsonl'),'Codex')
        self.v=dict(provider='Codex',label='example',role='tester',cwd='/demo',reader=self.r)
        self.found={'example':self.v}
    def tearDown(self):
        self.db.c.close()
    def update(self):
        self.board.update(self.found,now=self.t)
        return self.board.agents[0]
    def batch(self):
        self.t+=6
        with patch('time.time',return_value=self.t):return self.board.due()
    def result(self,batch,role='designer',decision='idle'):
        rows=[dict(id=k,role=role,description='Prepares interactive designs.',evidence='Owner assignment.',state=decision,stateReason='A new decision is needed.') for k in batch]
        self.board.apply(batch,dict(results=rows))
        return self.update()

    def test_compaction_always_reaches_model(self):
        self.r.boundary('historical','compacted',100)
        self.update()
        startup=self.batch()
        self.assertEqual(['start'],[v['kind'] for v in startup.values()])
        a=self.result(startup)
        self.assertEqual(a['role'],'Designer')
        for index in range(2):
            self.r.boundary('new-'+str(index),'compacted',self.t)
            self.update()
        jobs=self.batch()
        self.assertEqual(['compaction','compaction'],[j['kind'] for j in jobs.values()])
        a=self.result(jobs,'reviewer')
        self.assertEqual((a['role'],a['roleTrigger']),('Reviewer','compaction'))
        self.assertFalse(self.board.jobs)
        self.r.boundary('new-1','compacted',self.t)
        self.update()
        self.assertFalse(self.board.jobs)
        self.board=Board(self.db,'project',describe=True)
        a=self.update()
        self.assertEqual('Reviewer',a['role'])
        self.assertTrue(a['rolePending'])
        self.assertEqual(self.result(self.batch(),'engineer')['role'],'Engineer')
    def test_idle_review_cannot_assign_a_role(self):
        self.update();self.result(self.batch())
        self.r.note(1020,'Did you know that all the checks passed?')
        self.r.finish(1020)
        self.update()
        self.t=1056
        jobs=self.batch()
        self.assertEqual(['pause'],[j['kind'] for j in jobs.values()])
        a=self.result(jobs,'tester','idle')
        self.assertEqual('Designer',a['role'])
        self.assertFalse(a['statePending'])
        self.assertEqual(a['stateSource'],'Simorgh')
    def test_stale_pause_cannot_override_active_work(self):
        self.r.note(1001,'Ready to proceed?')
        self.r.finish(1001)
        self.update()
        snapshot=self.batch()
        self.r.begin(1008)
        self.update()
        a=self.result(snapshot,'engineer','waiting')
        self.assertEqual('working',a['state'])
        self.assertEqual('Engineer',a['role'])
    def test_invalid_result_retry(self):
        self.update()
        batch=self.batch()
        with patch('time.time',return_value=self.t):
            a=self.result(batch,'invented')
            self.assertEqual(a['role'],'Pending')
            self.assertFalse(self.board.due())
        self.t+=35
        self.assertEqual(self.result(self.batch())['role'],'Designer')
    def test_ordinary_activity_does_not_assign(self):
        self.update();self.result(self.batch())
        for i in range(50):
            self.r.use(self.t,str(i),'Bash',dict(command='pytest -q'))
            self.r.note(self.t,'Progress '+str(i))
            self.v['label']='tester'
            self.assertEqual('Designer',self.update()['role'])
        self.assertFalse(self.batch())
    def test_codex_prompt_and_duplicate_signals(self):
        self.r.codex({'payload':dict(type='message',role='user',content=[
            dict(type='input_text',text='# AGENTS.md instructions for /test'),
            dict(type='input_text',text='Please implement the new editor and fix the paste issue.')
        ])},'response_item',800)
        self.update();first=self.batch()
        self.assertIn('implement the new editor',next(iter(first.values()))['row']['assignment'])
        self.result(first)
        self.r.boundary('event','event_msg',1020,'turn-3')
        self.r.boundary('record','compacted',1020.01,'turn-3')
        self.update()
        self.assertEqual(1,len(self.batch()))
    def test_no_more_heuristics_when_offline(self):
        self.board.describe=False
        self.r.note(990,'All tests passed. Should we proceed?')
        self.r.finish(990)
        a=self.update()
        self.assertEqual((a['role'],a['state']),('Unassigned','idle'))
        self.assertFalse(self.batch())
    def test_exit_rejoin(self):
        self.update()
        old=self.batch()
        self.board.update({})
        self.update()
        self.assertEqual('Pending',self.result(old)['role'])
        self.assertTrue(self.batch())
