"""Open and label SDLC task tabs in the caller's verified Rex session."""

import argparse
import fcntl
import hashlib
import json
import os
import pwd
import re
import secrets
import shutil
import stat
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit


TASK_ENV = "AI_AGENTS_SDLC_REX_TASK"
KEY_ENV = "AI_AGENTS_SDLC_REX_KEY"
ATTEMPT_ENV = "AI_AGENTS_SDLC_REX_ATTEMPT"
HARNESSES = ("claude", "opencode", "codex", "omp")
TASK_ID = re.compile(r"[A-Za-z0-9#][A-Za-z0-9._#-]{0,63}")


def rex(*args):
    command = ["rex", "--autostart=false", *args]
    operation = args[4] if args[:2] == ("api", "call") else " ".join(args[:2])
    try:
        return subprocess.run(command, capture_output=True, text=True, check=True, timeout=20).stdout
    except FileNotFoundError as error:
        raise ValueError("Rex CLI is unavailable on PATH.") from error
    except subprocess.CalledProcessError as error:
        raise ValueError(f"Rex {operation} failed (exit {error.returncode}).") from error
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"Rex {operation} timed out.") from error


def rex_json(*args):
    result = json.loads(rex(*args))
    if not isinstance(result, dict):
        raise ValueError("Unexpected Rex response.")
    return result


def full_id(value, kind):
    return isinstance(value, str) and re.fullmatch(
        kind + r":[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value
    )


def harness_process(process, executable):
    executable = executable.resolve()
    paths = {executable}
    # The npm Codex launcher runs an installed native binary in the same npm scope.
    package = executable.parent.parent
    if executable.name == "codex.js" and package.name == "codex" and package.parent.name == "@openai":
        for scope in (package.parent, package / "node_modules/@openai"):
            paths.update(path.resolve() for path in scope.glob("codex-*/vendor/*/bin/codex"))
    candidates = [process.get("foreground"), process.get("child"), *(process.get("ancestors") or [])]
    return next((candidate for candidate in candidates if candidate and
                 any(candidate.get(field) and Path(candidate[field]).resolve() in paths
                     for field in ("path", "invoked_path", "script"))), None)


def caller_ancestors():
    result = subprocess.run(["ps", "-axo", "pid=,ppid="], check=True, capture_output=True, text=True, timeout=3)
    parents = dict(tuple(map(int, row.split())) for row in result.stdout.splitlines())
    ancestors, pid = set(), os.getpid()
    while pid in parents and pid not in ancestors:
        ancestors.add(pid)
        pid = parents[pid]
    return ancestors


def block_call(session_id, block_id, method):
    return rex_json("block", "call", "-s", session_id, "-b", block_id, method)


def origin(harness, executable):
    # Rex's environment selects a candidate only. In particular, whoami may
    # resolve the same inherited ID for a tool running outside that terminal.
    block_id = os.environ.get("REX_BLOCK")
    unlinked = "No verifiable Rex origin: this tool could not link itself to its Rex pane."
    if harness == "opencode":
        unlinked += " For a future handoff, start OpenCode in Rex with `opencode --standalone`."
    if not full_id(block_id, "block"):
        raise ValueError(unlinked)
    identity = rex_json("whoami", "--json")
    if identity.get("principal", {}).get("transport") != "unix" or not identity.get("host_id"):
        raise ValueError("Rex could not verify the local server.")
    details = rex_json("block", "inspect", "-s", block_id, block_id, "--json")
    block = details.get("block", {})
    session_id, window_id = details.get("session_id"), block.get("window_id")
    if (not full_id(session_id, "session") or not full_id(window_id, "window") or block.get("block_id") != block_id
            or block.get("host_id") != identity["host_id"]):
        raise ValueError("Rex could not verify that this pane belongs to the current session and host.")
    state = block_call(session_id, block_id, "process")
    process = harness_process(state, executable)
    if state.get("last_exit") is not None or not process:
        raise ValueError("The Rex pane does not show the current harness running.")
    pid = process.get("pid")
    try:
        linked = type(pid) is int and pid > 1 and pid in caller_ancestors()
    except (OSError, ValueError, subprocess.SubprocessError):
        linked = False
    if not linked:
        raise ValueError(unlinked)
    return session_id, window_id, details


def recheck_origin(harness, executable, previous):
    session_id, window_id, details = previous
    current_session, current_window, current_details = origin(harness, executable)
    if (current_session != session_id or current_window != window_id
            or any(current_details["block"][key] != details["block"][key] for key in ("block_id", "host_id"))):
        raise ValueError("The verified Rex origin changed before the operation.")


