// Fire, glints on the river and fireflies are in world coordinates, so they
// pan with the ground and remain anchored when the camera zooms.
let terrainContext,worldTime=0,lastDraw=0;
const fires=[[.056,.179],[.153,.163],[.443,.265],[.544,.257],[.437,.619],[.54,.612],[.788,.127],[.866,.74],[.134,.73]];
const dust=Array.from({length:75},(_,i)=>[Math.random(),Math.random(),Math.random()*6.28,Math.random()+.5]);
function paintWorld(w,h){
 const surface=$('#atmos'),dpr=Math.min(1.75,devicePixelRatio||1);
 surface.width=w*dpr;surface.height=h*dpr;terrainContext=surface.getContext('2d');
 terrainContext.setTransform(dpr,0,0,dpr,0,0);
 animateWorld(performance.now(),true);
}
function animateWorld(t,force=false){
 const c=terrainContext,w=boardW,h=boardH;
 if(!c||!force&&(quiet||paused||view!=='map'||document.hidden||t-lastDraw<45))return;
 worldTime+=Math.min(80,t-lastDraw)*.001;lastDraw=t;
 const z=worldTime;
 c.clearRect(0,0,w,h);c.save();c.globalCompositeOperation='lighter';
 for(const [i,[x,y]] of fires.entries()){
  const u=x*w,v=y*h,R=(15+Math.sin(z*7+i*12)*3+Math.cos(z*10)*2)*w/960;
  let g=c.createRadialGradient(u,v,0,u,v,R);
  g.addColorStop(0,'#fff39375');g.addColorStop(.32,'#ff9a112c');g.addColorStop(1,'#f1820000');
  c.fillStyle=g;c.fillRect(u-R,v-R,R*2,R*2);
  for(let j=0;j<4;j++){
   const f=(z*(.46+j*.09)+j*.23+i*.17)%1;
   c.fillStyle='rgba(255,185,55,'+(.92-f*.91)+')';c.beginPath();c.arc(u+Math.sin(z*3+j*8+i)*4*f,v-f*23,1.1-f*.7,0,Math.PI*2);c.fill();
  }
 }
 for(const [u,v,p,s] of dust){
  const q=.5+.5*Math.sin(p+z*s*2);
  if(q<.25)continue;
  c.fillStyle='rgba(240,255,114,'+(.62*q)+')';c.beginPath();c.arc(w*u+Math.sin(z*s+p)*9,h*v+Math.cos(p+z*.63)*6,q*1.5,0,Math.PI*2);c.fill();
 }
 for(let n=0;n<70;n++){
  const f=(n*.3685+z*.035)%1;
  if(f>.235&&f<.34||f>.61&&f<.7)continue;
  const x=w*(.488+Math.sin(f*15)*.017+.014*Math.cos(63*n));
  c.globalAlpha=(.5+.5*Math.cos(z*2+n))* .40;c.fillStyle='#72faff';
  c.fillRect(x,f*h,2+n%5,1);
 }
 c.restore();
}
