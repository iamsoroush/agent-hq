"""Exercise the live map with two isolated, fictional families. No CLI requests."""
import sys
from playwright.sync_api import sync_playwright

base=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:4173/'
fixture="""() => {
 stream.close();endDrills();currentProject='';quiet=false;motion();
 const sample=[
 ['Kian',null,'team-lead','waiting','Awaiting your input'],
 ['Bijan','w0','engineer','idle','Available'],
 ['Ava','w0','reviewer','done','Review complete'],
 ['Tara',null,'team-lead','blocked','Waiting on workers'],
 ['Behnam','w3','engineer','working','Building the parser'],
 ['Marjan','w3','tester','working','Testing the filters'],
 ['Roya','w3','designer','working','Drawing the cards']];
 const projects=[{id:'first',name:'Example project',count:3},{id:'second',name:'Paper Trail',count:4}];
 const people=sample.map(([name,parent,job,state,summary],i)=>({
  id:'w'+i,name,parent,characterId:job,role:cast[job].role,state,summary,
  provider:i<3?'Codex':'Claude Code',model:i<3?'gpt-5.4':'claude-opus-4-6',effort:'high',
  projectId:projects[+(i>=3)].id, updated:data.now, sent:[],reason:summary,
  recentSubagents:i===3?[{name:'Nika',brief:'Check the menu',endedAt:data.now-310}]:[]
 }));
 const links=people.filter(a=>a.parent).map(a=>[a.parent,a.id]);
 incoming({agents:people,project:'Demo',projects,now:data.now,source:'live',links,monitor:{phase:'sleeping',targets:[],pending:0}},true);
 $('#health span').textContent='Sample agents';$('#announce').hidden=true;
}"""

def test():
 with sync_playwright() as p:
  browser=p.chromium.launch(args=['--no-sandbox'])
  q=browser.new_page(viewport={'width':1440,'height':850},reduced_motion='no-preference')
  q.set_default_timeout(9500)
  errors=[]
  q.on('pageerror',lambda err:errors.append(str(err)[:150]))
  q.goto(base)
  q.wait_for_selector('.node .overhead')
  v=q.evaluate
  v(fixture)
  v("""() => {
    window.hits=new Set();window.leads=new Set();
    new MutationObserver(()=>{for(const el of $$('.node.struck'))hits.add(el.dataset.person);
      for(const el of $$('.node.drilling'))leads.add(el.dataset.person)
    }).observe($('#units'),{attributes:true,attributeFilter:['class'],subtree:true});
    tick=2
  }""")
  q.wait_for_selector('.w3.drilling .tin-whistle',state='attached')
  assert v("$$('#lash [data-target]').length===3 && !$('.w0.drilling')")
  v("window.ongoing=$('#lash g');byId('w4').summary='Running checks';layout()")
  assert v("ongoing.isConnected && !$('#packet .parcel')")
  q.wait_for_selector('.w6.struck',state='attached')
  assert v("[...hits].sort().join()==='w4,w5,w6' && [...leads].join()==='w3'")
  q.wait_for_selector('#lash g',state='detached')
  assert v("!$('.node.drilling,.node.struck') && data.links.length===5")
  print('Only the active family auto-drilled. All three workers reacted across a redraw.')
  v("tick=3;byId('w1').state='working';layout();drill(false)")
  assert v("drills.size===2 && $$('#lash g[data-parent]').length===2")
  v("byId('w5').state='done';layout()")
  q.wait_for_selector('#lash [data-target=w5]',state='detached')
  v("quiet=true;motion()")
  assert v("!$('#lash g,.node.drilling,.node.struck') && drills.size===0")
  v("quiet=false;motion();focusBase('squad-w3')")
  q.click('#drill')
  assert v("!$('.w0.drilling') && !$('#lash [data-target=w5]') && !!$('.w3.drilling')")
  v("endDrills();quiet=true;motion()")
  q.locator('.node.w3 .overhead').hover()
  q.wait_for_selector('#peek .subagents')
  assert q.locator('#peek .live-workers span').count()==3
  assert 'Nika' in q.locator('#peek .ended-run').inner_text()
  q.set_viewport_size({'width':390,'height':844})
  q.wait_for_selector('#drill')
  assert v("document.body.scrollWidth<=innerWidth && !!$('#motion').offsetWidth")
  assert not errors,errors
  print('Simultaneous families, completion, pause, focus, hover history and mobile controls passed.')
  browser.close()

if __name__=='__main__':test()
