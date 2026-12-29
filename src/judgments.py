"""Only Simorgh assigns roles and interprets the meaning of a completed reply."""
import json,time
from collections import deque
from observe import key,short
from monitor import safe,ROLES

def observe_state(v,r,now):
    """Immediately report direct evidence. Never infer task completion from prose."""
    parent=bool(v.get('parent'))
    status=v.get('status')
    if (r and r.question) or status in ('waiting_for_permission','permission','waiting_for_input','waiting_for_user','needs_input','permission_prompt'):
        return ('blocked' if parent else 'waiting','Needs parent' if parent else 'Needs input',
                (r.question if r else '') or 'A prompt is open in the terminal')
    if r and r.failure:return ('error','Session error','The CLI reported an error')
    if r and r.turn=='working' and (status!='idle' or r.at>v.get('statusAt',0)) and not (status=='shell' and now-r.at>300):
        return 'working',r.tool or 'Working','Live session activity'
    if status=='busy' and (not r or v.get('statusAt',0)>r.at):
        return 'working','Working','The CLI reports an active turn'
    if r and r.pending_inputs:
        return ('blocked' if parent else 'waiting','Needs parent' if parent else 'Needs input',
                'An unanswered question remains after the turn ended.')
    return ('idle','Available','No active turn observed') if r else ('idle','No transcript yet','Waiting for session data')

def excerpt(s,limit):
    return safe(short(s,limit),limit)

def review_context(v,r,label,session,latest,messages,actual):
    directions=list(getattr(r,'directions',[]))
    opening=list(getattr(r,'opening',[]))
    first=getattr(r,'assignment','')
    assignment=v.get('brief') or getattr(r,'initial_brief','') or first
    recent=getattr(r,'brief','')
    # Include earlier goals plus current owner directions, without sending raw logs.
    instructions=list(dict.fromkeys(s for s in [*opening[:3],*directions[-3:],recent] if s and s!=assignment))
    return dict(
        session=excerpt(session,80),title=excerpt(label,90),profile=excerpt(v.get('role'),70),
        teamLead=bool(v.get('lead')),teammate=bool(v.get('team') and not v.get('lead')),subagent=bool(v.get('parent')),
        directWorkers=v.get('direct_workers',0),otherTeamMembers=v.get('other_team_members',0),
        branch=excerpt(v.get('branch'),65),scope=excerpt(v.get('route'),60),
        assignment=excerpt(assignment,420),directions=[excerpt(s,210) for s in instructions],
        toolActivity=dict(r.skills.most_common(5)) if r else {},
        latestActivity=excerpt(r.tool,100) if r else '',
        recent=[excerpt(m['text'],160) for m in messages[-6:] if m is not latest and not m.get('receipt')][-2:],
        last=safe(latest['text'][-520:],520) if latest else '',
        recipient='parent' if v.get('parent') else 'peer' if latest and latest['target'] else 'owner',
        observedState=actual[0])

def lead_supported(context,result):
    """Check the model's provenance without assigning a role from keywords."""
    if context.get('teamLead'):return True
    appointment=result.get('leadAppointment')
    if not isinstance(appointment,str) or not 4<=len(appointment.strip())<=180:return False
    sources=[context.get(field,'') for field in ('session','profile','assignment')]
    sources.extend(context.get('directions',[]))
    return any(appointment.strip() in source for source in sources)


