"""Passive, scoped readers. Never write to or attach to a monitored CLI."""
from __future__ import annotations
import json, re, os, datetime, time, subprocess, contextlib, hashlib
from pathlib import Path
from collections import deque,Counter
from monitor import safe,ROLES,ROOT
from host import processes, native_path, LINUX

HOME=Path.home()
CDX=Path(os.environ.get('CODEX_HOME',HOME/'.codex'))
CLAUDE=list(dict.fromkeys([Path(os.environ.get('CLAUDE_CONFIG_DIR',HOME/'.claude')),HOME/'.claude',HOME/'.claude-second']))
RECENT_RUN_SECONDS=30*60
UUID=r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
def key(s):return 'u'+hashlib.sha256(s.encode()).hexdigest()[:16]
def timestamp(s):
    try:return datetime.datetime.fromisoformat(s).timestamp() if isinstance(s,str) else float(s)/1000
    except (TypeError,ValueError,OverflowError):return 0
def getjson(f):
    try:
        if f.is_symlink() or f.stat().st_size>1024*1024:return {}
        o=json.loads(f.read_bytes())
        if isinstance(o,dict):return o
    except (OSError,ValueError,RecursionError):pass
    return {}
def records(f,start=0,limit=2**22):
    size=f.stat().st_size
    offset=max(start if start<=size else 0,size-limit)
    with f.open('rb') as stream:
        stream.seek(offset)
        if offset>start:stream.readline()
        for line in stream:
            if not line.endswith(b'\n'):break
            try:
                d=json.loads(line)
                if isinstance(d,dict):yield stream.tell(),d
            except (ValueError,RecursionError):pass
def read_first(f):
    try:
        with f.open('rb') as s:return json.loads(s.readline(2**21))
    except (OSError,ValueError):return {}
def short(v,n=60):return ' '.join(str(v or '').split())[:n]
def cleanlabel(v):
    s=short(v,90)
    if not s or s.startswith(('uds:','/','file:')):return ''
    return safe(s,90)
def session_text(value):
    return safe(value,240) if isinstance(value,str) else ''

def explicit_source(record):
    src=(record.get('nameSource') or record.get('name_source') or record.get('by') or record.get('title_source') or record.get('source') or '')
    if src in ('user','manual','custom','explicit','user_assigned','user-defined'):return True
    if src in ('auto','derived','generated','agent','system','automatic','model','inferred'):return False
    return None

def claude_title(registry,transcript,reader):
    """Pick the most recent sourced title, including an explicit clear."""
    events=[]
    if registry:
        source=explicit_source(registry)
        if source is not None or registry.get('nameSince'):
            events.append((timestamp(registry.get('nameSince')),session_text(registry.get('name')) if source else ''))
    if transcript:
        sidecar=getjson(transcript.with_suffix('')/'custom-title.json')
        if sidecar and explicit_source(sidecar) is not None:
            events.append((timestamp(sidecar.get('at')),session_text(sidecar.get('customTitle')) if explicit_source(sidecar) else ''))
    if reader and reader.rename:
        events.append(reader.rename)
    return max(events,key=lambda v:v[0])[1] if events else ''

class CodexNames:
    """Unattributed initial suggestions are not evidence of a user rename."""
    def __init__(self):
        self.entries={}
        self.version=None
    def load(self,path):
        try:stat=path.stat()
        except FileNotFoundError:
            self.entries={};self.version=None;return
        version=(stat.st_ino,stat.st_size,stat.st_mtime_ns)
        if self.version==version:return
        index={}
        for _,row in records(path,limit=max(stat.st_size,1)):
            sid=row.get('id')
            if not isinstance(sid,str) or 'thread_name' not in row:continue
            name=session_text(row.get('thread_name'))
            source=explicit_source(row)
            old=index.get(sid) or self.entries.get(sid)
            if source is None and old:
                source=old[1] if name==old[0] else bool(old[0])
            index[sid]=(name,source)
        self.entries=index
        self.version=version

