import json,time,unittest,uuid
import test_observe
from state import Board
from observe import Transcript,activity

class Evidence(unittest.TestCase):
    setUp=test_observe.Reader.setUp
    tearDown=test_observe.Reader.tearDown
    def test_no_local_roles(self):
        r=self.reader
        r.skills['Running tests']=99
        r.skills['Edit']=17
        r.inspect_prompt({},'First fix those bugs and then verify them by running all tests.',1)
        for n in range(8):
            r.inspect_prompt({},'Please continue taking care of the outstanding work and testing '+str(n),2)
        r.note(3,'I ran the test suite again. All tests passed.')
        self.board.describe=True
        self.board.update(self.found)
        self.assertTrue(all(a['role']=='Pending' for a in self.board.agents))
        lead=next(j for j in self.board.jobs.values() if j['row']['teamLead'])
        self.assertIn('fix those bugs',lead['row']['assignment'])
        self.assertNotIn('role',lead['row'])
        self.assertNotEqual(activity('Bash',{'command':'rg test README.md'}),'Running tests')
        self.assertEqual(activity('Bash',{'command':'cd app && python3 -m pytest -q'}),'Running tests')

    def test_explicit_profile_is_evidence_only(self):
        self.one.update(role='reviewer')
        self.board.describe=True
        self.board.update(self.found)
        job=next((i,j) for i,j in self.board.jobs.items() if j['row']['profile']=='reviewer')
        self.assertEqual('Pending',self.board.agents[0]['role'])
        self.board.apply(dict(self.board.jobs),dict(results=[dict(id=job[0],role='engineer',description='Builds a new editor.')]))
        self.board.update(self.found)
        self.assertEqual(self.board.agents[0]['role'],'Engineer')
        self.assertTrue(self.board.agents[0]['lead'])

    def test_receipt_from_log_prefix(self):
        tag='session-abcd'
        marker='Deliver the new state catalog for the latest screens.'
        wrapped='<teammate-message teammate_id="team-lead">'+marker+'</teammate-message>'
        first=dict(type='user',teamName=tag,agentName='tester',uuid='s',timestamp='2026-12-11T14:21:00Z',message={'content':wrapped})
        self.f.write_text(json.dumps(first)+'\n'+json.dumps({'type':'ignored','unused':'x'*(9*1024*1024)})+'\n')
        self.reader.update()
        self.one.pop('reader')
        self.one.update(team_ref=tag)
        self.two.update(reader=self.reader,team_ref=tag)
        self.board.update(self.found)
        self.assertEqual(len(self.board.links),1)
        self.assertEqual(len(self.board.events),1)
        msg=self.board.events[0]
        self.assertEqual(msg['sender'],self.board.agents[0]['id'])
        self.assertEqual(msg['text'],marker)
        self.assertTrue(msg['receipt'])
        self.board.update(self.found)
        self.assertEqual(len(self.board.events),1)
    def test_no_evidence_no_links(self):
        self.one['team_ref']='real'
        self.two.update(reader=self.reader,team_ref='real')
        self.reader.inspect_prompt({'teamName':'other','agentName':'tester'},'<teammate-message teammate_id="team-lead">No.</teammate-message>',1)
        self.reader.inspect_prompt({'teamName':'real','agentName':'tester'},'<teammate-message teammate_id="team-lead">{"type":"idle_notification"}</teammate-message>',1)
        self.board.update(self.found)
        self.assertFalse(self.board.links)
    def test_session_identity(self):
        self.assertTrue(self.board)
        sid=str(uuid.uuid4())
        child_id=sid+'/agent-worker'
        other=str(uuid.uuid4())
        self.two.update(team=None,parent=sid)
        self.one.update(team=None,lead=False)
        self.board.update({sid:self.one,child_id:self.two,other:dict(provider='Codex',label='code',cwd='/tmp')})
        byid={a['sessionId']:a for a in self.board.agents}
        self.assertEqual(byid['']['ownerSessionId'],sid)
        self.assertEqual(byid[other]['sessionId'],other)
        self.assertNotEqual(byid[sid]['id'],sid)
if __name__=='__main__':unittest.main()
