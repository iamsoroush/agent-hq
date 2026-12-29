"""Codex acknowledges async questions long before the human answers."""
import json
from pathlib import Path
import tempfile
import unittest

from observe import Transcript
from state import Board, Store


class AsyncInput(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.log = Path(root.name) / 'session.jsonl'
        self.reader = Transcript(self.log, 'Codex')
        self.store = Store(':memory:')
        self.addCleanup(self.store.c.close)
        self.board = Board(self.store, root.name)
        self.found = {'one': dict(reader=self.reader, provider='Codex', cwd=root.name)}

    def append(self, kind, event=False, **payload):
        row = dict(type='event_msg' if event else 'response_item',
                   payload=dict(type=kind, **payload), timestamp='2026-01-01T00:00:00Z')
        with self.log.open('a', encoding='utf-8') as f:
            f.write(json.dumps(row)+'\n')
        self.reader.update()
        return self.snapshot()

    def snapshot(self):
        self.board.update(self.found)
        return self.board.agents[0]

    def ask(self, tid, titles):
        self.append('function_call', name='request_user_input_async', call_id=tid,
                    arguments=json.dumps({'questions':[dict(title=t) for t in titles]}))
        return self.append('function_call_output', call_id=tid, output='{"accepted":true}')

    def reply(self, tid, index):
        data = [dict(answer='private answer', question='Original prompt',
                     questionItemId=json.dumps(['request_user_input_async',tid,index]))]
        body = '<send_user_message_question_reply>\n'+json.dumps(data)+'\n</send_user_message_question_reply>'
        return self.append('message', role='user', content=[dict(type='input_text', text=body)])

    def test_delivery_work_and_separate_answers(self):
        self.append('task_started',event=True)
        first = self.ask('call-a',['Pick a region?', 'Ship now?'])
        self.assertTrue(first['needsInput'])
        self.assertEqual(first['state'],'working')
        self.ask('call-b',['Ship now?'])
        self.append('function_call',name='exec_command',call_id='cmd',arguments='{"cmd":"git status"}')
        busy = self.append('function_call_output',call_id='cmd',output='done')
        self.assertEqual(busy['state'],'working')
        self.assertEqual(len(busy['questions']),3)
        self.append('user_message',event=True,message='Continue the other work.')
        self.assertEqual(len(self.reply('unknown',0)['questions']),3)
        self.reply('call-a',1)
        self.assertEqual([q['title'] for q in self.reply('call-a',0)['questions']], ['Ship now?'])
        self.found['one']['reader']=self.reader=Transcript(self.log,'Codex')
        self.reader.update()
        self.assertTrue(self.snapshot()['needsInput'])
        closed = self.reply('call-b',0)
        self.assertFalse(closed['needsInput'])
        self.assertEqual(closed['state'],'working')
        self.assertNotIn('private answer',json.dumps(closed))
        self.assertFalse(self.board.jobs)

    def test_end_abort_failure_and_new_turn(self):
        self.ask('first',['Still open?'])
        ended=self.append('task_complete',event=True)
        self.assertEqual(ended['state'],'waiting')
        self.assertFalse(self.append('task_started',event=True)['needsInput'])
        self.ask('second',['Another?'])
        self.assertFalse(self.append('turn_aborted',event=True)['needsInput'])
        self.ask('third',['Declined?'])
        self.assertFalse(self.append('function_call_output',call_id='third',output='{"accepted":false}')['needsInput'])

    def test_subagents_do_not_prompt_owner(self):
        self.found['one']['parent']='owner'
        self.found['owner']=dict(provider='Codex',cwd='test')
        self.ask('worker',['Which file?'])
        self.assertTrue(all(not a['needsInput'] for a in self.board.agents))

    def test_blocking_input_is_still_blocking(self):
        prompt=self.append('function_call', name='request_user_input',call_id='blocking',
                           arguments='{"questions":[{"question":"Continue?"}]}')
        self.assertEqual(prompt['state'],'waiting')
        self.assertFalse(self.append('function_call_output',call_id='blocking',output='yes')['needsInput'])
