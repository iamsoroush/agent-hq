"""AgentHQ, a user-local passive session monitor for a set of selected projects and their worktrees."""
import asyncio,contextlib,json,os,time,subprocess,ipaddress,sys,signal
from pathlib import Path
from aiohttp import web
import secrets
import observe
from host import LINUX, WINDOWS
if LINUX:
    from inotify_simple import INotify, flags
from types import SimpleNamespace
from monitor import ROOT,Simorgh,safe,ROLES
from observe import Discovery,CDX,key
from state import Store,Board
SRC=ROOT/'src'
os.umask(0o077)
def owned_client(peer,local):
    """Authorize the connecting Linux user on this host, including its own tailnet IP."""
    def endpoint(ip,port,ipv6):
        packed=ipaddress.ip_address(ip).packed
        if ipv6 and len(packed)==4:packed=b'\0'*10+b'\xff\xff'+packed
        addr=''.join(packed[i:i+4][::-1].hex().upper() for i in range(0,len(packed),4))
        return f'{addr}:{port:04X}'
    for ipv6 in (False,True):
        a,b=endpoint(*peer[:2],ipv6),endpoint(*local[:2],ipv6)
        try:
            with open('/proc/net/tcp'+('6' if ipv6 else '')) as rows:
                for line in rows:
                    f=line.split()
                    if f[1]==a and f[2]==b and f[3]=='01':return int(f[7])==os.getuid()
        except (OSError,ValueError,IndexError):pass
    return False

class Project:
    def __init__(self,root,db,request_inboxes=False):
        self.path=root
        self.title=root.name.replace('-',' ').replace('_',' ').title()
        self.reader=Discovery(root,request_inboxes=request_inboxes)
        self.board=Board(db,root,describe=True)
        self.uid=self.board.project
        self.status='discovering'

    def read(self,available):
        sessions=self.reader.discover(available)
        for session in sessions.values():
            session['branch']=self.reader.branches.get(self.reader.root(session['cwd']),'')
        return sessions

    def info(self):
        return dict(id=self.uid,name=self.title,source=self.status,worktrees=len(self.reader.roots),
                    updated=self.board.last,count=len(self.board.agents))

