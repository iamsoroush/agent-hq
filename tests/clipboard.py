"""Use an isolated browser clipboard. No harness calls or writes to session files."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import sys, re
base=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:4173/'
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox'])
 q=b.new_page(viewport=dict(width=1440,height=900))
 q.set_default_timeout(6000)
 errors=[]
 q.on('pageerror',lambda err:errors.append(str(err)))
 q.goto(base)
 q.wait_for_selector('.node .overhead')
 vals=q.evaluate('agents.filter(a=>a.sessionId).map(a=>[a.id,a.provider,a.sessionId])')
 print(len(vals),'sessions with IDs, secure context',q.evaluate('isSecureContext'))
 tested=set()
 def check(where,sid):
  e=q.locator(where+' .session-copy input')
  assert e.input_value()==sid
  q.locator(where+' .copy-id').click()
  q.locator(where+' .copy-id.copied').wait_for(timeout=2500)
  q.evaluate('''() => {const sink=document.createElement('textarea'); sink.id='clipboard-test'; (dialog.open?dialog:document.body).appendChild(sink);sink.focus()}''')
  q.keyboard.press('Control+v')
  assert q.locator('#clipboard-test').input_value()==sid
  q.evaluate("document.getElementById('clipboard-test').remove()")
 for aid,provider,sid in vals:
  if provider in tested:continue
  assert re.fullmatch('[0-9a-f-]{36}',sid) and aid!=sid
  q.mouse.move(0,0)
  node=q.locator('.node.'+aid+' .overhead')
  node.hover()
  q.locator('#peek .copy-id[data-copy-id="'+sid+'"]').wait_for()
  check('#peek',sid);tested.add(provider)
  print('Copied and pasted',provider,'ID from the preview')
  q.mouse.move(0,0)
  q.keyboard.press('Escape')
 q.set_viewport_size(dict(width=390,height=844))
 q.wait_for_timeout(350)
 aid,provider,sid=vals[0]
 q.locator('.node.'+aid+' .overhead').click()
 check('#panel',sid)
 print('Mobile ID copy/paste passed')
 assert not errors,errors
 b.close()