def windows(session_id):
    listing = rex_json("window", "ls", "-s", session_id, "--json")
    records = listing.get("windows")
    if (listing.get("session_id") != session_id or not isinstance(records, list)
            or not all(isinstance(item, dict) and isinstance(item.get("label"), str)
                       and full_id(item.get("window_id"), "window") for item in records)):
        raise ValueError("Could not verify the current Rex session's tab list.")
    return {item["window_id"]: item["label"] for item in records}


def panes(session_id):
    records = rex_json("block", "ls", "-s", session_id, "--json").get("blocks")
    if not isinstance(records, list) or not all(isinstance(pane, dict) for pane in records):
        raise ValueError("Could not verify the current Rex session's pane list.")
    return records


def done_label(task_id):
    return f"✓ {task_id} — Safe to close"


def pane_label(key):
    return f"SDLC {key}"


def work_item_key(url):
    parts = urlsplit(url)
    path = parts.path.rstrip("/")
    if parts.hostname == "linear.app" and re.match(r"^/[^/]+/issue/[^/]+", path):
        # Linear's optional title slug changes when the issue is retitled.
        path = "/".join(path.split("/")[:4])
    return hashlib.sha256(f"{parts.scheme}://{parts.netloc.lower()}{path}".encode()).hexdigest()


def task_record(session_id, key):
    # Rex spawns programs with its own environment, independent of the caller's
    # HOME and XDG_STATE_HOME. Both commands use the same local account.
    home = Path(pwd.getpwuid(os.geteuid()).pw_dir)
    if not home.is_absolute() or not home.is_dir():
        raise ValueError("Could not verify the local account's home directory for Rex task records.")
    state = home / ".local/state/ai-agents/rex-tasks"
    return state / session_id.removeprefix("session:") / f"{key}.json"


@contextmanager
def locked_record(record):
    record.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    location = record.parent.lstat()
    if not stat.S_ISDIR(location.st_mode) or location.st_uid != os.geteuid() or location.st_mode & 0o077:
        raise ValueError("Rex task records require a private directory owned by the local account.")
    with record.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("A Rex handoff for this work item is already in progress.") from error
        yield


def read_record(record):
    stored = json.loads(record.read_text()) if record.is_file() else {}
    if not isinstance(stored, dict):
        raise ValueError("The Rex task record is invalid.")
    return stored


def save_record(record, stored):
    pending = record.with_suffix(".tmp")
    pending.write_text(json.dumps(stored))
    pending.replace(record)


def prepare_launch(previous, intent, window_ids, pane_list, retry):
    pane_ids = [pane.get("block_id") for pane in pane_list]
    if not all(full_id(block_id, "block") for block_id in pane_ids):
        raise ValueError("Could not verify the current Rex session's complete pane inventory.")
    inventory = {"windows": sorted(window_ids), "panes": sorted(pane_ids)}
    unconfirmed = previous and "block_id" not in previous
    if retry:
        if not unconfirmed or previous.get("retried"):
            raise ValueError("No unconfirmed Rex launch is eligible for another retry.")
        if previous.get("before") != inventory or any(previous.get(key) != value for key, value in intent.items()):
            raise ValueError("Could not verify absence of the prior Rex launch in the same session and project.")
        return {**previous, "retried": True}
    if unconfirmed:
        raise ValueError("A prior Rex launch is unconfirmed. Verify absence and ask the user before retrying.")
    return {**intent, "attempt": secrets.token_hex(16), "before": inventory}


def installed_harness(harness):
    executable = shutil.which(harness)
    if not executable:
        raise ValueError(f"The current harness ({harness}) is unavailable on PATH.")
    return Path(executable).absolute()


def check_origin(args):
    origin(args.harness, installed_harness(args.harness))
    print("Verified the current Rex pane.")


def verify_startup(session_id, block_id, executable, project):
    for attempt in range(3):
        state = block_call(session_id, block_id, "process")
        if state.get("last_exit") is not None:
            break
        process = harness_process(state, executable)
        if process and process.get("cwd"):
            if Path(process["cwd"]).resolve() != project:
                raise ValueError("The new harness is running in a different project directory.")
            return
        if attempt < 2:
            time.sleep(0.5)
    raise ValueError("Could not verify the requested harness and project directory in the new tab.")


