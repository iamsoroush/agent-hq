"""End-to-end installed launcher test with real processes and disposable CLI records.

Requires Node.js for fixture processes only. Never opens the user's agent data.
"""
import http.cookiejar
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler
import uuid

WINDOWS = sys.platform == 'win32'
LINUX = sys.platform.startswith('linux')


def launch_fixture(home, project, script, file):
    entry = home / 'node_modules' / script
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text("const fd = require('fs').openSync(process.argv[2], 'a');"
                     "console.log('ready'); setInterval(() => {}, 500);", encoding='utf-8')
    child = subprocess.Popen(['node', str(entry), str(file)], cwd=project, stdout=subprocess.PIPE)
    assert child.stdout.readline().strip() == b'ready'
    return child


def check(home):
    home = home.resolve()
    project = home / 'Example project'
    other = home / 'Second'
    project.mkdir()
    other.mkdir()
    claude = home / '.claude'
    codex = home / '.codex'
    sessions = claude / 'sessions'
    sessions.mkdir(parents=True)
    (codex / 'sessions').mkdir(parents=True)
    sid, thread = str(uuid.uuid4()), str(uuid.uuid4())
    log = codex / 'sessions' / f'rollout-{thread}.jsonl'
    log.write_text(json.dumps(dict(type='session_meta',payload=dict(id=thread,cwd=str(project),source='cli')))+'\n')
    root = claude / 'projects' / re.sub('[^a-zA-Z0-9]', '-', str(project))
    root.mkdir(parents=True)
    transcript = root / (sid+'.jsonl')
    transcript.write_text(json.dumps(dict(type='assistant',timestamp='2026-01-01T00:00:00Z',
        message=dict(content=[dict(type='text',text='Synthetic update')],model='demo')))+'\n')
    children = []
    try:
        children.append(launch_fixture(home,project,'@openai/codex/bin/codex.js',log))
        children.append(launch_fixture(home,project,'@anthropic-ai/claude-code/cli.js',transcript))
        if LINUX:
            for fixture in children:
                proc = Path('/proc') / str(fixture.pid)
                print('Fixture process name:', (proc/'comm').read_text().strip())
        registry = sessions / (str(children[-1].pid)+'.json')
        record = dict(sessionId=sid,cwd=str(project),startedAt=time.time()*1000,
                      name='Example label',nameSource='user')
        registry.write_text(json.dumps(record))
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port = sock.getsockname()[1]
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(codex),
                   CLAUDE_CONFIG_DIR=str(claude))
        launcher = home / '.local/bin' / ('agent-hq.cmd' if WINDOWS else 'agent-hq')
        args = [str(launcher), 'run', '--project', str(project), '--project', str(other), '--port', str(port)]
        proc = subprocess.Popen(args, cwd=project, env=env, stdout=subprocess.PIPE, text=True)
        children.append(proc)
        url = None
        for line in proc.stdout:
            if line.startswith('Open AgentHQ: '):
                url=line.split()[-1]
                break
        assert url, 'No dashboard URL'
        base = 'http://127.0.0.1:'+str(port)
        opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar()))
        if not LINUX:
            for route in ('/api/state','/events','/connect/invalid'):
                try:
                    with opener.open(base+route, timeout=3):raise AssertionError('Anonymous request succeeded')
                except HTTPError as e:
                    assert e.code == 403
        with opener.open(url, timeout=5) as response:
            assert b'AgentHQ' in response.read()
        with opener.open(base+'/demo',timeout=5) as response:
            assert b'AgentHQ' in response.read()

        def wait_for(expected, label):
            deadline = time.monotonic()+20
            while time.monotonic() < deadline:
                with opener.open(base+'/api/state',timeout=4) as response:
                    data = json.load(response)
                agents = {a['sessionId']:a for a in data['agents']}
                if agents.keys()==expected and (not label or agents[sid]['sessionName']==label):
                    return data,agents
                time.sleep(.3)
            raise AssertionError((data['source'], len(agents), [a['provider'] for a in agents.values()]))

        data, agents = wait_for({sid,thread},'Example label')
        assert len(data['projects'])==2 and data['monitor']['harness']=='none'
        assert agents[sid]['sent'][0]['text']=='Synthetic update'
        assert agents[thread]['folder']=='Example project'
        record.update(name='Renamed project')
        registry.write_text(json.dumps(record))
        wait_for({sid,thread},'Renamed project')
        for child in children[:2]:
            child.terminate()
            child.wait(timeout=8)
        wait_for(set(),None)
        assert not list(project.iterdir()) and not list(other.iterdir())
        print('PASS',sys.platform,'install, local access, two CLI processes, rename, exit and project isolation')
    finally:
        for child in reversed(children):
            if child.poll() is None:
                if WINDOWS:
                    subprocess.run(['taskkill','/F','/T','/PID',str(child.pid)],capture_output=True)
                else:
                    child.terminate()
                child.wait(timeout=15)
            child.stdout.close()


if __name__ == '__main__':
    with TemporaryDirectory(prefix='AgentHQ smoke ') as tmp:
        home = Path(tmp)
        env = dict(os.environ,HOME=str(home),USERPROFILE=str(home),PYTHON=sys.executable)
        install = [sys.executable,'install.py'] if WINDOWS else ['bash','install.sh']
        subprocess.run(install,env=env,check=True)
        check(home)
