"""Read session process metadata without hooks, platform services or elevated privileges."""
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

LINUX = sys.platform.startswith('linux')
# Some Node versions expose the main thread's label as the process name.
RUNTIMES = ('node', 'nodejs', 'bun', 'mainthread')
WINDOWS = sys.platform == 'win32'


@dataclass(frozen=True)
class SessionProcess:
    pid: str
    kind: str
    cwd: str
    files: tuple = ()
    flags: tuple = ()
    start_ticks: str = ''
    created: float = 0

    def matches_registry(self, record, started, modified):
        if self.kind != 'claude':
            return False
        if self.start_ticks and record.get('procStart'):
            return str(record['procStart']) == self.start_ticks
        # procStart isn't a Linux tick count on other platforms. Exclude
        # reused PIDs whose new process was born after the registry entry.
        return not self.created or self.created <= (started or modified) + 2


def cli_kind(name, argv=()):
    stem = name.casefold().removesuffix('.exe')
    if stem in ('claude', 'claude-code') or re.fullmatch(r'\d+\.\d+\.\d+', stem):
        return 'claude'
    if stem == 'codex' or re.fullmatch(r'codex-(?:x86_64|aarch64)-(?:pc-windows-msvc|apple-darwin|unknown-linux-musl)', stem):
        return 'codex'
    if stem in RUNTIMES and len(argv) > 1:
        script = argv[1].lower().replace('\\', '/')
        if script.endswith(('/@anthropic-ai/claude-code/cli.js', '/bin/claude')):
            return 'claude'
        if script.endswith(('/@openai/codex/bin/codex.js', '/bin/codex')):
            return 'codex'
    return None


def native_path(value):
    """Normalize extended Windows prefixes used in some CLI transcripts."""
    text = str(value)
    if WINDOWS and text.startswith('\\\\?\\'):
        if text[4:8].upper() == 'UNC\\':
            text = '\\\\' + text[8:]
        elif len(text) > 6 and text[5] == ':':
            text = text[4:]
    return Path(text)


def linux_files(proc):
    for fd in (proc / 'fd').iterdir():
        try:
            yield fd.readlink()
        except OSError:
            continue


def linux_processes():
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            name = (proc / 'comm').read_text(errors='replace').strip()
            if not cli_kind(name) and name.casefold() not in RUNTIMES:
                continue
            argv = (proc / 'cmdline').read_bytes().decode(errors='replace').split('\0')
            kind = cli_kind(name, argv)
            if not kind:
                continue
            flags = tuple(argv) if '--parent-session-id' in argv else ()
            cwd = str((proc / 'cwd').readlink())
            ticks = (proc / 'stat').read_text(errors='replace').rsplit(')', 1)[1].split()[19]
            files = tuple(linux_files(proc)) if kind == 'codex' or flags else ()
            yield SessionProcess(proc.name, kind, cwd, files, flags, start_ticks=ticks)
        except (OSError, IndexError):
            continue


def portable_processes():
    import psutil
    owner = psutil.Process().username()
    for proc in psutil.process_iter():
        try:
            name = proc.name()
            if not cli_kind(name) and name.lower().removesuffix('.exe') not in RUNTIMES:
                continue
            if proc.username() != owner:
                continue
            try:
                argv = proc.cmdline()
            except psutil.AccessDenied:
                argv = []
            kind = cli_kind(name, argv)
            if not kind:
                continue
            flags = tuple(argv) if '--parent-session-id' in argv else ()
            created = proc.create_time()
            try:
                cwd = proc.cwd() or ''
            except psutil.AccessDenied:
                cwd = ''
            files = ()
            if kind == 'codex' or flags:
                try:
                    files = tuple(native_path(entry.path) for entry in proc.open_files())
                except psutil.AccessDenied:
                    pass
            if proc.is_running():
                yield SessionProcess(str(proc.pid), kind, cwd, files, flags, created=created)
        except (psutil.Error, OSError, ValueError):
            continue


def processes():
    return linux_processes() if LINUX else portable_processes()


def harness_command(command):
    """Launch a native executable or a known npm entry point without a shell."""
    import shutil
    path = shutil.which(command)
    if not path:
        raise FileNotFoundError(command)
    if not WINDOWS or Path(path).suffix.lower() == '.exe':
        return [path]
    # npm's Windows launchers are batch files. Never pass the prompt through
    # cmd.exe. Invoke the installed script with node instead.
    modules = Path(path).parent / 'node_modules'
    target = modules / ('@openai/codex/bin/codex.js' if command == 'codex'
                        else '@anthropic-ai/claude-code/cli.js')
    node = shutil.which('node.exe')
    if node and target.is_file():
        return [node, str(target)]
    raise FileNotFoundError('A native executable or standard npm launcher is required')
