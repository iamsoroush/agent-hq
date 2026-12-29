import sqlite3,json,time,datetime,re
from observe import key,cleanlabel,short,ROOT,UUID
from judgments import Reviews,observe_state
from collections import Counter
POOL=json.loads((ROOT/'src/names.json').read_text(encoding='utf-8'))
STATES=('working','idle','waiting','blocked','done','error')
class Store:
    def __init__(self,path):
        self.c=sqlite3.connect(path,isolation_level=None)
        self.c.executescript("""
        CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE IF NOT EXISTS calls(t REAL, kind TEXT);
        CREATE TABLE IF NOT EXISTS links(project TEXT,a TEXT,b TEXT,at REAL,PRIMARY KEY(project,a,b));
        """)
        self.kv=dict(self.c.execute('select k,v from kv'))
        self.edges={(p,a,b):t for p,a,b,t in self.c.execute('select * from links')}
    def get(self,k,d=''):return self.kv.get(k,d)
    def put(self,k,v):
        if self.kv.get(k)==v:return
        self.c.execute('insert or replace into kv values(?,?)',(k,v));self.kv[k]=v
    def link(self,p,a,b,t):
        a,b=sorted([a,b])
        if self.edges.get((p,a,b),0)>=t:return
        self.edges[p,a,b]=t
        self.c.execute('insert or replace into links values(?,?,?,?)',(p,a,b,t))
    def call(self,kind):
        self.c.execute('insert into calls values(?,?)',(time.time(),kind))
    def totals(self,now):
        local=datetime.datetime.fromtimestamp(now)
        try:
            midnight=local.replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
        except (OSError,OverflowError):
            # Windows cannot round-trip local midnights near the Unix epoch.
            midnight=now-(local-datetime.datetime.combine(local.date(),datetime.time())).total_seconds()
        t,n,h,a,last=self.c.execute("select max(t),count(*) filter(where t>=?),count(*) filter(where kind='classify' and t>?),count(*) filter(where kind='classify' and t>=?),max(t) filter(where kind='classify') from calls",(midnight,now-3600,midnight)).fetchone()
        batches=self.c.execute("select count(*) from calls where kind='assignment' and t>=?",(midnight,)).fetchone()[0]
        return dict(last=t or 0,today=n,hour=h,auto=a,lastAuto=last or 0,assignmentBatches=batches)
    def session_name(self,uid,v):
        if v.get('provider')!='Codex':return v.get('session_name','')
        title=v.get('session_title','')
        if not title:return ''
        source=v.get('title_source')
        # Save only a fingerprint, so a rewritten index is recognized across restarts.
        current=key(title)
        last=self.get('codex-title.'+uid)
        if source is None and last:
            source=last[0]=='1' if last[1:]==current else True
        self.put('codex-title.'+uid,('1' if source else '0')+current)
        return title if source else ''
    def name(self,aid,used):
        saved=self.get('name.'+aid)
        if saved and saved.lower() not in used:return saved
        remaining=[n for n in POOL if n.lower() not in used]
        taken={v for k,v in self.kv.items() if k.startswith('name.')}
        choices=[n for n in remaining if n not in taken] or remaining
        name=choices[int(aid[1:6],16)%len(choices)] if choices else 'Arash '+aid[1:5]
        self.put('name.'+aid,name)
        return name

def received_messages(found,aliases):
    """Native delivery receipts include the actual opening brief of a named teammate."""
    incoming={}
    for sid,v in found.items():
        team=v.get('team')
        r=v.get('reader')
        if not team or not r or not v.get('team_ref'):continue
        target='team-lead' if v.get('lead') else v.get('label')
        seen=set()
        for event in [r.initial_delivery,*r.receipts]:
            if not event or event['eid'] in seen or event['team']!=v['team_ref'] or event['recipient']!=target:continue
            seen.add(event['eid'])
            sender=team if event['sender']=='team-lead' else aliases.get((team,event['sender']))
            if not sender or sender==sid or sender not in found:continue
            if event['at']+5<max(v.get('started') or 0,found[sender].get('started') or 0):continue
            incoming.setdefault(sender,[]).append(dict(target=sid,text=event['text'],at=event['at'],eid=event['eid'],receipt=True))
    return incoming