def activity(name,args):
    if not isinstance(args,dict):args={}
    if name in ['Bash','exec_command','shell','shell_command']:
        cmd=str(args.get('command',args.get('cmd','')))
        # Infer a transient action from actual command positions. An incidental
        # "test" in a search, comment, heredoc or path is not a test invocation.
        head=cmd.split('<<',1)[0][:3000]
        test_runner=r'(?:^|&&|[;|\n])\s*(?:[\w]+=[^\s]+\s+)*(?:(?:uv run|poetry run|npx|pnpm exec|bunx|python[\d.]* -m)\s+)?(?:[\w./-]*/)?(?:pytest|vitest|jest|playwright test|unittest|go test|cargo test|dotnet test|npm (?:run )?test|pnpm (?:run )?test|yarn test|bun test|make test)\b'
        if re.search(test_runner,head):return 'Running tests'
        for pattern,title in [(r'git diff','Reviewing changes'),(r'git status','Checking branch'),(r'\bbuild\b','Building project'),(r'\b(?:grep|rg)\b','Searching code'),(r'\bsleep ','Waiting on command')]:
            if re.search(pattern,head):return title
        return 'Running command'
    if name in ('Edit','Write','MultiEdit','Read','apply_patch'):
        fn=Path(str(args.get('file_path',''))).name
        return (('Reading ' if name=='Read' else 'Editing ')+(short(fn,24) or 'files'))
    return {'Glob':'Finding files','Grep':'Searching code','Agent':'Delegating work','Task':'Delegating work','spawn_agent':'Delegating work','send_input':'Sending a message','send_message':'Sending a message','SendMessage':'Sending a message','WebSearch':'Searching the web','WebFetch':'Reading a page','wait_agent':'Waiting on worker','wait':'Waiting on worker','write_stdin':'Checking command'}.get(name,short(name.split('__')[-1].replace('_',' '),32) or 'Working')

