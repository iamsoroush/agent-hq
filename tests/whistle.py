"""Exercise the live map with two isolated, fictional families. No CLI requests."""
import sys
from playwright.sync_api import sync_playwright

base=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:4173/'
fixture="""() => {
 stream.close();endDrills();currentProject='';quiet=false;motion();
 const sample=[
 ['Kian',null,'coordinator','waiting','Awaiting your input'],
 ['Bijan','w0','engineer','idle','Available'],
 ['Ava','w0','reviewer','done','Review complete'],
 ['Tara',null,'coordinator','blocked','Waiting on workers'],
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
  q.route('**/api/history*',lambda route:route.fulfill(json=[]))
  q.goto(base)
  q.wait_for_selector('#health.online')
  v=q.evaluate
  v(fixture)
  assert v("leashes.size===5 && $$('#leashes .leash').length===5")
  v("window.realLinks=data.links;data.links=[];layout()")
  assert v("leashes.size===5 && !$('[data-pair],#leashes .hit,#packet .parcel')")
  v("byId('w4').parent='w0';layout()")
  assert v("leashes.get('w4').owner==='w0' && !$('.leash[data-owner=w3][data-worker=w4]')")
  v("byId('w4').parent=null;layout()")
  assert v("leashes.size===4 && !$('.leash[data-worker=w4]')")
  v("byId('w4').parent='w3';data.links=realLinks;layout()")
  assert v("$$('#leashes [data-pair]').length===5 && !$('#roads .cord')")
  # Verify that clicks on the chain itself open the real pair's history.
  v("quiet=true;motion();layout()")
  xy=v('''() => {
    const path=leashes.get('w6').path, box=$('#leashes').getBoundingClientRect();
    const pt=path.getPointAtLength(path.getTotalLength()/2);
    return {x:box.left+pt.x,y:box.top+pt.y};
  }''')
  q.mouse.click(**xy)
  q.wait_for_selector('#past')
  assert q.locator('#panel-heading').inner_text()=='Tara ↔ Roya'
  q.click('#dismiss')
  v("quiet=false;motion();tick=3")
  for sender,receiver in [('w3','w6'),('w6','w3')]:
   assert v('''([sender,to])=>{
     courier({sender,to});
     const tag=$('#packet .parcel'),anim=tag.getAnimations()[0];
     anim.pause();
     const path=leashes.get('w6').path, box=$('#leashes').getBoundingClientRect();
     const follows=[0,.5,1].every(t=>{
       anim.currentTime=t*2300;
       const point=path.getPointAtLength((sender==='w3'?t:1-t)*path.getTotalLength());
       const r=tag.getBoundingClientRect();
       return Math.hypot(r.left+r.width/2-box.left-point.x,r.top+r.height/2-box.top-point.y)<4;
     });
     anim.cancel();tag.remove();return follows;
   }''',[sender,receiver])
  print('Leashes follow reassignment independently of message history.')
  v("""() => {
    endDrills();window.hits=new Set();window.leads=new Set();
    new MutationObserver(()=>{for(const el of $$('.node.struck'))hits.add(el.dataset.person);
      for(const el of $$('.node.drilling'))leads.add(el.dataset.person)
    }).observe($('#units'),{attributes:true,attributeFilter:['class'],subtree:true});
    tick=2
  }""")
  q.wait_for_selector('.w3.drilling .tin-whistle',state='attached')
  assert v("$$('#lash [data-target]').length===3 && !$('.w0.drilling')")
  v("window.ongoing=$('#lash g');byId('w4').summary='Running checks';layout()")
  assert v("ongoing.isConnected && !$('#packet .parcel') && Number.isFinite(leashes.get('w4').start)")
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
  v("window.stationary=$('#leashes').innerHTML")
  q.wait_for_timeout(110)
  assert v("$('#leashes').innerHTML===stationary")
  v("quiet=false;motion();focusBase('squad-w3')")
  q.click('#drill')
  q.wait_for_selector('.w3.drilling',state='attached')
  assert v("!$('.w0.drilling') && !$('#lash [data-target=w5]') && !!$('.w3.drilling')")
  v("endDrills();quiet=true;motion()")
  q.locator('.node.w3 .overhead').hover()
  q.wait_for_selector('#peek .subagents')
  assert q.locator('#peek .live-workers span').count()==3
  assert 'Nika' in q.locator('#peek .ended-run').inner_text()
  q.set_viewport_size({'width':390,'height':844})
  q.wait_for_selector('#drill')
  v("layout()")
  assert v("$$('.chain-base').every(path=>{const b=path.getBBox();return b.width>0&&b.x>=10&&b.x+b.width<=boardW-10})")
  assert v("document.body.scrollWidth<=innerWidth && !!$('#motion').offsetWidth")
  q.set_viewport_size({'width':1440,'height':850})
  v('''() => {
    quiet=false; motion(); focus='';tick=6;
    Object.assign(byId('w0'),{characterId:'team-lead',role:'Team Lead',state:'working',lead:true,team:'w0',teamName:'Search'});
    Object.assign(byId('w1'),{parent:null,team:'w0',state:'working'});
    Object.assign(byId('w2'),{state:'working'});
    refresh();drill(false);rally(false);
  }''')
  q.wait_for_selector('.w0.commanding .command-flag')
  assert v("leashes.size===3 && !$('.leash[data-owner=w0]') && !leashes.has('w1') && !leashes.has('w2')")
  assert v("$$('#roads .cord').length===2 && !!$('#roads .peer') && getComputedStyle($('#roads .delegated .cord')).strokeDasharray==='none'")
  q.wait_for_selector('.w1.saluting .salute-mark')
  assert v("!$('#lash [data-parent=w0]') && !!$('.w3.drilling') && !$('.w0.drilling')")
  v("layout()")
  q.wait_for_selector('.w2.saluting .salute-mark')
  assert v("!$('.w2.struck,.w1.struck') && !$('#packet .parcel') && data.links.length===5")
  v("quiet=true;motion()")
  assert v("!$('.commanding,.saluting,.field-command,.salute-mark,.drilling,.struck') && rallies.size===0")
  v("quiet=false;motion();byId('w0').lead=false;byId('w0').team=null;byId('w1').team=null;refresh()")
  q.click('#rally')
  q.wait_for_selector('.w0.commanding .command-flag')
  assert v("!$('#lash [data-parent=w0]')")
  print('Lead waves a standard, teammates and workers salute. Ordinary parents still crack the whip.')
  assert not errors,errors
  print('Simultaneous families, completion, pause, focus, hover history and mobile controls passed.')
  browser.close()

if __name__=='__main__':test()