class Service:
    def __init__(self,cfg):
        self.cfg=cfg
        # /proc/net/tcp gives Linux a same-user check. Elsewhere issue a
        # fresh per-run capability instead of trusting all loopback clients.
        self.access=None if LINUX else secrets.token_urlsafe(32)
        self.cookie_name='agent_hq_'+str(cfg.port)
        self.db=Store(ROOT/'hq.sqlite')
        paths=list(dict.fromkeys(Path(p).resolve() for p in (getattr(cfg,'projects',None) or [cfg.project])))
        self.projects=[Project(path,self.db,str(path)==getattr(cfg,'request_project',None)) for path in paths]
        self.clients=set()
        self.trigger=asyncio.Event()
        self.rename_event=False
        self.monitor=Simorgh(cfg,self.db,self.publish)
        self.monitor.hkey+='.'+'.'.join(sorted(p.uid for p in self.projects))
        self.monitor.thread=self.db.get(self.monitor.hkey)
        self.monitor.model=self.db.get('model.'+self.monitor.hkey,cfg.model)
        self.started=time.time()
        self.old=None
        self.status='discovering'
        self.revision=0
        self.watch={}
        self.valid={}
        self.auto=cfg.auto
        for p in self.projects:p.board.describe=self.auto
        self.last_manual=0
        self.count=0
        self.attention=''
    def roster(self):
        return [a for p in self.projects for a in p.board.agents]
    def snapshot(self):
        projects=[p.info() for p in self.projects]
        return dict(project=projects[0]['name'] if len(projects)==1 else 'All projects',projects=projects,
          worktrees=sum(p['worktrees'] for p in projects),source=self.status,revision=self.revision,
          observations=self.count,agents=self.roster(),links=[pair for p in self.projects for pair in p.board.links],
          monitor=dict(**self.monitor.status(),pending=sum(len(p.board.jobs) for p in self.projects) if self.auto else 0,automatic=self.auto),
          started=self.started,updated=max(p.board.last for p in self.projects),now=time.time(),warning=self.attention)
    def publish(self):
        self.revision+=1
        for c in self.clients:c.set()
    def on_fs(self):
        # The Codex root is watched for atomic index replacements, never for
        # ordinary database or log activity. Renames do not queue a model turn.
        for event in self.inotify.read(timeout=0):
            if event.wd==self.watch.get(CDX.resolve()) and event.name!='session_index.jsonl':continue
            if (event.name in ('session_index.jsonl','custom-title.json') or event.name.endswith('.json') and event.name[:-5].isdecimal()):
                self.rename_event=True
            if flags.IGNORED in flags.from_mask(event.mask):
                self.watch={p:wd for p,wd in self.watch.items() if wd!=event.wd}
            self.trigger.set()
    def refresh_watches(self):
        want=set().union(*(p.reader.watches for p in self.projects))
        for target in set(self.watch)-want:
            with contextlib.suppress(OSError):self.inotify.rm_watch(self.watch[target])
            self.watch.pop(target)
        for target in want-set(self.watch):
            with contextlib.suppress(OSError):
                self.watch[target]=self.inotify.add_watch(str(target),flags.MODIFY|flags.CREATE|flags.DELETE|flags.MOVED_TO|flags.MOVED_FROM|flags.DELETE_SELF|flags.MOVE_SELF)
    async def observe(self):
        self.inotify=None
        loop=asyncio.get_running_loop()
        if LINUX:
            try:
                self.inotify=INotify(nonblocking=True)
                loop.add_reader(self.inotify.fd,self.on_fs)
            except OSError:
                if self.inotify:self.inotify.close()
                self.inotify=None
        try:
            while True:
                self.trigger.clear()
                self.rename_event=False
                try:
                    available=await asyncio.to_thread(lambda:tuple(observe.processes()))
                    results=await asyncio.gather(*(asyncio.to_thread(p.read,available) for p in self.projects),return_exceptions=True)
                    if self.inotify:self.refresh_watches()
                    observed_at=time.time()
                    claimed=set()
                    reserved=set()
                    for p,items in zip(self.projects,results):
                        if isinstance(items,Exception):
                            p.status='retrying'
                            print('Observation retry:',p.title,type(items).__name__,flush=True)
                            continue
                        own={sid:a for sid,a in items.items() if sid not in claimed}
                        claimed.update(own)
                        if not p.board.last:p.board.boot=observed_at
                        p.board.update(own,now=observed_at,reserved=reserved)
                        p.status='live'
                        for a in p.board.agents:
                            a.update(projectId=p.uid,projectName=p.title)
                        for e in p.board.events:e['projectId']=p.uid
                        for job in p.board.jobs.values():job['row']['project']=p.title
                    diff=sum(p.reader.count for p in self.projects)
                    if self.old is not None:self.count+=max(0,diff-self.previous)
                    self.previous=diff
                    fp=([(p.status,p.board.agents,p.board.links,len(p.board.jobs),len(p.reader.roots)) for p in self.projects],self.count)
                    next_status='live' if all(p.status=='live' for p in self.projects) else 'partial'
                    changed=fp!=self.old or self.status!=next_status
                    self.status=next_status
                    self.old=fp
                    if changed:self.publish()
                except Exception as e:
                    print('Discovery retry:',type(e).__name__,file=sys.stderr,flush=True)
                    self.status='retrying';self.publish()
                try:await asyncio.wait_for(self.trigger.wait(),4 if self.inotify else .75)
                except TimeoutError:pass
                await asyncio.sleep(.035 if self.rename_event else .36)
        finally:
            if self.inotify:
                loop.remove_reader(self.inotify.fd)
                self.inotify.close()
    async def auto_loop(self):
        while True:
            await asyncio.sleep(3)
            if not self.auto or self.status not in ('live','partial') or self.monitor.phase!='sleeping' or self.monitor.lock.locked():continue
            # Coalesce lifecycle assessments and eligible idle checks across projects.
            eligible={k:v for p in self.projects if p.status=='live' for k,v in p.board.due().items()}
            batch=dict(sorted(eligible.items(),key=lambda kv:(kv[1]['kind']=='pause',kv[1]['due']))[:24])
            if not batch:continue
            try:
                r=await self.monitor.ask(dict(operation='classify',records=[v['row'] for v in batch.values()]),targets=list({v['agent'] for v in batch.values()}))
            except RuntimeError:
                r={}
            for p in self.projects:
                p.board.apply(batch,r)
            self.trigger.set()
    async def ask(self,req):
        if req.content_type!='application/json' or req.headers.get('X-AgentHQ')!='owner':raise web.HTTPForbidden()
        if self.monitor.phase!='sleeping' or self.monitor.lock.locked() or time.time()<self.last_manual+4:
            return web.json_response({'error':'Simorgh is busy or offline. Try again shortly.'},status=409)
        try:
            payload=await req.json()
            question=safe(payload.get('question',''),800)
            scope=payload.get('project') or ''
            if scope and scope not in {p.uid for p in self.projects}:raise web.HTTPBadRequest()
        except Exception:raise web.HTTPBadRequest()
        if not question:raise web.HTTPBadRequest()
        self.last_manual=time.time()
        rows=[]
        for a in [x for x in self.roster() if not scope or x['projectId']==scope][:60]:
            rows.append(dict(project=a['projectName'],assignment=a['purpose'],id=a['id'],name=a['name'],label=a['label'],role=a['role'],state=a['state'],reason=a['reason'],activity=a['summary'],parent=a['parent'],team=a['team'],
               needsInput=a['needsInput'],questions=[safe(q['title'],360) for q in a['questions'][:4]],
               messages=[{'to':e['to'] or e['dest'],'text':safe(e['text'],460)} for e in a['sent']]))
        try:
            result=await self.monitor.ask(dict(operation='ask',question=question,records=rows))
            return web.json_response({'answer':safe(result.get('answer'),5000) or 'No conclusive answer.'})
        except RuntimeError:
            return web.json_response({'error':self.monitor.error or 'Simorgh could not answer.'},status=503)
    async def stream(self,req):
        if len(self.clients)>=24:raise web.HTTPTooManyRequests()
        event=asyncio.Event();self.clients.add(event)
        res=web.StreamResponse(headers={'Content-Type':'text/event-stream','Cache-Control':'private, no-store','X-Accel-Buffering':'no'})
        try:
            await res.prepare(req)
            since=time.time()
            while True:
                event.clear()
                await res.write(('data: '+json.dumps(self.snapshot(),ensure_ascii=False)+'\n\n').encode())
                try:await asyncio.wait_for(event.wait(),18)
                except TimeoutError:pass
                if time.time()-since>120:
                    if not await self.allowed(req):break
                    since=time.time()
        except (ConnectionError,RuntimeError):pass
        finally:self.clients.discard(event)
        return res
    def local_url(self):
        url=f'http://127.0.0.1:{self.cfg.port}/'
        return url+'connect/'+self.access if self.access else url

    async def connect(self,req):
        if req.remote!='127.0.0.1':raise web.HTTPForbidden()
        target=web.HTTPSeeOther(location='/')
        target.set_cookie(self.cookie_name,self.access,httponly=True,samesite='Strict')
        target.headers.update({'Cache-Control':'no-store','Referrer-Policy':'no-referrer'})
        raise target

    async def allowed(self,req):
        remote=req.remote
        if remote and remote in ('127.0.0.1',self.tail):
            if self.access:
                credential=req.match_info.get('access',req.cookies.get(self.cookie_name,''))
                return secrets.compare_digest(credential.encode(),self.access.encode())
            conn=req.transport
            if not conn:return False
            return await asyncio.to_thread(owned_client,conn.get_extra_info('peername'),conn.get_extra_info('sockname'))
        if not self.tail or not remote:return False
        if self.valid.get(remote,0)>time.monotonic():return True
        try:
            ipaddress.ip_address(remote)
            who=await asyncio.to_thread(get_tail,['whois','--json',remote])
            if who['UserProfile']['ID']!=self.owner or who.get('Node',{}).get('Tags'):return False
            self.valid[remote]=time.monotonic()+45
            return True
        except Exception:return False
    @web.middleware
    async def guard(self,req,handler):
        host=req.headers.get('Host','')
        if host not in self.hosts or not await self.allowed(req):raise web.HTTPForbidden()
        origin=req.headers.get('Origin')
        if (origin and origin!='http://'+host) or req.headers.get('Sec-Fetch-Site')=='cross-site' and req.path not in ('/','/demo'):raise web.HTTPForbidden()
        if req.method=='POST' and origin!='http://'+host:raise web.HTTPForbidden()
        out=await handler(req)
        if not out.prepared:
            out.headers['X-Content-Type-Options']='nosniff'
            out.headers['X-Frame-Options']='DENY'
            out.headers['Referrer-Policy']='no-referrer'
            out.headers['Cache-Control']='private, no-store'
            if req.path!='/demo':
                out.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self' data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"
        return out
    async def data(self,req):return web.json_response(self.snapshot())
    async def history(self,req):
        scope=req.query.get('project')
        rows=[e for p in self.projects if not scope or p.uid==scope for e in p.board.events]
        return web.json_response(sorted(rows,key=lambda e:-e['at']))
    async def assets(self,req):
        return web.FileResponse(self.paths[req.path])
    async def run(self):
        app=web.Application(middlewares=[self.guard],client_max_size=6000)
        self.paths={'/':SRC/'live.html','/demo':ROOT/'demo.html',**{'/'+s:SRC/s for s in ['live.css','live.js','art.js','world.js','theme.css','characters.json']}}
        for path in self.paths:app.router.add_get(path,self.assets)
        if self.access:app.router.add_get('/connect/{access}',self.connect)
        app.router.add_get('/api/state',self.data)
        app.router.add_get('/api/history',self.history)
        app.router.add_get('/events',self.stream)
        app.router.add_post('/api/ask',self.ask)
        runner=web.AppRunner(app,access_log=None,shutdown_timeout=1)
        await runner.setup()
        self.tail=None
        if self.cfg.tailscale:
            try:
                own=get_tail(['status','--json'])['Self']
                ip=next(x for x in own['TailscaleIPs'] if ':' not in x)
                self.owner=own['UserID']
                if self.owner and not own.get('Tags'):self.tail=ip
            except Exception:print('Tailscale unavailable. Listening on loopback only.',flush=True)
        self.hosts={f'{ip}:{self.cfg.port}' for ip in ('127.0.0.1','localhost',self.tail) if ip}
        await web.TCPSite(runner,'127.0.0.1',self.cfg.port).start()
        if self.tail:
            try:await web.TCPSite(runner,self.tail,self.cfg.port).start()
            except OSError:self.tail=None;print('Private network address unavailable.',flush=True)
        print('Open AgentHQ:',self.local_url(),flush=True)
        if self.tail:print(f'Tailscale: http://{self.tail}:{self.cfg.port}/',flush=True)
        active=[asyncio.create_task(f()) for f in [self.observe,self.auto_loop,self.monitor.supervise]]
        finish=asyncio.Event()
        if not WINDOWS:
            for signum in (signal.SIGTERM,signal.SIGINT):
                asyncio.get_running_loop().add_signal_handler(signum,finish.set)
        try:await finish.wait()
        finally:
            if not WINDOWS:
                for signum in (signal.SIGTERM,signal.SIGINT):
                    asyncio.get_running_loop().remove_signal_handler(signum)
            for t in active:t.cancel()
            await asyncio.gather(*active,return_exceptions=True)
            await runner.cleanup()
            await self.monitor.stop()
            self.db.c.close()
def get_tail(args):
    return json.loads(subprocess.check_output(['tailscale',*args],timeout=3,stderr=subprocess.DEVNULL))
if __name__=='__main__':
    cfg=SimpleNamespace(**json.loads(Path(sys.argv[1]).read_text()))
    asyncio.run(Service(cfg).run())