class Transcript:
    def __init__(self,path,provider):
        self.path,self.provider=path,provider
        self.offset=self.ino=0
        self.out=deque(maxlen=70)
        self.question=self.model=self.effort=self.brief=self.tool=''
        self.rename=None
        self.turn='idle'
        self.at=0
        self.sends={}
        self.ids={}
        self.pending_inputs={}
        self.called={}
        self.count=0
        self.failure=False
        self.started=0
        self.latest_result=None
        self.route=None
        self.skills=Counter()
        self.delivery={}
        self.files=deque(maxlen=30)
        self.archive={}
        self.assignment=''
        self.directions=deque(maxlen=6)
        self.receipts=deque(maxlen=100)
        self.initial_delivery=None
        self.initial_brief=''
        self.opening=[]

        self.compaction=''
        self.boundaries=deque(maxlen=128)
        self.compact_pair=None
        self.final_id=''
        self.final_at=0


    def boundary(self,epoch,kind,t,turn=None):
        # Some Codex clients record a compaction twice, as an event and
        # a persisted context window. Only one reassessment is needed.
        epoch=str(epoch or self.offset)
        if epoch in self.boundaries:return
        if self.compact_pair:
            prev,prev_time,prev_turn=self.compact_pair
            if prev!=kind and (turn and turn==prev_turn or (t and abs(prev_time-t)<2)):
                self.compact_pair=None
                return
        self.compact_pair=None if kind=='claude' else (kind,t,turn)
        self.compaction=epoch
        self.boundaries.append(epoch)

    def ask_async(self,tid,args,t):
        # The tool result acknowledges delivery, not the human's answer.
        # Each item in a batch has an independently addressable reply.
        if not isinstance(tid,str) or not tid:return
        for i,q in enumerate(args.get('questions') or []):
            if not isinstance(q,dict):continue
            title=q.get('title') or q.get('question')
            if not isinstance(title,str) or not title.strip():continue
            self.pending_inputs[tid,i]=dict(title=safe(title,4000),at=t)

    def answer_async(self,text):
        match=re.fullmatch(r'<send_user_message_question_reply>\s*(.*?)\s*</send_user_message_question_reply>',text.strip(),re.S)
        if not match:return False
        try:answers=json.loads(match[1])
        except (ValueError,RecursionError):return True
        for reply in (answers if isinstance(answers,list) else [answers]):
            if not isinstance(reply,dict) or 'answer' not in reply:continue
            raw=reply.get('questionItemId')
            if raw is not None:
                try:item=json.loads(raw) if isinstance(raw,str) else raw
                except (ValueError,RecursionError):continue
                if (isinstance(item,list) and len(item)==3 and item[0]=='request_user_input_async'
                        and isinstance(item[1],str) and type(item[2]) is int):
                    self.pending_inputs.pop((item[1],item[2]),None)
            elif isinstance(reply.get('question'),str):
                # Older clients sometimes omit the ID. Don't guess between
                # identical prompts, and never retain or forward answer text.
                title=safe(reply['question'],4000)
                keys=[k for k,q in self.pending_inputs.items() if q['title']==title]
                if len(keys)==1:self.pending_inputs.pop(keys[0])
        return True

    def async_output(self,tid,output,success):
        if not any(k[0]==tid for k in self.pending_inputs):return
        try:result=json.loads(output) if isinstance(output,str) else output
        except (ValueError,RecursionError):result=None
        rejected=isinstance(result,dict) and (result.get('accepted') is False or result.get('error') or result.get('cancelled'))
        if not success or rejected:
            self.pending_inputs={k:q for k,q in self.pending_inputs.items() if k[0]!=tid}

    def codex_prompt(self,payload,t,opening=False):
        if payload.get('type')=='user_message':
            parts=[payload.get('message','')]
        elif payload.get('type')=='message' and payload.get('role')=='user':
            parts=[p.get('text','') for p in payload.get('content',[]) if p.get('type')=='input_text']
        else:return
        for text in parts:
            if not opening and self.pending_inputs and isinstance(text,str) and self.answer_async(text):continue
            if not isinstance(text,str) or text.lstrip().startswith(('# AGENTS.md instructions','<','You are a coding agent.')):continue
            if self.inspect_prompt({},text,t,opening) and not opening:self.begin(t)

    def finish(self,t):
        self.turn='idle'
        self.question=''
        if self.out and self.out[-1]['at']>=self.started:
            self.final_id=self.out[-1]['eid']
            self.final_at=t or self.out[-1]['at']

    def inspect_prompt(self,e,text,t,opening=False):
        """Separate the actual user assignment and delivered team messages from CLI metadata."""
        if not isinstance(text,str):return False
        text=text.strip()
        envelope=re.fullmatch(r'(?:Another Claude session sent a message:\s*)?<teammate-message\b([^>]*)>(.*?)</teammate-message>',text,re.S)
        if envelope:
            from_id=re.search(r'\bteammate_id="([^"]+)"',envelope[1])
            body=envelope[2].strip()
            if not from_id or not body or not e.get('teamName') or not e.get('agentName'):return False
            if body.startswith('{'):
                try:
                    if json.loads(body).get('type') in {'idle_notification','shutdown_request','shutdown_approved','plan_approval_request','task_assignment','permission_request','permission_response'}:return False
                except (ValueError,AttributeError):pass
            source=from_id[1]
            msg=dict(sender=source,text=safe(body,50000),at=t,team=e['teamName'],recipient=e['agentName'],
                     eid=key(str(self.path)+str(e.get('uuid') or t)+source))
            if source=='team-lead' and not self.initial_delivery:
                self.initial_delivery=msg
                self.initial_brief=safe(short(body,520),520)
            self.receipts.append(msg)
            return False
        if not text or text.startswith(('<','[Request interrupted','Another Claude session sent a message:', 'This session is being continued from a previous conversation','[This message was generated','[This is an automated')) or e.get('isMeta') or e.get('isCompactSummary'):return False
        line=safe(short(text,520),520)
        if len(line)>=30:
            if not self.assignment:self.assignment=line
            if len(self.opening)<3 and line not in self.opening:self.opening.append(line)
            if not opening and line not in self.directions:self.directions.append(line)
        if not opening:self.brief=line
        return True
    def read_opening(self):
        # A busy session may have rotated its original task out of the tail.
        # Read only a bounded prefix for durable assignment evidence.
        with self.path.open('rb') as src:
            for raw in src.read(1536*1024).splitlines():
                try:
                    e=json.loads(raw)
                    if e.get('type')=='user' and self.provider=='Claude Code':
                        content=e.get('message',{}).get('content',[])
                        if isinstance(content,str):content=[{'type':'text','text':content}]
                        for c in content:
                            if c.get('type')=='text':self.inspect_prompt(e,c.get('text'),timestamp(e.get('timestamp')),True)
                    elif self.provider=='Codex' and e.get('type') in ('event_msg','response_item'):
                        self.codex_prompt(e.get('payload',{}),0,True)
                except (ValueError,TypeError,AttributeError):continue
                if len(self.opening)>=3 or self.initial_delivery:break

    def update(self):
        st=self.path.stat()
        if st.st_ino!=self.ino or st.st_size<self.offset:
            self.__init__(self.path,self.provider)
            self.ino=st.st_ino
        if self.offset==st.st_size:return 0
        if not self.offset and st.st_size>8388608:self.read_opening()
        old=self.count
        for pos,e in records(self.path,self.offset,8388608 if not self.offset else 16777216):
            self.offset=pos
            typ=e.get('type')
            t=timestamp(e.get('timestamp'))
            try:
                if self.provider=='Codex':self.codex(e,typ,t)
                else:self.claude(e,typ,t)
            except (TypeError,AttributeError,KeyError,ValueError,IndexError):continue
            self.count+=1
        return self.count-old

    def note(self,t,text,target='',event=''):
        if not isinstance(text,str) or not text.strip():return
        text=safe(text,50000)
        if self.out and self.out[-1]['text']==text and self.out[-1]['target']==target:return
        self.out.append(dict(at=t,target=str(target or '')[:176],text=text,eid=key(str(self.path)+str(event or t)+text)))
    def begin(self,t):
        self.turn='working'
        self.question=''
        self.at=t
        self.started=t
        self.final_id=''
        self.failure=False
        self.tool='Working'
    def use(self,t,tid,name,args):
        self.at=t;self.turn='working'
        self.tool=activity(name,args)
        skill=self.tool if name in ('Bash','exec_command','shell_command') else name.split('__')[-1]
        if re.fullmatch('[A-Za-z_ ]{1,50}',skill):self.skills[skill]+=1
        # A cross-CLI request is observable when the sender successfully wrote
        # to one of the two inboxes. Merely reading or mentioning it is not a send.
        if name in ('Write','Edit','MultiEdit','apply_patch','Bash','exec_command','shell_command','custom_tool_call'):
            raw=str(args.get('file_path') if name in ('Write','Edit','MultiEdit') else args.get('patch') or args.get('command') or args.get('cmd') or '')
            dest=re.search(r'(?:~|\$HOME|'+re.escape(str(HOME))+r')/(designer|integrator)/requests/([a-zA-Z0-9._-]{1,175}\.md)\b',raw)
            if dest:
                left=raw[:dest.start()]
                if name in ('Write','Edit','MultiEdit') or re.search(r'(?:\*\*\* (?:Add|Update) File:|>>?|tee(?: +[-]a)?)\s*[\x22\x27]?$',left):
                    self.delivery[tid]=(dest[1],dest[2])

        if name.rsplit('.',1)[-1]=='request_user_input_async':
            self.ask_async(tid,args,t)
            self.tool='Asking for input'
        if name in ('AskUserQuestion','request_user_input','ExitPlanMode'):
            q=args.get('questions') or [{}]
            self.question=short(q[0].get('question') or q[0].get('title') or args.get('message') or 'Review the plan',350)
            self.ids[tid]='ask'
        if name in ('SendMessage','send_input','send_message','followup_task'):
            who=args.get('to') or args.get('recipient') or args.get('target') or args.get('id')
            msg=args.get('message') or args.get('content') or args.get('summary')
            if who and isinstance(msg,str):self.sends[tid]=(who,msg)
        if name in ('Agent','Task','spawn_agent'):
            self.called[tid]=(short(args.get('description') or args.get('message') or args.get('prompt'),260),short(args.get('name')))
        if len(self.called)>120:self.called.pop(next(iter(self.called)))
    def result(self,t,tid,ok=True):
        if self.ids.pop(tid,None)=='ask':self.question=''
        file=self.delivery.pop(tid,None)
        if file and ok:self.files.append((file,t,tid))
        sent=self.sends.pop(tid,None)
        if sent and ok:self.note(t,sent[1],sent[0],tid)
        self.at=t
        self.tool='Reviewing results' if ok else 'Checking failure'
        self.turn='working'
    def claude(self,e,typ,t):
        if e.get('effort') or e.get('perTurnEffort'):self.effort=short(e.get('perTurnEffort') or e['effort'],12)
        if typ=='custom-title' and explicit_source(e) is not None:
            self.rename=(timestamp(e.get('at')) or t,session_text(e.get('customTitle')) if explicit_source(e) else '')
        if typ=='system':
            if e.get('subtype') in ('compact_boundary','compactBoundary'):
                self.boundary(e.get('uuid') or e.get('timestamp'),'claude',t)
            if e.get('subtype') in ('turn_duration','stop_hook_summary'):
                self.finish(t);self.at=t
            return
        if typ not in ('user','assistant'):return
        m=e.get('message') or {};parts=m.get('content') or []
        if isinstance(parts,str):parts=[dict(type='text',text=parts)]
        if typ=='assistant':
            if m.get('model') and m['model']!='<synthetic>':self.model=m['model']
            self.at=t
            self.turn='working'
            for c in parts:
                if c['type']=='text':
                    self.note(t,c.get('text'),event=e.get('uuid'))
                    self.tool=short(c.get('text'),110)
                    if m.get('stop_reason')=='end_turn':
                        self.finish(t)
                if c['type']=='tool_use':self.use(t,c['id'],c.get('name',''),c.get('input',{}))
            if e.get('isApiErrorMessage'):self.failure=True;self.turn='idle'
        else:
            for c in parts:
                if c['type']=='tool_result':
                    self.result(t,c.get('tool_use_id'),not c.get('is_error'))
                elif c['type']=='text' and not e.get('isMeta'):
                    s=short(c.get('text'),300)
                    if s.startswith('[Request interrupted'):self.turn='idle';self.question='';continue
                    if self.inspect_prompt(e,c.get('text'),t):self.begin(t)
    def codex(self,e,typ,t):
        a=e.get('payload') or {}
        k=a.get('type')
        if typ=='compacted' or typ=='event_msg' and k=='context_compacted':
            self.boundary(a.get('compaction_response_id') or a.get('window_id') or e.get('timestamp'),typ,t,a.get('turn_id'))
        if typ in ('turn_context','token_usage_record'):
            self.model=a.get('model') or self.model
            self.effort=a.get('effort') or self.effort
        elif typ=='event_msg':
            if k in ('task_started','turn_started'):
                self.pending_inputs.clear()
                self.begin(t)
            elif k=='user_message':
                self.codex_prompt(a,t)
            elif k=='request_user_input_async':
                self.ask_async(a.get('call_id'),a,t)
            elif k in ('task_complete','turn_complete','turn_aborted','task_aborted'):
                self.at=t;self.turn='idle';self.question=''
                if k=='task_complete':self.note(t,a.get('last_agent_message'))
                if k in ('task_complete','turn_complete'):self.finish(t)
                else:
                    self.final_id=''
                    self.pending_inputs.clear()
            elif k in ('request_user_input','exec_approval_request','apply_patch_approval_request'):
                self.question=short((a.get('questions') or [{}])[0].get('question') or 'Action needs approval',350)
            elif k in ('collab_agent_interaction_end','collab_agent_spawn_end'):
                if a.get('receiver_thread_id') or a.get('new_thread_id'):
                    dest=a.get('receiver_thread_id') or a.get('new_thread_id')
                    self.note(t,a.get('prompt'),dest,a.get('call_id'))
        elif typ=='response_item':
            if k=='message' and a.get('role')=='user':
                self.codex_prompt(a,t)
            elif k=='message' and a.get('role')=='assistant':
                text='\n'.join(p.get('text','') for p in a.get('content',[]) if p.get('type')=='output_text')
                self.note(t,text,event=a.get('id'))
                if a.get('phase')=='final_answer':self.finish(t)
                else:self.turn='working'
                self.tool=short(text,110)
                self.at=t
            elif k in ('function_call','custom_tool_call'):
                try:args=json.loads(a.get('arguments','{}'))
                except (TypeError,ValueError):args={}
                if k=='custom_tool_call' and a.get('name')=='apply_patch':args={'patch':a.get('input','')}
                self.use(t,a.get('call_id'),a.get('name',''),args if isinstance(args,dict) else {})
            elif k in ('function_call_output','custom_tool_call_output'):
                success=not re.search(r'(?i)(?:process exited with code |exit code: )[1-9]',str(a.get('output',''))[:600])
                success=success and not a.get('is_error') and not str(a.get('output','')).lower().startswith(('error','tool error','failed'))
                self.async_output(a.get('call_id'),a.get('output'),success)
                self.result(t,a.get('call_id'),success)

