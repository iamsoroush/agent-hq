"""Exercise the filesystem lifecycle of a resumed Claude worker."""
import json, os, re, time, unittest, uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from host import SessionProcess
from observe import Discovery, RECENT_RUN_SECONDS
from state import Board, Store


class Subagents(unittest.TestCase):
    def test_quiet_finish_and_resume(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            project=base/'repo'
            project.mkdir()
            profile=base/'profile'
            (profile/'sessions').mkdir(parents=True)
            sid=str(uuid.uuid4())
            now=time.time()
            registry=dict(sessionId=sid,cwd=str(project),startedAt=(now-7200)*1000)
            (profile/'sessions'/'53.json').write_text(json.dumps(registry))
            root=profile/'projects'/re.sub('[^a-zA-Z0-9]','-',str(project))
            workers=root/sid/'subagents'
            workers.mkdir(parents=True)
            (root/(sid+'.jsonl')).touch()

            def worker(index,age,**fields):
                meta=workers/f'agent-a{index}.meta.json'
                log=workers/f'agent-a{index}.jsonl'
                meta.write_text(json.dumps(dict(agentType='general-purpose',description='Job '+str(index),**fields)))
                log.touch()
                for f in (meta,log):os.utime(f,(now-age,now-age))

            worker(1,15)
            worker(2,700)  # Quiet for more than five minutes
            worker(3,90)
            worker(4,9000) # Orphaned before this parent process started
            worker(5,RECENT_RUN_SECONDS+10,finished=True)
            store=Store(':memory:')
            self.addCleanup(store.c.close)
            board=Board(store,project,describe=True)
            reader=Discovery(project)

            def update():
                board.update(reader.discover())
                parent=next(a for a in board.agents if not a['parent'])
                kids={a['id']:a['name'] for a in board.agents if a['parent']==parent['id']}
                return kids,parent['recentSubagents']

            with patch('observe.CLAUDE',[profile]),patch('observe.CDX',base/'codex'),patch('observe.processes',return_value=[SessionProcess('53','claude',str(project))]):
                original,recent=update()
                self.assertEqual(len(original),3)
                self.assertFalse(recent)
                worker(3,10,finished=True)
                live,recent=update()
                self.assertEqual(len(live),2)
                self.assertEqual(len(recent),1)
                self.assertEqual(recent[0]['name'],original[next(iter(original.keys()-live.keys()))])
                self.assertEqual(recent[0]['brief'],'Job 3')
                self.assertEqual(len(board.jobs),3)
                worker(3,0)
                live,recent=update()
                self.assertEqual(live,original)
                self.assertFalse(recent)
                self.assertEqual(len(board.jobs),4)
            self.assertFalse(list(project.iterdir()))
