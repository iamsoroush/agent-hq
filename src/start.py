"""Command-line entry point for foreground runs and the systemd user service."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
from types import SimpleNamespace

BASE = Path(__file__).resolve().parents[1]
NAME = 'agent-hq.service'
UNIT = Path.home() / '.config/systemd/user' / NAME
CONFIG = Path.home() / '.config/agent-hq/live.json'


def parse_args(argv):
    parser = argparse.ArgumentParser(prog='agent-hq', description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    for action, help_text in [('run', 'Serve in this terminal until Ctrl+C'),
                              ('start', 'Save settings and start or replace the systemd user service')]:
        p = actions.add_parser(action, help=help_text)
        p.add_argument('--project', type=Path, action='append', required=True,
                       help='Project directory. Repeat to monitor multiple projects.')
        p.add_argument('--port', type=int, default=4173, help='HTTP port (default 4173)')
        p.add_argument('--harness', choices=['claude', 'codex', 'none'], default='none',
                       help='Optional CLI for Simorgh, independent of the observed CLIs (default none)')
        p.add_argument('--model', help='Model for Simorgh (default haiku for Claude, account default for Codex)')
        p.add_argument('--effort', default='medium', choices=['low', 'medium', 'high', 'xhigh', 'max'])
        p.add_argument('--manual-only', action='store_true', help='Disable automatic model reviews')
        p.add_argument('--request-project', type=Path, help='Enable Designer and Integrator file inboxes for one selected project')
        address = p.add_mutually_exclusive_group()
        address.add_argument('--local-only', action='store_true', help='Bind to loopback only (default)')
        address.add_argument('--tailscale', action='store_true', help='Also listen on a personal Tailscale IPv4 address')
    for action in ('stop', 'restart', 'status', 'logs', 'uninstall'):
        actions.add_parser(action, help=f'{action.capitalize()} the systemd user service')
    # Preserve the shorthand used by the original service launcher.
    if argv and argv[0].startswith('--') and argv[0] != '--help':
        argv = ['start' if sys.platform.startswith('linux') else 'run', *argv]
    args = parser.parse_args(argv)
    if args.action not in ('run', 'start'):
        return args.action, None
    roots = list(dict.fromkeys(p.expanduser().resolve() for p in args.project))
    for root in roots:
        if not root.is_dir():
            parser.error(f'Project directory does not exist: {root}')
    if not 1023 < args.port < 65536:
        parser.error('Choose a port between 1024 and 65535')
    if args.harness != 'none' and not shutil.which(args.harness):
        parser.error(f'{args.harness} is not on PATH')
    if args.model and (args.model.startswith('-') or any(c.isspace() for c in args.model)):
        parser.error('Invalid model name')
    if args.harness == 'codex' and args.effort == 'max':
        parser.error('Use low, medium, high or xhigh for Codex')
    inbox = args.request_project.expanduser().resolve() if args.request_project else None
    if inbox and inbox not in roots:
        parser.error('--request-project must also be selected with --project')
    return args.action, dict(
        harness=args.harness, model=args.model or ('haiku' if args.harness == 'claude' else 'default'),
        effort=args.effort, port=args.port, projects=[str(p) for p in roots], tailscale=args.tailscale,
        auto=not args.manual_only and args.harness != 'none', request_project=str(inbox) if inbox else None)


def ctl(*args, check=True):
    return subprocess.run(['systemctl', '--user', *args], check=check)


def service_unit(config):
    # GUI user services often lack the login shell's Node and CLI paths.
    search = [str(Path.home() / '.local/bin'), '/usr/local/bin', '/usr/bin', '/bin']
    if config['harness'] != 'none':
        for command in ('node', config['harness']):
            path = shutil.which(command)
            if path:
                search.insert(0, str(Path(path).absolute().parent))
    env = {'PATH': ':'.join(dict.fromkeys(search))}
    for name in ('CLAUDE_CONFIG_DIR', 'CODEX_HOME'):
        if os.environ.get(name):
            env[name] = str(Path(os.environ[name]).expanduser().resolve())
    def quote(s):
        return json.dumps(str(s).replace('%', '%%'), ensure_ascii=False)
    settings = '\n'.join('Environment=' + quote(k+'='+v) for k, v in env.items())
    return f"""[Unit]
Description=AgentHQ passive dashboard and Simorgh monitor
After=network-online.target
[Service]
Type=simple
WorkingDirectory={str(BASE).replace('%', '%%')}
{settings}
ExecStart=:{quote(BASE / 'venv/bin/python')} -u {quote(BASE / 'src/server.py')} {quote(CONFIG)}
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=yes
KillMode=mixed
TimeoutStopSec=12
[Install]
WantedBy=default.target
"""


def main():
    os.umask(0o077)
    action, config = parse_args(sys.argv[1:])
    if action == 'run':
        from server import Service
        async def serve():
            await Service(SimpleNamespace(**config)).run()
        print('Starting AgentHQ (Ctrl+C to stop)', flush=True)
        try:
            asyncio.run(serve())
        except KeyboardInterrupt:
            return
        except OSError as err:
            sys.exit(f'Could not start AgentHQ: {err}')
        return
    if not sys.platform.startswith('linux') or not shutil.which('systemctl'):
        sys.exit('systemctl is unavailable. Use agent-hq run --project PATH for a foreground session.')
    if action == 'start':
        CONFIG.parent.mkdir(exist_ok=True, parents=True)
        CONFIG.write_text(json.dumps(config))
        UNIT.parent.mkdir(exist_ok=True, parents=True)
        UNIT.write_text(service_unit(config))
        ctl('daemon-reload')
        ctl('enable', NAME)
        ctl('restart', NAME)
        print(f"Starting AgentHQ at http://127.0.0.1:{config['port']}/")
    elif action == 'status':
        if ctl('is-active', NAME, check=False).returncode:
            sys.exit(1)
        port = json.loads(CONFIG.read_text())['port']
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/state', timeout=4) as response:
                data = json.load(response)
        except (OSError, ValueError) as err:
            sys.exit(f'AgentHQ is not ready. Check agent-hq logs. {err}')
        print(data['project'], data['source'], len(data['agents']), 'sessions', data['worktrees'], 'checkouts')
        for p in data['projects']:
            print(' ', p['name'], p['source'], p['count'], 'sessions')
        print('Simorgh', json.dumps(data['monitor']))
    elif action == 'logs':
        subprocess.run(['journalctl', '--user', '-u', NAME, '-n', '60', '--no-pager'])
    elif action == 'uninstall':
        ctl('disable', '--now', NAME, check=False)
        UNIT.unlink(missing_ok=True)
        ctl('daemon-reload')
        print('User service removed. Private app data kept at', BASE)
    else:
        ctl(action, NAME)


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as err:
        sys.exit(f'systemctl exited with status {err.returncode}. Without a user manager, use agent-hq run --project PATH.')