class Board:
    def __init__(self,db,project,describe=False):
        self.db=db
        self.project=key(str(project))
        self.describe=describe
        self.boot=time.time()
        self.agents=[]
        self.events=[]
        self.links=[]
        self.since={}
        self.reviews=Reviews(db)
        self.jobs=self.reviews.jobs
        self.last=0
    def update(self,found,now=None,reserved=None):
        now=now or time.time()
        agents=[];events=[];names=reserved if reserved is not None else set();aliases={};ids={};labels={}
        sessions={}
        for sid,v in found.items():
            uid=key(v['provider']+sid)
            ids[sid]=uid
            sessions[sid]=self.db.session_name(uid,v)
            label=cleanlabel(v.get('label'))
            labels[sid]=label
            for alias in [label,sessions[sid],sid,v.get('route'),'uds:'+v['socket'] if v.get('socket') else None]:
                if not alias:continue
                aliases[alias]=uid if alias not in aliases or aliases[alias]==uid else None
                if v.get('team'):aliases[(v['team'],alias)]=uid
        teamAliases={(v['team'],labels[sid]):sid for sid,v in found.items() if v.get('team') and labels[sid]}
        deliveries=received_messages(found,teamAliases)
        worker_counts=Counter(v['parent'] for v in found.values() if v.get('parent'))
        team_sizes=Counter(v['team'] for v in found.values() if v.get('team'))
        for sid,v in sorted(found.items(),key=lambda x:(not x[1].get('lead'),bool(x[1].get('parent')),x[1].get('started') or 0,x[0])):
            r=v.get('reader')
            label,uid=labels[sid],ids[sid]
            parent=ids.get(v.get('parent'));team=ids.get(v.get('team'))
            self.since.setdefault(uid,now)
            name=self.db.name(uid,names)
            names.add(name.lower())
            messages=list(r.out) if r else []
            if r and r.archive:
                for msg in r.archive.values():
                    if not any(m['target']==msg['target'] and (msg['file'] in m['text'] or abs(m['at']-msg['at'])<45) for m in r.out):
                        messages.append(msg)
                messages.sort(key=lambda m:m['at'])

            # History can recover a missing send. A receipt must never change
            # the sender's live state or fabricate another active delivery.
            latest=messages[-1] if messages else None
            for m in deliveries.get(sid,[]):
                if not any((aliases.get((v.get('team'),x['target'])) or aliases.get(x['target']))==ids[m['target']] and
                           x['text']==m['text'] and abs(m['at']-x['at'])<120 for x in messages):
                    messages.append(m)
            messages.sort(key=lambda x:x['at'])
            facts=observe_state(v,r,now)
            context=dict(v,direct_workers=worker_counts[sid],
                         other_team_members=max(0,team_sizes[v.get('team')]-1))
            assessment=self.reviews.plan(uid,context,r,label,sessions[sid],latest,messages,facts,now,self.describe)
            questions=list(r.pending_inputs.values()) if r else []
            sent=[]
            for ev in messages:
                raw=ev['target']
                to=parent if parent else 'user' if not raw else (team if team and raw=='team-lead' else aliases.get((v.get('team'),raw),aliases.get(raw)))
                if to==uid:to=None
                if to and to!='user':self.db.link(self.project,uid,to,ev['at'])
                dest=cleanlabel(raw) if not to else ''
                item=dict(id=ev['eid'],at=ev['at'],sender=uid,to=to,receipt=bool(ev.get('receipt')),dest=dest or ('Agent' if not to else ''),text=ev['text'])
                sent.append(item)
            events+=sent
            model=short(getattr(r,'model','') or v.get('model'),50)
            effort=short(getattr(r,'effort','') or v.get('effort'),14)
            touched=(r.at if r else 0) or v.get('started') or now
            # Application IDs and synthetic keys are never used for resuming sessions.
            session_id=sid if re.fullmatch(UUID,sid,re.I) else ''
            owner_sid=v.get('parent') or v.get('team') or ''
            parent_session_id=owner_sid if not session_id and re.fullmatch(UUID,owner_sid,re.I) else ''
            # History is metadata only. Ended workers never enter live counts
            # or Simorgh's assignment queue and never claim a new display name.
            recent=[dict(name=self.db.get('name.'+run['uid']),brief=run['brief'],endedAt=run['endedAt'])
                    for run in v.get('recent_runs',())]
            a=dict(id=uid,sessionId=session_id,ownerSessionId=parent_session_id,name=name,fa=POOL.get(name,''),label=sessions[sid],sessionName=sessions[sid],provider=v['provider'],model=model,effort=effort,
                **assessment,
                recentSubagents=recent,questions=questions,
                needsInput=not parent and (bool(questions) or assessment['state']=='waiting'),
                parent=parent,team=team,lead=bool(v.get('lead')),teamName=v.get('team_name','') if team else '',branch=v.get('branch',''),folder=Pathname(v['cwd']),pane=short(v.get('pane'),20),
                updated=touched,started=v.get('started') or 0,sent=sent[-2:][::-1])
            agents.append(a)
        self.reviews.prune(set(ids.values()))
        self.links=[[a,b] for (p,a,b),t in self.db.edges.items() if p==self.project and a in ids.values() and b in ids.values()]
        self.agents=agents
        self.events=sorted(events,key=lambda e:e['at'],reverse=True)[:400]
        self.last=now
        self.since={u:t for u,t in self.since.items() if u in ids.values()}
    def apply(self,batch,result):
        self.reviews.apply(batch,result)
    def due(self):
        return self.reviews.due()

def Pathname(folder):return str(folder).replace('\\','/').rstrip('/').split('/')[-1]
