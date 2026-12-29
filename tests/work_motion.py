"""Isolated browser fixture covering actual map animation, motion settings and state transitions."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
base=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:4173/'
boot="""() => {
 stream.close();currentProject='';heraldry.clear();
 const titles=['Runs filter tests','Checks the change','Assigns work','Paints new layout','Merges changes','Builds the parser','Studies citations','Drafts the guide','Checks access','Plots usage','Coordinates jobs','Scans the area'];
 const names=['Parsa','Mina','Negin','Shirin','Setareh','Arman','Darya','Kian','Kamran','Roya','Yalda','Bijan'];
 const cards=library.map((spec,i)=>{
   const provider=[1,5,6,8,10,11].includes(i)?'Codex':'Claude Code';
   return {id:'x'+i,role:spec.role,name:names[i],state:'working',lead:i===2,characterId:spec.id,projectId:'stage',team:[0,2,3].includes(i)?'x2':null,parent:i===1||i===6?'x5':null,summary:titles[i],provider,model:provider==='Codex'?'gpt-5.4':'claude-sonnet-4-6',effort:'medium',updated:Date.now()/1000,sent:[]}
 });
 cards[2].teamName='Findings';
 const demo={project:'Motion preview',projects:[{id:'stage',name:'Motion preview',count:cards.length}],source:'live',agents:cards,links:[['x0','x2'],['x2','x3'],['x5','x1'],['x5','x6']],now:Date.now()/1000,monitor:{phase:'sleeping',pending:0,targets:[]}};
 incoming(demo,true);quiet=false;motion();
 document.body.classList.add('maponly');layout();$('#health span').textContent='Sample agents';$('#announce').hidden=true;
}"""
sample="""() => Object.fromEntries($$('.node').map(b=>[b.dataset.job,['.actor','.activity-prop'].map(s=>{const el=b.querySelector(s);return [getComputedStyle(el).animationName,getComputedStyle(el).transform]})]))"""
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox'])
 q=b.new_page(viewport={'width':1440,'height':960})
 q.set_default_timeout(10000)
 errors=[]
 q.on('pageerror',lambda e:errors.append(str(e)[:100]))
 # Keep the seven-second drill timer from interrupting the idle pose check.
 q.add_init_script('window.setInterval = () => 0')
 q.goto(base);q.wait_for_selector('.node .overhead')
 q.evaluate(boot)
 q.wait_for_timeout(550)
 if len(sys.argv)>2:q.screenshot(path=sys.argv[2]+'-a.png')
 snapshots=[q.evaluate(sample)]
 q.evaluate("window.pre=document.querySelector('.x5 .actor');window.beforeAnimation=pre.getAnimations()[0];byId('x5').summary='Compiling parser';layout()")
 assert q.evaluate("pre===$('.x5 .actor')&&beforeAnimation===pre.getAnimations()[0]")
 for _ in range(4):
  q.wait_for_timeout(171)
  snapshots.append(q.evaluate(sample))
 assert len(snapshots[0])==12
 for role in snapshots[0]:
  for i in (0,1):
   transforms={s[role][i][1] for s in snapshots}
   assert len(transforms)>1,(role,i,snapshots[0][role])
 print('Moving bodies and tools verified for all 12 jobs. Animation preserved on update.')
 if len(sys.argv)>2:q.screenshot(path=sys.argv[2]+'-b.png')
 q.evaluate("byId('x5').state='idle';byId('x5').summary='Available';layout()")
 assert not q.locator('.x5 .activity-prop').count()
 assert q.evaluate("getComputedStyle($('.x5 .actor')).animationName==='doze'")
 q.click('#motion')
 assert q.evaluate("$$('.node .actor,.node .activity-prop').every(el=>getComputedStyle(el).animationName==='none')")
 assert not errors,errors
 print('Idle and pause checks passed')
 b.close()
