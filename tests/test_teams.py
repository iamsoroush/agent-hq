from tempfile import TemporaryDirectory
from pathlib import Path
import json,time,unittest,uuid
from unittest.mock import patch
from host import SessionProcess
from observe import Discovery
from state import Board, Store

class TeamDetection(unittest.TestCase):
    def test_lead_recovery(self):
        with TemporaryDirectory() as name:
            home=Path(name)
            project=home/'project';project.mkdir()
            profile=home/'profile'
            sessions=profile/'sessions';sessions.mkdir(parents=True)
            config=profile/'teams'/'session-abc'/'config.json';config.parent.mkdir(parents=True)
            sid=str(uuid.uuid4())
            proc=home/'53';proc.mkdir()
            (proc/'stat').write_text(('x '*21)+'1902')
            data=dict(sessionId=sid,procStart='1902',cwd=str(project),name='search-lead',nameSource='user')
            (sessions/'53.json').write_text(json.dumps(data))
            team=dict(name='session-abc',leadSessionId='obsolete',leadProcess=dict(pid=53,procStart='1902'),members=[dict(name='team-lead')])
            config.write_text(json.dumps(team))
            with patch('observe.CLAUDE',[profile]),patch('observe.CDX',home/'codex'),patch('observe.processes',return_value=[SessionProcess('53','claude',str(project),start_ticks='1902')]):
                view=Discovery(project)
                lead=view.discover()[sid]
                self.assertFalse(lead.get('lead'))
                self.assertIsNone(lead.get('team'))
                self.assertEqual(lead['session_name'],'search-lead')
                team['members'].append(dict(name='search-review',cwd=str(project),agentType='reviewer',isActive=False))
                config.write_text(json.dumps(team))
                found=view.discover()
                self.assertEqual(len(found),2)
                self.assertTrue(all(a['team']==sid for a in found.values()))
                team['members'].pop()
                config.write_text(json.dumps(team))
                after=view.discover()
                self.assertEqual(list(after),[sid])
                self.assertFalse(after[sid].get('lead'))
                self.assertIsNone(after[sid].get('team'))
                self.assertNotIn('team_ref',after[sid])
                team['members'].append(dict(name='second',cwd=str(project),isActive=True))
                config.write_text(json.dumps(team))
                again=view.discover()
                self.assertTrue(again[sid]['lead'])
                self.assertEqual(again[sid+'@second']['team'],sid)
                team['members'].pop()
                config.unlink()
                self.assertIsNone(view.discover()[sid].get('team'))
                data.update(name='unrelated',nameSource='auto')
                (sessions/'53.json').write_text(json.dumps(data))
                config.write_text(json.dumps(team))
                self.assertIsNone(view.discover()[sid].get('team'))
            self.assertFalse(list(project.iterdir()))

    def test_startup_batch(self):
        db=Store(':memory:')
        now=time.time()
        a=Board(db,'a',describe=True);b=Board(db,'b',describe=True)
        used=set()
        for board,label in ((a,'integrator'),(b,'unknown-33')):
            board.boot=now
            board.update({label:dict(label=label,provider='Claude Code',cwd='/test')},now=now,reserved=used)
        with patch('state.time.time',return_value=now+3):
            self.assertFalse(a.due() or b.due())
        with patch('state.time.time',return_value=now+7):
            self.assertEqual(len(a.due()|b.due()),2)
        db.c.close()
if __name__=='__main__':unittest.main()
