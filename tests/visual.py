from playwright.sync_api import sync_playwright
import sys
from pathlib import Path
Path("test-results").mkdir(exist_ok=True)
url=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:4173/'
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox'])
 q=b.new_page(viewport={'width':1440,'height':900})
 q.set_default_timeout(5000)
 q.on('pageerror',lambda e:print(str(e)[:170]))
 q.on('console',lambda e:print(e.text[:120]) if e.type=='error' else None)
 q.goto(url)
 q.wait_for_timeout(1150)
 print('nodes:',q.locator('.node').count())
 q.add_style_tag(content='.summarytext,article,.sub,.statebar div{visibility:hidden}')
 for w,h in [(1440,900),(1280,720),(390,844)]:
  q.set_viewport_size({'width':w,'height':h});q.wait_for_timeout(350)
  q.screenshot(path='test-results/live-'+str(w)+'.png')
 b.close()
