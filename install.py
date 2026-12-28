"""Per-user AgentHQ installer. No system service or CLI is started here."""
import os
import shutil
import subprocess
import sys
from pathlib import Path


def main():
    if sys.version_info < (3, 11):
        sys.exit('AgentHQ needs Python 3.11 or later.')
    if sys.platform not in ('linux', 'darwin', 'win32'):
        sys.exit('Supported platforms are Linux, macOS and Windows.')
    os.umask(0o077)
    windows = sys.platform == 'win32'
    source = Path(__file__).resolve().parent
    local = Path.home() / '.local'
    dest = local / 'share' / 'agent-hq'
    for directory in (dest / 'src', dest / 'tests', dest / 'run', local / 'bin'):
        directory.mkdir(parents=True, exist_ok=True)
    env = dest / 'venv'
    python = env / ('Scripts/python.exe' if windows else 'bin/python')
    subprocess.run([sys.executable, '-m', 'venv', str(env)], check=True)
    subprocess.run([str(python), '-m', 'pip', 'install', '--disable-pip-version-check',
                    '-r', str(source / 'requirements.txt')], check=True)
    if source != dest.resolve():
        for folder in ('src', 'tests'):
            for item in (source / folder).iterdir():
                if item.is_file() and item.suffix in ('.py', '.css', '.js', '.json', '.html'):
                    shutil.copyfile(item, dest / folder / item.name)
        for filename in ('demo.html', 'agent-hq.sh', 'agent-hq.cmd', 'README.md', 'OFL.txt', 'requirements.txt'):
            shutil.copyfile(source / filename, dest / filename)
    launcher = local / 'bin' / ('agent-hq.cmd' if windows else 'agent-hq')
    shutil.copyfile(dest / ('agent-hq.cmd' if windows else 'agent-hq.sh'), launcher)
    if not windows:
        launcher.chmod(0o700)
    print('Installed. From a project directory, run:')
    if windows:
        print('  & "$HOME\\.local\\bin\\agent-hq.cmd" run --project "$PWD"')
    else:
        print('  ~/.local/bin/agent-hq run --project "$PWD"')


if __name__ == '__main__':
    main()