class Reviews:
    def __init__(self,db):
        self.db=db
        self.jobs={}
        self.life={}
        self.sequence=0

    def next_id(self,uid):
        self.sequence+=1
        return key(uid+'-'+str(self.sequence))

    def prune(self,active):
        for uid in self.life.keys()-active:del self.life[uid]
        for ticket,job in list(self.jobs.items()):
            if job['agent'] not in active:del self.jobs[ticket]

    def plan(self,uid,v,r,label,session,latest,messages,actual,now,enabled):
        # Work from session identity and provider events, never file mtimes.
        record=json.loads(self.db.get('assessment.'+uid,'{}'))
        cached_role=record.get('role')
        if cached_role not in ROLES:cached_role=None
        # A peer leaving changes the workspace immediately. Retain a verified
        # role between the monitor's scheduled reassessments.
        if cached_role=='team-lead' and not (v.get('lead') or record.get('leadVerified') or record.get('appointmentVerified')):
            cached_role=None
        purpose=record if record.get('text') else json.loads(self.db.get('purpose.'+uid,'{}'))
        marker=latest['eid'] if latest else ''
        stop=bool(marker and actual[0]=='idle' and r and r.final_id==marker)
        signature=(v.get('registry_pid'),v.get('proc_start'))
        new=uid not in self.life or self.life[uid]['signature']!=signature
        boundaries=list(getattr(r,'boundaries',()))
        epoch=getattr(r,'compaction','') or (self.life.get(uid) or record).get('epoch','initial')
        if new:
            for k,j in list(self.jobs.items()):
                if j['agent']==uid:del self.jobs[k]
            self.life[uid]=dict(signature=signature,seen=deque(boundaries,maxlen=256),epoch=epoch,
                                current=None,decision=None)
        life=self.life[uid]
        # Startup covers the most recent context. Never replay compact events from
        # historical transcripts. Multiple live boundaries each get a separate record.
        changes=[('start',epoch)] if new else []
        if not new:
            for item in boundaries:
                if item not in life['seen']:
                    changes.append(('compaction',item))
                    life['seen'].append(item)
        life['epoch']=epoch

        if enabled:
            for trigger,gen in changes:
                ticket=self.next_id(uid)
                life['current']=ticket
                self.jobs[ticket]=dict(agent=uid,epoch=gen,kind=trigger,due=now+5,attempt=0)

        current=life['current']
        pending=current in self.jobs
        decision=json.loads(self.db.get('interpretation.'+uid,'{}'))
        judged=(stop and decision.get('mark')==marker and decision.get('epoch')==epoch)
        if judged:
            value=decision['value']
            actual=(value,{'idle':'Available','blocked':'Waiting on dependency','waiting':'Needs your input','done':'Task complete'}[value],decision['reason'])
        if life['decision'] and (not stop or judged or pending or self.jobs.get(life['decision'],{}).get('mark')!=marker):
            self.jobs.pop(life['decision'],None)
            life['decision']=None
        if enabled and stop and not judged and not pending and not life['decision']:
            ticket=self.next_id(uid)
            life['decision']=ticket
            self.jobs[ticket]=dict(agent=uid,epoch=epoch,kind='pause',due=now+30,attempt=0)

        for ticket,job in self.jobs.items():
            if job['agent']!=uid:continue
            if ticket!=current and job.get('row') and job['kind']!='pause':continue
            ctx=review_context(v,r,label,session,latest,messages,actual)
            job['mark']=marker if stop else ''
            if job.get('correction'):ctx['correction']=job['correction']
            job['row']=dict(id=ticket,trigger=job['kind'],**ctx)
        if life['decision'] and not judged:
            actual=('idle','Review pending','Simorgh will check the last reply for a decision, dependency or completion.')
        return dict(
            role=ROLES[cached_role] if cached_role else ('Pending' if pending else 'Unassigned'),
            characterId=cached_role or 'generalist',roleSource='Simorgh' if cached_role else 'Pending' if pending else 'Unassigned',
            rolePending=pending,roleTrigger=record.get('trigger',''),roleAt=record.get('at',0),
            roleEvidence=(record.get('evidence') if cached_role else '') or ('Awaiting Simorgh’s assessment.' if pending else 'No Simorgh assessment available.'),
            purpose=purpose.get('text',''),describedAt=purpose.get('at',0),refreshing=pending,
            state=actual[0],summary=safe(actual[1],115),reason=safe(actual[2],260),
            stateSource='Simorgh' if judged else 'Observed',statePending=bool(life['decision'] or (pending and stop)))

    def due(self):
        now=time.time()
        totals=self.db.totals(now)
        # Only discretionary idle checks have a wake-up rate limit. Required
        # lifecycle work is batched once across the selected projects.
        can_pause=totals['hour']<6 and totals['auto']<40 and totals['lastAuto']+300<=now
        return {k:{**v,'row':dict(v['row'])} for k,v in self.jobs.items()
                if v['due']<=now and (v['kind']!='pause' or can_pause)}

    def apply(self,batch,result):
        rows=result.get('results')
        rows=rows if isinstance(rows,list) else []
        byid={r['id']:r for r in rows[:64] if isinstance(r,dict) and isinstance(r.get('id'),str)}
        now=time.time()
        for ticket,job in list(batch.items()):
            live=self.jobs.get(ticket)
            uid=job['agent']
            life=self.life.get(uid)
            if not live or not life:continue
            profile=job['kind']!='pause'
            if profile and ticket!=life['current']:
                # A newer boundary arrived while the model was responding.
                self.jobs.pop(ticket,None)
                continue
            row=byid.get(ticket,{})
            role=row.get('role')
            state=row.get('state')
            desc=excerpt(row.get('description'),180) if isinstance(row.get('description'),str) else ''
            valid_profile=isinstance(role,str) and role in ROLES and len(desc)>=6
            if profile and role=='team-lead' and not lead_supported(job['row'],row):
                live['correction']='Missing peer leadership evidence. Reconsider the actual job. Workers alone do not qualify.'
                valid_profile=False
            valid_pause=state in ('waiting','idle','blocked','done')
            if (profile and not valid_profile) or (not profile and not valid_pause):
                live['attempt']+=1
                live['due']=now+min(1800,35*2**min(6,live['attempt']-1))
                continue
            if profile:
                evidence=excerpt(row.get('evidence'),230) if isinstance(row.get('evidence'),str) else ''
                profile_record=dict(role=role,text=desc,evidence=evidence or 'Simorgh reviewed the assignment and available session context.',
                                    leadVerified=role=='team-lead',
                                    trigger=job['kind'],at=now,epoch=job['epoch'])
                self.db.put('assessment.'+uid,json.dumps(profile_record))
                life['current']=None
            else:
                life['decision']=None
            if valid_pause and job['mark'] and job['mark']==live['mark']:
                if job['row']['recipient']!='owner' and state=='waiting':state='blocked'
                reason=excerpt(row.get('stateReason'),240) if isinstance(row.get('stateReason'),str) else ''
                self.db.put('interpretation.'+uid,json.dumps(dict(mark=job['mark'],value=state,epoch=job['epoch'],
                      reason=reason or 'Simorgh reviewed the latest completed reply.')))
            self.jobs.pop(ticket,None)
