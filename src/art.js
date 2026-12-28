// The two transparent atlases are embedded once. Each view uses a native
// image tile, including the large portraits and small activity feed icons.
const palettes={tess:'#deafff',
 atlas:'#dfc2ff',pixel:'#cdb2ff',vera:'#ffbfad',forge:'#ffa090',
 bolt:'#9eceff',sage:'#b8ef8d',echo:'#d8b8ff',rook:'#84edcf'
};
// Stable character IDs are independent of roles, providers and reporting lines.
// The future monitor may supply characterId; a manual choice takes precedence.
const library=[
 ['tester','Tester','Alchemist','qa,quality assurance,test engineer,sdet','Runs test cases','Fills a vial, checks the result, then stamps a pass or flags a failure.','Testing the build','Running edge cases','Retesting fixes','A fresh set of test cases is ready.','test'],
 ['reviewer','Reviewer','Inspector','code reviewer,peer reviewer,auditor','Checks changes','Marks checklist items one by one and seals the review.','Checking the diff','Verifying sources','Reading findings','I’ll review the changes and flag anything that needs attention.','review'],
 ['team-lead','Team Lead','Marshal','lead,outcome lead,team leader','Directs the team','Raises a standard and signals the next assignment with a burst of light.','Assigning work','Reading updates','Checking priorities','I’m coordinating the next round of work.','lead'],
 ['designer','Designer','Painter','ux,ui,product designer,design','Designs interfaces','Swipes a paintbrush across a canvas and compares three color swatches.','Sketching the layout','Comparing colors','Testing text size','I’m checking the design at different screen sizes.','design'],
 ['integrator','Integrator','Mechanic','integration,release manager,merger','Integrates changes','Brings two branches together and locks the merge with a turning wrench.','Comparing branches','Checking builds','Preparing a merge','I’m checking the two branches before integration.','integrate'],
 ['engineer','Engineer','Builder','developer,coder,implementer,programmer,software engineer,backend,frontend','Writes code','Types into a floating terminal and runs the build.','Reading the code','Writing changes','Running the build','I’m tracing the implementation and preparing a patch.','code'],
 ['researcher','Researcher','Pathfinder','research,investigator,explorer','Finds sources','Sweeps a lens over the terrain and locks onto a new source.','Reading references','Finding sources','Checking citations','I’ll compare sources and report what I find.','scope'],
 ['writer','Writer','Scribe','technical writer,documentation,docs,copywriter','Writes documentation','Fills a scroll with a moving quill and starts another page.','Drafting a guide','Checking headings','Editing examples','I’m drafting notes on the current changes.','custom'],
 ['security','Security','Sentinel','security reviewer,security engineer,guard','Checks safeguards','Scans a shield from top to bottom and snaps its lock shut.','Checking safeguards','Auditing settings','Verifying the fix','I’m reviewing the access controls.','scope'],
 ['analyst','Analyst','Surveyor','data analyst,metrics,evaluator','Compares results','Builds a bar chart and marks the strongest result.','Comparing metrics','Reading results','Plotting changes','I’m comparing the latest results with the baseline.','activity'],
 ['coordinator','Coordinator','Foreman','manager,dispatcher,orchestrator','Coordinates tasks','Directs work between stations with a whistle and signal rings.','Sorting tasks','Checking handoffs','Reading replies','I’m checking the dependencies for the next task.','map'],
 ['generalist','Generalist','Scout','assistant,helper,utility,other','Handles other tasks','Checks a spinning compass and picks a new direction.','Reading the brief','Checking progress','Preparing a handoff','I’m picking up the next available task.','custom']
].map(([id,role,name,aliases,job,behavior,a,b,c,message,icon])=>({id,role,name,aliases:aliases.split(','),job,behavior,work:[a,b,c],message,icon}));
const cast=Object.fromEntries(library.map(row=>[row.id,row]));
const normalize=value=>String(value||'').toLowerCase().replace(/[_-]+/g,' ').trim().replace(/\s+/g,' ');
function characterFor(agent){
 const selected=agent.characterOverride||agent.characterId;
 if(Object.hasOwn(cast,selected))return cast[selected];
 const role=normalize(agent.role),choices=library.flatMap(c=>[c.role,c.id,...c.aliases].map(k=>[normalize(k),c]));
 const exact=choices.find(([k])=>k===role);
 if(exact)return exact[1];
 const words=' '+role.replace(/[^a-z0-9]+/g,' ')+' ';
 return choices.sort((a,b)=>b[0].length-a[0].length).find(([k])=>words.includes(' '+k+' '))?.[1]||cast.generalist;
}
const roleDetails={
 tester:['Test vials, goggles or a scan lens','Bubbles rise before a pass or retry stamp appears'],
 reviewer:['Clipboard, monocle or holographic tablet','Check marks appear in sequence'],
 'team-lead':['Royal cape, gold crown and scepter','Signals the team with a waving standard'],
 designer:['Beret, brush and pigment palette','Paints swatches and checks contrast'],
 integrator:['Construction helmet and wrench','Turns a tool across a merge diagram'],
 engineer:['Goggles and plans or a portable terminal','Types into a command prompt'],
 researcher:['Telescope or scanning lens','Scans a document from edge to edge'],
 writer:['Quill, book and scroll','Writes several lines and turns the page'],
 security:['Plumed helmet and padlock shield','Sweeps a security scanner over the shield'],
 analyst:['Measuring tools and bar chart','Plots three animated columns'],
 coordinator:['Signal rings and a whistle or a lookout scope','Sends pulsing signals'],
 generalist:['Utility belt and compass','Finds a heading with a rotating needle']
};
const characterCatalog={
 schemaVersion:1,selectorField:'characterId',fallback:'generalist',
 selection:'Use the work the agent performs. Select the matching ID or omit it for role matching. Never infer a job from a team, a provider or a parent. The UI preserves the original role.',
 example:{role:'Tester',provider:'Codex',parent:'bolt',characterId:'tester'},
 entries:library.map(({id,role,name,aliases,job,behavior,work})=>({id,role,name,aliases,job,appearance:roleDetails[id][0],animation:roleDetails[id][1],behavior,work}))
};
// For each character: a Codex drone, a Claude imp and a Release-team variant.
const wardrobe={
 'team-lead':['officers00','goblins00','goblins01'],designer:['officers10','goblins10','jobs01'],
 integrator:['officers01','guard10','goblins11'],engineer:['officers11','newbies00','jobs11'],
 tester:['machines10','jobs00','guard01'],reviewer:['machines01','jobs10','guard11'],
 researcher:['machines11','newbies11','newbies11'],writer:['spares10','newbies10','newbies10'],
 security:['spares00','guard00','guard00'],analyst:['spares01','newbies00','newbies00'],
 coordinator:['machines00','newbies11','newbies11'],generalist:['spares11','newbies01','newbies01']
};
function getLook(a){
 const role=characterFor(a).id;
 if(a.id&&a.provider==='Codex'&&children(a).length&&!a.characterOverride&&role==='engineer')return 'machines00';
 return wardrobe[role][a.provider==='Codex'?0:a.team&&heraldry.get(a.team)%2?2:1];
}
function lookClass(look){return look.slice(0,-2)+' at-'+look.slice(-2)}
const identities=Object.create(null);
function actorById(id){return agents?.find(a=>a.id===id)||identities[id]}
function sprite(id,portrait=false){
 const a=typeof id==='object'?id:actorById(id);if(!a)return '';
 const look=getLook(a),base='figure '+lookClass(look);
 const fixed=look==='goblins11'&&!portrait&&a.state==='waiting';
 const relaxed=fixed?'<span class="rig figure-forge" aria-hidden="true"><i class="'+base+' torso"></i><i class="'+base+' fore-arm"></i><i class="'+base+' wrench-arm"></i></span>':'<span aria-hidden="true" class="'+base+'"></span>';
 const alternate=look.startsWith('machines')?'surge':look.startsWith('goblins')?'react':'';
 return '<span class="pose">'+relaxed+'</span>'+(!portrait&&alternate?'<span aria-hidden="true" class="alt-pose figure '+alternate+' at-'+look.slice(-2)+'"></span>':'');
}
const avatar=id=>'<span class="avatar">'+sprite(id,true)+'</span>';
// Each class has a small animated prop. These are independent of chat delivery.
function jobGlyph(id){
 const paths={
  tester:'<path d="M13 4h14M16 4v11L7 31q-1 4 4 4h18q5 0 4-4l-9-16V4" fill="#22354b" stroke="#ddfcff"/><path d="m14 21-5 10q0 2 3 2h16q3 0 3-2l-5-10Z" fill="#7bfb39" stroke="none"/><g fill="#efffaf" stroke="none"><circle class="foam" cx="16" cy="29" r="2.5"/><circle class="foam second" cx="23" cy="26" r="2"/><circle class="foam third" cx="20" cy="22" r="2.5"/></g><path class="test-ok" d="M22 25l5 6 10-13" stroke="#06432b" stroke-width="5"/><path class="test-ok" d="M22 25l5 6 10-13" stroke="#eeffb9"/>',
  reviewer:'<rect x="7" y="5" width="26" height="31" rx="3" fill="#f9edbe" stroke="#815331"/><rect x="14" y="3" width="12" height="5" rx="2" fill="#daae5f" stroke="#674630"/><path stroke="#835b3c" d="M21 15h7m-7 7h7m-7 7h7"/><g stroke="#007647"><path class="write" d="m10 14 3 3 5-6"/><path class="write second" d="m10 21 3 3 5-6"/><path class="write third" d="m10 28 3 3 5-6"/></g>',
  'team-lead':'<path d="M10 35V5" stroke="#ffd26c"/><circle cx="10" cy="4" r="2.7" fill="#fff3be"/><g class="rally"><path d="M11 7q6-4 12 0t12-1l-3 8 3 7q-6 5-13 1t-11-1z" fill="var(--kit)" stroke="#ffda86"/><path fill="#ffda86" d="m21 10 1.4 3 3.6.3-2.7 2.4.8 3.4-3.1-1.8-3.1 1.8.8-3.4-2.7-2.4 3.6-.3Z" stroke="none"/></g>',
  designer:'<rect x="3" y="7" width="33" height="28" rx="5" fill="#fff4d9" stroke="#66324f"/><g stroke-width="5"><path class="write" d="M10 15h20" stroke="#f46893"/><path class="write second" d="M10 22h15" stroke="#578bf3"/><path class="write third" d="M10 29h10" stroke="#24c390"/></g><path class="brush" d="m22 21 11-17 4 4-13 15-6 2Z" fill="#ffb748" stroke="#4d2c2d"/>',
  integrator:'<path d="M7 6v9q0 6 6 6h14q6 0 6-6V6M20 21v13" stroke="#fbdd9d"/><circle cx="7" cy="6" r="4" fill="#ff9772"/><circle cx="33" cy="6" r="4" fill="#64e0c5"/><circle cx="20" cy="34" r="3" fill="#fdc646"/><g class="tool"><path d="M9 33 24 18a9 9 0 0 1 9-13l-5 6 3 4 6-5a9 9 0 0 1-11 11L12 36Z" fill="#f0f9ff" stroke="#425679"/></g>',
  engineer:'<rect x="2" y="5" width="36" height="30" rx="4" fill="#0a253a" stroke="#9bdfff"/><path d="M4 12h32" stroke="#589dcb"/><path class="write" d="m8 17 5 4-5 4" stroke="#91fff2"/><path class="write second" d="M17 21h8" stroke="#fff"/><path class="cursor" d="M26 27h6" stroke="#65ffbf"/>',
  researcher:'<path d="M6 7h26v27H6z" fill="#e9c794" stroke="#a85d2d"/><path d="M10 12h14M10 19h18M10 26h15" stroke="#814b29"/><g class="scope"><circle cx="19" cy="18" r="10" fill="#87fbf2b3" stroke="#fdffeb"/><path d="m26 26 9 9" stroke-width="6" stroke="#e5ae60"/></g>',
  writer:'<path d="M8 6h23L28 34H5Z" fill="#fff2c3" stroke="#ad7f51"/><path class="write" d="M12 15h13M11 21h14M10 27h10" stroke="#614935"/><path class="brush" d="M15 31Q18 5 36 4L32 15 26 18 28 20Z" fill="#ffe4ad" stroke="#825344"/>',
  security:'<path d="M20 3 5 9v10q0 12 15 18 15-6 15-18V9Z" fill="#154671" stroke="#ebc25a"/><path d="M15 20v-5a5 5 0 1 1 10 0v5" stroke="#fff"/><rect x="13" y="19" width="14" height="10" rx="2" fill="#f5cb72"/><path class="scanbar" d="M3 20h34" stroke="#91fff3"/>',
  analyst:'<path d="M5 5v30h32" stroke="#e4ecff"/><g stroke-width="7"><path class="growth" d="M12 30V20" stroke="#ffbe4f"/><path class="growth second" d="M21 30V14" stroke="#83dfed"/><path class="growth third" d="M30 30V6" stroke="#7bfea6"/></g>',
  coordinator:'<path class="rings" d="M11 8a17 17 0 0 0 0 24M29 8a17 17 0 0 1 0 24M13 13a10 10 0 0 0 0 14m14-14a10 10 0 0 1 0 14" stroke="#9be8ff"/><circle cx="20" cy="19" r="5" fill="#fff07c"/><path d="M20 24v10" stroke="#fff07c"/>',
  generalist:'<circle cx="20" cy="20" r="16" fill="#263c55" stroke="#ffda75"/><g class="needle"><path d="M20 6l5 14H15Z" fill="#ff7754"/><path d="M20 34l-5-14h10Z" fill="#e6f6ff"/></g>'
 };
 return '<svg class="job-prop" aria-hidden="true" viewBox="0 0 40 40" fill="none" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">'+paths[id]+'</svg>';
}
const crown='<svg aria-hidden="true" class="gold-crown" viewBox="0 0 32 24"><path fill="#ffe498" d="M2 5 10 11 16 1 22 11 30 5 26 19H6Z"/><path fill="#ffb537" d="M6 16 16 12 26 16 26 19H6ZM6 21h20v2H6z"/><circle cx="2" cy="5" r="2" fill="#fff5ca"/><circle cx="16" cy="2" r="2" fill="#fff5ca"/><circle cx="30" cy="5" r="2" fill="#fff5ca"/></svg>';
const shields={
 findings:'<path d="M4 3h22v14l-11 9L4 17z" fill="#883fc3" stroke="#f1c578" stroke-width="1.7"/><path fill="#ffdf76" d="M16 5 9 15h5l-2 8 9-12h-5l3-6z"/>',
 release:'<path d="M4 3h22v14l-11 9L4 17z" fill="#b13836" stroke="#f6b272" stroke-width="1.7"/><path d="m9 8 6 4 6-4M9 14l6 4 6-4" stroke="#fff4cc" stroke-width="2.8" fill="none"/>',
 workshop:'<path d="M4 3h22v14l-11 9L4 17z" fill="#275487" stroke="#74d6fc" stroke-width="1.7"/><path fill="#dbf8ff" d="M15 5 9 14l6 8 6-8z"/><path fill="#2e96e7" d="m15 9-2 6 2 4 3-5z"/>',
 watch:'<path d="M4 3h22v14l-11 9L4 17z" fill="#145a53" stroke="#85d9be" stroke-width="1.7"/><path fill="#eaffdc" d="m15 5 2 6 6 2-6 2-2 6-2-6-6-2 6-2z"/>'
};
const shield=z=>'<svg class="crest" viewBox="0 0 30 28" aria-hidden="true">'+shields[z]+'</svg>';
