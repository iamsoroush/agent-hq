import sys,json,os,time
from playwright.sync_api import sync_playwright
from pathlib import Path
base=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:4173/'
def fixture(q,spec='demo'):
 q.evaluate('''spec=>{
 stream.close();
 const roles={t:'tester',d:'designer',r:'reviewer',e:'engineer',m:'team-lead',i:'integrator',s:'researcher',w:'writer'};
 const group=[['Arash','m','A'],['Tara','t','A'],['Shirin','d','A'],['Kian','e','', '',true],['Roya','m','B'],['Kaveh','i','B'],['Darya','s','', '',true],['Parsa','t','', 'Kian',true],['Nika','r','','Kian',true]];
 if(spec==='more')group.push(['Behnam','w','A'],['Ziba','r','A'],['Sam','t','B'],['Azad','e','C'],['Navid','m','C'],['Farhad','w','','Shirin'],['Bijan','r','','Shirin'])
 const ids=Object.fromEntries(group.map(([name],i)=>[name,'g'+i]))
 const test=group.map(([name,k,team,parent,codex],i)=>{
  const id=ids[name],lead=k==='m',state=['working','working','working','working','working','waiting','working','idle','done'][i]||'working';
  const summary=['Reviewing finding 1','Filter test 5/7','Checking 320px layout','Checking link 12/24','Reviewing changes','Needs your input','Scanning clause 4','Waiting on Kian','Review complete'][i]||'Working';
  return {id,name,provider:codex?'Codex':'Claude Code',label:name,role:cast[roles[k]].role,characterId:roles[k],lead,
    team:team?{A:ids.Arash,B:ids.Roya,C:ids.Navid}[team]:null, parent:ids[parent]||null,state,summary,reason:summary,model:codex?'gpt-5.4':lead?'claude-opus-4-6':'claude-sonnet-4-6',effort:lead?'high':'medium',updated:data.now-i*46,sent:[{text:['Please check the layout for findings.','Filter tests passed. Checking pagination next.','Kian, can you check the PDF links in my preview?','The current build passes all 42 checks.','I’ve checked the release notes against the build.','Checks passed. I need your go-ahead to open the PR from dev to main.','I’m comparing terminology in three standards.','18 tests passed. I need the latest PDF for the last six.','Verified all 24 findings against the sources.'][i]||'Work is underway.',sender:id,to:['g2','g0','g3','g5','g5','user','user','g3','g3'][i]||'user',at:data.now-i*46,id:'mm'+i}]}
 })
 const pairs=[[0,1],[2,0],[2,3],[3,7],[8,3],[3,5],[5,4]].map(([a,b])=>['g'+a,'g'+b])
 test[0].teamName='Findings';test[4].teamName='Release';heraldry.clear();currentProject='';incoming({...data,project:'Sample teams',projects:[{id:'sample',name:'Sample teams',count:test.length}],agents:test,links:pairs,monitor:{...data.monitor,phase:'sleeping',pending:0}},true);
 layout();$('#health span').textContent='Preview';$('#announce').hidden=true;
}''',spec)

with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox'])
 q=b.new_page(viewport={'width':1440,'height':900},device_scale_factor=1)
 q.set_default_timeout(7000)
 errors=[]
 q.on('pageerror',lambda e:errors.append(str(e)[:80]))
 q.goto(base)
 q.wait_for_selector('.node .overhead')
 q.evaluate("stream.close()")
 for w,h in [(1440,900),(1280,720),(1024,768),(390,844)]:
  q.set_viewport_size(dict(width=w,height=h))
  for preset in ('demo','more','demo'):
   fixture(q,preset)
   q.wait_for_timeout(160)
   assert q.locator('.base-camp.team').count()==(2 if preset=='demo' else 3)
   assert q.locator('.node').count()==(9 if preset=='demo' else 16)
   assert q.evaluate("agents.every(a=>!!coords[a.id])")
   assert q.evaluate("coords.g0.y<coords.g1.y&&coords.g3.y<coords.g7.y")
   assert q.evaluate("coords.g0.hue===coords.g1.hue && coords.g0.hue!==coords.g4.hue")
   assert q.evaluate("document.body.scrollWidth<=innerWidth")
  if len(sys.argv)>2:q.screenshot(path=sys.argv[2]+'-'+str(w)+'.png')
  print(w,'formations and arrivals verified')
 assert not errors,errors
 b.close()
