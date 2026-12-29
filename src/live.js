'use strict';
const $=q=>document.querySelector(q), $$=q=>[...document.querySelectorAll(q)],esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icons={book:'M12 6C9 3 6 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2v15M5 8h4m6 0h4m-14 4h4m6 0h4',next:'m9 5 7 7-7 7',history:'M3 12a9 9 0 1 0 2-6L2 9m0-6v6h6m4-2v6l4 2',activity:'M1 12h6l3-9 4 18 3-9h6',search:'M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',list:'M8 5h14M8 12h14M8 19h14M2 5h1M2 12h1M2 19h1',map:'M3 5l6-3 6 3 6-3v17l-6 3-6-3-6 3zM9 2v17m6-14v17',pause:'M8 4v16m8-16v16',play:'M5 3v18l15-9z',check:'m4 13 6 6L21 6',group:'M6 12a3 3 0 1 0 0-6 3 3 0 1 0 0 6M18 12a3 3 0 1 0 0-6 3 3 0 1 0 0 6M1 21v-3q5-8 10 0v3m2 0v-3q5-8 10 0v3'};
function icon(k){return '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[k]+'"/></svg>'}
$$('[data-ico]').forEach(n=>n.outerHTML=icon(n.dataset.ico));
const stage=$('#viewport'),field=$('#land'),panel=$('#panel'),dialog=$('#details'),peek=$('#peek');
const stateNames={all:'All agents',working:'Working',waiting:'Needs input',blocked:'Blocked',idle:'Idle',done:'Done',error:'Error'};
let boardW=1,boardH=1,quiet=matchMedia('(prefers-reduced-motion:reduce)').matches,paused=false,view='map',agents=[],data=null,coords={},zoom=1,stateFilter='all',focus='',detail='',highlight='',closed=false,hideTimer,hoverTimer,toastTimer,lastData='',metaKey='',questionResult='',asked='',questionBusy=false,bookProvider='Claude Code',pick='tester',flying=null;
const byId=id=>agents.find(a=>a.id===id),children=a=>agents.filter(b=>b.parent===a.id),contacts=a=>data.links.filter(x=>x.includes(a.id)).map(x=>byId(x.find(id=>id!==a.id))).filter(Boolean);
const trim=(t,n)=>[...t].length>n?[...t].slice(0,n-1).join('')+'…':t;
const elapsed=t=>{const d=Math.max(0,Math.floor((data?.now||Date.now()/1000)+(performance.now()-received)/1000-t));return !t?'—':d<3?'now':d<60?d+'s ago':d<3600?Math.floor(d/60)+'m ago':d<86400?Math.floor(d/3600)+'h ago':Math.floor(d/86400)+'d ago'};
const stamp=t=>'<time data-at="'+t+'" title="'+esc(new Date(t*1000).toLocaleString())+'">'+elapsed(t)+'</time>';
const fmt=m=>m?m.replace(/^claude-(\w+)-(\d+)-(\d+).*/i,(_,a,b,c)=>a[0].toUpperCase()+a.slice(1)+' '+b+'.'+c).replace(/^gpt-/,'GPT-').replace(/-astra$/,' Astra').replace(/-mini$/,' mini'):'Model unknown';
// Project selection is presentation state. Simorgh and the readers never
// restart or receive jobs as a result of browsing.
let showAssignments=false,currentProject='',multi=false,projects=[],snapshot=null;
const hues=['#ffc86e','#6be2f5','#f9a597','#a4e49e','#ddafff'];
const projectTone=k=>hues[Math.max(0,projects.findIndex(p=>p.id===k))%hues.length];
function projectMark(id){
 const i=projects.findIndex(p=>p.id===id);
 const marks=['M12 2 3 6l1 10 8 6 8-6 1-10z M8 12l3 3 5-6','m12 2 10 6-10 6L2 8Zm-10 10 10 6 10-6M2 16l10 6 10-6','M4 5h3m4 0h9M4 12h3m4 0h9M4 19h3m4 0h9','M3 6h6l2 2h10v12H3Z'];
 const path=i===-1?'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z':marks[i%marks.length];
 return '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" stroke-linejoin="round" stroke-linecap="round"><path d="'+path+'"/></svg>'
}
const projectSlug=p=>p.name.toLowerCase().replace(/[^a-z0-9]+/g,'-')||p.id;
function projectMenu(){
 const options=[{id:'',name:'All projects',count:snapshot.agents.length},...projects];
 const tabs=projects.length>1?options:projects;
 const nav=$('#project-name');
 nav.innerHTML=tabs.map(p=>'<button data-project="'+p.id+'" style="--tone:'+projectTone(p.id)+'" aria-pressed="'+(currentProject===p.id||projects.length===1)+'">'+projectMark(p.id)+esc(p.name)+' <b>'+p.count+'</b></button>').join('');
 const mobile=$('#mobile-project');
 mobile.innerHTML=tabs.map(p=>'<option value="'+p.id+'">'+esc(p.name)+' ('+p.count+')</option>').join('');
 mobile.value=currentProject||tabs[0].id;
 document.body.classList.toggle('overview',multi);
}
function setProject(id,save=true){
 if(!snapshot)return;
 endDrills();
 currentProject=id;asked='';questionResult='';focus='';stateFilter='all';$('#filter').value='';
 $('#q').value='';$('#q').hidden=true;unpeek();dialog.close();
 document.body.classList.remove('mobile-rail','maponly');
 stage.scrollTop=stage.scrollLeft=0;zoom=1;$('#zoom').textContent='100%';
 if(save){
  const url=new URL(location.href);
  if(id)url.searchParams.set('project',projectSlug(projects.find(p=>p.id===id)));
  else url.searchParams.delete('project');
  history.pushState(null,'',url)
 }
 lastModel='';incoming(snapshot,true);
}
function scopeFromURL(){
 const id=new URL(location.href).searchParams.get('project');
 return projects.find(p=>projectSlug(p)===id||p.id===id)?.id||''
}
window.addEventListener('popstate',()=>setProject(scopeFromURL(),false));
$('#mobile-project').onchange=e=>setProject(e.target.value);
// Activity and a pending decision are independent for asynchronous questions.
const needsInput=a=>!!a.needsInput||a.state==='waiting';
const hasState=(a,k)=>k==='waiting'?needsInput(a):a.state===k;
function projectBanner(project,w,h,x,y,people){
 const count=people.length,req=people.filter(needsInput).length,working=people.filter(a=>a.state==='working').length;
 const tone=projectTone(project.id);
 let content='<button data-project="'+project.id+'" class="project-title" title="Open '+esc(project.name)+'" style="top:'+y+'px;left:'+x+'px;width:'+w+'px;--tone:'+tone+'">'+projectMark(project.id)+'<strong>'+esc(project.name)+'</strong><small>'+count+' agent'+(count===1?'':'s')+'</small><span></span>';
 if(working&&w>310)content+='<small class="activity-info">'+working+' working</small>';
 if(req)content+='<small class="attention-info">'+req+' need'+(req===1?'s':'')+' input</small>';
 if(project.source!=='live')content+='<small>Syncing</small>';
 content+=icon('next')+'</button>';
 return content
}
function mapFrames(width,H){
 if(!multi)return [{id:currentProject||projects[0]?.id,x:0,y:0,w:width,h:H,people:agents}];
 const groups=projects.map(p=>({...p,people:agents.filter(a=>a.projectId===p.id)}));
 const split=width>=980&&groups.length>=2;
 const gutter=12;
 // Choose a split that leaves each formation room without stranding a
 // large empty strip beneath the shorter of the two map columns.
 const right=groups.slice(1);
 const requested=groups[0].count/Math.max(1,agents.length);
 const preferred=Math.max(.46,Math.min(.64,requested));
 function lane(group,w,x){
  const pack=group.map(p=>{
   const rows=rowsFor(w,p.people);
   const weight=rows.reduce((v,row)=>v+row.height,0)||1;
   return {...p,rows,weight}
  });
  const weight=pack.reduce((s,p)=>s+p.weight,0);
  const rowMin=(showAssignments?279:261)*Math.max(.91,zoom);
  const fixed=37*pack.length+gutter*(pack.length-1);
  return {pack,w,x,weight,fixed,minimum:weight*rowMin+fixed};
 }
 let best=Infinity,lanes=[];
 if(split){
  for(let t=42;t<=64;t++){
   const ratio=t/100,left=Math.round((width-gutter)*ratio);
   const a=lane([groups[0]],left,0);
   const b=lane(right,width-gutter-left,left+gutter);
   const cost=Math.max(a.minimum,b.minimum)+.32*Math.abs(a.minimum-b.minimum)+Math.abs(ratio-preferred)*630;
   if(cost<best){best=cost;lanes=[a,b]}
  }
 }else lanes=[lane(groups,width,0)];
 const height=Math.max(H,...lanes.map(l=>l.minimum));
 const frames=[];
 for(const {pack,w,x,weight,fixed} of lanes){
  const each=(height-fixed)/weight;
  let y=0;
  for(const p of pack){
   const h=p.weight*each+37;
   frames.push({...p,x,y,w,h});y+=h+gutter;
  }
 }
 return frames
}
function projectChip(a){
 return multi&&a?.projectId?'<span class="project-chip" style="color:'+projectTone(a.projectId)+'">'+projectMark(a.projectId)+esc(a.projectName)+'</span>':''
}
function purpose(a){
 return a.purpose?'<div class="purpose">'+esc(a.purpose)+'</div>':data?.monitor?.automatic&&a.refreshing?'<div class="sub">Assignment queued for Simorgh</div>':''
}
function family(a){
 let labels=[];
 if(a.team)labels.push((a.lead?'Lead':'Teammate')+' · '+teamLabel(byId(a.team))+' team');
 if(a.parent)labels.push('Subagent of '+(primaryName(byId(a.parent))||'parent'));
 if(children(a).length)labels.push('Parent · '+children(a).length);
 if(!labels.length)labels.push(contacts(a).length?'Independent · Linked':'Solo');
 return labels.join(' · ');
}
function teamLabel(a){return a?.teamName||a?.sessionName?.match(/\bo\d+\b/i)?.[0]?.toUpperCase()||(a?.name||'Agent')+'’s'}
function matches(a){
 const mode=$('#filter').value,match=({'':true,team:!!a.team,parent:!!children(a).length,child:!!a.parent,solo:!a.team&&!a.parent&&!children(a).length&&!contacts(a).length,linked:!!contacts(a).length})[mode]??a.provider===mode;
 return match&&(!focus||coords[a.id]?.base===focus)&&(stateFilter==='all'||hasState(a,stateFilter))
}
const primaryName=a=>a?.sessionName||a?.name;
const fullName=a=>a.sessionName?a.sessionName+' · '+a.name:a.name;
const target=e=>e?.to==='user'?'You':primaryName(byId(e?.to))||e?.dest||'Agent';
function sessionTag(a){
 if(!a?.sessionName)return '';
 return '<span class="session-tag" title="'+esc(a.sessionName)+'"><svg aria-hidden="true" class="icon" viewBox="0 0 24 24" stroke-linejoin="round"><path d="M3 4h10l9 9-9 9-10-10z"/><circle cx="8" cy="9" r="1.5"/></svg><bdi dir="auto">'+esc(a.sessionName)+'</bdi></span>'
}
function caption(a){return a.fa?' <bdi lang="fa" dir="rtl">'+esc(a.fa)+'</bdi>':''}
function toast(s){clearTimeout(toastTimer);$('#announce').textContent=s;$('#announce').hidden=false;toastTimer=setTimeout(()=>$('#announce').hidden=true,4300)}
function status(a){return '<span class="hint-text" data-state="'+a.state+'">'+esc(a.state==='waiting'?'Needs your input':stateNames[a.state]+' · '+a.summary)+'</span>'}
function counters(){
 document.body.classList.toggle('working-now',agents.some(a=>a.state==='working'));
 $('#counts').innerHTML=Object.keys(stateNames).map(k=>{
  let n=k==='all'?agents.length:agents.filter(a=>hasState(a,k)).length;
  return !n&&['blocked','error'].includes(k)&&stateFilter!==k?'':'<button data-filter="'+k+'" data-state="'+k+'" class="'+(stateFilter===k?'selected':'')+'">'+(k==='all'?'':'<i class="status-dot"></i>')+stateNames[k]+' <b>'+n+'</b></button>'
 }).join('');
 const teams=agents.filter(a=>a.lead).length,workers=agents.filter(a=>a.parent).length;
 const indie=agents.filter(a=>!a.parent&&!a.team&&!children(a).length);
 $('#totals').textContent=teams+' team'+(teams===1?'':'s')+'   ·   '+indie.filter(a=>!contacts(a).length).length+' solo · '+indie.filter(a=>contacts(a).length).length+' linked · '+workers+' subagent'+(workers===1?'':'s');
 $('#drill').hidden=view!=='map'||!agents.some(a=>!hasCommand(a)&&children(a).length);
 $('#rally').hidden=view!=='map'||!agents.some(hasCommand);
}
function personRow(a,full=false){
 const e=a.sent[0];
 const prompt=a.questions?.[0];
 const question=prompt?'<span class="question-preview"><b>'+(a.parent?'Needs parent':'Needs input')+' · </b>'+esc(prompt.title)+'</span>':'';
 return '<button class="'+(needsInput(a)?'has-input':'')+'" data-person="'+a.id+'" data-state="'+a.state+'">'+avatar(a.id)+'<span class="dispatchbody"><span class="dispatchline"><i class="status-dot"></i>'+sessionTag(a)+'<b>'+esc(a.name)+'</b>'+(a.lead?crown:'')+teamBadge(a)+(full?caption(a)+' · '+esc(a.role):e?' → '+esc(trim(target(e),18)):'')+stamp(e?.at||a.updated)+'</span>'+question+projectChip(a)+purpose(a)+(a.state==='waiting'||a.state==='working'||full?status(a):'')+'<span class="summarytext">'+esc(e?.text||a.summary)+'</span>'+(full?'<span class="hint-text">'+esc(family(a)+' · '+a.provider+' · '+fmt(a.model)+(a.effort?' · '+a.effort:''))+'</span>':'')+'</span></button>'
}
function dispatch(){
 const query=$('#q').value.toLowerCase().replaceAll('ي','ی').replaceAll('ك','ک');
 const rows=agents.filter(matches).sort((x,y)=>needsInput(y)-needsInput(x)||(y.state==='working')-(x.state==='working')||y.updated-x.updated);
 const render=rows.filter(a=>[a.name,a.fa,a.role,a.sessionName,a.sessionId,a.provider,a.summary,a.purpose,a.projectName,...(a.questions||[]).map(q=>q.title),...a.sent.map(e=>e.text)].join(' ').toLowerCase().includes(query));
 $('#dispatch-items').innerHTML=render.map(a=>personRow(a)).join('')||'<div class="emptybox">No matching agents</div>';
 if(view==='list')$('#roster').innerHTML=rows.map(a=>personRow(a,true)).join('')||'<div class="emptybox">No matching sessions</div>';
}
const serviceMark=a=>a.provider==='Claude Code'?'<svg class="svc claude-mark" viewBox="0 0 24 24" aria-hidden="true">'+Array.from({length:12},(_,i)=>'<path transform="rotate('+(i*30)+' 12 12)" d="M11 12 10 1 13.4 1 12.6 12Z" fill="currentColor"/>').join('')+'</svg>':'<svg class="svc codex-mark" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 3h10l5 9-5 9H7l-5-9zM8 9l3 3-3 3m5 0h3"/></svg>';
// Each color and crest belongs to a team for its lifetime, even when a different team leaves.
const teamColors=[['#d9a8ff','#9141ed'],['#ffafa8','#db383a'],['#ffda83','#c38119'],['#8ce3ff','#2376ce'],['#ffadde','#cf368d'],['#c8ed82','#668e1a']];
const heraldry=new Map();
function updateTeams(){
 const live=(snapshot?.agents||agents).filter(a=>a.lead);
 for(const id of heraldry.keys())if(!live.some(x=>x.id===id))heraldry.delete(id);
 for(const a of live)if(!heraldry.has(a.id)){
  let i=0;while([...heraldry.values()].includes(i))i++;
  heraldry.set(a.id,i)
 }
}
function colors(t){
 const i=heraldry.get(t)??0;
 return teamColors[i]||['hsl('+i*137.51+' 90% 81%)','hsl('+i*137.51+' 69% 46%)'];
}
function sigil(i){
 return ['M16 1 2 14h8L6 25 23 9h-9z','M2 5l10 5 10-5v5l-10 5L2 10Zm0 9 10 5 10-5v5l-10 5L2 19z','M12 1 23 12 12 23 1 12zm0 6-5 5 5 5 5-5z','M12 0l3 9 9 3-9 3-3 9-3-9-9-3 9-3Z','M0 6l12 5L24 6l-4 9-8 8-8-8z','M4 3h16v6H4zM4 13h16v6H4z'][i%6]
}
function crest(team){
 const i=heraldry.get(team)??0;
 return '<svg class="clan-crest" viewBox="0 0 30 32" aria-hidden="true"><path d="M2 3Q15 6 28 3L27 19Q26 24 15 30Q4 24 3 19Z" fill="'+colors(team)[1]+'" stroke="#ffdd95" stroke-width="2"/><path d="'+sigil(i)+'" fill-rule="evenodd" transform="translate(5,4) scale(.83)" fill="'+(i%6===0?'#ffe369':'#fff4ce')+'"/></svg>'
}
function uniform(a){
 if(!a.team||a.parent||a.provider!=='Claude Code')return '';
 const t=heraldry.get(a.team)??0;
 return '<svg viewBox="0 0 44 39" class="tabard" aria-hidden="true"><path d="M12 3 22 8 32 3 37 9 33 16 34 30 22 37 10 30 11 16 7 9Z" fill="var(--uniform,var(--kit))" stroke="#ffd385" stroke-width="1.6"/><path d="M8 9 22 14 36 9 33 14 22 18 11 14M10 29 22 32 34 29 22 36Z" fill="#1d0c44" opacity=".47"/><path d="'+sigil(t)+'" fill-rule="evenodd" transform="translate(13,11) scale(.76)" fill="#fff4b8"/></svg>'
}
function teamBadge(a){
 if(!a.team||a.parent)return '';
 const color=colors(a.team);
 return '<span class="dispatch-team" style="--tint:'+color[0]+';--kit:'+color[1]+'">'+crest(a.team)+esc(teamLabel(byId(a.team)))+'</span>'
}
// Working characters use a separate moving tool and articulated foreground hands.
// A shared phase keeps the action, recoil and impact marks together.
function workGear(job){
 const gear=jobGlyph(job);
 const heat='<path class="impact-rays" d="M41 9l5-7M45 15l9-3M46 20l6 2" fill="none" stroke="#fff4ae" stroke-width="3.2" stroke-linecap="round"/>';
 const glove='<path fill="#9daeb7" stroke="#203140" stroke-width="1.6" d="M-7 3L-5-3Q-4-6-1-4L1-6 5-4 8 0 6 5 0 7-6 6Z"/><path stroke="#fff5d7" fill="none" stroke-width="2" stroke-linecap="round" d="M-3-3l-1 3M1-4l-1 4M5-2l-1 3"/>';
 const digits='<g class="code-keys"><path d="M5 30H35L42 39H-2Z" stroke="#3c6679" fill="#c3e5eb" stroke-width="2"/><path d="M6 33h28M3 36h34" stroke="#33576f" stroke-width="2" stroke-dasharray="4 1.5"/></g>'+
  '<g transform="translate(7 30)"><g class="glove-left">'+glove+'</g></g><g transform="translate(31 30)"><g class="glove-right">'+glove+'</g></g>';
 const extra={
  engineer:digits,
  tester:'<g class="spray" fill="#d8ff76" stroke="#254321" stroke-width="1"><circle cx="19" cy="6" r="4"/><circle cx="27" cy="1" r="2.5"/><circle cx="11" cy="1" r="2"/></g>',
  reviewer:'<g class="stamp"><path d="M18 12h20v7H18z" fill="#efaa56" stroke="#45251a" stroke-width="2"/><path fill="#ce5634" stroke="#562118" stroke-width="2" d="M24 12V9a6 6 0 1 1 8 0v3Z"/></g>',
  writer:'<path class="quill" d="M18 26Q22 6 42-2L39 9 34 10 35 13 22 22Z" fill="#fff6cc" stroke="#633124" stroke-width="1.5"/>',
  security:'<path class="sweep" d="M-4 5H44" stroke="#8afffb" stroke-width="3"/>',
  analyst:'<path class="pointer" d="M43 32 18 14" stroke="#fff4b6" stroke-width="3" stroke-linecap="round"/>',
  coordinator:'<g class="broadcast" stroke="#ffe486" stroke-width="2.4" fill="none"><path d="M2 8Q-6 20 2 32M38 8Q46 20 38 32"/></g>',
  researcher:'<path class="glint" fill="white" stroke="none" d="M18 3l2 8 8 2-8 2-2 8-2-8-8-2 8-2Z"/>'
 };
 return gear.replace('</svg>',(extra[job]||'')+heat+'</svg>')
}
// Leave live animation timelines running while unrelated agents and work summaries update.
function drawActors(html){
 const root=$('#units');
 if(!html){root.innerHTML='<div class="emptybox">Waiting for a session in '+esc(data.project)+'</div>';return}
 const existing=new Map([...root.children].map(el=>[el.dataset.person,el]));
 const fresh=document.createElement('template');fresh.innerHTML=html;
 for(const el of [...fresh.content.children]){
   const key=el.dataset.person,old=existing.get(key);
   existing.delete(key);
   if(!old){root.append(el);continue}
   const actor=old.querySelector('.actor'),tag=old.querySelector('.label');
   if(!actor||old.dataset.job!==el.dataset.job||old.dataset.state!==el.dataset.state||actor.innerHTML!==el.querySelector('.actor').innerHTML){
    old.replaceWith(el);continue
   }
   const keep=['lit','feeling','drilling','struck','pinged','commanding','saluting'].filter(c=>old.classList.contains(c));
   old.className=el.className;old.classList.add(...keep);
   old.dataset.kind=el.dataset.kind;
   old.style.cssText=el.style.cssText;
   old.setAttribute('aria-label',el.getAttribute('aria-label'));
   const work=old.querySelector('.overhead'),next=el.querySelector('.overhead');
   if(work.innerHTML!==next.innerHTML)work.innerHTML=next.innerHTML;
   const newTag=el.querySelector('.label');
   if(tag.innerHTML!==newTag.innerHTML)tag.innerHTML=newTag.innerHTML;
 }
 existing.forEach(el=>el.remove())
}

function concurrentInput(a){return needsInput(a)&&a.state!=='waiting'}
function person(a,pos){
 const alert=concurrentInput(a)?'<span class="open-question"><b>?</b>Needs input'+(a.questions?.length>1?' ×'+a.questions.length:'')+'</span>':'';
 const {x,y,size,tint,hue,i,cell,kind,unit}=pos;
 const spec=characterFor(a),link=a.parent?'worker':children(a).length?'parent':a.team?'teammate':'independent';
 const act=a.state==='waiting'?'<span class="ask">?</span>':a.state==='done'?icon('check'):a.state==='idle'?icon('pause'):a.state==='working'?'<span class="equalizer"><i></i><i></i><i></i></span>':'!';
 const description=(showAssignments||a.state==='idle'&&a.summary==='Available')&&a.purpose;
 const work=description?a.purpose:showAssignments?'Pending description':a.state==='idle'&&a.summary==='Available'?'':a.state==='waiting'?(a.summary.includes('permission')?'Permission':'Awaiting your input'):a.summary;
 const extra=a.parent?'<span class="worker-ref">↳ '+esc(primaryName(byId(a.parent))||'Parent')+'’s subagent</span>':
   a.team?crest(a.team)+(kind==='squad'?'Parent · '+children(a).length:esc(teamLabel(byId(a.team)))+(children(a).length?' · Parent':a.lead?' · Lead':' · Teammate')):
   children(a).length?'Parent · '+children(a).length:kind==='linked'?'Independent · Linked':'Solo';
 const cls='node '+(a.sessionName?'named ':'')+(cell<150?'compact-unit ':'')+a.id+' '+(a.lead?'leader ':'')+(a.provider==='Claude Code'?'imp ':'drone ')+link+(matches(a)?'':' faded');
 return `<button class="${cls}" data-person="${a.id}" data-kind="${kind}" data-state="${a.state}" data-job="${spec.id}"
 aria-label="${esc([a.sessionName,a.name,a.role,family(a),stateNames[a.state],alert?'Needs input':''].filter(Boolean).join(', '))}"
 style="--uniform:${a.team?colors(a.team)[1]:hue};--unit:${unit}px;top:${y}px;left:${x}px;--cell:${cell}px;--hero:${size}px;--tint:${tint};--kit:${hue};--delay:-${i*.75}s">
 <span class="art"><span class="aura"></span><span class="pad"></span>${a.state==='working'?'<span aria-hidden="true" class="work-signal"><i></i><i></i><i></i></span>':''}
 <span class="actor">${sprite(a)}${uniform(a)}</span>
 <span class="overhead"><span class="work-state">${act}${stateNames[a.state]}</span>${alert}${work?'<span class="current-work '+(description?'purpose-line':'')+'">'+esc(description?work:trim(work,35))+'</span>':''}</span>
 ${a.state==='working'?'<span class="activity-prop" aria-hidden="true">'+workGear(spec.id)+'</span>':''}<i class="fury"></i><i class="sweat"></i><i class="smoke"></i><span class="effect"></span><span class="emote" aria-hidden="true"></span></span>
 <span class="label">${sessionTag(a)}<span class="identity">${a.lead?crown:''}<span class="name">${esc(a.name)}</span><span class="role">${cell<140&&a.role==='Team Lead'?'Lead':esc(a.role)}</span></span>
 <span class="affiliation">${extra}</span><span class="model">${serviceMark(a)}${esc(fmt(a.model))}${a.effort?' · '+esc(a.effort):''}</span></span></button>`
}
function formations(people=agents){
 const teams=[],families=[],solo=[],linked=[],workers=[];
 const roots=people.filter(a=>!a.parent);
 const grouped=new Set();
 for(const a of roots.filter(a=>a.lead)){
   const peers=roots.filter(b=>b!==a&&b.team===a.id);
   if(!peers.length)continue;
   const members=[a,...peers];
   members.forEach(m=>grouped.add(m.id));
   teams.push({kind:'team',lead:a,members})
 }
 for(const a of people){
   const kids=children(a);
   if(kids.length){
    if(a.parent||grouped.has(a.id))workers.push({kind:'workers',lead:a,members:kids});
    else families.push({kind:'squad',lead:a,members:[a,...kids]})
   }
   if(a.parent||grouped.has(a.id)||kids.length)continue;
   (contacts(a).length?linked:solo).push(a)
 }
 const groups=[];
 if(teams.length)groups.push(teams.shift());
 if(families.length)groups.push(families.shift());
 if(solo.length)groups.push({kind:'solo',members:solo});
 groups.push(...teams,...families,...workers);
 if(linked.length)groups.push({kind:'linked',members:linked});
 return groups
}
function rowsFor(width,people=agents){
 const spacing=width<480?157:multi?169:182;
 const capacity=Math.max(2,Math.floor((width-12)/(Math.max(.88,Math.min(1,zoom))*spacing)));
 const pending=formations(people),rows=[];
 // Pair whole territories, never individual teammates. Each formation keeps
 // its own outline and gets an extra line if its roster exceeds the row.
 while(pending.length){
  const first=pending.shift(),row=[first];
  const count=first.members.length;
  const pair=width>=(multi?480:618)?pending.findIndex(p=>p.members.length+count<=capacity):-1;
  if(pair!==-1)row.push(pending.splice(pair,1)[0]);
  const left=count,right=row.length>1?row[1].members.length:0;
  let divider=width;
  if(right){
   const min=Math.min(spacing*zoom,spacing,width/(left+right));
   const share=(Math.max(1.45,left)/(Math.max(1.45,left)+Math.max(1.45,right)));
   divider=Math.round(Math.max(left*min,Math.min(width-right*min,width*share)))
  }
  for(const [i,p] of row.entries()){
   p.x=i?divider:0;p.width=i?width-divider:divider;
   const limit=row.length===2?p.members.length:capacity;
   p.lines=Math.ceil(p.members.length/limit);
   // A triangle on narrow screens fits the lead and two followers in two tiers.
   p.triangle=(p.kind==='team'||p.kind==='squad')&&p.members.length===3&&limit===2;
   if(p.triangle)p.lines=1.84;
   p.lineCount=Math.ceil(p.members.length/Math.ceil(p.lines));
   p.pyramid=!p.triangle&&p.lines===2&&p.lineCount%2===0&&p.members.length===2*p.lineCount-1&&(p.kind==='squad'||p.kind==='team');
  }
  rows.push({groups:row,height:Math.max(...row.map(p=>p.lines))});
 }
 return rows
}
function regionTitle(p){
 const n=p.members.length;
 if(p.kind==='team')return [crest(p.lead.id),teamLabel(p.lead)+' team',n+' members'];
 if(p.kind==='squad'||p.kind==='workers'){
  const m=n-(p.kind==='squad'?1:0);
  return [shield('workshop'),primaryName(p.lead)+' · Parent',m+' subagent'+(m===1?'':'s')];
 }
 if(p.kind==='solo')return [shield('watch'),n===1?'Solo · '+primaryName(p.members[0]):'Solo agents',n===1?'1 agent':n+' agents'];
 return [icon('activity'),'Independent agents',n+' linked'];
}
function terrainFrame(p,h){
 const w=p.width,team=p.kind==='team',inset=12,top=38,bottom=h-10;
 const ext=Math.min(w*.24,105);
 const path=team?
  'M'+(inset+30)+' '+top+'H'+(w-inset-30)+'Q'+(w-inset)+' '+top+' '+(w-inset)+' '+(top+30)+'L'+(w-inset+3)+' '+(bottom-38)+'Q'+(w-inset+4)+' '+bottom+' '+(w-inset-40)+' '+bottom+'H'+(inset+40)+'Q'+(inset-4)+' '+bottom+' '+(inset-3)+' '+(bottom-38)+'L'+inset+' '+(top+30)+'Q'+inset+' '+top+' '+(inset+30)+' '+top+'Z':
  'M'+ext+' '+top+'H'+(w-ext)+'L'+(w-inset)+' '+Math.min(top+119,bottom-50)+'V'+(bottom-20)+'L'+(w-35)+' '+bottom+'H35L'+inset+' '+(bottom-20)+'V'+Math.min(top+119,bottom-50)+'Z';
 const border='<svg width="'+w+'" height="'+h+'" class="perimeter" viewBox="0 0 '+w+' '+h+'"><path class="region glow" d="'+path+'"/><path class="region '+(team?'team-shape':'tree-shape')+'" d="'+path+'"/><path class="region stitch" d="'+path+'"/></svg>';
 if(!team)return border;
 return border+['left','right'].map(edge=>'<div class="standard '+edge+'">'+crest(p.lead.id)+'</div>').join('')
}
function layout(){
 if(!data)return;
 if(view!=='map'){dispatch();return}
 const W=stage.clientWidth,H=stage.clientHeight;
 if(!W||!H)return;
 const width=Math.max(W,W*zoom,304);
 const frames=mapFrames(width,H-2);
 const oldW=boardW,oldH=boardH;
 boardW=width;boardH=Math.max(H-2,...frames.map(f=>f.y+f.h));
 field.classList.toggle('tall',boardH>boardW);
 field.style.width=boardW+'px';field.style.height=boardH+'px';
 if(boardW!==oldW||boardH!==oldH)paintWorld(boardW,Math.min(boardH,2500));
 let ground='',people='',order=0,landscape='',allPacks=[];
 coords={};
 for(const frame of frames){
  const rows=frame.rows||rowsFor(frame.w,frame.people);
  const weight=frame.weight||rows.reduce((s,r)=>s+r.height,0)||1;
  const height=frame.h-(multi?37:0);
  const rh=Math.max(multi?215:Math.max(257,270*zoom),height/weight);
  const unit=Math.min(1.18*zoom,rh/280,frame.w<610?1.02:1.17);
  let top=frame.y+(multi?37:0);
  if(multi){
   const index=projects.findIndex(p=>p.id===frame.id);
   landscape+='<div class="project-terrain valley-'+index%4+'" style="top:'+top+'px;left:'+frame.x+'px;width:'+frame.w+'px;height:'+height+'px"></div>';
   ground+=projectBanner(frame,frame.w,height,frame.x,frame.y,frame.people);
   if(!frame.people.length)ground+='<div class="empty-map" style="top:'+(top+height/2)+'px;left:'+(frame.x+frame.w/2)+'px">No open sessions</div>';
  }else if(rows.length)boardH=Math.max(boardH,weight*rh);
  for(const row of rows){
   const h=rh*row.height;
   for(const p of row.groups){
    const {kind,members,width:w}=p,x=p.x+frame.x;
    const team=kind==='team',family=kind==='squad'||kind==='workers',separate=!team&&!family;
    const [tint,hue]=team?colors(p.lead.id):family?['#87dcff','#207cce']:kind==='solo'?['#73f3c4','#118a69']:['#ffdc97','#9a6826'];
    const [badge,label,desc]=regionTitle(p);
    const style='--unit:'+unit+'px;--tint:'+tint+';--kit:'+hue+';--zone:'+tint+';--wash:'+hue+';';
    const id=p.lead?kind+'-'+p.lead.id:(frame.id||'')+'-'+kind;p.base=id;allPacks.push(p);
    ground+='<div class="base-camp '+kind+'" data-base="'+id+'" style="left:'+x+'px;top:'+top+'px;width:'+w+'px;height:'+h+'px;'+style+'">'+
       (separate?'':terrainFrame(p,h))+'<button class="base-banner" data-focus="'+id+'" title="Focus on '+esc(label)+'">'+badge+'<strong>'+esc(label)+'</strong><small>'+esc(desc)+'</small></button></div>';
    const stride=p.lineCount;
    for(let j=0;j<members.length;j++){
      const a=members[j];
      const line=p.triangle?(j?1:0):Math.floor((j+(p.pyramid?1:0))/stride);
      const count=p.triangle?(j?2:1):p.pyramid?(line?stride:stride-1):Math.min(stride,members.length-line*stride);
      const lineH=p.triangle?(h-32)/2:(h-32)/p.lines;
      const part=(j+(p.pyramid&&line?1:0))%stride;
      const ind=p.triangle?(j?j-1:0):count>=3&&!line&&!separate?(part===0?Math.floor(count/2):part<=Math.floor(count/2)?part-1:part):part;
      const gap=separate?7:11;
      const step=Math.min((w-2*gap)/count,(separate?318:268)*Math.max(1,unit));
      const cx=x+w/2+(ind-(count-1)/2)*step;
      const cell=Math.min(173,step-(step<160?13:22),w/count-12);
      const y=top+32+line*lineH,isLeader=a===p.lead;
      const high=separate?Math.min(28,lineH*.10)*(1+Math.cos((j+1)*2.72))/2:isLeader&&count>1?Math.min(lineH*.13,count===2?19:30):0;
      const gapTop=a.state==='waiting'?1.22:1;
      const verticalScale=Math.min(unit,cell/144);
      const footRoom=Math.max(64,60*verticalScale+11)+(a.sessionName?23:0);
      const textSpace=48+Math.max(1,verticalScale)*24;
      const captionHeight=(showAssignments||a.state==='idle'&&a.summary==='Available'&&a.purpose?textSpace:a.state==='idle'&&a.summary==='Available'?31:53)+(concurrentInput(a)?20:0);
      // Agent art and readable text scale separately. Spread spare space
      // around the entire figure, including its caption and its nameplate.
      const goal=(isLeader?91:a.parent?67:separate?78:75)*verticalScale;
      const size=Math.max(46,Math.floor(Math.min(goal,(lineH-footRoom-captionHeight-8)/gapTop)));
      const spare=Math.max(0,lineH-footRoom-captionHeight-size*gapTop);
      const inset=Math.min(spare*.82,spare*.36+high);
      const cy=y+lineH-footRoom-inset;
      const pos=coords[a.id]={x:cx,y:cy,size,tint,hue,i:order++,cell,kind,unit:verticalScale,base:id,left:x,right:x+w};
      if(separate){
        const rx=Math.min(step*.38,size*.82),ry=Math.min(rx*.86,size*.74);
        ground+='<svg data-halo="'+id+'" class="solo-halo '+kind+'" style="left:'+(cx-rx-7)+'px;top:'+(cy-size*.38-ry-7)+'px;'+style+'" width="'+(rx*2+14)+'" height="'+(ry*2+14)+'"><ellipse class="region alone" cx="50%" cy="50%" rx="'+rx+'" ry="'+ry+'"/><ellipse class="region orbit" cx="50%" cy="50%" rx="'+(rx+5)+'" ry="'+(ry+5)+'"/></svg>';
      }
      people+=person(a,pos);
    }
  }
   top+=h
  }
 }
 field.style.height=boardH+'px';
 $('#landscapes').innerHTML=landscape;
 if(focus&&!allPacks.some(p=>p.base===focus)){focus='';requestAnimationFrame(refresh)}
 $('#zones').innerHTML=ground;
 drawActors(people);
 for(const el of $$('#land .session-tag bdi')){
   if(el.scrollWidth>el.clientWidth){
     const size=parseFloat(getComputedStyle(el).fontSize)*el.clientWidth/(el.scrollWidth+1);
     el.style.fontSize=Math.max(14,size)+'px';
   }
 }
 for(const el of $$('#land .identity .name')){
   if(el.scrollWidth>el.clientWidth){
    const fit=el.clientWidth/(el.scrollWidth+1);
    el.style.fontSize=Math.max(10,parseFloat(getComputedStyle(el).fontSize)*fit)+'px';
   }
 }
 for(const el of $$('#land .model')){
   const diff=el.scrollWidth-el.clientWidth;
   if(diff>0){
     const scale=(el.clientWidth-4)/(el.scrollWidth+5);
     el.style.fontSize=Math.max(8.1,parseFloat(getComputedStyle(el).fontSize)*scale)+'px';
     el.style.gap='1px';
   }
 }
 layLeashes();routes();renderKeys(allPacks);
 $$('[data-focus]').forEach(n=>n.classList.toggle('active',n.dataset.focus===focus));
 $$('.base-camp').forEach(n=>n.classList.toggle('muted',!!focus&&focus!==n.dataset.base));
 $$('.solo-halo').forEach(n=>n.classList.toggle('muted',!!focus&&n.dataset.halo!==focus));
}
function renderKeys(groups){
 const holder=$('#area-jumps');if(!holder)return;
 holder.innerHTML=groups.map(p=>{
  const [mark,name,desc]=regionTitle(p);
  return '<button data-focus="'+p.base+'" title="'+esc(name+' · '+desc)+'" aria-label="Focus on '+esc(name)+'">'+mark+'</button>'
 }).join('');
}
function focusBase(id){
 const turnOff=focus===id;
 focus=turnOff?'':id;
 if(!turnOff){
   stateFilter='all';$('#filter').value='';view='map';refresh();
   $('.base-camp[data-base="'+id+'"]')?.scrollIntoView({block:'nearest',inline:'center',behavior:quiet?'instant':'smooth'});
 }else refresh();
}
function curve(a,b){
 const start=coords[a],end=coords[b],pathLen=Math.hypot(end.x-start.x,end.y-start.y);
 const lift=Math.min(pathLen*.34,160),mx=(start.x+end.x)/2;
 return 'M'+start.x+' '+(start.y-8)+' Q'+(mx+(Math.abs(end.x-start.x)<80?lift:0))+' '+((start.y+end.y)*.5-lift)+' '+end.x+' '+(end.y-8)
}
// The chain is the only visible path for a leashed pair. Only a real
// exchange makes it clickable or sends a courier down it.
const leashes=new Map();
let leashFrame=0;
function leashBetween(a,b){
 const one=leashes.get(a),two=leashes.get(b);
 return one?.owner===b?one:two?.owner===a?two:null;
}
function layLeashes(){
 const links=[];
 for(const kid of agents){
  const master=kid.parent&&byId(kid.parent);
  if(!master||hasCommand(master)||!coords[master.id]||!coords[kid.id])continue;
  const p=coords[master.id],q=coords[kid.id],id='chain-'+kid.id;
  const dim=!matches(master)&&!matches(kid);
  const prev=leashes.get(kid.id);
  const start=prev?.owner===master.id?prev.start:undefined;
  links.push({kid:kid.id,owner:master.id,p,q,start,dim,id});
 }
 const svg=$('#leashes');
 svg.innerHTML=links.map(({owner,kid,id,dim})=>
  '<g data-owner="'+owner+'" data-worker="'+kid+'" class="leash'+(dim?' muted':'')+'">'+
  '<path id="'+id+'" class="chain-base"/><use href="#'+id+'" class="chain-links"/>'+
  '<use href="#'+id+'" class="chain-gaps"/><use href="#'+id+'" class="chain-glints"/>'+
  '<use href="#'+id+'" class="chain-pins"/>'+
  '<circle class="swivel" r="6"/><circle class="swivel" r="5"/></g>'
 ).join('');
 leashes.clear();
 links.forEach((l,i)=>{
  const g=svg.children[i];
  g.classList.toggle('highlight',highlight===l.owner||highlight===l.kid);
  l.path=g.firstElementChild;
  l.ends=g.querySelectorAll('circle');
  leashes.set(l.kid,l);
 });
 paintLeashes(performance.now(),true)
}
function paintLeashes(t,force=false){
 if(!leashes.size||(!force&&(t-leashFrame<40||view!=='map'||document.hidden)))return;
 leashFrame=t;
 for(const l of leashes.values()){
  const {p,q}=l,dx=q.x-p.x,dy=q.y-p.y;
  const sideBySide=Math.abs(dy)<90;
  // On stacked layouts bow around the nameplate instead of hiding the
  // chain behind it. Tie the two ends at the edges of the characters.
  const stacked=Math.abs(dx)<80;
  const dir=stacked?(p.x<(p.left+p.right)/2?-1:1):Math.sign(dx);
  const age=t-l.start;
  const pull=quiet||!Number.isFinite(age)?0:Math.max(0,1-Math.abs(age-910)/290);
  const swing=quiet?0:Math.sin(t*.003+q.i*1.7)*2.4;
  const sx=p.x+dir*p.size*.43,sy=p.y-p.size*.39-pull*5;
  const ex=q.x+(stacked?dir:-dir)*q.size*.43,ey=q.y-q.size*.37+swing*.48-pull*3;
  let d='M'+sx+' '+sy;
  if(sideBySide){
   const sag=(Math.min(54,Math.abs(ex-sx)*.16)+swing)*(1-.95*pull);
   d+=' Q'+((sx+ex)/2)+' '+((sy+ey)/2+sag*2)+' '+ex+' '+ey;
  }else{
   // Both cubic handles contribute up to 3/4 of their offset at midspan.
   const room=dir<0?Math.min(sx,ex)-p.left:p.right-Math.max(sx,ex);
   const bow=Math.min(p.cell*.63,88,Math.max(0,(room-22)/.75));
   const bend=stacked?dir*(bow+swing)*(1-.3*pull):0;
   const x=stacked?0:(ex-sx)*(.72-.34*pull);
   const drop=dy*(.12+.19*pull);
   d+=' C'+(sx+bend+x)+' '+(sy+drop+swing)+' '+(ex+bend-x)+' '+(ey-drop+swing)+' '+ex+' '+ey;
  }
  l.path.setAttribute('d',d);
  if(l.hit)l.hit.setAttribute('d',d);
  l.ends[0].setAttribute('cx',sx);l.ends[0].setAttribute('cy',sy);
  l.ends[1].setAttribute('cx',ex);l.ends[1].setAttribute('cy',ey);
 }
}
function routes(){
 $('#roads').innerHTML=data.links.filter(([a,b])=>coords[a]&&coords[b]).map(([a,b])=>{
  const first=byId(a),second=byId(b),chain=leashBetween(a,b);
  const label=primaryName(first)+' ↔ '+primaryName(second);
  if(chain){
   const group=chain.path.parentNode;
   group.dataset.pair=a+' '+b;
   group.insertAdjacentHTML('beforeend','<path class="hit"><title>'+esc(label)+'</title></path>');
   chain.hit=group.lastElementChild;
   chain.hit.setAttribute('d',chain.path.getAttribute('d'));
   return '';
  }
  const p=curve(a,b);
  const rel=first.parent===b||second.parent===a?'delegated':(first.team&&first.team===second.team?'peer':'cross');
  const muted=!matches(first)||!matches(second);
  const tint=coords[a].tint;
  return '<g class="'+rel+(muted?' muted':'')+'" style="--peer:'+tint+'" data-pair="'+a+' '+b+'"><path class="shadowline" d="'+p+'"/><path class="cord" d="'+p+'"/>'+(rel==='peer'?'<path class="team-stitch" d="'+p+'"/>':'')+'<path class="hit" d="'+p+'"><title>'+esc(label)+'</title></path></g>'
 }).join('')
}
function courier(e){
 if(!coords[e.to]||!coords[e.sender]||quiet||document.hidden||view!=='map')return;
 const tag=document.createElement('div');tag.className='parcel';tag.textContent='✉';
 const chain=leashBetween(e.sender,e.to);
 const reverse=chain?.kid===e.sender;
 tag.style.offsetPath=chain?'url(#'+chain.id+')':'path("'+curve(e.sender,e.to)+'")';
 tag.style.offsetRotate='0deg';$('#packet').appendChild(tag);
 const stops=reverse?['100%','0%']:['0%','100%'];
 const fly=tag.animate(stops.map(offsetDistance=>({offsetDistance})),{duration:2300,easing:'ease-in-out',fill:'both'});
 fly.onfinish=()=>{tag.remove();react(e.to,'startled')};
}
const reactions={
 delight:['HA!','YES!','NICE!'],bravo:['HURRAH!','BRAVO!','WOO!'],panic:['EEK!','YIKES!','OH NO!'],startled:['?!','WHAT?!','WHOA!'],curious:['Hmm…','Aha!','?!'],rage:['GRRR!','MOVE!','HEY!'],join:['Ready!','On it!'],focus:['…','Hmm.'],shock:['OUCH!','AGAIN?!','ACK!']
};
function triggerFor(a,event='message'){
 if(event==='whistle')return 'rage';
 if(event==='hit')return 'shock';
 if(a.state==='waiting')return 'panic';
 if(a.state==='done')return 'bravo';
 if(event==='resume')return 'delight';
 return ({atlas:'delight',pixel:'startled',bolt:'rage',forge:'delight',vera:'bravo',rook:'curious',sage:'startled',echo:'bravo'})[a.id]|| (a.parent?'startled':'curious');
}
function react(id,mood,ms=1800){
 if(quiet||view!=='map'||!id||document.hidden)return;
 const unit=$('.node.'+id);if(!unit||unit.hidden||unit.disabled||unit.matches('.drilling,.struck,.commanding,.saluting'))return;
 const a=byId(id);if(!a)return;
 const word=reactions[mood]||reactions.curious;
 clearTimeout(unit.stopReaction);
 unit.classList.remove('feeling');void unit.offsetWidth;
 unit.dataset.mood=mood;
 const stamp=unit.querySelector('.emote');
 stamp.textContent=word[Math.floor(Math.random()*word.length)];
 unit.classList.add('feeling');
 unit.stopReaction=setTimeout(()=>{unit.classList.remove('feeling');delete unit.dataset.mood;stamp.textContent=''},ms);
}
// Session identity belongs to the harness. AgentHQ's hashed map key is never a resume ID.
function sessionControl(a){
 const sid=a.sessionId||a.ownerSessionId;
 if(!sid)return '<div class="no-id">No separate session ID reported</div>';
 const isOwner=!a.sessionId;
 const info=isOwner?(a.parent?'Parent session ID':'Team lead session ID'):'Session ID';
 return '<div class="session-copy"><div class="copy-header"><span>'+info+'</span><button class="copy-id" type="button" aria-label="Copy '+info.toLowerCase()+'" data-copy-id="'+esc(sid)+'"><svg class="icon" viewBox="0 0 24 24"><rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 5V3H3v13h2" /></svg><span aria-live="polite">Copy</span></button></div><input readonly autocomplete="off" spellcheck="false" aria-label="'+info+'" value="'+esc(sid)+'">'+(isOwner?'<small>Shared session. Open the owner to reach this worker.</small>':'')+'</div>';
}
async function copySession(button){
 const value=button.dataset.copyId;
 const field=button.closest('.session-copy').querySelector('input');
 let success=false;
 // Tailnet HTTP and older browsers may not expose the async Clipboard API.
 if(navigator.clipboard?.writeText){
  try{await navigator.clipboard.writeText(value);success=true}catch{}
 }
 if(!success){
  field.focus({preventScroll:true});field.select();field.setSelectionRange(0,value.length);
  try{success=document.execCommand('copy')}catch{}
 }
 const label=button.querySelector('span');
 label.textContent=success?'Copied ✓':'Select & copy';
 button.classList.toggle('copied',success);
 if(success){button.focus({preventScroll:true});field.setSelectionRange(0,0)}
 clearTimeout(button.timer);
 button.timer=setTimeout(()=>{label.textContent='Copy';button.classList.remove('copied')},2000);
}

function openQuestions(a){
 if(!a.questions?.length)return '';
 const heading=a.parent?'Questions for parent':'Needs your input';
 return '<section class="pending-questions"><strong>'+heading+'</strong>'+
   a.questions.map(q=>'<p><bdi dir="auto">'+esc(q.title)+'</bdi> '+stamp(q.at)+'</p>').join('')+'</section>'
}
function summary(a){
 const alias=esc(a.name)+caption(a);
 const heading=a.sessionName?'<h2>'+sessionTag(a)+'</h2><div class="alias">'+alias+'</div>':'<h2>'+alias+'</h2>';
 return '<div class="above">'+avatar(a.id)+'<div>'+heading+'<small>'+esc(a.role)+' · '+esc(family(a))+'</small>'+projectChip(a)+'</div></div>'+openQuestions(a)+sessionControl(a)+purpose(a)+'<div class="statebar" data-state="'+a.state+'"><strong>'+stateNames[a.state]+'</strong> · '+esc(a.summary)+'<div>'+esc(a.reason)+'</div></div><p class="sub">'+esc([a.provider,fmt(a.model),a.effort].filter(Boolean).join(' · '))+'</p>'
}
function subagentRoster(a){
 const current=children(a),recent=a.recentSubagents||[];
 if(!current.length&&!recent.length)return '';
 const names=current.map(k=>'<span data-state="'+k.state+'"><i class="status-dot"></i>'+esc(fullName(k))+' <small>'+stateNames[k.state]+'</small></span>');
 const ended=recent.map(r=>'<div class="ended-run"><span><b>'+esc(r.name||'Subagent')+'</b>'+ (r.brief?' · '+esc(r.brief):'')+'</span>'+stamp(r.endedAt)+'</div>');
 return '<section class="subagents"><h3>Subagents · '+current.length+' live</h3><div class="live-workers">'+names.join('')+'</div>'+
   (recent.length?'<h3>Ended in the last 30 min · '+recent.length+'</h3>'+ended.join(''):'')+'</section>';
}
function message(e){
 return '<article>'+projectChip(byId(e.sender))+'<div class="dispatchline">'+sessionTag(byId(e.sender))+'<b>'+esc(byId(e.sender)?.name||'Agent')+'</b> → '+esc(target(e))+stamp(e.at)+'</div>'+esc(e.text)+'</article>'
}
function lastTwo(a){return '<h3>Latest two messages</h3>'+(a.sent.map(message).join('')||'<p class="sub">No outgoing messages recorded.</p>')}
function unpeek(){
 clearTimeout(hoverTimer);clearTimeout(hideTimer);peek.hidden=true;highlight='';
 $$('.highlight').forEach(n=>n.classList.remove('highlight'));
}
function preview(node){
 clearTimeout(hideTimer);clearTimeout(hoverTimer);
 hoverTimer=setTimeout(()=>{
  if(dialog.open||!node.isConnected)return;
  const a=byId(node.dataset.person);
  if(!a)return;
  highlight=a.id;peek.hidden=false;peek.scrollTop=0;
  peek.innerHTML=summary(a)+subagentRoster(a)+lastTwo(a);
  const rect=node.getBoundingClientRect(),bounds=stage.getBoundingClientRect();
  // A long prompt must leave the toolbar and filters reachable.
  peek.style.maxHeight=Math.max(90,bounds.height-16)+'px';
  const x=rect.right+10+peek.offsetWidth<innerWidth?rect.right+8:rect.left-8-peek.offsetWidth;
  peek.style.left=Math.max(8,Math.min(innerWidth-peek.offsetWidth-8,x))+'px';
  peek.style.top=Math.max(bounds.top+8,Math.min(bounds.bottom-peek.offsetHeight-8,rect.top-85))+'px';
  $$('.leash').forEach(n=>n.classList.toggle('highlight',n.dataset.owner===a.id||n.dataset.worker===a.id));
  $$('[data-pair]').forEach(n=>n.classList.toggle('highlight',n.dataset.pair.includes(a.id)))
 },215);
}
document.addEventListener('pointerover',e=>{let b=e.target.closest('[data-person]');if(e.pointerType==='mouse'&&b&&!b.contains(e.relatedTarget))preview(b)});
document.addEventListener('pointerout',e=>{let b=e.target.closest('[data-person]');if(b&&!b.contains(e.relatedTarget)){clearTimeout(hoverTimer);hideTimer=setTimeout(unpeek,460)}});
peek.onpointerenter=()=>{clearTimeout(hideTimer);clearTimeout(hoverTimer)};
peek.onpointerleave=()=>{clearTimeout(hideTimer);hideTimer=setTimeout(unpeek,160)};
document.addEventListener('click',e=>{
 if(e.target.matches('.session-copy input'))e.target.select();
});
function open(title,id){
 unpeek();detail=id;$('#panel-heading').textContent=title;
 if(!dialog.open)dialog.showModal();panel.scrollTop=0
}
function personDetail(id,update=false){
 const a=byId(id);
 if(!a)return;
 if(!update)open('Agent details',id);
 let scroll=panel.scrollTop;
 panel.innerHTML=summary(a)+subagentRoster(a)+'<div class="toolrow"><button class="go" id="locate">Locate on map</button><button class="action" id="history-agent">Messages</button></div><dl>'+
 [['Project',a.projectName||data.project],['Assignment updated',a.describedAt?elapsed(a.describedAt):'Pending'],['Worktree',a.folder],['Branch',a.branch||'—'],['Agent',a.provider],['Model',fmt(a.model)],['Effort',a.effort||'Not reported'],['Terminal',a.pane||'—'],['Role source',a.roleSource],['Role reviewed',a.roleAt?elapsed(a.roleAt)+(a.roleTrigger==='compaction'?' · Compaction':' · Startup'):'—'],['Status source',a.statePending?'Review pending':a.stateSource||'Observed'],['Last activity',elapsed(a.updated)]].map(([x,y])=>'<dt>'+x+'</dt><dd>'+esc(y)+'</dd>').join('')+'</dl>'+
 '<p class="sub role-evidence"><b>'+esc(a.role)+'</b> · '+esc(a.roleEvidence||'')+(a.rolePending&&a.roleAt?' <span class="gold">Reassessment queued.</span>':'')+'</p>'+
 '<h3>Character</h3><select id="assign" aria-label="Choose character"><option value="">Automatic · '+esc(cast[a.characterId].name)+'</option>'+library.map(c=>'<option value="'+c.id+'" '+(c.id===a.characterOverride?'selected':'')+'>'+c.name+' · '+c.role+'</option>').join('')+'</select><div class="sub">Character overrides apply to this browser only.</div>'+
 (contacts(a).length?'<h3>Exchanged messages with</h3><div class="toolrow">'+contacts(a).map(b=>'<button class="action" data-channel="'+a.id+' '+b.id+'">'+esc(fullName(b))+'</button>').join('')+'</div>':'')+
 lastTwo(a)+'<p class="sub">Use the original session for replies and approvals.</p>';
 panel.scrollTop=scroll;
 $('#assign').onchange=e=>{a.characterOverride=e.target.value;localStorage.setItem('hq-skin-'+id,a.characterOverride);layout();dispatch();personDetail(id,true)};
 $('#history-agent').onclick=()=>historyFor(id);
 $('#locate').onclick=()=>{dialog.close();focus='';stateFilter='all';$('#filter').value='';view='map';document.body.classList.remove('mobile-rail');refresh();requestAnimationFrame(()=>{const el=$('.node.'+id);if(el){el.scrollIntoView({block:'center',inline:'center',behavior:'smooth'});el.classList.add('lit');setTimeout(()=>el.classList.remove('lit'),3500)}})}
}
async function historyFor(id='',peer=''){
 open(peer?primaryName(byId(id))+' ↔ '+primaryName(byId(peer)):'Message history','history');
 panel.innerHTML='<p class="sub">Reading recent messages…</p>';
 try{
 const msgs=await fetch('/api/history'+(currentProject?'?project='+currentProject:''),{cache:'no-store'}).then(r=>r.json());
 if(detail!=='history')return;
 panel.innerHTML='<p class="sub">Recent outgoing messages from current sessions. Newest first.</p><select id="assign" aria-label="Show messages for"><option value="">All agents</option>'+agents.map(a=>'<option value="'+a.id+'" '+(a.id===id?'selected':'')+'>'+esc(fullName(a))+'</option>').join('')+'</select><div id="past"></div>';
 function list(){let who=$('#assign').value;$('#past').innerHTML=msgs.filter(e=>(!who||[e.sender,e.to].includes(who))&&(!peer||[e.sender,e.to].includes(peer))).map(message).join('')||'<div class="emptybox">No recent messages for this connection</div>'}
 $('#assign').onchange=()=>{peer='';$('#panel-heading').textContent='Message history';list()};list()
 }catch{panel.textContent='The history stream is offline.'}
}
function book(){
 open('Character roster','book');
 panel.innerHTML='<div class="toolrow">'+['Claude Code','Codex'].map(p=>'<button data-provider="'+p+'" class="'+(p===bookProvider?'go':'action')+'">'+p+'</button>').join('')+'<a class="gold" href="/characters.json" download>Catalog ↓</a></div><p class="sub" id="explain"></p><div class="lineup">'+library.map(c=>'<button data-skin="'+c.id+'"><span class="avatar">'+sprite({provider:bookProvider,characterId:c.id},true)+'</span><b>'+c.role+'</b><small>'+c.name+'</small></button>').join('')+'</div>';
 showSkin()
}
function showSkin(){const c=cast[pick];$('#explain').textContent=c.name+' · '+c.behavior;$$('[data-skin]').forEach(el=>el.classList.toggle('chosen',el.dataset.skin===pick))}
function health(){
 open('Connection details','health');
 panel.innerHTML='<h2>'+esc(data.project)+'</h2><div class="sub">Read-only session monitoring across '+data.worktrees+' Git checkouts. No AgentHQ hooks installed.</div><dl><dt>Feed</dt><dd>'+esc(closed?'Disconnected':data.source)+'</dd><dt>Sessions</dt><dd>'+agents.length+'</dd><dt>Observed updates</dt><dd>'+data.observations+'</dd><dt>Last check</dt><dd>'+stamp(data.updated)+'</dd></dl><p class="sub">The map shows open, project-matched sessions. Activity and message history depend on what each CLI records. A quiet terminal can have an unrecorded prompt. Check the original session before acting.</p><h3>Sandbox</h3><a class="gold" href="/demo" target="_blank" rel="noopener">Open the simulated prototype ↗</a>'
}
function birdStats(){
 if(!$('#bird-stats'))return;
 const m=data.monitor;
 $('#bird-stats').innerHTML='<dl>'+[['Status',m.phase],['Harness',m.harness==='claude'?'Claude Code':m.harness],['Model',fmt(m.model)],['Effort',m.effort],['Today',m.today+' requests'],['Assignment batches',m.assignmentBatches||0],['Idle checks',m.auto+' of 40 today'],['Pending checks',m.pending],['Last wake-up',elapsed(m.last)],['Observed updates',data.observations]].map(([k,v])=>'<dt>'+k+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl><p class="sub">'+esc(m.error||(m.harness==='none'?'Local observation only. Choose --harness claude or --harness codex to enable Simorgh.':!m.automatic?'Automatic checks are off.':'Simorgh chooses each role at startup and after context compaction. It reviews quiet sessions for outstanding decisions, dependencies and completed work.'))+'</p>'
}
function watchtower(){
 open('Simorgh · سیمرغ','monitor');
 panel.innerHTML='<div id="bird-stats"></div><h3>Ask Simorgh</h3><form id="ask-live"><textarea id="inquiry" maxlength="800" required placeholder="Who is waiting for me?">'+esc(asked)+'</textarea><button class="go" '+(questionBusy||data.monitor.harness==='none'?'disabled':'')+'>Wake and ask</button></form><p class="sub">Sends your question and short activity and message excerpts to your selected harness. Simorgh cannot send replies or change project files.</p><div class="result" id="answer" '+(questionResult||questionBusy?'':'hidden')+'>'+esc(questionBusy?'Reading the latest activity…':questionResult)+'</div>';
 birdStats();
 $('#ask-live').onsubmit=async e=>{
  e.preventDefault();
  if(questionBusy)return;
  asked=$('#inquiry').value.trim();if(!asked)return;questionBusy=true;questionResult='';
  $('#ask-live button').disabled=true;$('#answer').hidden=false;$('#answer').textContent='Reading the latest activity…';
  try{
   const d=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json','X-AgentHQ':'owner'},body:JSON.stringify({question:asked,project:currentProject})}).then(r=>r.json());
   questionResult=d.answer||d.error||'No reply.'
  }catch{questionResult='Unable to reach the service.'}
  questionBusy=false;if(detail==='monitor')watchtower();else toast('Simorgh has replied')
 }
}
function bird(){
 let m=data.monitor,b=$('#bird');
 b.dataset.phase=m.phase;$('#bird-mode').textContent=m.harness==='none'?'Off':m.phase==='sleeping'&&m.pending?'Sleeping · '+m.pending+' queued':m.phase[0].toUpperCase()+m.phase.slice(1);
 birdStats();
 let target=m.targets.find(t=>$('.node.'+t));
 if(m.phase==='investigating'&&target&&!flying&&!quiet&&!document.hidden){
  const a=b.getBoundingClientRect(),r=$('.node.'+target).getBoundingClientRect();
  let f=$('#phoenix').cloneNode(true);f.removeAttribute('id');f.classList.add('scout');document.body.appendChild(f);flying=f;
  f.style.top=(a.top+5)+'px';f.style.left=a.left+'px';
  f.animate([{transform:'translate(0,0)'},{transform:'translate('+(r.left-a.left)+'px,'+(r.top-a.top-53)+'px)'}],{duration:1250,easing:'ease-out',fill:'both'})
 }
 if((m.phase!=='investigating'||quiet)&&flying){const f=flying;flying=null;const anim=f.getAnimations()[0];if(anim){anim.reverse();anim.onfinish=()=>f.remove()}else f.remove()}
}
// A leader signals a formation. This visual cue does not create a message,
// change a status or draw a route between agents who never communicated.
const hasCommand=a=>!!a&&(a.lead||a.characterId==='team-lead'||a.characterOverride==='team-lead');
const rallies=new Map();
function formationOf(lead){
 return agents.filter(a=>a.id!==lead.id&&(a.parent===lead.id||lead.lead&&a.team===lead.id));
}
function rally(manual=true){
 if(quiet){if(manual)toast('Resume animations to rally the team.');return}
 if(view!=='map'||document.hidden||dialog.open)return;
 let started=false;
 for(const a of agents.filter(hasCommand)){
  const castOff=member=>member.state==='working'||(manual&&member.state==='idle');
  const crew=formationOf(a).filter(m=>coords[m.id]&&castOff(m)&&(matches(a)||matches(m)));
  if(!coords[a.id]||(!crew.length&&(!matches(a)||!castOff(a))))continue;
  if(a.state==='waiting'||a.state==='error'||a.state==='done')continue;
  started=true;
  if(rallies.has(a.id)&&!manual)continue;
  rallies.get(a.id)?.();
  raiseBanner(a,crew,castOff)
 }
 if(manual&&!started)toast('No team ready to rally in this selection.');
}
function raiseBanner(a,crew,eligible){
 const boss=$('.node.'+a.id);
 const wave=document.createElement('span');
 wave.className='field-command';wave.setAttribute('aria-hidden','true');
 const motif=a.team?sigil(heraldry.get(a.team)??0):sigil(3);
 wave.innerHTML='<i></i><i></i><svg viewBox="0 0 80 90" class="command-flag" stroke-linejoin="round">'+
  '<path d="M13 86V10" stroke="#271728" stroke-width="8"/><path d="M13 86V10" stroke="#ffc067" stroke-width="4"/>'+
  '<path d="m13 1 6 8-6 5-6-5z" stroke="#563025" stroke-width="2" fill="#fff6b7"/>'+
  '<g class="flag-cloth"><path d="M15 15C36 -1 49 29 76 13L66 34 76 53C51 68 35 37 15 52Z" fill="var(--kit)" stroke="#431e25" stroke-width="6"/>'+
  '<path d="M15 15C36 -1 49 29 76 13L66 34 76 53C51 68 35 37 15 52Z" fill="var(--kit)" stroke="#ffe7a0" stroke-width="3"/>'+
  '<path d="M16 16Q33 7 48 17L43 48Q28 42 16 50Z" fill="#fff" opacity=".19"/>'+
  '<path d="'+motif+'" transform="translate(27 19)" stroke="#592f33" stroke-width="1.1" fill="#fff6ae"/></g>'+
  '<path d="M3 64Q4 57 10 59L17 56Q27 58 24 65L21 75 8 76Z" stroke="#372131" stroke-width="3" fill="#ffb63e"/>'+
  '<path d="M8 63L18 60M10 68L21 65" stroke="#fff4b1" stroke-width="3"/></svg>';
 boss.querySelector('.art').append(wave);
 boss.classList.add('commanding');
 const replies=crew.map((member,i)=>({id:member.id,at:480+i*Math.min(210,720/crew.length)}));
 let frame;
 function clearReply(r){
  if(r.badge){r.badge.remove();r.node.classList.remove('saluting');r.badge=null}
 }
 function cancel(){
  cancelAnimationFrame(frame);wave.remove();boss.classList.remove('commanding');
  replies.forEach(clearReply);rallies.delete(a.id)
 }
 rallies.set(a.id,cancel);
 const start=performance.now();
 function run(t){
  const age=t-start,lead=byId(a.id);
  if(!boss.isConnected||!hasCommand(lead)||document.hidden||quiet||view!=='map'||dialog.open||age>=2400){cancel();return}
  for(const r of replies){
   const member=byId(r.id);
   if(!member||!eligible(member)||!(member.parent===lead.id||lead.lead&&member.team===lead.id)||age>r.at+1100){
    clearReply(r);r.finished=true;continue
   }
   if(age<r.at||r.finished||r.badge)continue;
   r.node=$('.node.'+r.id);
   if(!r.node||r.node.matches('.drilling,.commanding,.struck,.saluting'))continue;
   r.node.classList.add('saluting');
   r.badge=document.createElement('span');
   r.badge.className='salute-mark';r.badge.setAttribute('aria-hidden','true');
   r.badge.innerHTML='<svg viewBox="0 0 36 36" stroke-linejoin="round" stroke="#371a22" stroke-width="2" fill="#ffe487"><path d="M3 23L18 14 33 23V32L18 23 3 32Z"/><path d="M3 11L18 2 33 11V20L18 11 3 20Z"/></svg>';
   r.node.querySelector('.art').append(r.badge);
  }
  frame=requestAnimationFrame(run)
 }
 frame=requestAnimationFrame(run)
}

// Drills are visual only. Every family has its own timeline and a dedicated
// SVG group, separate from the paths rebuilt on each real message.
const drills=new Map();
const whistle='<svg class="tin-whistle" viewBox="0 0 42 30" aria-hidden="true"><g stroke="#281824" stroke-linejoin="round" stroke-width="2.2"><path fill="#f8aa36" d="M2 10h15l4-4h4a11 11 0 1 1-10 12H2z"/><circle fill="#df632d" cx="26" cy="17" r="6"/><path fill="none" stroke="#fff6bb" d="M5 13h12m6-3 4-1"/></g><path stroke="#fff6ac" stroke-linecap="round" stroke-width="2.6" d="m32 5 2-3m3 7 4-2M26 4V1"/></svg>';
$('#drill').insertAdjacentHTML('afterbegin',whistle);
function endDrills(){for(const cancel of [...drills.values(),...rallies.values()])cancel()}
function drill(manual=true){
 if(quiet){if(manual)toast('Resume animations to blow the whistle.');return}
 if(view!=='map'||document.hidden||dialog.open)return;
 const eligible=k=>k.state==='working'||(manual&&k.state==='idle');
 let count=0;
 for(const parent of agents){
  const here=coords[parent.id];
  if(!here||hasCommand(parent))continue;
  const kids=children(parent).filter(k=>coords[k.id]&&eligible(k)&&(matches(k)||matches(parent)));
  if(!kids.length)continue;
  count++;
  if(drills.has(parent.id)&&!manual)continue;
  drills.get(parent.id)?.();
  startDrill(parent.id,kids.map(k=>k.id),eligible);
 }
 if(manual&&!count)toast('No working or idle subagents in this selection.');
}
function startDrill(id,ids,eligible){
 const group=document.createElementNS('http://www.w3.org/2000/svg','g');
 group.dataset.parent=id;
 $('#lash').append(group);
 const step=Math.min(440,1400/Math.max(1,ids.length-1));
 const shots=ids.map((target,i)=>{
  const line=document.createElementNS(group.namespaceURI,'g');
  line.dataset.target=target;
  line.innerHTML='<path stroke="#391b18" stroke-width="6.5"/><path stroke="#ff852e" stroke-width="4"/><path stroke="#fff89c" stroke-width="1.7"/><circle r="4" fill="#fffac1" stroke="#ff7a29" stroke-width="2"/>';
  line.style.display='none';
  group.append(line);
  return {target,line,delay:i*step};
 });
 let boss,frame;
 const clear=(node,cls)=>{
   if(!node)return;
   node.classList.remove(cls);
   if(!node.matches('.drilling,.struck'))node.querySelector('.effect').replaceChildren();
 };
 const cancel=()=>{
  cancelAnimationFrame(frame);group.remove();clear(boss,'drilling');
  for(const s of shots){const l=leashes.get(s.target);if(l)l.start=undefined}
  shots.forEach(s=>clear(s.node,'struck'));drills.delete(id);
 };
 const start=performance.now();
 for(const shot of shots){
  const leash=leashes.get(shot.target);if(leash)leash.start=start+shot.delay;
 }
 drills.set(id,cancel);
 function run(t){
  const ms=t-start,p=coords[id],lead=$('.node.'+id);
  if(!lead||!p||hasCommand(byId(id))||view!=='map'||quiet||dialog.open||document.hidden||ms>1900+step*(ids.length-1)){cancel();return}
  if(lead!==boss){
   boss=lead;boss.classList.add('drilling');
   boss.querySelector('.effect').innerHTML=whistle+'<b>FWEEET!</b>';
  }
  let alive=false;
  for(const s of shots){
   const age=ms-s.delay,k=byId(s.target),q=coords[s.target],node=$('.node.'+s.target);
   if(s.expired)continue;
   if(!node||!q||k?.parent!==id||!eligible(k)||age>=1870){
    s.line.remove();clear(s.node,'struck');s.expired=true;continue
   }
   alive=true;
   if(age<340)continue;
   if(age<1330)paintLash(s.line,p,q,age);
   else s.line.remove();
   if(age>=910&&node!==s.node){
    s.node=node;
    node.querySelector('.effect').textContent=['SNAP!','YIKES!','ACK!'][q.i%3];
    node.classList.add('struck');
   }
  }
  if(alive)frame=requestAnimationFrame(run);else cancel();
 }
 frame=requestAnimationFrame(run);
}
function paintLash(line,p,q,age){
 // Unroll a loop from the parent's hand, hold the tip through impact,
 // then curl it back. Re-read the endpoints so live layout changes are safe.
 const wind=Math.min(1,(age-340)/570),back=Math.max(0,(age-1010)/320);
 const reach=wind*wind*(1-back*back),loop=Math.sin(Math.PI*(wind+back));
 const dir=q.x>=p.x?1:-1,x=p.x+dir*p.size*.32,y=p.y-p.size*.39;
 const dx=q.x-dir*q.size*.26-x,dy=q.y-q.size*.43-y;
 const endX=x+dx*reach+dir*46*loop,endY=y+dy*reach-46*loop;
 const lift=Math.min(116,Math.hypot(dx,dy)*.24)*reach;
 const mx=x+(endX-x)*.45+dir*28*loop,my=y+(endY-y)*.42-lift*.86;
 const d='M'+x+' '+y+' Q'+(x+dir*125*loop)+' '+(y-104*loop-lift*.58)+' '+mx+' '+my+
   ' Q'+(mx-dir*110*loop+(endX-mx)*.55)+' '+(my+(endY-my)*.1+42*loop)+' '+endX+' '+endY;
 line.style.display='';
 for(const path of line.querySelectorAll('path'))path.setAttribute('d',d);
 line.lastChild.setAttribute('cx',endX);line.lastChild.setAttribute('cy',endY);
}
function refresh(){
 $('#mode').innerHTML=icon(view==='map'?'list':'map');
 field.hidden=view!=='map';$('#roster').hidden=view==='map';
 if(data){counters();layout();dispatch()}
}
function motion(){
 document.body.classList.toggle('quiet',quiet);
 if(quiet){endDrills();paintLeashes(performance.now(),true)}
 if(quiet&&flying){flying.remove();flying=null}
 $('#motion').innerHTML=icon(quiet?'play':'pause');
 $('#motion').title=quiet?'Resume animation':'Pause animation';
 $('#motion').setAttribute('aria-label',$('#motion').title)
}
document.addEventListener('click',e=>{
 let btn=e.target.closest('button,[data-pair]');if(!btn)return;
 let d=btn.dataset;
 if(!data&&!['motion','characters','dismiss'].includes(btn.id)&&!dialog.open)return;
 if(d.copyId){copySession(btn);return}
 if(d.project!==undefined){setProject(d.project);return}
 if(d.focus){focusBase(d.focus);return}
 if(d.filter){focus='';stateFilter=d.filter;refresh();return}
 if(d.person){personDetail(d.person);return}
 if(d.channel||d.pair){historyFor(...(d.channel||d.pair).split(' '));return}
 if(d.provider){bookProvider=d.provider;book();return}
 if(d.skin){pick=d.skin;showSkin();return}
 switch(btn.id){
 case 'descriptions':
   showAssignments=!showAssignments;
   btn.setAttribute('aria-pressed',showAssignments?'true':'false');
   btn.title=showAssignments?'Return to live actions':'Show assignments on all characters';
   document.body.classList.toggle('assignments',showAssignments);
   if(view!=='map')view='map';
   refresh();break;
 case 'motion':quiet=!quiet;motion();break;
 case 'characters':book();break;
 case 'health':if(data)health();break;
 case 'bird':if(data)watchtower();break;
 case 'mode':view=view==='map'?'list':'map';refresh();break;
 case 'dismiss':dialog.close();break;
 case 'history':case 'all-msg':historyFor();break;
 case 'drill':drill();break;
 case 'rally':rally();break;
 case 'rail-open':document.body.classList.toggle(innerWidth>1100&&!multi?'maponly':'mobile-rail');break;
 case 'close-rail':document.body.classList.remove('mobile-rail');break;
 case 'find-live':$('#q').hidden=!$('#q').hidden;$('#q').value='';dispatch();if(!$('#q').hidden)$('#q').focus();break;
 case 'smaller':case 'larger':case 'zoom':
   zoom=btn.id==='zoom'?1:Math.max(.75,Math.min(1.6,zoom+(btn.id==='larger'?.15:-.15)));$('#zoom').textContent=Math.round(zoom*100)+'%';layout();break;
 }
});
$('#q').oninput=dispatch;
$('#filter').onchange=()=>{focus='';refresh()};
dialog.onclose=()=>{detail='';unpeek()};
dialog.addEventListener('click',e=>{if(e.target===dialog&&e.clientX<dialog.getBoundingClientRect().left)dialog.close()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){if(!dialog.open&&focus){focus='';refresh()}document.body.classList.remove('mobile-rail');unpeek()}});
function connected(live){
 $('#health').classList.toggle('online',live);$('#health span').textContent=live?'Live':closed?'Reconnecting':'Syncing';
 $('#health').title=live?'Live · connection details':'Showing last known state';
}
let received=performance.now(),seen=new Set(),lastModel='';
function incoming(payload,changed=false){
 const old=agents,first=!data||changed;
 snapshot=payload;
 projects=payload.projects||[{id:'',name:payload.project,count:payload.agents.length}];
 if(!data)currentProject=scopeFromURL();
 if(currentProject&&!projects.some(p=>p.id===currentProject))currentProject='';
 multi=!currentProject&&projects.length>1;
 const active=currentProject&&projects.find(p=>p.id===currentProject);
 const d=active?{...payload,project:active.name,worktrees:active.worktrees,agents:payload.agents.filter(a=>a.projectId===currentProject)}:payload;
 if(active){const ids=new Set(d.agents.map(a=>a.id));d.links=d.links.filter(([s,t])=>ids.has(s)&&ids.has(t))}
 projectMenu();
 received=performance.now();closed=false;data=d;connected(d.source==='live');

 agents=d.agents;updateTeams();

 agents.forEach(a=>{a.characterOverride=localStorage.getItem('hq-skin-'+a.id)||''});
 const model=JSON.stringify([d.agents,d.links,projects.map(p=>[p.id,p.source,p.count]),currentProject]);
 if(model!==lastModel){
  lastModel=model;
  const previous=new Map(old.map(a=>[a.id,a]));
  let fresh=[];
  agents.forEach(a=>{
   for(const e of a.sent){
    if(!e.receipt&&!first&&!seen.has(e.id)&&e.at>=d.now-18&&e.to&&byId(e.to))fresh.push(e);
    seen.add(e.id)
   }
  });
  if(seen.size>2000)seen=new Set(agents.flatMap(a=>a.sent.map(e=>e.id)));
  refresh();
  for(const a of agents){
   const before=previous.get(a.id);
   if(!first&&!before){react(a.id,'join');toast(primaryName(a)+' joined · '+a.role)}
   else if(before&&concurrentInput(a)&&!needsInput(before))react(a.id,'panic',1300)
   else if(before&&before.state!==a.state)react(a.id,triggerFor(a,'resume'))
  }
  fresh.slice(0,4).forEach((e,i)=>setTimeout(()=>courier(e),i*400));
  if(detail&&byId(detail)&&!document.activeElement?.closest('.session-copy')&&document.activeElement?.id!=='assign'&&!getSelection()?.toString())personDetail(detail,true);
  if(highlight&&!byId(highlight))unpeek();
  if(highlight&&byId(highlight)&&!peek.matches(':hover')&&!peek.contains(document.activeElement)){const a=byId(highlight);peek.innerHTML=summary(a)+subagentRoster(a)+lastTwo(a)}
  if(!first&&old.length>agents.length){
   const departed=old.filter(a=>!byId(a.id));
   const ended=departed.filter(a=>byId(a.parent)?.recentSubagents?.some(r=>r.name===a.name));
   toast(ended.length?ended.map(a=>a.name+'’s run under '+byId(a.parent).name+' ended').join(' · '):'Session left the map')
  }
  if(previous.has(detail)&&!byId(detail))dialog.close()
 }
 bird()
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)endDrills()});
const stream=new EventSource('/events');
stream.onmessage=e=>incoming(JSON.parse(e.data));
stream.onerror=()=>{closed=true;connected(false)};
motion();
new ResizeObserver(()=>{unpeek();layout()}).observe(stage);
let tick=0;
setInterval(()=>{
 if(document.hidden)return;
 $$('time[data-at]').forEach(t=>t.textContent=elapsed(+t.dataset.at));
 if(!agents.length||quiet||view!=='map'||dialog.open)return;
 tick++;
 if(tick%7===0){const pool=agents.filter(a=>matches(a)&&a.state!=='idle');if(pool.length){const a=pool[Math.floor(tick/7)%pool.length];react(a.id,triggerFor(a))}}
 if(tick%7===3)drill(false);
 if(tick%7===6)rally(false)
},1000);
function frame(t){if(!quiet&&boardW>1){animateWorld(t);paintLeashes(t)}requestAnimationFrame(frame)}
requestAnimationFrame(frame);