def launch(args):
    if TASK_ENV in os.environ:
        raise ValueError("This is already an SDLC task tab. Continue in this conversation.")
    task_url = urlsplit(args.url)
    if (not TASK_ID.fullmatch(args.task_id)
            or not re.fullmatch(r"https?://[A-Za-z0-9.\-:\[\]]+/[A-Za-z0-9/%._~-]+", args.url)
            or not task_url.hostname or task_url.username or task_url.password):
        raise ValueError("Provide the provider's plain task ID and canonical HTTP(S) issue URL.")

    project = Path(args.project_dir)
    if not project.is_absolute() or not project.is_dir():
        raise ValueError("Pass the intended project or worktree as an existing absolute directory.")
    project = project.resolve(strict=True)
    executable = installed_harness(args.harness)
    verified = origin(args.harness, executable)
    session_id, _, details = verified
    key = work_item_key(args.url)
    intent = {
        "task_id": args.task_id,
        "source": args.source,
        "harness": args.harness,
        "project_dir": str(project),
        "host_id": details["block"]["host_id"],
    }
    start = ("This is tracker-triggered work; verify its ready marker."
             if args.source == "tracker" else "The user directly requested this work during intake.")
    prompt = (f"Use the sdlc-workflow skill for {args.task_id}: {args.url}. {start} "
              "This is the Rex task tab; do not hand off again. "
              "Resolve the work item and obtain human approval for the implementation plan before editing.")

    command = [str(executable)]
    if args.harness == "opencode":
        # A shared background service cannot prove which TUI owns its shell
        # tool. Keep the new tab's tool execution under its own TUI.
        command.extend(["--standalone", "--prompt"])
    elif args.harness == "omp":
        overlay = Path(__file__).resolve().with_name("omp-fresh.yml")
        if not overlay.is_file():
            raise ValueError("OMP's fresh-session overlay is missing. Resync the SDLC skill.")
        command.extend(["--config", str(overlay)])
    command.append(prompt)

    # Rex and the local record use the canonical work item, not its display ID.
    request_key = hashlib.sha256(f"{session_id}\n{key}".encode()).hexdigest()
    options = {
        "shell": "none",
        "command": command,
        "cwd": str(project),
        "path_prepend": [str(executable.parent)],
        "env": {TASK_ENV: args.task_id, KEY_ENV: key},
        "exit": {"on_completion": False},
    }
    request = {
        "idempotency_key": f"sdlc-{request_key}",
        "window_label": args.task_id,
        "layout": {"block": {
            "flavor": "com.superlogical.terminal.shell",
            "label": pane_label(key),
            "options": options,
        }},
    }
    record = task_record(session_id, key)
    with locked_record(record):
        window_ids = windows(session_id)
        previous = read_record(record)
        previous_block = previous.get("block_id")
        if previous.get("window_id") in window_ids:
            raise ValueError("A Rex tab for this work item already exists in this session.")
        pane_list = panes(session_id)
        if any(pane.get("label") == pane_label(key) or (previous_block and pane.get("block_id") == previous_block)
               for pane in pane_list):
            raise ValueError("A Rex tab for this work item already exists in this session.")
        stored = prepare_launch(previous, intent, window_ids, pane_list, args.retry_unconfirmed)
        options["env"][ATTEMPT_ENV] = stored["attempt"]
        create_args = json.dumps(request)
        recheck_origin(args.harness, executable, verified)
        # A lost create reply must not erase the intended harness, project or
        # launch identity that the task pane will need to prove at completion.
        save_record(record, stored)
        try:
            created = rex_json("api", "call", "-s", session_id, "session.new_window", create_args)
            window_id, blocks = created.get("window_id"), created.get("block_ids")
            if (not full_id(window_id, "window") or not isinstance(blocks, list)
                    or len(blocks) != 1 or not full_id(blocks[0], "block")):
                raise ValueError("Could not identify the created task tab.")
            if windows(session_id).get(window_id) != args.task_id:
                raise ValueError("Could not verify the created task tab.")
            verify_startup(session_id, blocks[0], executable, project)
            save_record(record, {**stored, "window_id": window_id, "block_id": blocks[0]})
        except (OSError, ValueError) as error:
            raise ValueError(f"{error} Inspect session {session_id} before any retry; leave any created tab open.") from error
    print(f"Rex task tab {args.task_id}: {window_id} ({blocks[0]}), session {session_id}.")


