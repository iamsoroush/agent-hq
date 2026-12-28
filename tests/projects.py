"""Run against a live, populated AgentHQ. No model requests or replies."""
from playwright.sync_api import sync_playwright
import sys
url=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:4173/'
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox'])
 q=b.new_page(viewport={'width':1440,'height':900})
 q.set_default_timeout(7000)
 errors=[]
 q.on('pageerror',lambda e:errors.append(str(e)[:85]))
 q.on('console',lambda e:errors.append(e.text[:85]) if e.type=='error' else None)
 q.goto(url)
 q.wait_for_selector('.node .overhead')
 v=q.evaluate
 ps=v("projects.map(p=>p.id)")
 assert len(ps)>1
 def check():
  assert v("agents.length===Object.keys(coords).length&&agents.length===$$('.node').length")
  assert v('document.body.scrollWidth<=innerWidth')
  assert v('stage.clientHeight>50')
  assert v('agents.every(a=>!a.parent||a.projectId===byId(a.parent).projectId)')
  print(v('[innerWidth,agents.length, $$(".project-title").length, $$(".node.compact-unit").length, boardH]'))
 check()
 q.click('#descriptions')
 assert v("agents.filter(a=>a.purpose).every(a=>document.querySelector('.node.'+a.id+' .purpose-line')?.textContent===a.purpose)")
 q.click('#descriptions')
 q.click('#rail-open')
 q.wait_for_selector('#dispatch-items>button')
 q.click('#close-rail')
 q.click('#mode')
 assert q.locator('#roster .project-chip').count()>=1
 q.click('#mode')
 q.click('#area-jumps button:first-child')
 assert v("!!focus&&$$('.node.faded').length>0")
 q.keyboard.press('Escape')
 for pid in ps:
  q.click('#project-name [data-project="'+pid+'"]')
  q.wait_for_timeout(250)
  assert v('currentProject')==pid
  assert v("agents.every(a=>a.projectId===currentProject)")
  check()
  q.click('#history')
  q.wait_for_selector('#past')
  assert v("$$('#past article').length <= 400")
  q.click('#dismiss')
 q.go_back()
 q.wait_for_timeout(150)
 assert v("currentProject")==ps[-2]
 q.click('#project-name [data-project=""]')
 q.wait_for_selector('.project-title')
 q.locator('.project-title').first.click()
 assert v('currentProject')==ps[0]
 q.reload()
 q.wait_for_selector('.node')
 assert v('currentProject')==ps[0]
 q.set_viewport_size({'width':390,'height':844})
 q.select_option('#mobile-project','')
 q.wait_for_timeout(300)
 check()
 q.click('#rail-open')
 q.locator('#dispatch-items>button').first.click()
 q.click('#locate')
 q.wait_for_timeout(400)
 q.click('#bird');q.click('#dismiss')
 print('errors',errors);assert not errors
 b.close()
