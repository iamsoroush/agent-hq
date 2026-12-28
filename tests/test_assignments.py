import test_observe
from state import Board
import unittest

class AssignmentTests(unittest.TestCase):
    setUp=test_observe.Reader.setUp
    tearDown=test_observe.Reader.tearDown
    append=test_observe.Reader.append
    assistant=test_observe.Reader.assistant

    def apply(self,description):
        batch=dict(self.board.jobs)
        results=[dict(id=k,role='reviewer',state='idle',description=description) for k in batch]
        self.board.apply(batch,{'results':results})
        self.board.update(self.found)
        self.assertFalse(self.board.jobs)
        self.assertTrue(all(a['purpose']==description for a in self.board.agents))

    def test_refresh(self):
        self.board.describe=True
        self.assistant(dict(type='text',text='First public update.'))
        self.assertEqual(len(self.board.jobs),2)
        self.apply('Checks the release criteria.')
        self.assistant(dict(type='text',text='Another update.'))
        self.assertEqual([v['kind'] for v in self.board.jobs.values()],['pause'])
        self.assertFalse(self.board.due())
        self.append('system',dict(subtype='compact_boundary',uuid='boundary-a'))
        self.assertEqual(len(self.board.jobs),1)
        old=dict(self.board.jobs)
        self.append('system',dict(subtype='compact_boundary',uuid='boundary-b'))
        uid=next(iter(old))
        self.board.apply(old,dict(results=[dict(id=uid,description='Should not be applied.')]))
        self.board.update(self.found)
        self.assertEqual(self.board.agents[0]['purpose'],'Checks the release criteria.')
        self.assertEqual(len(self.board.jobs),1)
        self.board.apply(dict(self.board.jobs),dict(results=[dict(id=next(iter(self.board.jobs)),role='designer',description='Reviews the export module.')]))
        self.board=Board(self.db,self.root,describe=True)
        self.board.update(self.found)
        self.assertEqual(len(self.board.jobs),2)
        self.assertTrue(self.board.agents[0]['rolePending'])
        self.assertEqual(self.board.agents[0]['role'],'Designer')
        self.assertEqual(self.board.agents[0]['purpose'],'Reviews the export module.')

    def test_codex_compaction(self):
        self.reader.provider=self.one['provider']='Codex'
        self.board.describe=True
        self.append('event_msg',{'payload':{'type':'task_started'}})
        self.apply('Checks source links.')
        self.append('compacted',{'payload':{'message':'compressed'}})
        self.assertEqual(len(self.board.jobs),1)
        self.assertEqual(self.board.agents[0]['purpose'],'Checks source links.')

if __name__=='__main__':unittest.main()
