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

    def test_worker_supervision_is_distinct_from_peer_leadership(self):
        self.board.describe=True
        self.one.update(lead=False,team=None,label='parent')
        self.two.update(parent='lead',team=None)
        self.board.update(self.found)
        parent=next(j['row'] for j in self.board.jobs.values() if not j['row']['subagent'])
        self.assertEqual((parent['directWorkers'],parent['otherTeamMembers']),(1,0))
        self.assertFalse(parent['teamLead'] or parent['teammate'])
        self.assertNotIn('role',parent)
        self.one.update(lead=True,team='lead')
        self.two.update(parent=None,team='lead')
        self.board.update(self.found)
        parent=next(j['row'] for j in self.board.jobs.values() if j['row']['teamLead'])
        self.assertEqual((parent['directWorkers'],parent['otherTeamMembers']),(0,1))
        self.assertFalse(parent['teammate'])

    def test_lead_requires_evidence_and_monitor_chooses_replacement(self):
        self.one.update(team=None,lead=False)
        self.two.update(team=None,parent='lead')
        self.board.describe=True
        self.board.update(self.found)
        ticket=next(k for k,v in self.board.jobs.items() if not v['row']['subagent'])
        def assess(role,**kw):
            self.board.apply({ticket:dict(self.board.jobs[ticket])},dict(results=[
                dict(id=ticket,role=role,description='Coordinates workers.',**kw)]))
            self.board.update(self.found)
            return self.board.agents[0]['role']
        self.assertEqual(assess('team-lead'),'Pending')
        self.assertIn('correction',self.board.jobs[ticket]['row'])
        self.assertEqual(assess('team-lead',leadAppointment='Invented Team Lead'),'Pending')
        self.assertEqual(assess('coordinator'),'Coordinator')
        self.assertNotIn(ticket,self.board.jobs)

    def test_leader_remains_assigned_after_the_last_peer_leaves(self):
        self.board.describe=True
        self.board.update(self.found)
        ticket=next(k for k,v in self.board.jobs.items() if v['row']['teamLead'])
        self.board.apply({ticket:dict(self.board.jobs[ticket])},dict(results=[
            dict(id=ticket,role='team-lead',description='Directs the search team.')]))
        self.one.update(team=None,lead=False)
        self.board.update({'lead':self.one})
        lead=self.board.agents[0]
        self.assertFalse(lead['lead'])
        self.assertIsNone(lead['team'])
        self.assertEqual(lead['role'],'Team Lead')

    def test_explicit_lead_mandate(self):
        self.one.update(team=None,lead=False,session_name='Search Lead')
        self.two.update(team=None,parent='lead')
        self.board.describe=True
        self.board.update(self.found)
        ticket=next(k for k,v in self.board.jobs.items() if v['row']['session']=='Search Lead')
        self.board.apply({ticket:dict(self.board.jobs[ticket])},dict(results=[
            dict(id=ticket,role='team-lead',leadAppointment='Search Lead',description='Leads the search team.')]))
        self.board.update(self.found)
        self.assertEqual('Team Lead',self.board.agents[0]['role'])

if __name__=='__main__':unittest.main()