class Discovery:
    def __init__(self,project,request_inboxes=False):
        self.request_inboxes=request_inboxes
        self.project=project.resolve()
        self.roots=[self.project]
        self.readers={}
        self.lastscan=0
        self.branches={}
        self.fresh=0
        self.watches=set()
        self.cache={}
        self.count=0
        self.errors=0
        self.files={}
        self.titles=CodexNames()

    def dirs(self):
        if time.monotonic()-self.lastscan>20:
            self.lastscan=time.monotonic()
            try:
                listing=subprocess.run(['git','--no-optional-locks','-C',str(self.project),'worktree','list','--porcelain','-z'],timeout=3,capture_output=True,text=True,encoding='utf-8',errors='replace',check=True).stdout
                branches={}
                for row in listing.split('\0'):
                    if row.startswith('worktree '):
                        path=Path(row[9:]).resolve()
                        if path.is_dir():branches[path]=''
                    if row.startswith('branch ') and path in branches:branches[path]=row.removeprefix('branch refs/heads/')
                if branches:self.branches=branches;self.roots=list(branches)
            except (OSError,subprocess.SubprocessError):pass
    def root(self,cwd):
        if not cwd:return None
        path=native_path(cwd)
        if not LINUX or '..' in path.parts or path.is_symlink():path=path.resolve()
        return next((r for r in self.roots if path.is_relative_to(r)),None)
    def claude_file(self,cwd,sid):
        if not re.fullmatch(UUID,sid):return None
        stub=re.sub(r'[^a-zA-Z0-9]','-',str(native_path(cwd)))
        for ch in CLAUDE:
            d=ch/'projects'/stub
            f=d/(sid+'.jsonl')
            if f.is_file():return f
            if not LINUX:
                for other in (ch/'projects').glob('*/'+sid+'.jsonl'):
                    if other.is_file() and not other.is_symlink():return other
            if len(stub)>=200:
                for x in (ch/'projects').glob(stub[:190]+'*/'+sid+'.jsonl'):return x
        return None

    def discover(self,available=None):
        self.dirs()
        found={}
        watches={p/'sessions' for p in CLAUDE}
        procs={p.pid:p for p in (processes() if available is None else available)}
        cli_threads=set()
        openlogs=set()
        for proc in procs.values():
            if proc.kind!='codex':continue
            for t in proc.files:
                if t.parent==CDX/'thread-writer-locks':cli_threads.add(t.stem)
                if t.name.startswith('rollout-') and t.is_relative_to(CDX/'sessions'):openlogs.add(t)
        if cli_threads:
            have={f.stem[-36:] for f in openlogs}
            missing=cli_threads-have
            if missing:
                for sid in list(missing):
                    if sid in self.files:openlogs.add(self.files[sid]);missing.remove(sid)
                if missing:
                    for f in (CDX/'sessions').glob('*/*/*/rollout-*.jsonl'):
                        if f.stem[-36:] in missing:self.files[f.stem[-36:]]=f;openlogs.add(f)
        index=CDX/'session_index.jsonl'
        self.titles.load(index)
        watches.add(CDX)
        for f in openlogs:
            if not f.is_file() or f.is_symlink():continue
            if f not in self.cache:
                meta=read_first(f).get('payload',{})
                if not meta:continue
                src=meta.get('source')
                sub=src.get('subagent',{}).get('thread_spawn',{}) if isinstance(src,dict) and isinstance(src.get('subagent'),dict) else {}
                self.cache[f]=(meta.get('id'),meta.get('cwd'),sub.get('parent_thread_id'),meta.get('agent_role') or sub.get('agent_role'),meta.get('agent_nickname') or sub.get('agent_nickname'),meta.get('timestamp'),sub.get('agent_path'))
            sid,cwd,parent,role,nick,started,route=self.cache[f]
            if not sid or not self.root(cwd):continue
            title,source=self.titles.entries.get(sid,('',None))
            found[sid]=dict(provider='Codex',cwd=cwd,file=f,label=nick or title,alias=not nick,session_title=title,title_source=source,parent=parent,role=role,started=timestamp(started),route=route)
        for ch in CLAUDE:
            for f in (ch/'sessions').glob('*.json'):
                if f.stem not in procs:continue
                data=getjson(f);cwd=data.get('cwd')
                if not self.root(cwd):continue
                sid=data.get('sessionId','')
                if not re.fullmatch(UUID,sid):continue
                try:
                    if not procs[f.stem].matches_registry(data,timestamp(data.get('startedAt')),f.stat().st_mtime):continue
                except (OSError,IndexError):continue
                if sid in found:continue
                tr=self.claude_file(cwd,sid)
                found[sid]=dict(provider='Claude Code',cwd=cwd,file=tr,label=cleanlabel(data.get('name')),alias=data.get('nameSource')!='user',
                  role=data.get('agent') if isinstance(data.get('agent'),str) else None,registry_pid=f.stem,proc_start=str(data.get('procStart','')),registry=data,
                  started=timestamp(data.get('startedAt')),status=data.get('status'),statusAt=timestamp(data.get('statusUpdatedAt')),socket=data.get('messagingSocketPath'),pane=str(data.get('tmux','')).split('.')[-1])
        # A resumed lead may have a new session ID. Match the live process only
        # when both PID and start time agree with the session registry.
        owners={(a['registry_pid'],a['proc_start']):sid for sid,a in found.items()
            if a.get('registry_pid') and a.get('proc_start')}
        team_files={}
        for ch in CLAUDE:
            watches.add(ch/'teams')
            for f in (ch/'teams').glob('*/config.json'):
                d=getjson(f)
                if not d:continue
                ref=d.get('leadProcess') or {}
                lead=owners.get((str(ref.get('pid')),str(ref.get('procStart'))),d.get('leadSessionId'))
                if lead not in found or found[lead]['provider']!='Claude Code':continue
                team_files[f]=(lead,d)
        # Independent terminal teammates don't always register under sessions/.
        mates={}
        for proc in procs.values():
            cwd=proc.cwd
            if not proc.flags or proc.kind=='codex' or not self.root(cwd):continue
            try:
                flags=proc.flags
                def arg(k):return flags[flags.index(k)+1] if k in flags else ''
                lead=arg('--parent-session-id');label=arg('--agent-name')
                if lead not in found:
                    lead=next((owner for owner,d in team_files.values() if d.get('leadSessionId')==lead),None)
                if lead not in found or not label:continue
                for fd in proc.files:
                    match=re.search('/('+UUID+')/tasks$',fd.as_posix())
                    if match:
                        mates[(lead,label)]=(match[1],cwd,arg('--agent-type'),arg('--effort'))
                        break
            except (OSError,IndexError):continue
        for f,(lead,d) in team_files.items():
            watches.add(f.parent)
            owner=found[lead]
            # Claude keeps a lead placeholder even when working alone.
            # A workspace exists only while a distinct peer is on the roster.
            title=cleanlabel(d.get('name'))
            for member in d.get('members',[]):
                label=member.get('name','')
                if not label or label=='team-lead':continue
                entry=mates.get((lead,label))
                if entry:
                    sid,cwd,role,eff=entry
                else:
                    cwd=member.get('cwd') or found[lead]['cwd']
                    sid=member.get('sessionId') or lead+'@'+label
                    role=member.get('agentType');eff=''
                if not self.root(cwd):continue
                tr=self.claude_file(cwd,sid)
                if not tr and member.get('backendType')=='in-process':
                    stem=found[lead].get('file')
                    if stem:
                        for meta in stem.with_suffix('').glob('subagents/agent-*.meta.json'):
                            v=getjson(meta)
                            if v.get('name',v.get('agentName'))==label:tr=meta.with_suffix('').with_suffix('.jsonl');break
                if sid==lead:continue
                owner.update(team=lead,lead=True,team_ref=d.get('name'),
                             team_name='' if title.startswith('session-') else title)
                found[sid]=dict(provider='Claude Code',cwd=cwd,file=tr,label=cleanlabel(label),team=lead,team_ref=d.get('name'),role=role,effort=eff,
                    started=timestamp(member.get('joinedAt')),status='idle' if member.get('isActive')==False else '')
        now=time.time()
        assigned_logs={v.get('file') for v in found.values()}
        for sid,a in list(found.items()):
            if not a.get('file') or a['provider']!='Claude Code':continue
            subdir=a['file'].with_suffix('')/'subagents'
            watches.add(subdir)
            recent=[]
            for f in subdir.glob('agent-*.meta.json'):
                meta=getjson(f)
                log=f.with_suffix('').with_suffix('.jsonl')
                if not meta or log in assigned_logs or log.is_symlink() or not log.is_file():continue
                try:
                    changed=f.stat().st_mtime
                    touched=max(changed,log.stat().st_mtime)
                except OSError:continue
                aid=log.stem[6:]
                if meta.get('finished'):
                    # A resumed task reuses its ID and clears this flag. Rebuild
                    # the list each scan so it can't be both active and ended.
                    if changed>=now-RECENT_RUN_SECONDS:
                        recent.append(dict(uid=key('Claude Code'+sid+'/'+aid),endedAt=changed,brief=safe(meta.get('description'),120)))
                    continue
                # Claude may omit "finished" for the entire run. Keep quiet
                # workers that belong to this instance of the parent process.
                start=a.get('started') or 0
                if 'finished' not in meta and touched<now-300 and (not start or touched<start):continue
                assigned_logs.add(log)
                found[sid+'/'+aid]=dict(provider='Claude Code',cwd=a['cwd'],file=log,parent=sid,label=cleanlabel(meta.get('name') or meta.get('agentType')),role=meta.get('agentType'),brief=safe(meta.get('description'),260),effort=meta.get('effort'),alias=True)
            if recent:a['recent_runs']=sorted(recent,key=lambda x:x['endedAt'],reverse=True)
        for sid,a in list(found.items()):
            if a.get('parent') and a['parent'] not in found:found.pop(sid);continue
            f=a.get('file')
            if a['provider']=='Claude Code':
                a['session_name']=claude_title(a.get('registry'),f,None)
                if f:watches.add(f.with_suffix(''))
            if not f or f.is_symlink():continue
            if f not in self.readers:self.readers[f]=Transcript(f,a['provider'])
            reader=self.readers[f]
            try:self.count+=reader.update()
            except OSError:continue
            a['reader']=reader
            if a['provider']=='Claude Code':
                a['session_name']=claude_title(a.get('registry'),f,reader)
            if self.request_inboxes:
                for (role,filename),ts,tid in reader.files:
                    dest=HOME/role/'requests'/filename
                    if dest.is_file() and not dest.is_symlink():
                        if not any(m['target']==role and (filename in m['text'] or abs(m['at']-ts)<45) for m in reader.out):
                            reader.archive[tid]=dict(at=ts,target=role,text='Request file · '+filename,eid=key(str(f)+str(tid)+filename),file=filename)
            watches.add(f.parent)
            watches.add(f)
        living={a.get('file') for a in found.values()}
        self.readers={f:r for f,r in self.readers.items() if f in living}
        if self.request_inboxes:
            for role in ('designer','integrator'):watches.add(HOME/role/'requests')
        self.watches={p.resolve() for p in watches if p.exists()}
        return found
