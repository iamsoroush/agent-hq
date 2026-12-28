import json,pathlib,tempfile,unittest,time,os
from unittest.mock import patch
from observe import Transcript,Discovery,key
from state import Board,Store
from pathlib import Path

class Reader(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.f=self.root/'x.jsonl';self.f.touch()
        self.reader=Transcript(self.f,'Claude Code')
        self.db=Store(':memory:')
        self.board=Board(self.db,self.root)
        self.one=dict(label='search-lead',provider='Claude Code',lead=True,cwd=str(self.root),reader=self.reader,team='lead')
        self.two=dict(label='tester',provider='Claude Code',team='lead',cwd=str(self.root))
        self.found={'lead':self.one,'worker':self.two}
    def tearDown(self):
        self.db.c.close();self.temp.cleanup()
    def append(self,t,content):
        with self.f.open('a') as f:
            f.write(json.dumps({'timestamp':'2026-12-28T12:00:00Z','type':t,**content})+'\n')
        self.reader.update();self.board.update(self.found)
        return self.board.agents[0]
    def assistant(self,block):
        return self.append('assistant',{'message':{'content':[block],'stop_reason':'end_turn' if block.get('type')=='text' else 'tool_use','model':'claude-haiku-5-5'}})
    def test_delivery(self):
        self.assistant(dict(type='tool_use',name='SendMessage',id='s1',input={'to':'tester','message':'Please test'}))
        self.assertEqual(len(self.board.links),0)
        self.append('user',{'message':{'content':[dict(type='tool_result',tool_use_id='s1',is_error=True)]}})
        self.assertFalse(self.board.links)
        self.assistant(dict(type='tool_use',name='SendMessage',id='s2',input={'to':'tester','message':'Another request'}))
        r=self.append('user',{'message':{'content':[dict(type='tool_result',tool_use_id='s2')]}})
        self.assertEqual(r['sent'][0]['to'],self.board.agents[1]['id'])
        self.assertEqual(1,len(self.board.links))
        self.assertEqual(0,self.reader.update())
        self.board.update({'lead':self.one});self.assertFalse(self.board.links)
        self.board.update(self.found);self.assertEqual(1,len(self.board.links))
    def judge(self,state):
        batch=dict(self.board.jobs)
        self.board.apply(batch,dict(results=[dict(id=k,state=state,role='reviewer',description='Checks exported pages.',stateReason='Model verdict') for k in batch]))
        self.board.update(self.found)
        return self.board.agents[0]
    def test_pause(self):
        self.board.describe=True
        self.assertEqual('idle',self.assistant(dict(type='text',text='I need your approval to ship.'))['state'])
        self.assertEqual('waiting',self.judge('waiting')['state'])
        self.assertEqual('working',self.append('user',{'message':dict(content='Go ahead')})['state'])
        self.assistant(dict(type='text',text='Waiting for the designer.'))
        self.assertEqual('blocked',self.judge('blocked')['state'])
        a=self.assistant(dict(type='text',text='All checks passed.'))
        self.assertEqual('idle',a['state'])
        self.assertEqual('done',self.judge('done')['state'])
        self.assertEqual(['All checks passed.','Waiting for the designer.'],[m['text'] for m in a['sent']])
        self.assertEqual('waiting',self.assistant(dict(type='tool_use',name='AskUserQuestion',id='q',input={'questions':[{'question':'Deploy now?'}]}))['state'])
        self.assertEqual('working',self.append('user',{'message':dict(content=[dict(type='tool_result',tool_use_id='q')])})['state'])
    def test_subagent(self):
        self.board.describe=True
        self.one.update(parent='worker',lead=False,team=None,label='reviewer')
        self.two.update(team=None)
        self.assistant(dict(type='text',text='Should I merge?'))
        self.judge('waiting')
        child=next(a for a in self.board.agents if a['parent'])
        self.assertEqual(child['state'],'blocked')
        self.assertEqual(child['role'],'Reviewer')
        self.assertEqual(child['parent'],child['sent'][0]['to'])
    def test_wakes(self):
        self.board.describe=True
        self.assistant(dict(type='text',text='Ready.'))
        self.judge('idle')
        self.assistant(dict(type='text',text='Your call on the wording.'))
        self.assertFalse(self.board.due())
        with patch('time.time',return_value=time.time()+35):batch=self.board.due()
        self.assertEqual(1,len(batch))
        self.assistant(dict(type='text',text='All checks passed.'))
        self.board.apply(batch,dict(results=[dict(id=next(iter(batch)),state='waiting')]))
        self.board.update(self.found)
        self.assertEqual('idle',self.board.agents[0]['state'])
        self.db.call('classify')
        self.assistant(dict(type='text',text='Your call.'))
        self.assertFalse(self.board.due())
        with patch('time.time',return_value=time.time()+305):
            self.assertTrue(self.board.due())
            for i in range(5):self.db.call('classify')
        with patch('time.time',return_value=time.time()+700):
            self.assertFalse(self.board.due())
    def test_worktree(self):
        reader=Discovery(self.root)
        self.assertTrue(reader.root(self.root/'folder'))
        self.assertFalse(reader.root(self.root.parent/'other'))
        self.assertFalse(reader.root(self.root/'..'/'other'))
    def test_codex(self):
        self.board.describe=True
        self.reader.provider=self.one['provider']='Codex'
        self.append('turn_context',{'payload':{'model':'gpt-5.4','effort':'medium'}})
        self.append('event_msg',{'payload':{'type':'task_started'}})
        self.append('response_item',{'payload':{'type':'reasoning','text':'this is private'}})
        self.assertFalse(self.board.events)
        result=self.append('response_item',{'payload':{'type':'message','role':'assistant','content':[{'type':'output_text','text':'I need your preference first.'}],'phase':'final_answer'}})
        self.assertEqual(result['state'],'idle')
        self.assertEqual(self.judge('waiting')['state'],'waiting')
        self.assertEqual(result['effort'],'medium')
    def test_repeat(self):
        r=self.assistant(dict(type='text',text='No action required.'))
        self.assertFalse(self.board.jobs)
        for i in range(40):
            self.assistant(dict(type='text',text='Progress update '+str(i)))
        self.assertFalse(self.board.jobs)
        self.assertEqual(r['name'],self.board.agents[0]['name'])
        self.assertEqual(2,len(self.board.agents[0]['sent']))
    def test_partial(self):
        data=json.dumps(dict(type='assistant',message={'content':[{'type':'text','text':'One full message.'}]}))
        self.f.write_text(data[:35]);self.reader.update();self.assertFalse(self.reader.out)
        with self.f.open('a') as f:f.write(data[35:]+'\n')
        self.reader.update();self.assertEqual(len(self.reader.out),1)
if __name__=='__main__':unittest.main()
