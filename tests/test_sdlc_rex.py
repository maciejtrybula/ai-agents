import argparse
import contextlib
import io
import json
import os
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


ROOT = Path(__file__).resolve().parents[1]
SKILL = Path("skills/sdlc-workflow")
SOURCE = ROOT / ".claude" / SKILL
HELPER = "scripts/rex-task.py"
TASK = runpy.run_path(str(SOURCE / HELPER))
TASK_ENV = TASK["TASK_ENV"]
KEY_ENV = TASK["KEY_ENV"]
ATTEMPT_ENV = TASK["ATTEMPT_ENV"]
ATTEMPT = "a" * 32
SESSION = "session:00000000-0000-0000-0000-000000000001"
WINDOW = "window:00000000-0000-0000-0000-000000000002"
BLOCK = "block:00000000-0000-0000-0000-000000000003"
TASK_WINDOW = "window:00000000-0000-0000-0000-000000000004"
TASK_BLOCK = "block:00000000-0000-0000-0000-000000000005"
URL = "https://github.com/example/project/issues/42"
KEY = TASK["work_item_key"](URL)
DONE = "✓ #42 — Safe to close"


class RexTaskTest(unittest.TestCase):
    def setUp(self):
        state = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"REX_BLOCK": BLOCK, "XDG_STATE_HOME": f"{state}/intake"}, clear=True))
        self.enterContext(patch.object(TASK["pwd"], "getpwuid", return_value=SimpleNamespace(pw_dir=state)))
        self.enterContext(patch.object(TASK["secrets"], "token_hex", return_value=ATTEMPT))
        self.run = self.enterContext(patch.object(TASK["subprocess"], "run"))
        self.which = self.enterContext(patch.object(TASK["shutil"], "which", side_effect=lambda name: f"/test bin/{name}"))
        self.ancestors = MagicMock(return_value={42, 43})
        self.enterContext(patch.dict(TASK["origin"].__globals__, {"caller_ancestors": self.ancestors}))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def set_responses(self, *responses):
        self.run.side_effect = [
            item if isinstance(item, Exception) else subprocess.CompletedProcess([], 0, json.dumps(item), "")
            for item in responses
        ]

    def origin(self, harness="claude", window=WINDOW, block=BLOCK, pid=42, native=False):
        return [
            {"host_id": "test-host", "principal": {"transport": "unix"}},
            {
                "session_id": SESSION,
                "block": {"window_id": window, "block_id": block, "host_id": "test-host"},
                "api": {"methods": {"program_status": {}} if native else {}},
            },
            self.process(harness, pid),
        ]

    @staticmethod
    def process(harness, pid=42, cwd=ROOT):
        return {"foreground": {"pid": pid, "path": f"/test bin/{harness}", "cwd": str(cwd)}}

    @staticmethod
    def listing(*windows):
        return {"session_id": SESSION, "windows": [
            {"window_id": window_id, "label": label} for window_id, label in windows
        ]}

    def launch(self, **overrides):
        args = {
            "harness": "claude", "source": "direct", "task_id": "#42", "url": URL,
            "project_dir": str(ROOT), "retry_unconfirmed": False,
        }
        TASK["launch"](argparse.Namespace(**(args | overrides)))

    def complete(self):
        TASK["complete"](argparse.Namespace(harness="claude"))

    @staticmethod
    def task_env(block=BLOCK):
        return {TASK_ENV: "#42", KEY_ENV: KEY, ATTEMPT_ENV: ATTEMPT, "REX_BLOCK": block}

    @staticmethod
    def intent(**binding):
        return {
            "task_id": "#42", "source": "direct", "harness": "claude", "project_dir": str(ROOT),
            "host_id": "test-host", "attempt": ATTEMPT, "before": {"windows": [WINDOW], "panes": []}, **binding,
        }

    @staticmethod
    def marked_pane(**overrides):
        return {
            "label": f"SDLC {KEY}", "block_id": TASK_BLOCK, "window_id": TASK_WINDOW,
            "host_id": "test-host", **overrides,
        }

    def command(self, index):
        call = self.run.call_args_list[index]
        self.assertEqual(call.args[0][:2], ["rex", "--autostart=false"])
        self.assertFalse(call.kwargs.get("shell", False))
        return call.args[0][2:]

    def launch_responses(self, harness="claude", startup=None):
        return [
            *self.origin(harness), self.listing((WINDOW, "intake")), {"blocks": []}, *self.origin(harness),
            {"window_id": TASK_WINDOW, "block_ids": [TASK_BLOCK]},
            self.listing((WINDOW, "intake"), (TASK_WINDOW, "#42")),
            self.process(harness) if startup is None else startup,
        ]

    def test_four_interactive_launch_paths_and_idempotency(self):
        overlay = str(SOURCE / "scripts/omp-fresh.yml")
        harnesses = {
            "claude": [], "opencode": ["--standalone", "--prompt"], "codex": [], "omp": ["--config", overlay],
        }
        keys = set()
        for harness, flags in harnesses.items():
            with self.subTest(harness=harness):
                self.run.reset_mock()
                TASK["task_record"](SESSION, KEY).unlink(missing_ok=True)
                self.set_responses(*self.launch_responses(harness))
                self.launch(harness=harness, source="tracker")
                self.assertEqual(self.command(1), ["block", "inspect", "-s", BLOCK, BLOCK, "--json"])
                self.assertEqual(self.command(7), ["block", "call", "-s", SESSION, "-b", BLOCK, "process"])
                create = self.command(8)
                self.assertEqual(create[:5], ["api", "call", "-s", SESSION, "session.new_window"])
                params = json.loads(create[5])
                keys.add(params["idempotency_key"])
                self.assertEqual(params["window_label"], "#42")
                self.assertEqual(params["layout"]["block"]["label"], f"SDLC {KEY}")
                options = params["layout"]["block"]["options"]
                self.assertEqual(options["command"][:-1], [f"/test bin/{harness}", *flags])
                self.assertEqual(options["shell"], "none")
                self.assertEqual(options["cwd"], str(ROOT))
                self.assertEqual(options["env"], {TASK_ENV: "#42", KEY_ENV: KEY, ATTEMPT_ENV: ATTEMPT})
                self.assertEqual(options["exit"], {"on_completion": False})
                self.assertIn(f"#42: {URL}", options["command"][-1])
                self.assertIn("verify its ready marker", options["command"][-1])
                self.assertIn("do not hand off again", options["command"][-1])
                self.assertIn("obtain human approval", options["command"][-1])
                self.assertEqual(self.command(10), ["block", "call", "-s", SESSION, "-b", TASK_BLOCK, "process"])
        self.assertEqual(len(keys), 1)
        self.assertEqual(Path(overlay).read_text(), "autoResume: false\n")

    def test_distinct_work_items_can_share_display_id(self):
        self.set_responses(*self.launch_responses())
        self.launch()
        first_key = json.loads(self.command(8)[5])["idempotency_key"]
        self.run.reset_mock()
        second = "https://github.com/example/other/issues/42"
        responses = self.launch_responses()
        responses[3] = self.listing((WINDOW, "#42"))
        responses[4] = {"blocks": [{"block_id": BLOCK, "label": f"SDLC {KEY}"}]}
        self.set_responses(*responses)
        self.launch(url=second)
        self.assertNotEqual(json.loads(self.command(8)[5])["idempotency_key"], first_key)
        self.assertEqual(TASK["work_item_key"]("https://linear.app/x/issue/ENG-12/before"),
                         TASK["work_item_key"]("https://linear.app/x/issue/ENG-12/after"))

    def test_existing_task_after_tab_and_pane_rename_blocks_reattempt(self):
        self.set_responses(*self.launch_responses())
        self.launch()
        self.run.reset_mock()
        self.set_responses(*self.origin(), self.listing((TASK_WINDOW, "renamed")), {"blocks": [
            {"block_id": TASK_BLOCK, "label": "also renamed"},
        ]})
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.launch()
        self.assertEqual(self.run.call_count, 4)

    def test_pending_duplicate_and_ambiguous_create(self):
        self.set_responses(*self.launch_responses()[:8], subprocess.TimeoutExpired("rex", 20))
        with self.assertRaisesRegex(ValueError, "Inspect session .* before any retry"):
            self.launch()
        self.assertEqual(self.run.call_count, 9)
        # A first create that reached Rex but timed out locally can be found by
        # its canonical pane marker even before the local record is written.
        self.set_responses(*self.origin(), self.listing(), {"blocks": [{"label": f"SDLC {KEY}"}]})
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.launch(retry_unconfirmed=True)

    def test_definitive_rejection_can_retry_once_with_unchanged_inventory(self):
        create = subprocess.CalledProcessError(1, "rex", stderr="Rex rejected window creation")
        before = self.launch_responses()[:8]
        self.set_responses(*before, create)
        with self.assertRaisesRegex(ValueError, "failed \\(exit 1\\)"):
            self.launch()
        request = self.command(8)

        self.run.reset_mock()
        self.set_responses(*before)
        with self.assertRaisesRegex(ValueError, "ask the user before retrying"):
            self.launch()
        self.assertEqual(self.run.call_count, 5)

        self.run.reset_mock()
        self.set_responses(*self.launch_responses())
        with patch.object(TASK["secrets"], "token_hex", return_value="b" * 32):
            self.launch(retry_unconfirmed=True)
        self.assertEqual(self.command(8), request)
        self.assertIn("Rex task tab", self.output.getvalue())

    def test_retry_rejects_changed_inventory_and_is_bounded_after_failure(self):
        before = self.launch_responses()[:8]
        timeout = subprocess.TimeoutExpired("rex", 20)
        self.set_responses(*before, timeout)
        with self.assertRaisesRegex(ValueError, "timed out"):
            self.launch()

        for inventory in (
            [self.listing((WINDOW, "intake"), (TASK_WINDOW, "renamed")), {"blocks": []}],
            [self.listing((WINDOW, "intake")), {"blocks": [{"block_id": TASK_BLOCK, "label": "renamed"}]}],
        ):
            self.run.reset_mock()
            self.set_responses(*self.origin(), *inventory)
            with self.assertRaisesRegex(ValueError, "Could not verify absence"):
                self.launch(retry_unconfirmed=True)
            self.assertEqual(self.run.call_count, 5)

        self.set_responses(*before, timeout)
        with self.assertRaisesRegex(ValueError, "timed out"):
            self.launch(retry_unconfirmed=True)
        self.run.reset_mock()
        self.set_responses(*before)
        with self.assertRaisesRegex(ValueError, "eligible for another retry"):
            self.launch(retry_unconfirmed=True)
        self.assertEqual(self.run.call_count, 5)

    def test_same_canonical_work_item_cannot_create_concurrently(self):
        record = TASK["task_record"](SESSION, KEY)
        record.parent.mkdir(parents=True, mode=0o700)
        self.set_responses(*self.origin())
        with record.with_suffix(".lock").open("a") as lock:
            TASK["fcntl"].flock(lock, TASK["fcntl"].LOCK_EX)
            with self.assertRaisesRegex(ValueError, "already in progress"):
                self.launch()
        self.assertEqual(self.run.call_count, 3)

    def test_timeout_recovers_unique_task_and_completes_despite_different_xdg(self):
        self.set_responses(*self.launch_responses()[:8], subprocess.TimeoutExpired("rex", 20))
        with self.assertRaisesRegex(ValueError, "Inspect session .* before any retry"):
            self.launch()
        record = TASK["task_record"](SESSION, KEY)
        self.assertEqual(json.loads(record.read_text()), self.intent())
        self.assertFalse(Path(os.environ["XDG_STATE_HOME"]).exists())
        self.run.reset_mock()
        with patch.dict(os.environ, self.task_env(TASK_BLOCK) | {
            "XDG_STATE_HOME": "/rex-server/xdg", "HOME": "/rex-server/home",
        }):
            self.assertEqual(TASK["task_record"](SESSION, KEY), record)
            origin = self.origin(window=TASK_WINDOW, block=TASK_BLOCK)
            self.set_responses(*origin,
                               self.listing((TASK_WINDOW, "#42")), {"blocks": [self.marked_pane()]},
                               self.process("claude"), *origin, None, self.listing((TASK_WINDOW, DONE)))
            self.complete()
        self.assertEqual(json.loads(record.read_text()), self.intent(window_id=TASK_WINDOW, block_id=TASK_BLOCK))
        self.assertEqual(self.command(8), ["block", "call", "-s", SESSION, "-b", TASK_BLOCK, "process"])
        self.assertEqual(self.command(9), ["window", "rename", "-s", SESSION, TASK_WINDOW, DONE])
        self.assertIn(DONE, self.output.getvalue())

    def test_recovery_rejects_mismatched_attempt_ambiguous_marker_and_wrong_cwd(self):
        record = TASK["task_record"](SESSION, KEY)
        record.parent.mkdir(parents=True, mode=0o700)
        record.write_text(json.dumps(self.intent()))
        origin = self.origin(window=TASK_WINDOW, block=TASK_BLOCK)
        with patch.dict(os.environ, self.task_env(TASK_BLOCK) | {ATTEMPT_ENV: "b" * 32}):
            self.set_responses(*origin)
            with self.assertRaisesRegex(ValueError, "do not match the recorded task launch"):
                self.complete()
        listing = self.listing((TASK_WINDOW, "#42"))
        with patch.dict(os.environ, self.task_env(TASK_BLOCK)):
            for matches in ([self.marked_pane(block_id=BLOCK)],
                            [self.marked_pane(), self.marked_pane(block_id=BLOCK)]):
                self.set_responses(*origin, listing, {"blocks": matches})
                with self.assertRaisesRegex(ValueError, "Could not uniquely verify"):
                    self.complete()
            self.set_responses(*origin, listing, {"blocks": [self.marked_pane()]}, self.process("claude", cwd=ROOT.parent))
            with self.assertRaisesRegex(ValueError, "different project directory"):
                self.complete()
        self.assertEqual(json.loads(record.read_text()), self.intent())
        self.assertFalse(any(call.args[0][2:4] == ["window", "rename"] for call in self.run.call_args_list))

    def test_no_recursion_or_prompt_injection(self):
        with patch.dict(os.environ, {TASK_ENV: "#42"}):
            with self.assertRaisesRegex(ValueError, "already an SDLC task tab"):
                self.launch()
        with self.assertRaisesRegex(ValueError, "canonical"):
            self.launch(url=f"{URL}?token=secret")
        with self.assertRaisesRegex(ValueError, "plain task ID"):
            self.launch(task_id="42; echo unexpected")
        self.run.assert_not_called()

    def test_unavailable_harness_or_unverified_pane_never_creates_tab(self):
        with patch.dict(os.environ, {"REX_BLOCK": ""}):
            with self.assertRaisesRegex(ValueError, "No verifiable Rex origin"):
                self.launch()
        self.run.assert_not_called()
        self.set_responses(FileNotFoundError("rex"))
        with self.assertRaisesRegex(ValueError, "Rex CLI is unavailable"):
            self.launch()
        self.set_responses({"principal": {"transport": "tcp"}})
        with self.assertRaisesRegex(ValueError, "verify the local server"):
            self.launch()
        with patch.object(TASK["shutil"], "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "current harness .* unavailable"):
                self.launch()
        self.assertEqual(self.run.call_count, 2)

    def test_same_live_harness_in_other_pane_is_not_origin_evidence(self):
        responses = self.origin("opencode", pid=99)
        responses[0].update(block_id=BLOCK, session_id=SESSION)
        self.set_responses(*responses)
        with self.assertRaisesRegex(ValueError, r"No verifiable Rex origin.*opencode --standalone"):
            self.launch(harness="opencode")
        self.assertEqual(self.run.call_count, 3)
        self.set_responses(*self.origin("codex"))
        with self.assertRaisesRegex(ValueError, "does not show the current harness running"):
            self.launch()
        self.assertEqual(self.run.call_count, 6)

    def test_origin_check_uses_the_calling_pane_regardless_of_other_tab(self):
        for harness in TASK["HARNESSES"]:
            with self.subTest(harness=harness):
                responses = self.origin(harness)
                responses[0].update(block_id=TASK_BLOCK, window_id=TASK_WINDOW)
                self.run.reset_mock()
                self.set_responses(*responses)
                TASK["check_origin"](argparse.Namespace(harness=harness))
                self.assertEqual(self.command(1), ["block", "inspect", "-s", BLOCK, BLOCK, "--json"])
                self.assertEqual(self.command(2), ["block", "call", "-s", SESSION, "-b", BLOCK, "process"])
                self.assertEqual(self.run.call_count, 3)
                self.assertIn("Verified the current Rex pane.", self.output.getvalue())

    def test_stale_origin_cannot_create_or_rename(self):
        responses = self.origin()
        responses[2]["last_exit"] = {"exit_code": 0}
        with patch.dict(os.environ, self.task_env()):
            self.set_responses(*responses)
            with self.assertRaisesRegex(ValueError, "does not show the current harness running"):
                self.complete()
        responses[1]["block"]["block_id"] = TASK_BLOCK
        self.set_responses(*responses)
        with self.assertRaisesRegex(ValueError, "could not verify that this pane belongs"):
            self.launch()
        self.assertEqual(self.run.call_count, 5)

    def test_create_rechecks_origin_after_inventory(self):
        moved = self.origin()
        other_session = "session:00000000-0000-0000-0000-000000000006"
        moved[1]["session_id"] = other_session
        self.set_responses(*self.launch_responses()[:5], *moved)
        with self.assertRaisesRegex(ValueError, "verified Rex origin changed"):
            self.launch()
        self.assertEqual(self.command(7), ["block", "call", "-s", other_session, "-b", BLOCK, "process"])
        self.assertEqual(self.run.call_count, 8)
        self.assertFalse(TASK["task_record"](SESSION, KEY).exists())

    def test_rename_rechecks_origin_after_reading_task_tab(self):
        record = TASK["task_record"](SESSION, KEY)
        record.parent.mkdir(parents=True, mode=0o700)
        record.write_text(json.dumps(self.intent(window_id=WINDOW, block_id=BLOCK)))
        self.set_responses(*self.origin(), self.listing((WINDOW, "#42")), *self.origin(window=TASK_WINDOW))
        with patch.dict(os.environ, self.task_env()):
            with self.assertRaisesRegex(ValueError, "verified Rex origin changed"):
                self.complete()
        self.assertEqual(self.command(6), ["block", "call", "-s", SESSION, "-b", BLOCK, "process"])
        self.assertEqual(self.run.call_count, 7)
        self.assertEqual(self.output.getvalue(), "")

    def test_intended_project_and_startup_harness_must_match(self):
        with self.assertRaisesRegex(ValueError, "existing absolute directory"):
            self.launch(project_dir="relative")
        self.run.assert_not_called()
        self.set_responses(*self.launch_responses(startup=self.process("claude", cwd=ROOT.parent)))
        with self.assertRaisesRegex(ValueError, "different project directory"):
            self.launch()
        self.assertNotIn("Rex task tab", self.output.getvalue())
        TASK["task_record"](SESSION, KEY).unlink()
        exited = self.process("claude") | {"last_exit": {"exit_code": 1}}
        self.set_responses(*self.launch_responses(startup=exited))
        with self.assertRaisesRegex(ValueError, "Could not verify the requested harness"):
            self.launch()
        self.assertNotIn("Rex task tab", self.output.getvalue())
        self.assertNotIn("block_id", TASK["read_record"](TASK["task_record"](SESSION, KEY)))

    def test_completion_requires_recorded_pane_and_survives_rename(self):
        with self.assertRaisesRegex(ValueError, "from the SDLC task tab"):
            self.complete()
        record = TASK["task_record"](SESSION, KEY)
        record.parent.mkdir(parents=True, mode=0o700)
        record.write_text(json.dumps(self.intent(window_id=TASK_WINDOW, block_id=TASK_BLOCK)))
        with patch.dict(os.environ, self.task_env()):
            self.set_responses(*self.origin())
            with self.assertRaisesRegex(ValueError, "not the recorded task tab"):
                self.complete()
            self.run.reset_mock()
            origin = self.origin(window=TASK_WINDOW, block=TASK_BLOCK)
            self.set_responses(*origin, self.listing((TASK_WINDOW, "renamed")),
                               *origin, None, self.listing((TASK_WINDOW, DONE)))
            with patch.dict(os.environ, {"REX_BLOCK": TASK_BLOCK}):
                self.complete()
        self.assertEqual(self.command(7), ["window", "rename", "-s", SESSION, TASK_WINDOW, DONE])
        self.assertEqual(self.output.getvalue().splitlines(), [DONE, "Native Rex indicator: unsupported"])

    def test_native_indicator_retries_after_durable_rename_and_verifies_status(self):
        record = TASK["task_record"](SESSION, KEY)
        record.parent.mkdir(parents=True, mode=0o700)
        record.write_text(json.dumps(self.intent(window_id=WINDOW, block_id=BLOCK)))
        tty = MagicMock()
        with patch.dict(os.environ, self.task_env()), \
                patch("builtins.open", return_value=contextlib.nullcontext(tty)), \
                patch.object(TASK["os"], "tcgetpgrp", side_effect=[8, 9]), \
                patch.object(TASK["os"], "getpgid", return_value=9):
            self.set_responses(*self.origin(native=True), self.listing((WINDOW, DONE)), {"records": []},
                               self.process("claude"))
            self.complete()
            self.set_responses(*self.origin(native=True), self.listing((WINDOW, DONE)), {"records": []},
                               self.process("claude"), {"records": [{"id": "sdlc-workflow", "state": "done"}]})
            self.complete()
        tty.write.assert_called_once_with(b"\x1b]7501;state=done:id=sdlc-workflow:app=sdlc-workflow\x1b\\")
        tty.flush.assert_called_once()
        self.assertIn("Native Rex indicator: unavailable (no verified task TTY)", self.output.getvalue())
        self.assertIn("Native Rex indicator: verified", self.output.getvalue())

    def test_skill_distribution(self):
        for harness in (".config/opencode", ".codex"):
            for path in ("SKILL.md", HELPER, "scripts/omp-fresh.yml"):
                with self.subTest(harness=harness, path=path):
                    self.assertEqual((SOURCE / path).read_bytes(), (ROOT / harness / SKILL / path).read_bytes())
