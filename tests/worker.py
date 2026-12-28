import asyncio,sys,os
from types import SimpleNamespace
import monitor
from monitor import Simorgh
from tempfile import TemporaryDirectory
from pathlib import Path
class Test:
 def get(self,*a):return ''
 def put(self,*a):pass
 def call(self,*a):pass
async def run():
 h=sys.argv[1]
 m=Simorgh(SimpleNamespace(harness=h,model='haiku' if h=='claude' else 'default',effort='medium'),Test(),lambda:None)
 try:
  await asyncio.wait_for(m.launch(),40)
  print('initialized',h,m.proc.pid,m.model,m.phase)
  if h=='claude':
   for n in [1,2]:
    r=await m.ask(dict(operation='classify',records=[{'id':'fixture'+str(n),'assignment':'Run all regression tests against a staging server','last':'The complete suite passed. Task finished.' if n==1 else 'I need your approval before publishing this report.'}]))
    print(m.proc.pid,m.model,m.thread[:8],r, m.phase)
    if n==1:session=m.thread;await asyncio.sleep(4)
    else:assert session and m.thread==session
 finally:await m.stop()
with TemporaryDirectory() as work:
 monitor.RUN=Path(work)
 asyncio.run(run())
