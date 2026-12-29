# AgentHQ

Watch Claude Code and Codex sessions across multiple projects on one animated map. See who is working, who needs an answer and which tasks have finished. Hover an agent for its last two outgoing messages, or copy its session ID to find it in the original CLI.

AgentHQ includes foreground launchers for Ubuntu, macOS and Windows. It reads local session records without installing hooks, editing monitored projects or sending commands to agents. By default it listens on loopback and makes no model calls.

![AgentHQ showing two sample projects, a Claude team, a Codex parent with two workers, and solo agents](docs/map.jpg)

*The screenshot uses simulated sessions with example role assignments. Automatic role selection requires the optional monitor.*

[Quick start](#quick-start) · [Enable the monitor](#enable-the-monitor) · [Read the map](#read-the-map) · [Privacy](#privacy-and-storage) · [Troubleshooting](#troubleshooting)

## Quick start

**Try the map without installing anything.** Download the repository and open [demo.html](demo.html) from disk in a modern browser. The self-contained prototype uses simulated events. Its controls and layout differ from the live dashboard.

**For live monitoring** you need Python 3.11 or newer with `venv` and pip, Git and a modern browser. Run AgentHQ as the same user and in the same OS as your CLI sessions. For agents in WSL, run the Linux version in that distribution. A native Windows install looks for Windows processes.

| Platform | Foreground dashboard | Background service |
| --- | --- | --- |
| Ubuntu | Bash launcher, Linux process records and inotify | systemd user service |
| macOS | Bash launcher, process inspection and polling | Keep the terminal open |
| Windows | PowerShell with a native Windows launcher, process inspection and polling | Keep the terminal open |

[Platform checks](https://github.com/iamsoroush/agent-hq/actions/workflows/compatibility.yml) test installation, process discovery, renames and shutdown with disposable fixtures. The [compatibility run on Ubuntu, Apple Silicon macOS and Windows](https://github.com/iamsoroush/agent-hq/actions/runs/52353246433) passed. It used real local processes with simulated session records and tested updates in Chromium. It did not sign in to Claude or Codex or make model calls.

### Ubuntu and macOS

Install Python and Git first. On recent Ubuntu releases, `sudo apt install git python3 python3-venv` provides the prerequisites. On macOS, use a current Python 3 installation. Check `python3 --version` before installing.

```bash
git clone https://github.com/iamsoroush/agent-hq.git
cd agent-hq
bash install.sh
```

From a terminal **in the project you want to monitor**, start the dashboard as your regular user. Leave existing agent sessions open.

```bash
~/.local/bin/agent-hq run --project "$PWD"
```

### Windows

Use PowerShell with Python and Git installed. Run `py -3 --version` to check the Python version. If your installation provides only `python`, substitute `python` for `py -3`.

```powershell
git clone https://github.com/iamsoroush/agent-hq.git
Set-Location agent-hq
py -3 install.py
```

From a PowerShell window **in the project you want to monitor**, run the following command.

```powershell
& "$HOME\.local\bin\agent-hq.cmd" run --project "$PWD"
```

### Open the dashboard

Open the **Open AgentHQ** link printed by the launcher. Ubuntu uses [http://127.0.0.1:4173/](http://127.0.0.1:4173/). On macOS and Windows the link includes a private sign-in code. Keep it secret. Open the new link after each restart. Press Ctrl+C in the dashboard terminal to stop it.

The **Live** indicator confirms a connection. Select it for counts and a link to the simulated demo. An empty map is normal until a matching CLI session is open.

Repeat `--project` to monitor more directories. Git worktrees of each selected repository are included automatically. Replace the example paths with existing directories.

```bash
~/.local/bin/agent-hq run --project "$HOME/code/web" --project "$HOME/code/api"
```

```powershell
& "$HOME\.local\bin\agent-hq.cmd" run --project "$HOME\code\web" --project "$HOME\code\api"
```

## Enable the monitor

**Simorgh** is an optional, long-lived monitoring session. Choose an installed CLI that is already signed in. Either choice can monitor both providers. Its model receives excerpts from your selected projects and consumes usage on that account. Read [Privacy and storage](#privacy-and-storage) before enabling it.

Stop any previous foreground run first. In your project, choose a harness. On Windows use native CLI executables or the standard npm installation with Node.js on PATH.

```bash
# Claude Code with Haiku
~/.local/bin/agent-hq run --project "$PWD" --harness claude --model haiku --effort medium

# Codex with the signed-in account's default model
~/.local/bin/agent-hq run --project "$PWD" --harness codex --effort medium
```

```powershell
# Windows PowerShell, pick one
& "$HOME\.local\bin\agent-hq.cmd" run --project "$PWD" --harness claude --model haiku --effort medium
& "$HOME\.local\bin\agent-hq.cmd" run --project "$PWD" --harness codex --effort medium
```

| Mode | What runs |
| --- | --- |
| `--harness none` (default) | Observe sessions, explicit prompts, activity and recorded messages locally. Previously saved assessments may still appear. |
| `--harness claude` or `--harness codex` | Also assign roles, describe work, review completed replies for unanswered questions and distinguish pauses from completion. |
| Add `--manual-only` to a CLI choice | Start Simorgh for questions you ask in the dashboard. Skip automatic assessments. |

Select **Simorgh** to see wake counts, pending work and errors, or ask a question such as “Which agents are waiting on me?” Model and effort support depends on the installed CLI and your account. The Codex adapter uses ChatGPT login. Use `run --help` with your platform’s launcher for all options.

### When Simorgh wakes

- On startup, discovery of a new session and observed context compaction, AgentHQ batches role and assignment reviews after about five seconds. The monitor considers the assignment, recent directions, team relationships, tool activity and messages.
- After a final reply, AgentHQ waits at least 30 seconds before a separate idle review. New activity cancels an obsolete review. These reviews are limited to one batch per five minutes, six per rolling hour and 40 per local day. Startup, compaction, new session reviews and manual questions have separate triggers.
- Map navigation, animations, tool events and session renames do not independently trigger model calls. Simorgh sleeps between requests.

## Read the map

| On the map | How to use it |
| --- | --- |
| **Working**, **Idle**, **Needs input**, **Blocked**, **Done**, **Error** | Select a status to highlight matching agents. A waving agent needs your input. A blocked worker may be waiting for its parent. Check the original CLI to reply or approve work. |
| Matching uniforms and a shared crest | The first Claude teammate creates a shared workspace. The last one leaving dissolves it. An idle teammate still counts until it leaves the roster. A lead title alone never creates a team. |
| Blue boundary | A parent and its subagents. Hover the parent for a live roster and Claude runs marked finished in the last 30 minutes. A resumed worker returns under the same display name. |
| Green and gold rings | Solo agents and independent agents with observed conversations. Select a connection to see recorded exchanges. A moving courier represents a new delivery. |
| Nameplate | A gold header shows your assigned session name first. The Persian display name stays underneath. Without a custom name, the Persian name heads the plate. Hover or tap to read a long title in full. |
| **Assignments**, **Dispatches**, **History** | Switch between live work and descriptions, search current messages, or inspect recent exchanges. Use the list view on narrow screens. |

**Working and Needs input can overlap.** A Codex agent can ask a question and keep working. The amber question badge stays on the green activity label, and both filters include the agent. Hover or tap for all pending prompts, or open Dispatches. Reply in the original session. AgentHQ matches structured replies to individual questions. Tool acknowledgements and unrelated messages leave the prompts open. A cancelled request, an aborted turn or a new turn clears outstanding prompts from that turn. Passive detection depends on Codex recording the request and its reply in the observed transcript.

**When a team dissolves**, the remaining agent returns to the parent group if it has subagents, the linked group if it has recorded exchanges with other open agents, or the solo group otherwise. Its role and session title are independent of that grouping.

Hover a character or tap it for details. **Copy** uses the native session ID when available. A worker without a separate resumable session shows its owner's ID when known. Select **Characters** to browse the 12 roles. A character override only changes that browser's artwork.

**Team Leads** raise their standard. Teammates and workers salute in sequence. Select **Rally team** to replay it. Simorgh receives separate counts for direct workers and team members. Choosing Team Lead requires a registered lead or evidence of an explicit appointment. Delegating subagents alone does not establish that role.

**Other parents** have a brass leash for each open subagent. It sways and pulls taut with the cartoon whip. After a pair exchanges messages, click the leash to open its history. New messages travel along the same chain. Select **Blow whistle** to include idle workers. Focus a banner to limit the action to one group. Both animations run locally and never send messages or change task states. Pause animations without pausing the feed.

## Run in the background

Stop the foreground instance first. On Linux with systemd user services, `start` saves the full selection, enables the service for future logins and starts it immediately. Add the same project, model and networking options as for `run`. Running `start` again **replaces** the saved options, so repeat every project you want to keep.

```bash
~/.local/bin/agent-hq start --project "$PWD"
~/.local/bin/agent-hq status
~/.local/bin/agent-hq logs
~/.local/bin/agent-hq restart
~/.local/bin/agent-hq stop
```

`status`, `logs`, `stop` and `restart` control only the systemd service. `stop` leaves it enabled for future logins. A foreground `run` does not replace saved service settings.

### Other options

- `--port 5173` changes the HTTP port. Use a free port from 1024 to 65535.
- `--local-only` is the default. `--tailscale` requests an additional listener on the machine's personal Tailscale IPv4 address. It requires the local `tailscale` command and an untagged node. Only untagged devices belonging to the same Tailscale user are accepted. If the address is unavailable, try loopback and check the logs.
- `--request-project PATH` enables a specialized file handoff convention for one selected project. It checks for observed successful writes to `~/designer/requests/*.md` and `~/integrator/requests/*.md`. The project path must also be selected with `--project`. Ordinary CLI messaging needs no inbox setup.

## Privacy and storage

Treat the dashboard as sensitive. It can show session IDs, file names, task descriptions and private messages. On Linux, local requests are checked against socket ownership. On macOS and Windows, opening the private link sets a browser session cookie valid for that server run. Anyone with the link on the same machine could access the dashboard. The HTTP service has no password login. Avoid public tunnels, reverse proxies and shared browser sessions.

- **Observation** reads session metadata and transcripts, including local Claude session registries, team files, Codex thread locks and open rollout files. Discovery uses process identity, working directories, CLI flags and open files. macOS and Windows use psutil to inspect same-user processes about once a second. If the OS withholds an open file, a session may be missing. See the [psutil notes on Windows file handles](https://psutil.io/faq/). No terminal capture is required. Supported home overrides include `CLAUDE_CONFIG_DIR` and `CODEX_HOME`. The reader also checks `~/.claude` and `~/.claude-second`.
- **Model access** sends selected assignment, direction, activity and message excerpts to the chosen CLI. Manual questions include recent excerpts from the current view. All selected projects share a monitor conversation. Project tabs do not isolate its context. Redaction is best effort. The CLI may retain the conversation. Use the default passive mode for projects you cannot share with a model.
- **Local files** live under `~/.local/share/agent-hq/`. The private `hq.sqlite` database stores names, assessments, links, call times and monitor thread IDs. Message history is read into memory from the source logs. The browser stores character overrides locally. The background service uses `~/.config/agent-hq/live.json` and `~/.config/systemd/user/agent-hq.service`.

**Limits.** AgentHQ depends on the records each CLI exposes. Remote sessions, missing prompts, old exchanges, custom messaging transports and automatically generated titles can be hard to identify. The reader starts with a bounded transcript window. History keeps up to 70 recent outgoing messages per session and 400 per project, with a 50,000-character message cap. A Claude worker that never receives an end marker can remain visible until its parent closes. Verify consequential decisions in the original CLI.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Empty map | Confirm the project path, user, machine and OS. Start a CLI in the selected directory and send a prompt so it has a transcript. Open **Live** to inspect the feed. |
| Simorgh says **Off**, or roles show **Unassigned** | Passive mode is working. Select a harness at launch for automatic roles. With a harness enabled, check **Simorgh** for login, model or usage errors. |
| Browser cannot connect or returns 403 | Use the latest link printed by the launcher. On macOS and Windows the bare local address requires an existing session cookie. For a remote Linux host, use the optional personal Tailscale listener. Check for an existing instance on that port. |
| No systemd user bus | Use `run` instead of `start`. |
| Missing `venv` or wrong Python | Install the venv package for your Python version. To choose an interpreter, run `PYTHON=python3.12 bash install.sh`. |
| CLI works in a shell but the service cannot find it | Check `command -v claude` or `command -v codex` and rerun `start` from that shell with your full options. |

## Update or remove

Stop the running dashboard, run `git pull --ff-only` in the checkout and repeat the install command for your OS. Restart the background service or relaunch your foreground command. Updates retain the local database.

On Linux, to remove the background service, run `~/.local/bin/agent-hq uninstall`. Stop any foreground process separately. The launcher and private data are retained. For full removal, delete `~/.local/bin/agent-hq` (on Windows, `~/.local/bin/agent-hq.cmd`), `~/.local/share/agent-hq/` and `~/.config/agent-hq/` after saving anything you want to keep. This does not clear CLI histories or browser storage.

## Development

From the repository root after installation, run the offline unit tests. They use temporary fixtures and require no CLI login.

```bash
py="$HOME/.local/share/agent-hq/venv/bin/python"
PYTHONPATH=src "$py" -m unittest discover -s tests
```

For the optional browser test, install Playwright in the same environment. It starts a temporary server and checks renames for both providers using simulated sessions.

```bash
"$py" -m pip install playwright
"$py" -m playwright install chromium
PYTHONPATH=src "$py" tests/rename_flow.py
```

On Windows PowerShell use the virtual environment under `Scripts`.

```powershell
$py = "$HOME\.local\share\agent-hq\venv\Scripts\python.exe"
$env:PYTHONPATH = "src"
& $py -m unittest discover -s tests
& $py -m pip install playwright
& $py -m playwright install chromium
& $py tests/rename_flow.py
```

`tests/native_smoke.py` installs a temporary copy and uses two Node.js processes with synthetic session records. It checks project isolation, local access, discovery, renames and session exits. Node.js is required for this fixture only. The other browser scripts expect a populated service. `tests/worker.py` uses a real CLI login and may consume model usage. Keep personal screenshots, logs and session data out of commits and issue reports.

Session discovery is in [observe.py](src/observe.py), state and reviews in [state.py](src/state.py) and [judgments.py](src/judgments.py), and the optional CLI adapters in [monitor.py](src/monitor.py). The [server](src/server.py) streams updates to the [live map](src/live.js) using server-sent events.

## Font attribution

The embedded Geist fonts are distributed under the [SIL Open Font License](OFL.txt).