def native_done(session_id, details):
    # The Rex method is read-only; a status report must reach the right PTY
    # as output. Shell-tool stdout is usually captured and cannot do that.
    if "program_status" not in details.get("api", {}).get("methods", {}):
        return "unsupported"
    block_id = details["block"]["block_id"]

    def verified_status():
        records = block_call(session_id, block_id, "program_status").get("records", [])
        return any(record.get("id") == "sdlc-workflow" and record.get("state") == "done" for record in records)

    try:
        if verified_status():
            return "verified"
        with open("/dev/tty", "wb") as tty:
            process = block_call(session_id, block_id, "process")
            foreground = process.get("foreground") or process.get("child") or {}
            pid = foreground.get("pid")
            if not isinstance(pid, int) or pid <= 0 or os.tcgetpgrp(tty.fileno()) != os.getpgid(pid):
                return "unavailable (no verified task TTY)"
            tty.write(b"\x1b]7501;state=done:id=sdlc-workflow:app=sdlc-workflow\x1b\\")
            tty.flush()
        return "verified" if verified_status() else "unverified after sending"
    except (OSError, ValueError):
        return "unavailable (could not write to or query the verified task pane)"


def complete(args):
    task_id = os.environ.get(TASK_ENV, "")
    key = os.environ.get(KEY_ENV, "")
    attempt = os.environ.get(ATTEMPT_ENV, "")
    if (not TASK_ID.fullmatch(task_id) or not re.fullmatch(r"[a-f0-9]{64}", key)
            or not re.fullmatch(r"[a-f0-9]{32}", attempt)):
        raise ValueError("Completion must run from the SDLC task tab.")
    executable = installed_harness(args.harness)
    verified = origin(args.harness, executable)
    session_id, window_id, details = verified
    record = task_record(session_id, key)
    block_id = details["block"]["block_id"]
    host_id = details["block"]["host_id"]
    with locked_record(record):
        stored = read_record(record)
        if (stored.get("task_id") != task_id or stored.get("harness") != args.harness
                or stored.get("attempt") != attempt or stored.get("host_id") != host_id):
            raise ValueError("Current Rex window and pane do not match the recorded task launch.")
        bound = "block_id" in stored or "window_id" in stored
        if bound and (stored.get("block_id") != block_id or stored.get("window_id") != window_id):
            raise ValueError("Current Rex window and pane are not the recorded task tab.")
        label = windows(session_id).get(window_id)
        if label is None:
            raise ValueError("Could not verify the recorded Rex task tab.")
        if not bound:
            matches = [pane for pane in panes(session_id) if pane.get("label") == pane_label(key)]
            if (len(matches) != 1 or matches[0].get("block_id") != block_id
                    or matches[0].get("window_id") != window_id or matches[0].get("host_id") != host_id):
                raise ValueError("Could not uniquely verify the unconfirmed Rex task pane.")
            project = stored.get("project_dir")
            if not isinstance(project, str) or not Path(project).is_absolute():
                raise ValueError("The launch record has no verified project directory.")
            verify_startup(session_id, block_id, executable, Path(project))
        if not bound or label != done_label(task_id):
            recheck_origin(args.harness, executable, verified)
        if not bound:
            save_record(record, {**stored, "window_id": window_id, "block_id": block_id})
        if label != done_label(task_id):
            rex("window", "rename", "-s", session_id, window_id, done_label(task_id))
            if windows(session_id).get(window_id) != done_label(task_id):
                raise ValueError("Could not verify the Rex completion title.")
    print(done_label(task_id))
    print(f"Native Rex indicator: {native_done(session_id, details)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    check = commands.add_parser("check-origin", help="verify the calling Rex pane without making changes")
    check.set_defaults(run=check_origin)
    open_tab = commands.add_parser("open", help="open an opted-in task in a fresh conversation")
    open_tab.add_argument("--source", choices=("direct", "tracker"), required=True)
    open_tab.add_argument("--task-id", required=True)
    open_tab.add_argument("--url", required=True)
    open_tab.add_argument("--project-dir", required=True)
    open_tab.add_argument("--retry-unconfirmed", action="store_true",
                          help="retry once after verifying absence and obtaining user authorization")
    open_tab.set_defaults(run=launch)
    finish = commands.add_parser("complete", help="label the current task tab after all SDLC gates pass")
    finish.set_defaults(run=complete)
    for action in (check, open_tab, finish):
        action.add_argument("--harness", choices=HARNESSES, required=True)
    args = parser.parse_args()
    try:
        args.run(args)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Rex handoff: {error}\n")


if __name__ == "__main__":
    main()
