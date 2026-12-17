"""Contract tests for the plan-work-verify harness (mock model + evaluator).

Run from the harness folder:

  uv run --no-project --python 3.12 --with websockets,openai \
    python tests/mock_contract_test.py

Nineteen scenarios assert the P1 exit conditions (bounded ends under
faults) plus the protocol contract:

  clean         scripted plan/work/gate PASS    -> done, phases logged
  fix_round     scripted check lists a gap once -> fix 1, gate 2, done
  retry_429     six 429s, then health           -> recovered, done
  retry_dead    every call 400 (no retry fit)   -> error frame, bounded
  timeout_wrap  slow model, 6 s task clock      -> done before 12 s
  budget_cap    3600 s clock, $PLE_BUDGET_SEC=6  -> capped, done before 12 s
  tool_error    exec exits 1                    -> model sees it, run ends
  context_full  400 "prompt is too long"        -> old results cut, done
  cancel        cancel mid-work                 -> done within 10 s
  socket_close  socket dropped mid-work         -> server survives, rerun
  redaction     key inside an error body        -> key never in any log
  gate_fallback gate emits no usable script     -> reviewer takes the round
  gate_exec     check prints no verdict lines   -> reviewer takes the round
  gate_stop     check PASSes a line, exits 1    -> repaired, not a PASS
  fix_round_cap  fix round that never ends       -> capped, gate 2 runs
  gate_raise    check FAILs a line, then raises  -> repaired, gaps sent
  gate_raise_twice  still raises after repair    -> FAIL count not ranked
  format_py     delivered .py does not compile   -> FAIL FORMAT, fix round
  gate_exc      script's own error, unchanged   -> gate repairs, PASS
  repeat_fail   FAIL unchanged by a fix round   -> resent once, then dropped
  ctx_budget    tiny $CONTEXT_TOKENS window     -> results cut before call
  ctx_discover  window announced on /v1/models  -> budget arms itself
  ctx_learn     window unknown, size-based 400  -> learned once, then cut
  empty_cut     reply cut with no answer text   -> nudge says so
  out_cap       known window, big output cap    -> reply <= window / 4
  gate_broke    check's own command missing     -> reviewer, no fix round
  gate_missing_file  deliverable path missing   -> still a gap, fix round
  blank_zip     zip of header-only files        -> FAIL BLANK, fix round
  legit_empty_register  one blank file of five  -> logged, not sent
  blank_repeat  same FAIL BLANK every round     -> resent once, then dropped
  blank_best    blank files, then script FAILs  -> not rolled back to round 1
  blank_skip    blank check does not run        -> as clean
  blank_rollback  last round blank again        -> rolled back to best round
"""

import asyncio
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import websockets

SECRET = "SECRETKEY123"  # stands in for $OPENAI_API_KEY in `redaction`


class MockModel(BaseHTTPRequestHandler):
  """OpenAI-compatible /v1/chat/completions scripted per MOCK_CASE."""

  n = 0  # HTTP responses given this scenario (fail injection counts)
  role_calls = {}  # per-role call counters
  flags = {}  # observations asserted after a run

  def role_of(self, messages):
    """Maps a request's system prompt to the harness role running it."""
    system = str((messages or [{}])[0].get("content", ""))
    if system.startswith("You check"):
      return "verifier"
    if system.startswith("You turn"):
      return "gate"
    if system.startswith("You are an expert"):
      return "worker"
    return "planner"

  def reply(self, request):
    """Returns the scripted assistant message for this request."""
    case = os.environ.get("MOCK_CASE", "clean")
    messages = request.get("messages") or []
    role = self.role_of(messages)
    MockModel.role_calls[role] = MockModel.role_calls.get(role, 0) + 1
    call = MockModel.role_calls[role]
    last = str((messages or [{}])[-1].get("content", ""))
    system = str((messages or [{}])[0].get("content", ""))
    if role == "worker" and "ple_formats.py start" in system:
      MockModel.flags["worker_formats"] = True  # P4 helper described
    if role == "gate" and "ple_formats.py inspect" in system:
      MockModel.flags["gate_formats"] = True
    if "A reviewer checked" in last:
      MockModel.flags["saw_gap"] = True  # the fix-round prompt arrived
    if "exit code 1" in json.dumps(messages):
      MockModel.flags["saw_exit1"] = True
    for m in messages:  # old tool calls cut by shorten() stay valid JSON
      for c in m.get("tool_calls") or ():
        arguments = c["function"]["arguments"]
        if "already run]" in arguments:
          MockModel.flags["saw_args_cut"] = True
        try:
          json.loads(arguments)
        except ValueError:
          MockModel.flags["bad_args"] = True
    if case == "fix_round_cap" and "A reviewer checked" in json.dumps(messages):
      # the minutes-left notes a fix round sees: counted to the task's
      # wrap-up they read >= 1 on the 130 s clock, counted to the round's
      # 6.5 s cap they would read 0
      shown = re.findall(r"\[(-?\d+) minutes left for this step\]",
                         str(messages[-1].get("content") or ""))
      if shown and messages[-1].get("role") == "tool":
        MockModel.flags.setdefault("fix_minutes", []).append(int(shown[-1]))
    if request.get("tool_choice") == "none":  # a wrap-up call
      if case == "fix_round_cap" and role == "worker" and call >= 3:
        MockModel.flags["cap_secs"] = (
            time.monotonic() - MockModel.flags.get("cap_start", 0))
      return {"role": "assistant", "content": "wrapped up: partial work"}
    if case == "cancel":
      return self.tool("bash", {"command": "echo spin"})
    if case == "socket_close":
      return self.tool("bash", {"command": "echo spin"})
    if "A reviewer checked" in last:  # each gap list a fix round received
      MockModel.flags.setdefault("gaps", []).append(last)
    if role == "planner":
      if call == 1:
        return self.tool("bash", {"command": "ls"})
      if case == "empty_cut" and call == 2:
        # all reasoning, no answer, cut at the output limit
        return {"role": "assistant", "content": "", "_finish": "length"}
      if case == "unfinished" and call == 2:  # one sentence of intent
        return {"role": "assistant", "content": "I will start by reading."}
      if "still to do instead" in last:
        MockModel.flags["pushes"] = MockModel.flags.get("pushes", 0) + 1
      if "ran past the output limit" in last:
        MockModel.flags["saw_empty_cut"] = True
      if "continue where it stopped" in last:
        MockModel.flags["saw_continue"] = True
      if case == "source_conds":  # a plan closing with cited conditions
        return {"role": "assistant", "content": (
            "PLAN: write /app/out.txt\n\n## Source conditions\n"
            "- Spec 31 20 00 3.4.B: 95% of ASTM D1557 maximum dry density\n"
            "### Letters\n"
            "2. Letter KE-L-2026-0713: surcharge 250 psf\n\n"
            "## Source discrepancies\n"
            "- Founding elevation: El. 740.5 (Report 4.2) vs El. 746.0"
            " (Calc Sheet 1)\n\n## Notes\nnone")}
      if case == "source_nodiff":  # nothing differs between the files
        return {"role": "assistant", "content": (
            "PLAN: write /app/out.txt\n\n**Source conditions:**\n"
            "- Spec 31 20 00 3.4.B: 95% of ASTM D1557 maximum dry density\n"
            "**Source discrepancies:**\n- None found.\n")}
      return {"role": "assistant", "content": "PLAN: write /app/out.txt"}
    if role == "worker":
      if case == "call_cut":  # first call cut at the output limit
        if call == 1:
          cut = self.tool(
              "write_file", {"path": "/app/out.txt", "content": "PARTIAL"}
          )
          cut["_finish"] = "length"
          return cut
        if "inside a tool call" in last:
          MockModel.flags["saw_call_cut"] = True
        call -= 1  # then as clean
      if case == "unfinished":  # a summary that lists the work still to do
        if call == 2:
          return {"role": "assistant", "content":
                  "Parsed the inputs.\n\n**Next Steps:**\n* write out.txt"}
        if "still to do instead" in last:
          MockModel.flags["pushes"] = MockModel.flags.get("pushes", 0) + 1
      if "missing, empty or do not open" in last:
        MockModel.flags["saw_missing"] = True
      if "Lines marked FAIL FORMAT" in last:
        MockModel.flags["format_note"] = True
      if "Lines marked FAIL BLANK" in last:
        MockModel.flags["blank_note"] = True
      if "Rebuild each Office file" in last:
        MockModel.flags["office_hints"] = MockModel.flags.get(
            "office_hints", 0) + 1
      if case == "ratio_carry":  # a long read first, then as clean
        if call == 1:
          return self.tool("bash", {"command": "cat big_input.txt"})
        call -= 1
      if case == "claimed_done":  # EXP-029 fire-solve: says done, wrote none
        if call == 1:
          return {"role": "assistant",
                  "content": "summary: saved /app/out.txt as asked"}
        call -= 1  # then as clean, once asked for the file
      if case == "repeat_write":  # EXP-048 mep: one write sent again and again
        if call <= 4:
          if "word for word the same" in last:
            MockModel.flags["repeat_notes"] = MockModel.flags.get(
                "repeat_notes", 0) + 1
          return self.tool(
              "write_file", {"path": "/app/out.txt", "content": "hi\n"}
          )
        if "word for word the same" in last:
          MockModel.flags["repeat_notes"] = MockModel.flags.get(
              "repeat_notes", 0) + 1
        return {"role": "assistant", "content": "summary: /app/out.txt written"}
      if case == "args_cut" and call == 1:  # a long file through a call
        return self.tool(
            "write_file", {"path": "/app/out.txt", "content": "x" * 30000}
        )
      if case == "fix_round_cap" and call >= 3:  # a fix round that never ends
        if call == 3:
          MockModel.flags["cap_start"] = time.monotonic()
        return self.tool("bash", {"command": f"echo spin {call}"})
      if case == "fix_round" and call >= 3:  # the fix round and its answer
        if call == 3:
          return self.tool("bash", {"command": "printf '\\n' >> /app/out.txt"})
        return {"role": "assistant", "content": "summary fixed: out.txt"}
      if call == 1:
        return self.tool(
            "write_file", {"path": "/app/out.txt", "content": "hi\n"}
        )
      return {"role": "assistant", "content": "summary: /app/out.txt written"}
    if role == "gate":
      first = str(messages[1].get("content", "")) if len(messages) > 1 else ""
      if "## Source conditions to check" in first:
        MockModel.flags["gate_conds"] = first
      if "names (absolute)\n/app/out.txt" in first:
        MockModel.flags["gate_paths"] = True  # the named paths reached it
      if "No module named 'pandas'" in last:  # the runtime repair turn
        MockModel.flags["saw_run_repair"] = True
      if "before finishing its checks" in last and "KeyError" in last:
        MockModel.flags["saw_stop_repair"] = True
      if "raised an error after 1 FAIL" in last and "FAIL Q1" in last:
        MockModel.flags["saw_raise_repair"] = True
      if "read like a Python error" in last and "already closed" in last:
        MockModel.flags["saw_exc_repair"] = True
      if "read like a Python error" in last and "file format" in last:
        MockModel.flags["saw_bytes_repair"] = True
      if "read like a Python error" in last and '"<string>"' in last:
        MockModel.flags["saw_self_repair"] = True
      if case == "gate_fallback":  # prose instead of a script
        return {"role": "assistant", "content": "I could not write a script"}
      if case == "gate_fence":  # the script itself checks for a fence
        return {
            "role": "assistant",
            "content": "Here is the check.\n```python\n"
                       "fence = '```json'\nprint('PASS fence-ok', len(fence))"
                       "\n```\n",
        }
      if case == "gate_repair" and "does not compile" not in last:
        return {  # an unterminated string, as EXP-028 #1's gate wrote
            "role": "assistant",
            "content": "```python\nimport os\nprint('PASS scripted-ok)\n```",
        }
      return {
          "role": "assistant",
          "content": "```python\nprint('PASS scripted-ok')\n```",
      }
    # verifier
    if call == 1:
      return self.tool("bash", {"command": "cat /app/out.txt"})
    asked = next((str(m.get("content", "")) for m in messages
                  if m.get("role") == "user"), "")
    if "## Source conditions\n" in asked:
      MockModel.flags["verifier_conds"] = asked
    if "## Already reported" in asked:  # a review round (REVIEW_NOTE)
      MockModel.flags["review_note"] = asked
      outs = json.loads(os.environ.get("MOCK_REVIEW_OUTS") or '["PASS"]')
      k = MockModel.flags.get("review_k", 0)
      MockModel.flags["review_k"] = k + 1
      return {"role": "assistant", "content": outs[min(k, len(outs) - 1)]}
    if case == "fix_round" and not MockModel.flags.get("gapped"):
      MockModel.flags["gapped"] = True
      return {"role": "assistant", "content": "1. out.txt needs a newline"}
    return {"role": "assistant", "content": "PASS"}

  def tool(self, name, args):
    """Builds a single tool-call message with a unique id."""
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [{
            "id": f"c{MockModel.n}",
            "type": "function",
            "function": {
                "name": name,
                "arguments": json.dumps(args),
            },
        }],
    }

  def do_GET(self):  # noqa: N802 required by BaseHTTPRequestHandler
    """Serves /v1/models: announces a window only when $MOCK_WINDOW > 0."""
    win = int(os.environ.get("MOCK_WINDOW", "0"))
    if self.path == "/v1/models" and win:
      body = json.dumps({
          "object": "list",
          "data": [{
              "id": "mock-model", "object": "model", "created": 0,
              "owned_by": "mock", "max_model_len": win,
          }],
      }).encode()
      self.send_response(200)
    else:
      body = json.dumps({"error": {"message": "not found"}}).encode()
      self.send_response(404)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)

  def do_POST(self):  # noqa: N802 required by BaseHTTPRequestHandler
    length = int(self.headers.get("Content-Length", "0"))
    request = json.loads(self.rfile.read(length) or b"{}")
    MockModel.n += 1
    # $MOCK_FAIL_FROM/$MOCK_FAIL_TO inject HTTP failures for response
    # numbers in that inclusive range (0 disables).
    # $MOCK_FAIL_MARK fails every call whose last message holds that text
    mark = os.environ.get("MOCK_FAIL_MARK", "")
    msgs = request.get("messages") or [{}]
    if int(os.environ.get("MOCK_FAIL_FROM", "0")) <= MockModel.n <= int(
        os.environ.get("MOCK_FAIL_TO", "0")
    ) or (mark and mark in str(msgs[-1].get("content", ""))):
      body = json.dumps({
          "error": {
              "message": os.environ.get("MOCK_FAIL_BODY", "injected failure")
          }
      }).encode()
      self.send_response(int(os.environ.get("MOCK_FAIL_STATUS", "500")))
      self.send_header("Content-Type", "application/json")
      self.send_header("Content-Length", str(len(body)))
      self.end_headers()
      self.wfile.write(body)
      return
    # $MOCK_CTX_LIMIT refuses any prompt over that many chars/4 the way
    # Ollama words it, counting each refusal (0 disables)
    limit = int(os.environ.get("MOCK_CTX_LIMIT", "0"))
    # $MOCK_TOKEN_RATIO: real tokens per chars/4 unit (default 1), which
    # usage.prompt_tokens reports and the window limits below are counted in
    # stored reasoning sent back is not part of the prompt, as with Ollama
    shown = [{k: v for k, v in m.items() if k != "reasoning_content"}
             for m in request.get("messages") or []]
    size = int(len(json.dumps(shown, ensure_ascii=False)) // 4
               * float(os.environ.get("MOCK_TOKEN_RATIO", "1")))
    if limit and size > limit:
      MockModel.flags["overflows"] = MockModel.flags.get("overflows", 0) + 1
      body = json.dumps({"error": {
          "message": "the prompt is longer than the context length"
                     " currently available to the model",
          "type": "invalid_request_error",
      }}).encode()
      self.send_response(400)
      self.send_header("Content-Type", "application/json")
      self.send_header("Content-Length", str(len(body)))
      self.end_headers()
      self.wfile.write(body)
      return
    # $MOCK_HANG_AT: that response number gets no reply for $MOCK_HANG_SEC,
    # then the socket closes without one (a server that never started on it)
    if MockModel.n == int(os.environ.get("MOCK_HANG_AT", "0")):
      MockModel.flags["hung"] = MockModel.flags.get("hung", 0) + 1
      time.sleep(float(os.environ.get("MOCK_HANG_SEC", "10")))
      self.close_connection = True
      return
    delay = float(os.environ.get("MOCK_DELAY", "0"))
    if delay:
      time.sleep(delay)
    asked = request.get("max_completion_tokens") or 0
    MockModel.flags["max_out"] = max(MockModel.flags.get("max_out", 0), asked)
    message = self.reply(request)
    # $MOCK_REASONING: characters of reasoning each reply carries
    thought = int(os.environ.get("MOCK_REASONING", "0"))
    if thought:
      message["reasoning_content"] = "r" * thought
    finish = message.pop("_finish", "stop")
    # a reply stopped at its budget used all of it
    made = asked if finish == "length" else 100
    # $MOCK_CTX_TRUNC: past that many tokens (prompt chars/4 + reply budget)
    # the reply stops at the window the way Ollama does: 200, "length",
    # fewer tokens than asked, and the cut-off tool call is lost
    trunc = int(os.environ.get("MOCK_CTX_TRUNC", "0"))
    if trunc and size + asked > trunc:
      MockModel.flags["truncs"] = MockModel.flags.get("truncs", 0) + 1
      message = {"role": "assistant", "content": "Partial answer, cut"}
      finish, made = "length", max(1, trunc - size)
    body = json.dumps({
        "id": f"cm{MockModel.n}",
        "object": "chat.completion",
        "model": "mock",
        "choices": [{
            "index": 0,
            "message": message,
            "finish_reason": finish,
        }],
        "usage": {
            "prompt_tokens": size,
            "completion_tokens": made,
            "total_tokens": size + made,
        },
    }).encode()
    self.send_response(200)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)

  def log_message(self, *args):  # keep the test output clean
    pass


class Evaluator:
  """Speaks the serve protocol: one task, answers tools, catches the end."""

  def __init__(self, case_cfg):
    self.cfg = case_cfg
    self.result = None
    self.logs = []
    self.execs = []
    self.n_execs = 0
    self.n_gate = 0  # mechanical-check runs (own counter, see below)
    self.n_tmpl = 0  # template comparisons (own counter)
    self.n_fmt = 0  # harness format checks (own counter)
    self.n_blank = 0  # blank-deliverable checks (own counter)
    self.guards = []  # check-guard commands (save / restore), not counted
    self.best_guards = []  # best-version snapshot commands, not counted
    self.n_size = 0  # deliverable size listings (own counter)
    self.named = []  # named-file checks and what each reported missing

  async def handle(self, ws):
    """Runs one full exchange on `ws` and returns the terminal frame."""
    await ws.send(json.dumps({
        "type": "task",
        "protocol": 1,
        "session": "mock",
        "instruction": self.cfg.get(
            "instruction", "Write /app/out.txt containing hi."),
        "workdir": "/app",
        "limits": {
            "agent_timeout_sec": self.cfg.get("agent_timeout_sec", 3600),
            "exec_timeout_sec": 600,
            "max_output_bytes": 100000,
            "max_write_bytes": 10000000,
        },
        "mcp_servers": [],
    }))
    self.cancel_sent = None
    async for raw in ws:
      message = json.loads(raw)
      kind = message.get("type")
      if kind == "log":
        self.logs.append(message.get("text", ""))
        continue
      if kind == "usage":
        continue
      if kind in ("done", "error"):
        self.result = message
        return message
      if kind == "exec":
        cmd = message.get("command", "")
        self.execs.append(cmd)
        if "ple_guard.py" in cmd:
          # the check guard runs outside the fault-injection counters; a
          # restore reports what $guard_out says the check had changed. The
          # best-version snapshot (PLE_GUARD_SNAP=...best...) is kept apart.
          words = cmd.split()
          at = next(i for i, w in enumerate(words) if w.endswith("ple_guard.py"))
          mode = words[at + 2]
          best = "ple_best_snap" in cmd
          (self.best_guards if best else self.guards).append(mode)
          out = self.cfg.get("best_out" if best else "guard_out", "")
          await ws.send(json.dumps({
              "type": "result",
              "id": message["id"],
              "exit_code": 0,
              "output": out if mode == "restore" else "",
              "truncated": False,
              "timed_out": False,
          }))
          continue
        if "-printf '%s" in cmd:
          # the deliverable size listing; scripted per call from $size_outs
          outs = self.cfg.get("size_outs") or [""]
          out = outs[min(self.n_size, len(outs) - 1)]
          self.n_size += 1
          await ws.send(json.dumps({
              "type": "result",
              "id": message["id"],
              "exit_code": 0,
              "output": out,
              "truncated": False,
              "timed_out": False,
          }))
          continue
        if "ple_deliverables" in cmd:
          # the named-file check runs outside the fault-injection counters;
          # $missing_outs scripts which paths it reports missing per call
          outs = self.cfg.get("missing_outs") or [""]
          out = outs[min(len(self.named), len(outs) - 1)]
          self.named.append(out)
          await ws.send(json.dumps({
              "type": "result",
              "id": message["id"],
              "exit_code": 0,
              "output": out,
              "truncated": False,
              "timed_out": False,
          }))
          continue
        if "ple_formats.py inspect" in cmd:
          # the harness's own format check runs outside the counters too;
          # scripted per call from $format_outs (default: nothing found)
          outs = self.cfg.get("format_outs") or [""]
          out = outs[min(self.n_fmt, len(outs) - 1)]
          self.n_fmt += 1
          await ws.send(json.dumps({
              "type": "result",
              "id": message["id"],
              "exit_code": 0,
              "output": out,
              "truncated": False,
              "timed_out": False,
          }))
          continue
        if "ple_templates" in cmd:
          # the template comparison runs outside the counters too; scripted
          # per call from $template_outs (default: no templates)
          outs = self.cfg.get("template_outs") or ["#templates 0 matched 0"]
          out = outs[min(self.n_tmpl, len(outs) - 1)]
          self.n_tmpl += 1
          await ws.send(json.dumps({
              "type": "result",
              "id": message["id"],
              "exit_code": 0,
              "output": out,
              "truncated": False,
              "timed_out": False,
          }))
          continue
        if "ple_blank" in cmd:
          # the blank-deliverable check runs outside the counters too;
          # scripted per call from $blank_outs (default: nothing blank) and
          # $blank_exits
          outs = self.cfg.get("blank_outs") or ["#blank 0 checked 0"]
          out = outs[min(self.n_blank, len(outs) - 1)]
          exits = self.cfg.get("blank_exits") or [0]
          code = exits[min(self.n_blank, len(exits) - 1)]
          self.n_blank += 1
          await ws.send(json.dumps({
              "type": "result",
              "id": message["id"],
              "exit_code": code,
              "output": out,
              "truncated": False,
              "timed_out": False,
          }))
          continue
        if "ple_gate.py" in cmd:
          # the mechanical check runs on its own counter, scripted from
          # gate_outs, so gate reruns never shift the fault injections
          if self.cfg.get("gate_fail_exec"):
            out = "Traceback (most recent call last):\n  crash (injected)"
          else:
            outs = self.cfg.get("gate_outs") or ["PASS scripted-ok"]
            out = outs[min(self.n_gate, len(outs) - 1)]
          exits = self.cfg.get("gate_exits") or [0]
          code = 1 if self.cfg.get("gate_fail_exec") else (
              exits[min(self.n_gate, len(exits) - 1)])
          self.n_gate += 1
          await ws.send(json.dumps({
              "type": "result",
              "id": message["id"],
              "exit_code": code,
              "output": out,
              "truncated": False,
              "timed_out": False,
          }))
          continue
        self.n_execs += 1
        big = self.cfg.get("exec_output_chars", 4)
        await ws.send(json.dumps({
            "type": "result",
            "id": message["id"],
            "exit_code": 1 if self.cfg.get(
                "fail_first_exec"
            ) and self.n_execs == 1 else 0,
            "output": ("x" * big) if big != 4 else "mock",
            "truncated": False,
            "timed_out": False,
        }))
        at = self.cfg.get("cancel_after_execs")
        if at and self.n_execs == at:
          await ws.send(json.dumps({"type": "cancel"}))
          self.cancel_sent = time.monotonic()
        at = self.cfg.get("close_after_execs")
        if at and self.n_execs == at:
          return None  # caller closes the socket
      if kind == "write_file":
        await ws.send(json.dumps({
            "type": "result",
            "id": message["id"],
            "ok": True,
            "size": len(base64.b64decode(message.get("content_b64", ""))),
        }))
      if kind == "read_file":
        data = b"hi\n"
        await ws.send(json.dumps({
            "type": "result",
            "id": message["id"],
            "ok": True,
            "content_b64": base64.b64encode(data).decode(),
            "size": len(data),
        }))
    return None


def free_port():
  import socket

  with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    return s.getsockname()[1]


async def connect(port):
  """Opens the harness socket, waiting up to 60 s for it to boot."""
  for _ in range(60):
    try:
      return await websockets.connect(f"ws://127.0.0.1:{port}")
    except OSError:
      await asyncio.sleep(1)
  raise AssertionError("harness never accepted the socket")


async def run_case(name, env_add, cfg, api_key="mock-test-key"):
  """Boots serve.py against a fresh mock model and returns the evaluator."""
  MockModel.n = 0
  MockModel.role_calls = {}
  MockModel.flags = {}
  m_port, s_port = free_port(), free_port()
  for key in (
      "MOCK_CASE", "MOCK_FAIL_FROM", "MOCK_FAIL_TO", "MOCK_FAIL_STATUS",
      "MOCK_FAIL_BODY", "MOCK_DELAY", "MOCK_WINDOW", "MOCK_CTX_LIMIT",
      "MOCK_CTX_TRUNC", "MOCK_TOKEN_RATIO", "MOCK_REASONING",
      "MOCK_HANG_AT", "MOCK_HANG_SEC", "MOCK_REVIEW_OUTS", "MOCK_FAIL_MARK",
  ):
    if key in env_add:
      os.environ[key] = str(env_add[key])
    else:
      os.environ.pop(key, None)
  server = ThreadingHTTPServer(("127.0.0.1", m_port), MockModel)
  threading.Thread(target=server.serve_forever, daemon=True).start()
  env = dict(
      os.environ,
      MODEL_NAME="mock-model",
      OPENAI_BASE_URL=f"http://127.0.0.1:{m_port}/v1",
      OPENAI_API_KEY=api_key,
      PORT=str(s_port),
      RETRY_WAITS="1,1,1,1,1",
      **{k: str(v) for k, v in env_add.items()},
  )
  env.pop("REASONING_EFFORT", None)
  # serve.py's stderr (serve.log in a real run), kept for the traces
  err = tempfile.TemporaryFile()
  proc = subprocess.Popen(
      [sys.executable, "serve.py"], env=env, cwd=os.getcwd(), stderr=err
  )
  try:
    ev = await _drive(name, cfg, s_port)
    await asyncio.sleep(0.5)  # lets the session's last stderr lines land
    err.seek(0)
    ev.stderr = err.read().decode(errors="replace")
    sys.stderr.write(ev.stderr)  # still shown, as before
    return ev, proc
  finally:
    proc.terminate()
    proc.wait()
    err.close()
    server.shutdown()


async def _drive(name, cfg, s_port):
  evaluator = Evaluator(cfg)
  ws = await connect(s_port)
  started = time.monotonic()
  async with ws:
    await evaluator.handle(ws)
  evaluator.secs = time.monotonic() - started
  if cfg.get("close_after_execs"):
    # the socket was dropped mid-work: the server must still accept a task
    # (the mock model lives in THIS process, so switch its script back)
    os.environ["MOCK_CASE"] = "clean"
    evaluator2 = Evaluator({"case": "rerun"})
    async with await connect(s_port) as ws2:
      end2 = await evaluator2.handle(ws2)
    assert end2 and end2["type"] == "done", f"{name}: rerun got {end2}"
  return evaluator


def check(ev, *, name, result_type="done", final_in=(), log_in=(),
          log_not_in=(), max_secs=None, cancel_max=None):
  """Asserts the recorded run against one scenario's contract."""
  assert ev.result is not None, f"{name}: no done/error frame"
  assert ev.result["type"] == result_type, f"{name}: got {ev.result}"
  final = ev.result.get("final_message") or ev.result.get("message", "")
  joined = "\n".join(ev.logs)
  for needle in final_in:
    assert needle in final, f"{name}: final lacks {needle!r}: {final[:200]}"
  for needle in log_in:
    assert needle in joined, f"{name}: log lacks {needle!r}: {joined[:400]}"
  for needle in log_not_in:
    assert needle not in joined, f"{name}: log contains {needle!r}"
  if max_secs is not None:
    assert ev.secs < max_secs, f"{name}: {ev.secs:.0f}s > {max_secs}s"
  if cancel_max is not None:
    left = (time.monotonic() - ev.cancel_sent)  # measured at done receipt
    assert left < cancel_max, f"{name}: done {left:.1f}s after cancel"
  print(f"[PASS] {name}: {ev.result['type']} secs={ev.secs:.1f}")


def guard_unit():
  """Runs serve.py's GUARD script for real on a scratch tree.

  The check writes a new file and a new folder, rewrites one deliverable
  and deletes another; the restore must leave the tree exactly as it was
  saved (contents and mtimes), and use its snapshot once. With a 0 MB cap
  nothing is kept, so a rewritten file is reported, not restored.
  """
  import ast
  import shutil
  import subprocess
  import tempfile

  here = os.path.dirname(os.path.abspath(__file__))
  tree = ast.parse(open(os.path.join(here, "..", "serve.py")).read())
  guard = next(
      ast.literal_eval(n.value) for n in tree.body
      if isinstance(n, ast.Assign)
      and getattr(n.targets[0], "id", "") == "GUARD"
  )
  tmp = tempfile.mkdtemp()
  try:
    script, snap = os.path.join(tmp, "g.py"), os.path.join(tmp, "snap")
    root = os.path.join(tmp, "work")
    os.makedirs(os.path.join(root, "output"))
    os.makedirs(os.path.join(root, "project"))
    for rel, data in (("output/submission.zip", b"PK-original"),
                      ("output/notes.md", b"notes"),
                      ("project/input.csv", b"a,b\n1,2\n")):
      with open(os.path.join(root, rel), "wb") as f:
        f.write(data)
    open(script, "w").write(guard)
    env = dict(os.environ, PLE_GUARD_SNAP=snap)

    def state():
      out = {}
      for d, _, names in os.walk(root):
        for name in names:
          p = os.path.join(d, name)
          out[os.path.relpath(p, root)] = (
              open(p, "rb").read(), os.stat(p).st_mtime_ns)
      dirs = sorted(os.path.relpath(d, root) for d, _, _ in os.walk(root))
      return out, dirs

    def run(mode, one="50", total="1000"):
      return subprocess.run(
          [sys.executable, script, root, mode, one, total], env=env,
          capture_output=True, text=True, check=True).stdout

    def meddle():
      time.sleep(0.01)
      with open(os.path.join(root, "output/submission.zip"), "ab") as f:
        f.write(b"+duplicates")
      os.remove(os.path.join(root, "output/notes.md"))
      with open(os.path.join(root, "acceptance_check.py"), "w") as f:
        f.write("print('PASS')")
      os.makedirs(os.path.join(root, "scratch/deep"))
      with open(os.path.join(root, "scratch/deep/x.txt"), "w") as f:
        f.write("x")

    before = state()
    assert run("save") == "", "guard: save printed output"
    assert run("restore") == "", "guard: an untouched tree reported changes"
    assert run("save") == ""
    meddle()
    out = run("restore")
    assert "removed 2 new file(s), restored 2 changed or deleted" in out, out
    after = state()
    off = sorted(k for k in set(before[0]) | set(after[0])
                 if before[0].get(k) != after[0].get(k))
    assert after == before, f"guard: differs at {off}, dirs {after[1]}"
    assert not os.path.exists(snap + ".json"), "guard: snapshot kept"
    assert run("restore") == "", "guard: a used snapshot was reused"
    run("save", one="0", total="0")
    meddle()
    out = run("restore", one="0", total="0")
    assert "could not restore 2 (too big)" in out, out
    assert not os.path.exists(os.path.join(root, "acceptance_check.py"))
    print("[PASS] guard_unit: restore matches the saved tree")
  finally:
    shutil.rmtree(tmp)


def files_unit():
  """Runs serve.py's FILES_CHECK script for real on scratch deliverables.

  Covers the EXP-029/030 fire-solve cases (no file; text saved as .docx; a
  hand-built package with a broken [Content_Types].xml) next to good files,
  which must print nothing. The broken package is only caught by opening it
  with python-docx, so that case runs where python-docx imports.
  """
  import ast
  import importlib.util
  import shutil
  import subprocess
  import tempfile
  import zipfile

  here = os.path.dirname(os.path.abspath(__file__))
  tree = ast.parse(open(os.path.join(here, "..", "serve.py")).read())
  check = next(
      ast.literal_eval(n.value) for n in tree.body
      if isinstance(n, ast.Assign)
      and getattr(n.targets[0], "id", "") == "FILES_CHECK"
  )
  has_docx = importlib.util.find_spec("docx") is not None
  tmp = tempfile.mkdtemp()
  try:
    p = lambda name: os.path.join(tmp, name)  # noqa: E731
    open(p("empty.pdf"), "wb").close()
    open(p("text.docx"), "w").write("Disposition, plain text")
    open(p("fake.pdf"), "w").write("not a pdf")
    open(p("good.pdf"), "wb").write(b"%PDF-1.7\n%%EOF\n")
    with zipfile.ZipFile(p("good.zip"), "w") as z:
      z.writestr("a.csv", "x,y\n")
    dxf = "  0\nSECTION\n  2\nENTITIES\n  0\nENDSEC\n  0\nEOF\n"
    open(p("good.dxf"), "w").write(dxf)
    open(p("text.dxf"), "w").write("plan drawing, plain text")
    open(p("bad.json"), "w").write("{'sfrs': 1,}")
    with zipfile.ZipFile(p("good_set.zip"), "w") as z:  # EXP-043 seismic
      z.writestr("plan.dxf", dxf)
      z.writestr("record.json", '{"sfrs": "W1"}')
    with zipfile.ZipFile(p("bad_set.zip"), "w") as z:
      z.writestr("plan.dxf", "plan drawing, plain text")
      z.writestr("record.json", "{'sfrs': 1,}")
      z.writestr("notes.txt", "not opened")
    with zipfile.ZipFile(p("noparts.docx"), "w") as z:
      z.writestr("readme.txt", "hi")
    with zipfile.ZipFile(p("broken.docx"), "w") as z:  # as EXP-030 #1 built
      z.writestr("[Content_Types].xml",
                 '<?xml version="1.0"?><Types xmlns="http://schemas.'
                 'openxmlformats.org/package/2006/content-types"><Override'
                 ' PartName="/word/document.xml" DataType="x"/></Types>')
      z.writestr("_rels/.rels", "<Relationships/>")
      z.writestr("word/document.xml", "<w:document/>")
    names = ["none.docx", "empty.pdf", "text.docx", "fake.pdf", "good.pdf",
             "good.zip", "noparts.docx", "broken.docx", "good.dxf",
             "text.dxf", "bad.json", "good_set.zip", "bad_set.zip"]
    if has_docx:
      import docx
      d = docx.Document()
      d.add_paragraph("ok")
      d.save(p("good.docx"))
      names.append("good.docx")
    script = p("check.py")
    open(script, "w").write(check)
    out = subprocess.run(
        [sys.executable, script] + [p(n) for n in names],
        capture_output=True, text=True, check=True).stdout
    got = dict(line.split("\t", 1) for line in out.splitlines())
    got = {os.path.basename(k): v for k, v in got.items()}
    want = {"none.docx": "does not exist", "empty.pdf": "is empty",
            "text.docx": "not a zip archive", "fake.pdf": "no %PDF header",
            "noparts.docx": "no word/document.xml",
            "text.dxf": ".dxf", "bad.json": "does not open as .json",
            "bad_set.zip": "holds plan.dxf, which"}
    if has_docx:
      want["broken.docx"] = "does not open as .docx"
    for name, needle in want.items():
      assert needle in got.get(name, ""), f"files: {name} -> {got.get(name)!r}"
    extra = set(got) - set(want) - ({"broken.docx"} if not has_docx else set())
    assert not extra, f"files: good files flagged {sorted(extra)}: {got}"
    print(f"[PASS] files_unit: {len(want)} faults found, good files pass"
          f"{'' if has_docx else ' (no python-docx: broken.docx not opened)'}")
  finally:
    shutil.rmtree(tmp)


def templates_unit():
  """Runs serve.py's TEMPLATE_CHECK for real on a scratch task folder.

  Templates under `templates/` (JSON, CSV, DXF, and an .xlsx where openpyxl
  imports) are compared with deliverables of the same name in `output/` and
  inside `output/submission.zip` (EXP-039..042 seismic: design_record.json
  lacked five template keys); a matching deliverable prints nothing, and a
  template with no deliverable of its name is skipped.
  """
  import ast
  import importlib.util
  import shutil
  import tempfile
  import zipfile

  here = os.path.dirname(os.path.abspath(__file__))
  tree = ast.parse(open(os.path.join(here, "..", "serve.py")).read())
  check = next(
      ast.literal_eval(n.value) for n in tree.body
      if isinstance(n, ast.Assign)
      and getattr(n.targets[0], "id", "") == "TEMPLATE_CHECK"
  )
  has_xl = importlib.util.find_spec("openpyxl") is not None
  tmp = tempfile.mkdtemp()
  try:
    task = os.path.join(tmp, "task")
    os.makedirs(os.path.join(task, "templates"))
    os.makedirs(os.path.join(task, "output"))
    os.makedirs(os.path.join(task, "50_cost"))
    w = lambda rel, data: open(os.path.join(task, rel), "w").write(data)  # noqa: E731
    w("templates/design_record.json", json.dumps(
        {"sfrs": "<key>", "seismic_basis": {"sds": None, "R": None},
         "piers": [{"id": "<id>", "length": None}], "<example>": 1}))
    w("templates/schedule_TEMPLATE.csv", "circuit,from,to,size\n")
    dxf = lambda names, used=(): "".join(  # noqa: E731
        f"  0\nLAYER\n  2\n{n}\n 70\n0\n" for n in names) + "".join(
        f"  0\nLINE\n  8\n{n}\n" for n in used) + "  0\nEOF\n"
    w("templates/plan_template.dxf",
      "  0\nSECTION\n  2\nTABLES\n" + dxf(["0", "CHORD", "COLLECTOR"]))
    w("50_cost/Estimate_Template.csv", "a,b\n")  # no deliverable by its name
    # matches in any letter case and spacing (EXP-044: `document` against
    # the template's `DOCUMENT`)
    w("output/schedule.csv", "Circuit,FROM,to,  size\nC1,A,B,4\n")
    w("output/plan.dxf", "  0\nSECTION\n  2\nTABLES\n"
      + dxf(["0", "chord"], used=["COLLECTOR"]))  # layer used, not listed
    with zipfile.ZipFile(os.path.join(task, "output/submission.zip"), "w") as z:
      z.writestr("design_record.json", json.dumps(
          {"seismic_basis": {"sds": 1.0}, "piers": [{"id": "P1"}]}))
      z.writestr("plan.dxf", dxf(["0"]))
    want = {"design_record.json": "lacks keys sfrs, seismic_basis.R,"
                                  " piers[0].length",
            "submission.zip!plan.dxf": "lacks layers CHORD, COLLECTOR"}
    if has_xl:
      import openpyxl
      for rel, head in (("templates/calc_TEMPLATE.xlsx",
                         ["id", "load", "capacity"]),
                        ("output/calc.xlsx", ["ID", "capacity", "Load"])):
        wb = openpyxl.Workbook()
        wb.active.title = "Calc" if rel.startswith("templates") else "CALC"
        wb.active.append(["Calculation package"])  # a title row first
        wb.active.append(head)
        if rel.startswith("templates"):
          wb.create_sheet("Loads").append(["case", "value"])
          wb.create_sheet("Instructions").append(["fill in", "each row"])
        wb.save(os.path.join(task, rel))
      want["calc.xlsx"] = "lacks sheets Loads"
      want["calc.xlsx#order"] = "sheet Calc headers are not in the template's"
    script = os.path.join(tmp, "check.py")
    open(script, "w").write(check)
    out = subprocess.run([sys.executable, script, task], capture_output=True,
                         text=True, check=True).stdout.splitlines()
    head = out[0]
    n_tmpl = 5 if has_xl else 4
    assert head.startswith(f"#templates {n_tmpl} matched "), head
    body = "\n".join(out[1:])
    for loc, needle in want.items():
      loc = loc.split("#")[0]
      assert any(loc in ln.split("\t")[0] and needle in ln
                 for ln in out[1:]), f"templates: {loc} lacks {needle!r}:\n{body}"
    for good in ("schedule.csv", "Estimate", "Instructions", "lacks sheets Calc"):
      assert good not in body, f"templates: {good} flagged:\n{body}"
    assert "output/plan.dxf\t" not in body, f"templates: used layer missed:\n{body}"
    # EXP-045 seismic: a copy outside the task's named output folder counts
    # only when no named files are given
    os.makedirs(os.path.join(task, "stray", "output"))
    w("stray/output/design_record.json", "{}")
    loose = subprocess.run([sys.executable, script, task], capture_output=True,
                           text=True, check=True).stdout
    assert "stray/output/design_record.json\t" in loose, loose
    named = subprocess.run(
        [sys.executable, script, task,
         os.path.join(task, "output", "submission.zip")],
        capture_output=True, text=True, check=True).stdout
    assert "stray/" not in named, f"templates: stray copy compared:\n{named}"
    assert "submission.zip!design_record.json\t" in named, named
    assert "output/schedule.csv" not in named  # same folder, still fine
    print(f"[PASS] templates_unit: {len(want)} gaps found, matching files pass"
          f"{'' if has_xl else ' (no openpyxl: .xlsx not compared)'}")
  finally:
    shutil.rmtree(tmp)


def formats_unit():
  """Runs serve.py's FORMATS_TOOL for real on scratch files.

  `inspect` must show an IFC's schema, units, spatial tree, what a storey
  holds, an undefined reference and a site outside the tree; a DXF's layers
  and the layer each entity sits on; a JSON's keys; and the same files
  inside a zip. `start` begins a DXF from its template with the template's
  layers. With ezdxf or openpyxl missing it falls back to reading text.
  """
  import ast
  import importlib.util
  import shutil
  import tempfile
  import zipfile

  here = os.path.dirname(os.path.abspath(__file__))
  tree = ast.parse(open(os.path.join(here, "..", "serve.py")).read())
  tool = next(
      ast.literal_eval(n.value) for n in tree.body
      if isinstance(n, ast.Assign)
      and getattr(n.targets[0], "id", "") == "FORMATS_TOOL"
  )
  has_dxf = importlib.util.find_spec("ezdxf") is not None
  tmp = tempfile.mkdtemp()
  try:
    p = lambda name: os.path.join(tmp, name)  # noqa: E731
    script = p("ple_formats.py")
    open(script, "w").write(tool)
    ifc = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION((''),'2;1');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCPROJECT('0a',$,'Hall',$,$,$,$,$,#9);
#2=IFCSITE('0b',$,'Site',$,$,$,$,$,.ELEMENT.,$,$,$,$,$);
#3=IFCBUILDING('0c',$,'B1; main',$,$,$,$,$,.ELEMENT.,$,$,$);
#4=IFCBUILDINGSTOREY('0d',$,'L1',$,$,$,$,$,.ELEMENT.,0.);
#5=IFCRELAGGREGATES('0e',$,$,$,#1,(#2));
#6=IFCRELAGGREGATES('0f',$,$,$,#2,(#3));
#7=IFCRELAGGREGATES('0g',$,$,$,#3,(#4));
#8=IFCFURNITURE('0h',$,'Rack 1',$,'Rack',$,$,$,$);
#10=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);
#9=IFCUNITASSIGNMENT((#10,#11));
#12=IFCRELCONTAINEDINSPATIALSTRUCTURE('0i',$,$,$,(#8),#4);
#13=IFCSITE('0j',$,'Stray site',$,$,$,$,$,.ELEMENT.,$,$,$,$,$);
#15=IFCPROPERTYSINGLEVALUE('a',$,IFCLABEL('x'),$)
#16=IFCRELDEFINESBYPROPERTIES('0l',$,$,,#8,#17);
#18=IFCPROPERTYSET('0m',$,'P',$,(#15),$);
ENDSEC;
END-ISO-10303-21;
"""
    open(p("model.ifc"), "w").write(ifc)
    # EXP-045 data-center: one argument too many shifts UnitsInContext
    open(p("shifted.ifc"), "w").write(ifc.replace(
        "#1=IFCPROJECT('0a',$,'Hall',$,$,$,$,$,#9);",
        "#1=IFCPROJECT('0a',$,'Hall',$,$,$,$,$,(#2),#9);"))
    layer = lambda n: f"  0\nLAYER\n  2\n{n}\n 70\n0\n"  # noqa: E731
    dxf = ("  0\nSECTION\n  2\nTABLES\n  0\nTABLE\n  2\nLAYER\n" + layer("0")
           + layer("S-CHRD") + layer("S-COLL") + "  0\nENDTAB\n  0\nENDSEC\n"
           "  0\nSECTION\n  2\nENTITIES\n  0\nLINE\n  8\nS-CHRD\n 10\n0\n"
           " 20\n0\n 11\n1\n 21\n0\n  0\nLINE\n  8\n0\n 10\n0\n 20\n0\n"
           " 11\n0\n 21\n1\n  0\nENDSEC\n  0\nEOF\n")
    open(p("plan_template.dxf"), "w").write(dxf)
    open(p("record.json"), "w").write('{"sfrs": "W1", "zones": {"Z1": 1}}')
    with zipfile.ZipFile(p("submission.zip"), "w") as z:
      z.writestr("plan.dxf", dxf)
      z.writestr("model.ifc", ifc)
    run = lambda *a: subprocess.run(  # noqa: E731
        [sys.executable, script] + list(a), capture_output=True, text=True,
        check=True).stdout
    out = run("inspect", p("model.ifc"), p("plan_template.dxf"),
              p("record.json"), p("submission.zip"), p("none.ifc"))
    for needle in ("schema: IFC4", "units: LENGTHUNIT=MILLI METRE",
                   "UNDEFINED references: #11",
                   "IFCPROJECT #1 'Hall'", "  IFCSITE #2 'Site'",
                   "IFCBUILDING #3 'B1; main'",
                   "IFCBUILDINGSTOREY #4 'L1'  holds IFCFURNITURE=1",
                   "NOT IN THE TREE: IFCSITE #13 'Stray site'",
                   "SYNTAX: statements not ending in ';': #15",
                   "SYNTAX: empty argument (',,'; write $ for unset): #16",
                   "SCHEMA: must be a list (...): IFCRELDEFINESBYPROPERTIES"
                   " #16 RelatedObjects",
                   "S-CHRD", "S-COLL",
                   "top-level keys: sfrs(str), zones(dict)",
                   "in the zip: plan.dxf", "in the zip: model.ifc",
                   "does not exist"):
      assert needle in out, f"formats: inspect lacks {needle!r}:\n{out}"
    assert ("entities by layer: 0=1, S-CHRD=1" in out), out
    assert "IFCPROPERTYSET #18 has 6, IFC4 has 5" in out, out
    assert "UnitsInContext" not in out.split("plan_template.dxf")[0], out
    shifted = run("inspect", p("shifted.ifc"))
    for needle in ("IFCPROJECT #1 has 10, IFC4 has 9",
                   "IFCPROJECT #1 UnitsInContext (9th argument) is IFCSITE,"
                   " not an IfcUnitAssignment"):
      assert needle in shifted, f"formats: shifted lacks {needle!r}:\n{shifted}"
    # EXP-047 data-center: shapes written but never attached to a product
    assert ("NO GEOMETRY: contained elements with Representation $:"
            " IFCFURNITURE #8 'Rack 1'") in out, out
    assert "GEOMETRY NOT ATTACHED" not in out, out
    open(p("loose.ifc"), "w").write(ifc.replace(
        "#18=", "#19=IFCSHAPEREPRESENTATION(#20,'Body','SweptSolid',(#21));\n"
        "#22=IFCSHAPEREPRESENTATION(#20,'Axis','Curve3D',(#21));\n"
        "#23=IFCPRODUCTDEFINITIONSHAPE($,$,(#22));\n#18="))
    loose = run("inspect", p("loose.ifc"))
    assert ("GEOMETRY NOT ATTACHED: no IfcProductDefinitionShape lists:"
            " IFCSHAPEREPRESENTATION #19\n") in loose, loose
    # EXP-051 mep-routing: USERDEFINED racks with no ObjectType (the
    # CorrectPredefinedType rule); a type object needs ElementType instead
    open(p("userdef.ifc"), "w").write(ifc.replace(
        "#8=IFCFURNITURE('0h',$,'Rack 1',$,'Rack',$,$,$,$);",
        "#8=IFCFURNITURE('0h',$,'Rack 1',$,$,$,$,$,.USERDEFINED.);\n"
        "#30=IFCFURNITURE('0n',$,'Rack 2',$,'Rack',$,$,$,.USERDEFINED.);\n"
        "#31=IFCFURNITURETYPE('0o',$,'RT',$,$,$,$,$,$,$,.USERDEFINED.);"))
    userdef = run("inspect", p("userdef.ifc"))
    assert ("SCHEMA: PredefinedType .USERDEFINED. needs ObjectType (types:"
            " ElementType) set: IFCFURNITURE #8, IFCFURNITURETYPE #31\n"
            ) in userdef, userdef
    assert "USERDEFINED" not in out, out
    # EXP-051 data-center (container without ifcopenshell): short GlobalIds,
    # integer coordinates, a shape with no placement; the 22-character id,
    # the REAL point and the placed product pass
    dc = """ISO-10303-21;
HEADER;
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCPROJECT('p_id',$,'P',$,$,$,$,$,$);
#2=IFCSITE('0aBcDeFgHiJkLmNoPqRs_$',$,'S',$,$,#9,$,$,$,$,$,$,$,$);
#3=IFCCARTESIANPOINT((170,190,0.));
#4=IFCCARTESIANPOINT((0.,1.0E-05,-2.));
#5=IFCCARTESIANPOINTLIST2D(((170.,190.),(230,190.)));
#6=IFCPRODUCTDEFINITIONSHAPE($,$,(#7));
#8=IFCBUILDING('2aBcDeFgHiJkLmNoPqRs_$',$,'DH_P1',$,$,$,#6,$,$,$,$,$);
#10=IFCBUILDING('3aBcDeFgHiJkLmNoPqRs_$',$,'DH_P2',$,$,#9,#6,$,$,$,$,$);
#11=IFCPROPERTYSINGLEVALUE('Length',$,IFCREAL(4.),$);
#12=IFCSHAPEREPRESENTATION(#13,'Body','SweptSolid',(#14));
#15=IFCBUILDING('SaBcDeFgHiJkLmNoPqRs_$',$,'SUB',$,'#tag',#9,#12,$,$,$,$,$);
#16=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.0E-05,#17,$);
#18=IFCRELAGGREGATES('1aBcDeFgHiJkLmNoPqRs_$',$,$,$,#2,(#id_hall));
ENDSEC;
END-ISO-10303-21;
"""
    open(p("dc.ifc"), "w").write(dc)
    dcout = run("inspect", p("dc.ifc"))
    for needle in ("SCHEMA: GlobalId must be 22 characters of 0-9 A-Z a-z _ $,"
                   " the first 0-3: IFCPROJECT #1 'p_id', IFCBUILDING #15"
                   " 'SaBcDeFgHiJkLmNoPqRs_$'\n",
                   "SYNTAX: a reference must be # and a number:"
                   " IFCRELAGGREGATES #18 #id_hall\n",
                   "SCHEMA: Representation (7th argument) must be an"
                   " IFCPRODUCTDEFINITIONSHAPE($,$,(<shape>)), not the shape"
                   " itself: IFCBUILDING #15 'SUB' -> IFCSHAPEREPRESENTATION"
                   " #12\n",
                   "SCHEMA: REAL coordinates written as integers (write 170."
                   " not 170): IFCCARTESIANPOINT #3, IFCCARTESIANPOINTLIST2D"
                   " #5\n",
                   "SCHEMA: shape (Representation) but ObjectPlacement $:"
                   " IFCBUILDING #8 'DH_P1'\n"):
      assert needle in dcout, f"formats: dc lacks {needle!r}:\n{dcout}"
    has_rules = importlib.util.find_spec("_pytest") is not None
    if importlib.util.find_spec("ifcopenshell") is not None:
      assert "validate:" in out, f"formats: ifcopenshell not used:\n{out}"
      if has_rules:  # a model that opens, written by ifcopenshell itself
        import ifcopenshell
        import ifcopenshell.api.root
        m = ifcopenshell.file(schema="IFC4")
        ifcopenshell.api.root.create_entity(
            m, ifc_class="IfcFurniture", name="R1",
            predefined_type="USERDEFINED")
        m.write(p("rules.ifc"))
        rules = run("inspect", p("rules.ifc"))
        assert ("1x rule IfcFurniture.CorrectPredefinedType violated" in rules
                ), f"formats: WHERE rules not checked:\n{rules}"
    # EXP-070 mep-routing-offset: the delivered solution.py did not compile
    open(p("solution.py"), "w").write("import sys\ndef main(:\n  pass\n")
    open(p("ok.py"), "w").write("print('ok')\n")
    pys = run("inspect", p("solution.py"), p("ok.py"))
    assert "SYNTAX: line 2: invalid syntax" in pys and "compiles" in pys, (
        f"formats: .py syntax not checked:\n{pys}")
    started = run("start", p("plan_template.dxf"), p("out/plan.dxf"))
    assert os.path.isfile(p("out/plan.dxf")), started
    assert "S-COLL" in started, f"formats: start lost a layer:\n{started}"
    has_ifc = importlib.util.find_spec("ifcopenshell") is not None
    print(f"[PASS] formats_unit: inspect and start"
          f"{' (with ezdxf)' if has_dxf else ' (no ezdxf: text reading)'}"
          f"{' (with ifcopenshell)' if has_ifc else ''}"
          f"{' (with WHERE rules)' if has_ifc and has_rules else ''}")
  finally:
    shutil.rmtree(tmp)


def best_unit():
  """Runs serve.py's `worse` on records of checked rounds.

  A round that has a deliverable the best round lacked is never worse, even
  with more format gaps (EXP-049 mep-routing: round 1 crashed before writing
  model.ifc, so its 0 gaps beat the later IFC and the rollback lost it).
  """
  import ast
  here = os.path.dirname(os.path.abspath(__file__))
  tree = ast.parse(open(os.path.join(here, "..", "serve.py")).read())
  keep = {"SHRUNK_TO", "SHRUNK_MIN", "shrunk", "worse"}
  nodes = [
      n for n in tree.body
      if getattr(n, "name", "") in keep or isinstance(n, ast.Assign)
      and getattr(n.targets[0], "id", "") in keep
  ]
  ns = {}
  exec(compile(ast.Module(body=nodes, type_ignores=[]), "serve.py", "exec"),
       ns)
  worse = ns["worse"]

  def rec(missing, shape, script, sizes):
    return {"missing": missing, "shape": shape, "script": script,
            "sizes": sizes}

  py = {"/w/output/solution.py": 3000}
  both = dict(py, **{"/w/output/model.ifc": 90000})
  assert not worse(rec(0, 1, None, both), rec(0, 0, 1, py)), (
      "best_unit: a new deliverable with format gaps counted as worse")
  assert worse(rec(0, 2, None, both), rec(0, 1, None, both)), (
      "best_unit: more format gaps on the same files not worse")
  assert worse(rec(1, 0, None, both), rec(0, 3, None, py)), (
      "best_unit: a missing deliverable not worse")
  assert worse(rec(0, 1, None, None), rec(0, 0, 1, py)), (
      "best_unit: unknown sizes should fall back to the gap counts")
  assert worse(rec(0, 0, 0, {"/w/output/solution.py": 900}),
               rec(0, 0, 0, py)), "best_unit: shrunk file not worse"
  # blank files: a round whose gate script lists 3 FAIL lines but whose files
  # hold their data is no worse than one the script passes with 7 blank files
  blanks = lambda r, n: dict(r, blank=n)  # noqa: E731
  assert not worse(blanks(rec(0, 0, 3, py), 0), blanks(rec(0, 0, 0, py), 7)), (
      "best_unit: fewer blank files should beat fewer script FAIL lines")
  assert worse(blanks(rec(0, 0, 0, py), 7), blanks(rec(0, 0, 0, py), 0)), (
      "best_unit: more blank files not worse")
  assert worse(blanks(rec(0, 0, 0, py), 2), blanks(rec(0, 1, 0, py), 1)), (
      "best_unit: more blank files not worse than more format gaps")
  # a round whose blank check did not run (None) is not decided by it
  assert not worse(blanks(rec(0, 0, 0, py), None),
                   blanks(rec(0, 0, 0, py), 5)), (
      "best_unit: an unchecked round beat nothing but was called worse")
  assert worse(blanks(rec(0, 2, 0, py), None), blanks(rec(0, 1, 0, py), 5)), (
      "best_unit: an unchecked round skipped the later comparisons")
  assert not worse(blanks(rec(0, 0, 0, py), 9), blanks(rec(0, 0, 0, py), None))
  print("best_unit: ok")


def blank_unit():
  """Runs serve.py's BLANK_CHECK for real on scratch deliverables.

  A zip of header-only CSV (with a BOM) and TSV files, JSON whose values are
  all empty or 0, and short or placeholder-only reports are listed; files
  with data, a short .txt, a template under `templates/`, `{"approved":
  false}` and a 300-word report are not. Where openpyxl and python-docx
  import, a workbook (a title row first) and a heading-only .docx are
  checked too, and a sheet of formulas nothing has calculated is not blank.
  """
  import ast
  import importlib.util
  import shutil
  import tempfile
  import zipfile

  here = os.path.dirname(os.path.abspath(__file__))
  tree = ast.parse(open(os.path.join(here, "..", "serve.py")).read())
  consts = {
      n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
      if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in (
          "BLANK_CHECK", "BLANK_WORDS", "BLANK_T0")
  }
  check = consts["BLANK_CHECK"]
  assert f'"{consts["BLANK_T0"]}"' in check, (
      "blank_unit: BLANK_T0 differs from the script's mark")
  assert f"WORDS = {consts['BLANK_WORDS']}\n" in check, (
      "blank_unit: BLANK_WORDS differs from the script's WORDS")
  has_xl = importlib.util.find_spec("openpyxl") is not None
  has_docx = importlib.util.find_spec("docx") is not None
  tmp = tempfile.mkdtemp()
  try:
    mark = os.path.join(tmp, "t0")  # stands in for /tmp/ple_t0, absent for now
    check = check.replace(f'"{consts["BLANK_T0"]}"', json.dumps(mark))
    task = os.path.join(tmp, "task")
    out = os.path.join(task, "output")
    os.makedirs(os.path.join(out, "templates"))
    os.makedirs(os.path.join(task, "stray"))
    words = lambda n: " ".join(f"w{i}" for i in range(n))  # noqa: E731
    with zipfile.ZipFile(os.path.join(out, "submission.zip"), "w") as z:
      z.writestr("flush_plan.csv", "\ufeffid,name,qty\n")
      z.writestr("pipes.tsv", "id\tdn\n\n")
      z.writestr("record.json", json.dumps(
          {"a": None, "b": "", "c": [0, {}], "d": {"e": "<value>"}}))
      z.writestr("notes.md", "# T\n\n[Details here]\n")
      z.writestr("short.md", "# Report\n\n" + words(23) + "\n")
      # a long title over a five-word body: headings are not counted
      z.writestr("titled.md", "# " + words(45) + "\n\n" + words(5) + "\n")
      z.writestr("data.csv", "id,name\n1,a\n")
      z.writestr("plain.txt", words(20))
      z.writestr("flag.json", '{"approved": false}')
      z.writestr("long.md", "# Report\n\n" + words(300) + "\n")
    w = lambda rel, data: open(  # noqa: E731
        os.path.join(task, rel), "w", encoding="utf-8").write(data)
    w("output/templates/blank_form.csv", "a,b\n")
    w("stray/lonely.csv", "a,b\n")  # outside an output folder
    want = {"flush_plan.csv": "table", "pipes.tsv": "table",
            "record.json": "json", "notes.md": "text", "short.md": "text",
            "titled.md": "text"}
    if has_xl:
      import openpyxl
      wb = openpyxl.Workbook()  # a title row, the header, no data
      wb.active.title = "Register"
      wb.active.append(["Fixture register"])
      wb.active.append(["id", "load", "capacity"])
      wb.create_sheet("Loads").append(["case", "value"])
      wb.create_sheet("Instructions").append(["fill in", "each row"])
      wb.save(os.path.join(out, "empty_book.xlsx"))
      wb = openpyxl.Workbook()  # formulas nothing has calculated
      wb.active.append(["id", "total"])
      wb.active.append(["=ROW()", "=SUM(B3:B9)"])  # no cached values
      wb.save(os.path.join(out, "formulas.xlsx"))
      wb = openpyxl.Workbook()
      wb.active.append(["id", "total"])
      wb.save(os.path.join(out, "one_sheet.xlsx"))
      want["empty_book.xlsx"] = "book"
      want["one_sheet.xlsx"] = "table"
    if has_docx:
      import docx
      d = docx.Document()
      d.add_heading("Memo", 0)
      d.add_heading("Scope", 1)
      d.add_paragraph("[to be written]")
      d.save(os.path.join(out, "memo.docx"))
      d = docx.Document()
      d.add_heading("Memo", 0)
      d.add_paragraph(words(60))
      d.save(os.path.join(out, "full.docx"))
      want["memo.docx"] = "text"
    script = os.path.join(tmp, "check.py")
    open(script, "w").write(check)

    def run(*named):
      lines = subprocess.run(
          [sys.executable, script, task, *named], capture_output=True,
          text=True, check=True).stdout.splitlines()
      head = re.fullmatch(r"#blank (\d+) checked (\d+)", lines[0])
      assert head, f"blank: first line {lines[0]!r}"
      return int(head.group(1)), int(head.group(2)), [
          ln.split("\t") for ln in lines[1:]]

    n_blank, n_checked, rows = run()  # no named files: the output folder
    got = {os.path.basename(r[0].split("!")[-1]): r[1] for r in rows}
    assert got == want, f"blank: found {got}, want {want}: {rows}"
    assert n_blank == len(want) and n_checked > n_blank, (n_blank, n_checked)
    assert all("submission.zip!" in r[0] for r in rows if r[0].endswith((
        ".csv", ".tsv", ".md", ".json"))), rows
    body = "\n".join("\t".join(r[1:]) for r in rows)  # kind and why
    for text in ("id,", "name", "load", "capacity", "Memo", "23", "dn"):
      assert text not in body.replace("under 40 words", ""), (
          f"blank: a line holds file content {text!r}:\n{body}")
    names = "\n".join(r[0] for r in rows)
    for good in ("data.csv", "plain.txt", "flag.json", "long.md",
                 "blank_form.csv", "lonely.csv", "formulas.xlsx", "full.docx"):
      assert good not in names, f"blank: {good} flagged:\n{names}"
    # named files: only they and the files of a named zip are looked at
    n_blank, n_checked, rows = run(os.path.join(out, "submission.zip"),
                                   os.path.join(task, "stray", "lonely.csv"))
    assert n_checked == 10 and n_blank == 7, (n_blank, n_checked, rows)
    assert not any("empty_book" in r[0] for r in rows), rows
    # a damaged zip member does not stop the rest (zlib.error on a bad
    # deflate stream), and the header-only file beside it is still listed
    bad = os.path.join(out, "damaged.zip")
    with zipfile.ZipFile(bad, "w", zipfile.ZIP_DEFLATED) as z:
      z.writestr("a_broken.csv", "id,name\n" + "1,x\n" * 400)
      z.writestr("b_header.csv", "id,name\n")
    raw = bytearray(open(bad, "rb").read())
    at = raw.index(b"a_broken.csv") + len("a_broken.csv") + 4
    raw[at:at + 8] = b"\xff" * 8  # inside the first member's data
    open(bad, "wb").write(bytes(raw))
    n_blank, n_checked, rows = run(bad)
    assert [r[0].split("!")[-1] for r in rows] == ["b_header.csv"], rows
    # the start mark: a header-only input that was there before it is left
    # alone, one written after it is listed (ctime cannot be set back, so
    # the old file is made and the mark follows after a 2.5 s wait; the
    # script's own margin is 1 s)
    os.remove(bad)
    inputs = os.path.join(task, "output2")
    os.makedirs(inputs)
    open(os.path.join(inputs, "old_input.csv"), "w").write("a,b\n")
    time.sleep(2.5)
    open(mark, "w").close()
    time.sleep(0.2)
    open(os.path.join(inputs, "new_out.csv"), "w").write("a,b\n")
    _, _, rows = run(os.path.join(inputs, "old_input.csv"),
                     os.path.join(inputs, "new_out.csv"))
    assert [os.path.basename(r[0]) for r in rows] == ["new_out.csv"], rows
    os.remove(mark)
    print(f"[PASS] blank_unit: {len(want)} blank files found, files with data"
          f" pass{'' if has_xl else ' (no openpyxl: .xlsx not checked)'}"
          f"{'' if has_docx else ' (no python-docx: .docx not checked)'}")
  finally:
    shutil.rmtree(tmp)


def blank_rules_unit():
  """Runs serve.py's `blank_lines` on found blank files.

  At least two blank files and half of the checked ones sends every one;
  one blank register among many is not sent unless it is a text report or a
  workbook; once armed, a later round sends the single file too; a check
  that did not run (None) sends nothing; the lines hold no file content.
  """
  import ast
  here = os.path.dirname(os.path.abspath(__file__))
  tree = ast.parse(open(os.path.join(here, "..", "serve.py")).read())
  keep = {"BLANK_MAX", "blank_lines"}
  nodes = [
      n for n in tree.body
      if getattr(n, "name", "") in keep or isinstance(n, ast.Assign)
      and getattr(n.targets[0], "id", "") in keep
  ]
  ns = {}
  exec(compile(ast.Module(body=nodes, type_ignores=[]), "serve.py", "exec"),
       ns)
  lines = ns["blank_lines"]
  why = {"table": "has its header row but no data rows",
         "text": "holds only headings or placeholder text, under 40 words",
         "book": "every sheet holds only its header row"}

  def blanks(kind, n=1):
    return [(f"/o/s.zip!f{i}", kind, why[kind]) for i in range(n)]

  got, armed = lines(blanks("table", 7), 7, False)
  assert len(got) == 7 and armed, f"blank_rules: 7 of 7 -> {got}"
  got, armed = lines(blanks("table"), 5, False)
  assert got == [] and not armed, f"blank_rules: 1 of 5 table -> {got}"
  got, armed = lines(blanks("text"), 5, False)
  assert len(got) == 1 and not armed, f"blank_rules: 1 of 5 text -> {got}"
  got, armed = lines(blanks("book"), 3, False)
  assert len(got) == 1, f"blank_rules: 1 of 3 book -> {got}"
  got, armed = lines(blanks("table"), 5, True)
  assert len(got) == 1 and armed, f"blank_rules: armed, 1 of 5 table -> {got}"
  got, armed = lines(blanks("table", 2), 4, False)
  assert len(got) == 2 and armed, f"blank_rules: 2 of 4 -> {got}"
  got, armed = lines(blanks("table"), 2, False)
  assert got == [] and not armed, f"blank_rules: 1 of 2 table -> {got}"
  got, armed = lines(blanks("table", 2), 2, False)
  assert len(got) == 2 and armed, f"blank_rules: 2 of 2 -> {got}"
  got, armed = lines(blanks("table", 40), 100, False, total=70)
  assert len(got) == 20 and armed, f"blank_rules: 70 of 100, 40 listed -> {got}"
  got, armed = lines(None, 0, True)
  assert got == [] and armed, f"blank_rules: check not run -> {got}"
  got, armed = lines(None, 0, False)
  assert got == [] and not armed, f"blank_rules: check not run -> {got}"
  got, armed = lines([], 0, False)
  assert got == [] and armed is False, f"blank_rules: nothing -> {got}"
  got, _ = lines(blanks("table", 30), 30, False)
  assert len(got) == ns["BLANK_MAX"], f"blank_rules: {len(got)} lines"
  assert got[0] == f"FAIL BLANK: /o/s.zip!f0: {why['table']}", got[0]
  assert not re.search(r"\d", got[0].split(": ", 2)[2]), got[0]
  print("blank_rules_unit: ok")


def hints_unit():
  """Runs serve.py's `ifc_hints` on FAIL FORMAT verdicts.

  Each fault kind seen in EXP-045..050 picks its hint; a DXF fault or a
  non-format line picks none; a hint stops after `IFC_HINT_SENDS` rounds.
  """
  import ast
  import re
  here = os.path.dirname(os.path.abspath(__file__))
  tree = ast.parse(open(os.path.join(here, "..", "serve.py")).read())
  keep = {"IFC_HINT_SENDS", "IFC_HINT_HEAD", "IFC_HINTS", "ifc_hints"}
  nodes = [
      n for n in tree.body
      if getattr(n, "name", "") in keep or isinstance(n, ast.Assign)
      and getattr(n.targets[0], "id", "") in keep
  ]
  ns = {"re": re}
  exec(compile(ast.Module(body=nodes, type_ignores=[]), "serve.py", "exec"),
       ns)
  hints = ns["ifc_hints"]
  f = "FAIL FORMAT: /w/output/model.ifc: "
  cases = {
      "pset.add_pset": f + "SCHEMA: must be a list (...): IFCPROPERTYSET #12"
                           " HasProperties",
      "ifcopenshell.guid.new": f + "ifcopenshell 0.8.4 validate: 450 SCHEMA"
                                   " VIOLATIONS (225x Attribute not optional"
                                   " IfcPropertySet.GlobalId)",
      "all_attributes": f + "validate: 488 SCHEMA VIOLATIONS (244x Attribute"
                            " not optional IfcCircleProfileDef.ProfileType)",
      "unit.assign_unit": f + "SCHEMA: IFCPROJECT #1 UnitsInContext (9th"
                              " argument) is unset, not an IfcUnitAssignment",
      "spatial.assign_container": f + "NOT IN THE TREE: IFCDUCTSEGMENT #40",
      "element.ObjectType": f + "validate: 128 SCHEMA VIOLATIONS (128x rule"
                                " IfcFurniture.CorrectPredefinedType violated)",
      "'0' + ''.join": f + "SCHEMA: GlobalId must be 22 characters of 0-9"
                           " A-Z a-z _ $, the first 0-3: IFCPROJECT #1 'p_id'",
      "keep those numbers in a dict": f + "SYNTAX: a reference must be # and"
                                          " a number: IFCPROJECT #1 #id_ctx",
      "never the shape itself": f + "SCHEMA: Representation (7th argument)"
                                    " must be an IFCPRODUCTDEFINITIONSHAPE"
                                    "($,$,(<shape>)), not the shape itself",
      "repr(float(x))": f + "SCHEMA: REAL coordinates written as integers"
                            " (write 170. not 170): IFCCARTESIANPOINT #3",
      "IFCLOCALPLACEMENT": f + "SCHEMA: shape (Representation) but"
                               " ObjectPlacement $: IFCBUILDING #8 'DH_P1'",
      "assign_representation": f + "GEOMETRY NOT ATTACHED: #19",
  }
  for want, verdict in cases.items():
    got = hints(verdict, {})
    assert want in got and got.startswith(ns["IFC_HINT_HEAD"]), (
        f"hints_unit: {want} not picked for {verdict[:80]}")
  assert hints("FAIL FORMAT: /w/a.dxf: SCHEMA: GlobalId", {}) == "", (
      "hints_unit: a DXF fault got an IFC hint")
  assert hints("FAIL REG_COLS: IfcPropertySet in model.ifc", {}) == "", (
      "hints_unit: a non-format line got a hint")
  sent = {}
  runs = [bool(hints(cases["pset.add_pset"], sent)) for _ in range(3)]
  assert runs == [True, True, False], f"hints_unit: sends {runs}"
  print("hints_unit: ok")


async def main():
  best_unit()
  blank_rules_unit()
  hints_unit()
  guard_unit()
  files_unit()
  templates_unit()
  blank_unit()
  formats_unit()

  # clean: the scripted full loop completes with all phase markers
  ev, _ = await run_case("clean", {"MOCK_CASE": "clean"}, {})
  assert ev.guards == ["save", "restore"], f"clean: guard calls {ev.guards}"
  assert ev.named == ["", ""], f"clean: named-file checks {ev.named}"
  assert MockModel.flags.get("gate_paths"), "clean: gate not given the paths"
  assert MockModel.flags.get("worker_formats") and MockModel.flags.get(
      "gate_formats"), "clean: format helper not described to worker and gate"
  check(ev, log_in=("phase: plan", "phase: work", "phase: gate 1",
                    "formats: helper ready at /tmp/ple_formats.py",
                    "gate: script ready", "verdict: PASS",
                    "deliverables: 1 of 1 named file(s) in order"),
        log_not_in=("reply announces work", "asking the worker to write"),
        final_in=("summary: /app/out.txt",), name="clean")

  # claimed_done: the worker says it saved the named file without a tool
  # call (EXP-029 fire-solve-convergence); the harness finds it missing and
  # sends the worker back once, before the gate
  ev, _ = await run_case(
      "claimed_done", {"MOCK_CASE": "claimed_done"},
      {"missing_outs": ["/app/out.txt\tdoes not exist\n", ""]},
  )
  assert MockModel.flags.get("saw_missing"), "claimed_done: no push"
  assert len(ev.named) == 2, f"claimed_done: checks {ev.named}"
  check(ev, log_in=("deliverables: 0 of 1 named file(s) in order; at fault:"
                    "\n- /app/out.txt does not exist",
                    "deliverables: asking the worker", "verdict: PASS"),
        log_not_in=("FAIL DELIVERABLE",),
        final_in=("summary: /app/out.txt written",), name="claimed_done")

  # deliverable_gate: the gate's script passes but the named file is gone;
  # the round fails on it and the fix round runs, then the rerun passes
  ev, _ = await run_case(
      "deliverable_gate", {"MOCK_CASE": "clean"},
      {"missing_outs": ["", "/app/out.txt\tdoes not open as .txt (x)\n", ""]},
  )
  assert MockModel.flags.get("saw_gap"), "deliverable_gate: no fix round"
  check(ev, log_in=("verdict: FAIL DELIVERABLE: /app/out.txt does not open",
                    "phase: fix 1", "phase: gate 2", "verdict: PASS"),
        log_not_in=("asking the worker to write",),
        name="deliverable_gate")

  # fix_round: the scripted mechanical check lists a gap once and the
  # worker is sent back to write; the rerun of the same check passes
  ev, _ = await run_case(
      "fix_round",
      {"MOCK_CASE": "fix_round"},
      {"gate_outs": ["FAIL g1: out.txt needs a trailing newline",
                     "PASS scripted-ok"]},
  )
  assert MockModel.flags.get("saw_gap"), "fix_round: worker never got the gap"
  check(ev, log_in=("phase: gate 1", "phase: fix 1", "phase: gate 2"),
        log_not_in=("phase: verify",), final_in=("summary fixed",),
        name="fix_round")

  # fix_round_cap (P6-04): a fix round that keeps calling tools is asked to
  # wrap up after FIX_ROUND_SHARE of the 130 s clock (6.5 s), not at the
  # task's own wrap-up (3 s before the end), and gate 2 then runs; its
  # minutes-left notes still count to the task's wrap-up, not to the cap
  # (EXP-074/075)
  ev, _ = await run_case(
      "fix_round_cap",
      {"MOCK_CASE": "fix_round_cap", "MOCK_DELAY": "1", "WRAP_UP_SEC": "3",
       "MIN_STEP_SEC": "1", "FIX_ROUND_SHARE": "0.05"},
      {"agent_timeout_sec": 130,
       "gate_outs": ["FAIL g1: out.txt needs a trailing newline",
                     "PASS scripted-ok"]},
  )
  assert MockModel.flags.get("saw_gap"), "fix_round_cap: no fix round"
  cap_secs = MockModel.flags.get("cap_secs", 0)
  assert 4 <= cap_secs <= 20, f"fix_round_cap: wrapped after {cap_secs} s"
  minutes = MockModel.flags.get("fix_minutes") or [0]
  assert min(minutes) >= 1, (
      f"fix_round_cap: the minutes-left notes showed the cap: {minutes}")
  check(ev, log_in=("phase: fix 1", "fix 1: hit its time cap (6 s)",
                    "phase: gate 2"),
        max_secs=50, name="fix_round_cap")

  # gate_fallback: the gate answers prose; the read-only reviewer takes
  # the round instead and passes
  ev, _ = await run_case("gate_fallback", {"MOCK_CASE": "gate_fallback"}, {})
  check(ev, log_in=("gate: no usable script (no code block, whole reply:"
                    " SyntaxError", "phase: verify 1"),
        final_in=("summary: /app/out.txt",), name="gate_fallback")

  # gate_exec: the check runs but prints no verdict lines; the reviewer
  # takes the round and the broken check is not rerun
  ev, _ = await run_case("gate_exec", {"MOCK_CASE": "clean"},
                         {"gate_fail_exec": True})
  check(ev, log_in=("phase: gate 1", "gate: no verdict lines",
                    "gate: script failed to run; asking for a fix",
                    "phase: verify 1"),
        log_not_in=("phase: gate 2",), name="gate_exec")

  # gate_crash: the script stops at a module the container lacks (EXP-028
  # #3/#4: pandas); its traceback goes back to the gate once, the fixed
  # script runs and its verdict stands, so no reviewer is needed
  ev, _ = await run_case(
      "gate_crash", {"MOCK_CASE": "clean"},
      {"gate_outs": ["Traceback (most recent call last):\n  File"
                     " \"/tmp/ple_gate.py\", line 4, in <module>\n"
                     "ModuleNotFoundError: No module named 'pandas'",
                     "PASS scripted-ok"]},
  )
  assert MockModel.flags.get("saw_run_repair"), "gate_crash: no traceback"
  check(ev, log_in=("gate: script failed to run; asking for a fix",
                    "gate: fixed script ready", "verdict: PASS"),
        log_not_in=("phase: verify 1",), name="gate_crash")

  # gate_stop: the script prints a PASS line, then raises and exits 1
  # (EXP-039/040: five tasks read as PASS with the rest unchecked); the
  # traceback goes back to the gate once and the fixed script's verdict stands
  ev, _ = await run_case(
      "gate_stop",{"MOCK_CASE": "clean"},
      {"gate_outs": ["PASS Q1: files present\nTraceback (most recent call"
                     " last):\n  File \"/tmp/ple_gate.py\", line 9, in"
                     " <module>\nKeyError: 'PLANT'",
                     "PASS scripted-ok"],
       "gate_exits": [1, 0]},
  )
  assert MockModel.flags.get("saw_stop_repair"), "gate_stop: no repair turn"
  check(ev, log_in=("gate: script stopped after 1 PASS line(s) (exit 1:",
                    "gate: script failed to run; asking for a fix",
                    "gate: fixed script ready", "verdict: PASS"),
        log_not_in=("phase: verify 1",), name="gate_stop")

  # gate_stop_twice: the fixed script stops the same way; the reviewer takes
  # the round instead of a PASS
  ev, _ = await run_case(
      "gate_stop_twice", {"MOCK_CASE": "clean"},
      {"gate_outs": ["PASS Q1\nTraceback (most recent call last):\n"
                     "KeyError: 'PLANT'"],
       "gate_exits": [1]},
  )
  check(ev, log_in=("gate: script stopped after 1 PASS line(s)",
                    "gate: fixed script ready", "phase: verify 1"),
        name="gate_stop_twice")

  # gate_raise: the script prints a FAIL line, then raises and exits 1
  # (EXP-070 mep-routing-offset, every round); its FAIL line is not taken as
  # the whole verdict: the traceback goes back to the gate once, and the
  # fixed script's full verdict goes to the fix round
  ev, _ = await run_case(
      "gate_raise", {"MOCK_CASE": "clean"},
      {"gate_outs": ["PASS Q0\nFAIL Q1: express_rules not used\nTraceback"
                     " (most recent call last):\n  File \"/tmp/ple_gate.py\","
                     " line 172, in main\nKeyError: 'IfcPipeSegment'",
                     "FAIL Q1: express_rules not used\nFAIL Q2: no pipes",
                     "PASS scripted-ok"],
       "gate_exits": [1, 0, 0]},
  )
  assert MockModel.flags.get("saw_raise_repair"), "gate_raise: no repair"
  check(ev, log_in=("gate: script raised after 1 FAIL and 1 PASS line(s)"
                    " (exit 1:", "gate: script failed to run; asking for a fix",
                    "gate: fixed script ready",
                    "verdict: FAIL Q1: express_rules not used\nFAIL Q2",
                    "phase: fix 1", "verdict: PASS"),
        log_not_in=("phase: verify 1", "phase: fix 2"), name="gate_raise")

  # gate_raise_twice: the fixed script raises too; its FAIL lines still go to
  # each fix round, but a count cut short by the error never ranks the rounds
  outs = [f"FAIL a{i}\nTraceback (most recent call last):\nKeyError: 'X'"
          for i in range(1, 9)]
  ev, _ = await run_case(
      "gate_raise_twice", {"MOCK_CASE": "clean"},
      {"gate_outs": outs, "gate_exits": [1]},
  )
  check(ev, log_in=("gate: script raised after 1 FAIL and 0 PASS line(s)",
                    "verdict: FAIL a2", "phase: fix 5",
                    "final check: 0 missing, 0 format or template gap(s),"
                    " None script FAIL line(s); best round 5: 0, 0, None"),
        log_not_in=("phase: verify 1", "rolled back"),
        name="gate_raise_twice")

  # retry_429: six 429s exhaust the SDK, recover() retries once more
  ev, _ = await run_case(
      "retry_429",
      {"MOCK_CASE": "clean", "MOCK_FAIL_FROM": 1, "MOCK_FAIL_TO": 6,
       "MOCK_FAIL_STATUS": 429, "MOCK_FAIL_BODY": "rate cap reached"},
      {},
  )
  check(ev, log_in=("again in 1 s", "model call failed"), name="retry_429")

  # retry_dead: 400s fit no retry rule; the run ends with an error frame
  ev, _ = await run_case(
      "retry_dead",
      {"MOCK_CASE": "clean", "MOCK_FAIL_FROM": 1, "MOCK_FAIL_TO": 999,
       "MOCK_FAIL_STATUS": 400, "MOCK_FAIL_BODY": "upstream exploded"},
      {},
  )
  check(ev, result_type="error", final_in=("BadRequestError",), max_secs=40,
        name="retry_dead")

  # timeout_wrap: a slow model on a 6 s clock still ends bounded
  ev, _ = await run_case(
      "timeout_wrap", {"MOCK_CASE": "clean", "MOCK_DELAY": "4"},
      {"agent_timeout_sec": 6},
  )
  check(ev, max_secs=12, name="timeout_wrap")

  # budget_cap (P6-04 budget sweep): the evaluator allows 3600 s but
  # $PLE_BUDGET_SEC=6 puts the run on a 6 s clock, so the same slow model
  # ends as bounded as timeout_wrap
  ev, _ = await run_case(
      "budget_cap",
      {"MOCK_CASE": "clean", "MOCK_DELAY": "4", "PLE_BUDGET_SEC": "6"},
      {"agent_timeout_sec": 3600},
  )
  check(ev, log_in=("budget: clock capped at 6 s",), max_secs=12,
        name="budget_cap")

  # tool_error: a failed exec reaches the model, the run continues
  ev, _ = await run_case("tool_error", {"MOCK_CASE": "clean"},
                         {"fail_first_exec": True})
  assert MockModel.flags.get("saw_exit1"), "tool_error: model never saw it"
  check(ev, name="tool_error")

  # context_full: a 400 overflow cuts old tool results and retries
  ev, _ = await run_case(
      "context_full",
      {"MOCK_CASE": "clean", "MOCK_FAIL_FROM": 2, "MOCK_FAIL_TO": 2,
       "MOCK_FAIL_STATUS": 400, "MOCK_FAIL_BODY": "prompt is too long"},
      {"exec_output_chars": 30000},
  )
  check(ev, log_in=("context full: cut",), name="context_full")

  # ctx_budget: with a tiny declared window, long old tool results are
  # cut BEFORE the call and no 400 is ever answered
  ev, _ = await run_case(
      "ctx_budget",
      {"MOCK_CASE": "clean", "CONTEXT_TOKENS": "1500",
       "CTX_MARGIN_TOKENS": "100", "MAX_OUTPUT_TOKENS": "1000"},
      {"exec_output_chars": 30000},
  )
  check(ev, log_in=("context budget: cut",),
        log_not_in=("context full: cut",), name="ctx_budget")

  # ctx_discover: no $CONTEXT_TOKENS anywhere; the endpoint announces a
  # tiny window on /v1/models, so the proactive budget arms itself and
  # cuts long old tool results before the call (GET never consumes a
  # $MOCK_FAIL slot; the 404 default keeps the other cases unchanged)
  ev, _ = await run_case(
      "ctx_discover",
      {"MOCK_CASE": "clean", "MOCK_WINDOW": "1500",
       "MAX_OUTPUT_TOKENS": "1000"},
      {"exec_output_chars": 30000},
  )
  check(ev, log_in=("context window: 1500 tokens", "context budget: cut"),
        log_not_in=("context full: cut",), name="ctx_discover")

  # ctx_learn: no window anywhere (neither $CONTEXT_TOKENS nor /v1/models);
  # the endpoint refuses oversized prompts with Ollama's 400. Two steps
  # (planner, then the fallback reviewer) each read a long tool result:
  # the first refusal teaches the window, so the second step is cut before
  # its call and the endpoint refuses exactly once
  ev, _ = await run_case(
      "ctx_learn",
      {"MOCK_CASE": "gate_fallback", "MOCK_CTX_LIMIT": "3000",
       "CTX_MARGIN_TOKENS": "100", "MAX_OUTPUT_TOKENS": "1000"},
      {"exec_output_chars": 30000},
  )
  overflows = MockModel.flags.get("overflows", 0)
  assert overflows == 1, f"ctx_learn: endpoint refused {overflows} times"
  check(ev, log_in=("context window: learned", "context full: cut",
                    "context budget: cut", "phase: verify 1"),
        name="ctx_learn")

  # ctx_trunc: no window anywhere, and the endpoint never refuses: past its
  # window it stops the reply short (200, "length", fewer tokens than
  # asked), as Ollama does. That one cut reply teaches the window, so the
  # later calls ask for a reply that fits and are never stopped again
  ev, _ = await run_case(
      "ctx_trunc",
      {"MOCK_CASE": "gate_fallback", "MOCK_CTX_TRUNC": "4000",
       "CTX_MARGIN_TOKENS": "100", "MAX_OUTPUT_TOKENS": "3000"},
      {"exec_output_chars": 8000},
  )
  truncs = MockModel.flags.get("truncs", 0)
  assert truncs == 1, f"ctx_trunc: {truncs} replies stopped at the window"
  check(ev, log_in=("from a reply cut at the window", "phase: verify 1"),
        name="ctx_trunc")

  # ctx_ratio: as ctx_trunc, but the endpoint's tokens run 1.5x chars/4 (a
  # code-heavy transcript). The window learned from the cut reply and the
  # budget both count the endpoint's tokens (usage), so the next calls fit
  # and the endpoint never stops a reply again
  ev, _ = await run_case(
      "ctx_ratio",
      {"MOCK_CASE": "gate_fallback", "MOCK_CTX_TRUNC": "4000",
       "MOCK_TOKEN_RATIO": "1.5", "CTX_MARGIN_TOKENS": "100",
       "MAX_OUTPUT_TOKENS": "3000"},
      {"exec_output_chars": 8000},
  )
  truncs = MockModel.flags.get("truncs", 0)
  assert truncs == 1, f"ctx_ratio: {truncs} replies stopped at the window"
  check(ev, log_in=("from a reply cut at the window", "phase: verify 1"),
        name="ctx_ratio")

  # empty_cut: a reply cut at the output limit with no answer text (all
  # reasoning) gets a nudge that says so, not "continue where it stopped"
  ev, _ = await run_case("empty_cut", {"MOCK_CASE": "empty_cut"}, {})
  assert MockModel.flags.get("saw_empty_cut"), "empty_cut: nudge not sent"
  assert not MockModel.flags.get("saw_continue"), "empty_cut: old nudge sent"
  check(ev, log_in=("reply cut off before any answer",),
        final_in=("summary: /app/out.txt",), name="empty_cut")

  # answer_room: a long tool result leaves the planner's next reply a
  # little over CTX_MIN_ANSWER; that reply runs out while reasoning, so the
  # following call cuts old results until a quarter of the window is free
  # (EXP-031: nine empty replies at 2.7-3.6K tokens of room in 64K)
  ev, _ = await run_case(
      "answer_room",
      {"MOCK_CASE": "empty_cut", "CONTEXT_TOKENS": "6800",
       "CTX_MARGIN_TOKENS": "100", "MAX_OUTPUT_TOKENS": "4000"},
      {"exec_output_chars": 30000},
  )
  check(ev, log_in=("reply cut off before any answer",
                    "tokens left for the reply, under 1700",
                    "context budget: cut"),
        final_in=("summary: /app/out.txt",), name="answer_room")

  # ratio_carry: every reply carries 16,000 characters of reasoning that the
  # endpoint does not read back. Sized by what is sent, and each
  # conversation by its own last real prompt, the work conversation still
  # fits at fix 1 after the gate's fresh one (EXP-032: counted, it looked
  # ~3.7x its real size there and fix 1 cut 9 results)
  ev, _ = await run_case(
      "ratio_carry",
      {"MOCK_CASE": "ratio_carry", "CONTEXT_TOKENS": "14000",
       "CTX_MARGIN_TOKENS": "100", "MAX_OUTPUT_TOKENS": "4000",
       "MOCK_REASONING": "16000"},
      {"exec_output_chars": 30000,
       "gate_outs": ["FAIL g1: out.txt needs a newline", "PASS scripted-ok"]},
  )
  check(ev, log_in=("phase: fix 1", "phase: gate 2", "verdict: PASS"),
        log_not_in=("context budget", "context full"), name="ratio_carry")

  # call_cut: a reply cut at the output limit inside a tool call is not
  # run (its arguments are cut); the model is asked for smaller calls
  ev, _ = await run_case("call_cut", {"MOCK_CASE": "call_cut"}, {})
  assert MockModel.flags.get("saw_call_cut"), "call_cut: nudge not sent"
  check(ev, log_in=("reply cut off inside a tool call",),
        log_not_in=("PARTIAL",), final_in=("summary: /app/out.txt",),
        name="call_cut")

  # args_cut: a long file written through a tool call fills the window as
  # a long result does; the budget cuts the old call's arguments, which
  # stay valid JSON
  ev, _ = await run_case(
      "args_cut",
      {"MOCK_CASE": "args_cut", "CONTEXT_TOKENS": "4000",
       "CTX_MARGIN_TOKENS": "100", "MAX_OUTPUT_TOKENS": "1000"},
      {},
  )
  assert MockModel.flags.get("saw_args_cut"), "args_cut: arguments not cut"
  assert not MockModel.flags.get("bad_args"), "args_cut: invalid arguments"
  check(ev, log_in=("context budget: cut",), name="args_cut")

  # gate_repair: a gate script that does not compile gets one repair turn
  # naming the error and its line; the corrected script then runs
  ev, _ = await run_case("gate_repair", {"MOCK_CASE": "gate_repair"}, {})
  check(ev, log_in=("gate: script does not compile (code block: SyntaxError",
                    "at line 2: \"print('PASS scripted-ok)\"",
                    "gate: script ready", "verdict: PASS"),
        name="gate_repair")

  # check_guard: every check round (gate, its script, the reviewer) runs
  # between a save and a restore of the workdir, and what the restore
  # undid reaches the log before the fix round
  ev, _ = await run_case(
      "check_guard", {"MOCK_CASE": "fix_round"},
      {"gate_outs": ["FAIL g1: out.txt needs a trailing newline",
                     "PASS g1"],
       "guard_out": "undid writes under /app since the snapshot: removed 1 new"
                    " file(s), restored 1 changed or deleted"},
  )
  assert ev.guards == ["save", "restore"] * 2, f"check_guard: {ev.guards}"
  check(ev, log_in=("check guard: undid writes under /app since the snapshot",
                    "phase: fix 1"), name="check_guard")

  # gate_fence: a gate script holding "```" inside a string is taken whole
  # (the closing fence is a line of its own), compiles and runs
  ev, _ = await run_case("gate_fence", {"MOCK_CASE": "gate_fence"}, {})
  check(ev, log_in=("gate: script ready", "verdict: PASS"),
        log_not_in=("does not compile",), name="gate_fence")

  # unfinished: a planner reply of one sentence of intent and a worker
  # summary listing "Next steps" are each sent back once to do the work;
  # the clean run's plan and summary are never sent back
  ev, _ = await run_case("unfinished", {"MOCK_CASE": "unfinished"}, {})
  pushes = MockModel.flags.get("pushes", 0)
  assert pushes == 2, f"unfinished: {pushes} replies sent back, want 2"
  check(ev, log_in=("reply announces work still to do",),
        final_in=("summary: /app/out.txt",), name="unfinished")

  # out_cap: with a known window, no call asks for more than a quarter of
  # it, even when $MAX_OUTPUT_TOKENS allows far more
  ev, _ = await run_case(
      "out_cap",
      {"MOCK_CASE": "clean", "CONTEXT_TOKENS": "8000",
       "CTX_MARGIN_TOKENS": "100", "MAX_OUTPUT_TOKENS": "32000"},
      {},
  )
  asked = MockModel.flags.get("max_out", 0)
  assert 0 < asked <= 2000, f"out_cap: a call asked for {asked} tokens"
  check(ev, name="out_cap")

  # gate_broke: the check's own tooling is missing (a bare command), so it
  # is a broken check, not a gap: the reviewer takes the round, no fix round
  ev, _ = await run_case(
      "gate_broke",
      {"MOCK_CASE": "clean"},
      {"gate_outs": ["FAIL F2: Could not read memo content: [Errno 2] No"
                     " such file or directory: 'strings'"]},
  )
  check(ev, log_in=("gate: check itself failed", "phase: verify 1"),
        log_not_in=("phase: fix 1", "phase: gate 2"), name="gate_broke")

  # gate_missing_file: a missing deliverable named by a path is still a
  # gap and drives a fix round
  ev, _ = await run_case(
      "gate_missing_file",
      {"MOCK_CASE": "fix_round"},
      {"gate_outs": ["FAIL g1: [Errno 2] No such file or directory:"
                     " '/app/out.txt'", "PASS scripted-ok"]},
  )
  check(ev, log_in=("phase: fix 1", "phase: gate 2"),
        log_not_in=("gate: check itself failed",), name="gate_missing_file")

  # repeat_fail: with most of the time left, a FAIL the fix round left word
  # for word unchanged is sent once more with a note (EXP-039/041: runs
  # ended with gaps and 5 h unused), then dropped (EXP-037: a false FAIL)
  ev, _ = await run_case(
      "repeat_fail", {"MOCK_CASE": "clean"},
      {"gate_outs": ["FAIL Q6: steady solution not stated"]},
  )
  gaps = MockModel.flags.get("gaps", [])
  assert len(gaps) == 2 and "left these lines exactly as they were" in (
      gaps[1]) and "exactly as" not in gaps[0], f"repeat_fail: {gaps}"
  check(ev, log_in=("phase: fix 1", "phase: gate 2",
                    "1 line(s) unchanged since the last fix round, sent once"
                    " more with a note", "phase: fix 2", "phase: gate 3",
                    "1 line(s) unchanged since the last fix round, not sent"
                    " again; 0 left"),
        log_not_in=("phase: fix 3", "own error"), name="repeat_fail")

  # review_round: once every line is stuck and most of the time is left, a
  # read-only review runs (EXP-051/052 ended with over 4 h unused); a new gap
  # it finds goes to a fix round, a PASS ends the loop, and the stuck line is
  # named so it is not repeated
  ev, _ = await run_case(
      "review_round",
      {"MOCK_CASE": "clean", "MOCK_REVIEW_OUTS": json.dumps(
          ["1. out.txt does not state the units", "PASS"])},
      {"gate_outs": ["FAIL Q6: steady solution not stated"]},
  )
  check(ev, log_in=("not sent again; 0 left", "phase: review 1",
                    "review 1: 1 new gap line(s); 1. out.txt does not state",
                    "phase: fix 3", "phase: gate 4", "phase: review 2",
                    "review 2: 0 new gap line(s)"),
        log_not_in=("phase: fix 4", "phase: review 3"), name="review_round")
  note = MockModel.flags.get("review_note", "")
  assert "FAIL Q6: steady solution not stated" in note, (
      f"review_round: stuck line not named: {note[-300:]!r}")
  assert MockModel.flags.get("review_k") == 2, (
      f"review_round: {MockModel.flags.get('review_k')} review(s)")

  # source_conds: the plan's `## Source conditions` lines reach the gate and
  # the review round numbered S1.., as the harness's own text (EXP-062/063:
  # the planner wrote them, the gate never made the S<n> checks); the next
  # heading ends the list
  ev, _ = await run_case(
      "source_conds",
      {"MOCK_CASE": "source_conds", "MOCK_REVIEW_OUTS": '["PASS"]'},
      {"gate_outs": ["FAIL Q6: steady solution not stated"]},
  )
  # and its `## Source discrepancies` lines follow as D1.. (EXP-054/064
  # footing); a deeper heading inside a list does not end it
  check(ev, log_in=("plan: 2 source condition line(s)",
                    "plan: 1 source discrepancy line(s)\nD1. Founding",
                    "phase: review 1"),
        name="source_conds")
  # the messages hold the plan too; its own heading comes last
  for key, top, head in (
      ("gate_conds", "## Source conditions to check\n",
       "## Source discrepancies to check\n"),
      ("verifier_conds", "## Source conditions\n",
       "## Source discrepancies\n")):
    got = MockModel.flags.get(key, "").rsplit(top, 1)[-1]
    assert ("S1. Spec 31 20 00 3.4.B: 95% of ASTM D1557" in got
            and "S2. Letter KE-L-2026-0713: surcharge 250 psf" in got
            and "S3." not in got and "Letters" not in got and head in got
            and "D1. Founding elevation: El. 740.5 (Report 4.2) vs El. 746.0"
            in got and "D2." not in got
            and "none" not in got.split("D1.")[1]), (
        f"source_conds: {key}: {got[-500:]!r}")
  ev, _ = await run_case("source_none", {"MOCK_CASE": "clean"}, {})
  check(ev, log_in=("plan: 0 source condition line(s)",
                    "plan: 0 source discrepancy line(s)"), name="source_none")
  assert "gate_conds" not in MockModel.flags, "source_none: list sent"
  # bold headings end each other's list; `None found.` is not a line
  ev, _ = await run_case("source_nodiff", {"MOCK_CASE": "source_nodiff"}, {})
  check(ev, log_in=("plan: 1 source condition line(s)",
                    "plan: 0 source discrepancy line(s)"),
        name="source_nodiff")
  got = MockModel.flags.get("gate_conds", "").split(
      "## Source conditions to check\n")[-1]
  assert "S1. Spec 31" in got and "S2." not in got and (
      "discrepanc" not in got.lower()), f"source_nodiff: {got[-400:]!r}"

  # repeat_late: with less than $RESEND_SHARE of the time left, an
  # unchanged FAIL is dropped at once
  ev, _ = await run_case(
      "repeat_late", {"MOCK_CASE": "clean", "RESEND_SHARE": "1.01"},
      {"gate_outs": ["FAIL Q6: steady solution not stated"]},
  )
  check(ev, log_in=("phase: fix 1", "phase: gate 2",
                    "not sent again; 0 left"),
        log_not_in=("phase: fix 2", "sent once more"), name="repeat_late")

  # gate_exc: a FAIL line that reads like the script's own error and that a
  # fix round left unchanged (EXP-041 heat-rejection) goes back to the gate
  # once; the fixed script's verdict stands
  exc = ("FAIL Q3: CUP.xlsx: error processing file: Attempt to use ZIP"
         " archive that was already closed")
  ev, _ = await run_case(
      "gate_exc", {"MOCK_CASE": "clean"},
      {"gate_outs": [f"PASS Q1\n{exc}", f"PASS Q1\n{exc}",
                     "PASS scripted-ok"]},
  )
  assert MockModel.flags.get("saw_exc_repair"), "gate_exc: no repair turn"
  check(ev, log_in=("phase: fix 1", "phase: gate 2",
                    "1 unchanged FAIL line(s) read like the script's own"
                    " error; asking for a fix", "gate: fixed script ready",
                    "verdict: PASS"),
        log_not_in=("phase: fix 2", "phase: verify"), name="gate_exc")

  # gate_exc_bytes: the script's own error comes back with different bytes
  # in it (EXP-043 eor); blanking them, it reads as unchanged and the gate
  # repairs the script
  ev, _ = await run_case(
      "gate_exc_bytes", {"MOCK_CASE": "clean"},
      {"gate_outs": ["FAIL C1: openpyxl does not support b'.xmlpk\\x05\\x12'"
                     " file format, please check you can open it",
                     "FAIL C1: openpyxl does not support b'.xmlpk\\x05\\xe7'"
                     " file format, please check you can open it",
                     "PASS scripted-ok"]},
  )
  assert MockModel.flags.get("saw_bytes_repair"), "gate_exc_bytes: no repair"
  check(ev, log_in=("phase: fix 1", "read like the script's own error",
                    "gate: fixed script ready", "verdict: PASS"),
        log_not_in=("phase: fix 2",), name="gate_exc_bytes")

  # gate_self: a FAIL line quoting code the script ran from a string
  # (EXP-047 mep-routing: `File "<string>", line 11` sent to the worker three
  # rounds running) goes to the gate in the first round, before any fix round
  ev, _ = await run_case(
      "gate_self", {"MOCK_CASE": "clean"},
      {"gate_outs": ['PASS Q1\nFAIL: Python execution error:   File'
                     ' "<string>", line 11', "PASS scripted-ok"]},
  )
  assert MockModel.flags.get("saw_self_repair"), "gate_self: no repair turn"
  check(ev, log_in=("1 FAIL line(s) read like the script's own error",
                    "gate: fixed script ready", "verdict: PASS"),
        log_not_in=("phase: fix 1", "unchanged FAIL"), name="gate_self")

  # gate_exc_new: the same kind of line seen for the first time is a gap for
  # the worker (EXP-041 lv-cable-sizing: the fix round cleared it)
  ev, _ = await run_case(
      "gate_exc_new", {"MOCK_CASE": "clean"},
      {"gate_outs": ["FAIL R4: calc_book.xlsx error: unsupported operand"
                     " type(s) for +=: 'float' and 'str'",
                     "PASS scripted-ok"]},
  )
  check(ev, log_in=("phase: fix 1", "phase: gate 2", "verdict: PASS"),
        log_not_in=("own error",), name="gate_exc_new")

  # repeat_part: late in the run, only the new gap goes to the second fix
  # round
  ev, _ = await run_case(
      "repeat_part", {"MOCK_CASE": "clean", "RESEND_SHARE": "1.01"},
      {"gate_outs": ["FAIL g1: a", "FAIL g1: a\nFAIL g2: b"]},
  )
  gaps = MockModel.flags.get("gaps", [])
  assert len(gaps) == 2 and "FAIL g2: b" in gaps[1] and (
      "FAIL g1: a" not in gaps[1]), f"repeat_part: gap lists {gaps}"
  check(ev, log_in=("not sent again; 1 left", "phase: fix 2"),
        name="repeat_part")

  # template_gap: the gate's script passes but a deliverable lacks a key its
  # template holds; the round fails on it, the fix round runs, the rerun
  # passes
  ev, _ = await run_case(
      "template_gap", {"MOCK_CASE": "clean"},
      {"template_outs": [
          "#templates 1 matched 1\n/app/output/a.json\tlacks keys sfrs"
          " (template /app/templates/a.json)",
          "#templates 1 matched 1"]},
  )
  check(ev, log_in=("templates: 1 found, 1 deliverable(s) matched, 1 gap(s)",
                    "verdict: FAIL TEMPLATE: /app/output/a.json lacks keys"
                    " sfrs", "phase: fix 1", "phase: gate 2",
                    "verdict: PASS"),
        log_not_in=("phase: fix 2",), name="template_gap")

  # format_gap: the gate passes but the harness's own inspect finds a schema
  # fault (EXP-046 data-center: IFCPROJECT with 10 arguments, seen seven
  # times by the worker and never fixed); it fails the round and, unchanged,
  # is sent again to the next fix round instead of being dropped
  bad = ("/app/out.ifc\n  9350 bytes\n  schema: IFC4\n  156 entities\n"
         "  SCHEMA: wrong argument count: IFCPROJECT #1 has 10, IFC4 has 9\n"
         "  units: LENGTHUNIT=METRE\n")
  ev, _ = await run_case(
      "format_gap", {"MOCK_CASE": "clean"}, {"format_outs": [bad, bad, ""]},
  )
  assert MockModel.flags.get("format_note"), "format_gap: no inspect note"
  check(ev, log_in=("format check: 1 gap(s)",
                    "verdict: FAIL FORMAT: /app/out.ifc: SCHEMA: wrong argument"
                    " count: IFCPROJECT #1 has 10, IFC4 has 9",
                    "phase: fix 1", "phase: fix 2", "phase: gate 3",
                    "verdict: PASS"),
        log_not_in=("not sent again",), name="format_gap")

  # ifc_hints: an IFC property-set fault stays for three fix rounds (EXP-050
  # mep-routing); the first two get the ifcopenshell hint, the third not
  pset = ("/app/output/model.ifc\n  schema: IFC4\n  40 entities\n"
          "  SCHEMA: must be a list (...): IFCPROPERTYSET #12 HasProperties\n")
  ev, _ = await run_case(
      "ifc_hints", {"MOCK_CASE": "clean"},
      {"format_outs": [pset, pset, pset, ""]},
  )
  sent = MockModel.flags.get("gaps") or []
  hinted = ["pset.add_pset" in g for g in sent]
  assert hinted[:3] == [True, True, False], f"ifc_hints: {hinted}"
  assert "import ifcopenshell.api` alone" in sent[0], "ifc_hints: no import"
  assert "assign_container" not in sent[0], "ifc_hints: unrelated hint sent"
  check(ev, log_in=("phase: fix 3", "verdict: PASS"), name="ifc_hints")

  # format_relative: the task names its deliverable without a leading slash
  # (EXP-047 data-center `submission/model.ifc`), so nothing is named; the
  # format check still looks in the working directory's deliverable folders
  rel = bad.replace("/app/out.ifc", "/app/submission/model.ifc")
  ev, _ = await run_case(
      "format_relative", {"MOCK_CASE": "clean"},
      {"format_outs": [rel, ""],
       "instruction": "Submit submission/model.ifc built from agent_view.json."},
  )
  inspects = [c for c in ev.execs if "ple_formats.py inspect" in c]
  assert inspects and "find /app -maxdepth 6" in inspects[0] and (
      "'*/submission/*'" in inspects[0]) and "-name" not in inspects[0].split(
      "-maxdepth 6")[1].split("-ipath")[0], f"format_relative: {inspects[:1]}"
  check(ev, log_in=("format check: 1 gap(s)",
                    "verdict: FAIL FORMAT: /app/submission/model.ifc: SCHEMA:",
                    "phase: fix 1", "verdict: PASS"),
        log_not_in=("phase: fix 2",), name="format_relative")

  # format_py: the gate passes but the delivered solution.py does not
  # compile (EXP-070 mep-routing-offset: the grader ran it, ERR_EXEC); the
  # format check looks at .py files in the deliverable folders too
  syn = ("/app/output/solution.py\n  1039 bytes\n"
         "  SYNTAX: line 12: invalid syntax: def main(:\n")
  ev, _ = await run_case(
      "format_py", {"MOCK_CASE": "clean"},
      {"format_outs": [syn, ""],
       "instruction": "Write output/solution.py that builds the model."},
  )
  # only the script the task names, not every .py beside it (EXP-072: the
  # worker's solution.py_part1.py... fragments took two fix rounds)
  inspects = [c for c in ev.execs if "ple_formats.py inspect" in c]
  assert inspects and "-o -name solution.py" in inspects[0] and (
      "'*.py'" not in inspects[0]), f"format_py: {inspects[:1]}"
  check(ev, log_in=("format check: 1 gap(s)",
                    "verdict: FAIL FORMAT: /app/output/solution.py: SYNTAX:"
                    " line 12", "phase: fix 1", "verdict: PASS"),
        log_not_in=("phase: fix 2",), name="format_py")

  # best_rollback: round 1 has the fewest FAIL lines; every later round is
  # worse and so is the unchecked last fix round, so the final check rolls
  # the workdir back to round 1's snapshot (EXP-048 mep-routing)
  outs = ["FAIL a1"] + [f"FAIL a{i}\nFAIL b{i}" for i in range(2, 6)] + [
      "FAIL a6\nFAIL b6\nFAIL c6"]
  ev, _ = await run_case(
      "best_rollback", {"MOCK_CASE": "clean"},
      {"gate_outs": outs, "best_out": "undid writes under /app since the"
       " snapshot: removed 1 new file(s)"},
  )
  assert ev.best_guards == ["save", "restore"], (
      f"best_rollback: {ev.best_guards}")
  check(ev, log_in=("phase: fix 5", "final check: 0 missing, 0 format or"
                    " template gap(s), 3 script FAIL line(s); best round 1:"
                    " 0, 0, 1", "rolled back to round 1"),
        name="best_rollback")

  # best_fix_error: fix round 2's model call fails for good (EXP-066 offset:
  # the context overflowed mid-fix and the run ended on a half-edited
  # solution.py); the loop stops, the final check still runs and rolls back
  # to round 1, and the evaluator gets `done`, not an error
  ev, _ = await run_case(
      "best_fix_error",
      {"MOCK_CASE": "clean", "MOCK_FAIL_MARK": "FAIL b2",
       "MOCK_FAIL_STATUS": 400, "MOCK_FAIL_BODY": "upstream exploded"},
      {"gate_outs": outs, "best_out": "undid writes under /app since the"
       " snapshot: removed 1 new file(s)"},
  )
  assert ev.best_guards == ["save", "restore"], (
      f"best_fix_error: {ev.best_guards}")
  check(ev, log_in=("phase: fix 2", "fix 2 stopped: BadRequestError",
                    "final check: 0 missing, 0 format or template gap(s),"
                    " 2 script FAIL line(s); best round 1: 0, 0, 1",
                    "rolled back to round 1"),
        log_not_in=("phase: gate 3", "harness error"), name="best_fix_error")

  # best_keep: the last fix round leaves the files better than any checked
  # round; nothing is rolled back (ties and better rounds replace the best)
  outs = ["FAIL a1\nFAIL b1"] + [f"FAIL a{i}" for i in range(2, 6)] + [
      "PASS scripted-ok"]
  ev, _ = await run_case(
      "best_keep", {"MOCK_CASE": "clean"}, {"gate_outs": outs},
  )
  assert ev.best_guards == ["save"] * 5, f"best_keep: {ev.best_guards}"
  check(ev, log_in=("final check: 0 missing, 0 format or template gap(s),"
                    " 0 script FAIL line(s); best round 5"),
        log_not_in=("rolled back",), name="best_keep")

  # best_shrunk: the counts tie, but the last fix round cut a deliverable to
  # a fragment of its size (EXP-048 mep: 5 KB solution.py -> 1.4 KB)
  outs = [f"FAIL a{i}" for i in range(1, 7)]
  ev, _ = await run_case(
      "best_shrunk", {"MOCK_CASE": "clean"},
      {"gate_outs": outs,
       "size_outs": ["5141\t/app/output/solution.py\n90\t/app/output/x.txt"]
       * 5 + ["1383\t/app/output/solution.py\n10\t/app/output/x.txt"]},
  )
  assert ev.best_guards == ["save"] * 5 + ["restore"], (
      f"best_shrunk: {ev.best_guards}")
  check(ev, log_in=("shrunk or gone: /app/output/solution.py",
                    "rolled back to round 5"),
        log_not_in=("x.txt",), name="best_shrunk")

  # repeat_write: the third identical write in a row and after are not run;
  # the worker is told so and moves on
  ev, _ = await run_case("repeat_write", {"MOCK_CASE": "repeat_write"}, {})
  assert MockModel.flags.get("repeat_notes") == 2, (
      f"repeat_write: notes {MockModel.flags.get('repeat_notes')}")
  check(ev, log_in=("write repeats the last 2 word for word; not run",
                    "write repeats the last 3 word for word; not run",
                    "verdict: PASS"), name="repeat_write")

  # format_zip: validator findings for a model inside a delivered zip carry
  # the zip path, the member and the most common violations
  zipped = ("/app/sub.zip\n  2000 bytes\n  entries: model.ifc (900 B)\n"
            " in the zip: model.ifc\n  schema: IFC4\n"
            "  ifcopenshell 0.8.4 validate: 2 SCHEMA VIOLATIONS\n"
            "    1x Attribute not optional IfcFurniture.GlobalId\n"
            "    1x Attribute not optional IfcCartesianPoint.Coordinates\n"
            "    e.g. Attribute not optional IfcFurniture.GlobalId at #8\n")
  ev, _ = await run_case(
      "format_zip", {"MOCK_CASE": "clean"}, {"format_outs": [zipped, ""]},
  )
  check(ev, log_in=("FAIL FORMAT: /app/sub.zip!model.ifc: ifcopenshell 0.8.4"
                    " validate: 2 SCHEMA VIOLATIONS (1x Attribute not optional"
                    " IfcFurniture.GlobalId; 1x Attribute not optional"
                    " IfcCartesianPoint.Coordinates)", "verdict: PASS"),
        log_not_in=("e.g. Attribute",), name="format_zip")

  # office_hint: a delivered zip holds a workbook that does not open (EXP-045
  # roof-deck: XML written by hand); the push after the work and the fix
  # round both say to rebuild it with its library
  bad = ("/app/out.txt\tholds calc.xlsx, which does not open as .xlsx"
         " (OSError: File contains no valid workbook part)\n")
  ev, _ = await run_case(
      "office_hint", {"MOCK_CASE": "clean"},
      {"missing_outs": [bad, bad, ""]},
  )
  assert MockModel.flags.get("office_hints") == 2, (
      f"office_hint: {MockModel.flags.get('office_hints')} hints, want 2")
  check(ev, log_in=("deliverables: asking the worker", "phase: fix 1",
                    "verdict: PASS"), name="office_hint")

  # repeat_deliverable: a named file still missing after a fix round is
  # sent again
  ev, _ = await run_case(
      "repeat_deliverable", {"MOCK_CASE": "clean"},
      {"missing_outs": ["", "/app/out.txt\tdoes not exist\n",
                        "/app/out.txt\tdoes not exist\n"]},
  )
  check(ev, log_in=("phase: fix 1", "phase: fix 2"),
        log_not_in=("not sent again",), name="repeat_deliverable")

  # cancel: done must arrive within the evaluator's 10 s window
  ev, _ = await run_case("cancel", {"MOCK_CASE": "cancel"},
                         {"cancel_after_execs": 2})
  check(ev, final_in=("(stopped: time is up)",), cancel_max=10, name="cancel")

  # socket_close: a dropped socket ends the task but not the server
  ev, _ = await run_case("socket_close", {"MOCK_CASE": "socket_close"},
                         {"close_after_execs": 2})
  # no log frame can reach an evaluator that left; stderr (serve.log) still
  # records how the session ended
  for line in ("taskbridge: the evaluator closed the connection",
               "taskbridge: session ended (cancelled"):
    assert line in ev.stderr, f"socket_close: no {line!r} on stderr"
  print("[PASS] socket_close: server accepted the rerun")

  # call_stall: the first model call gets no reply (EXP-039 heat-rejection,
  # where one silent call stopped the task for hours); after
  # $CALL_TIMEOUT_SEC it is sent again and the run completes
  ev, _ = await run_case(
      "call_stall",
      {"MOCK_CASE": "clean", "MOCK_HANG_AT": 1, "MOCK_HANG_SEC": 10,
       "CALL_TIMEOUT_SEC": 2},
      {},
  )
  assert MockModel.flags.get("hung") == 1, "call_stall: no call was held"
  for line in ("taskbridge: task received", "model call: no reply in 2 s",
               "model call: answered in", "taskbridge: session ended (done)"):
    assert line in ev.stderr, f"call_stall: no {line!r} on stderr"
  check(ev, log_in=("model call: no reply in 2 s; sending it again",),
        max_secs=30, name="call_stall")

  # blank_zip: the gate passes and the files exist, but every file in the
  # delivered zip holds only its header row; the round fails on it, the fix
  # round gets the note, the rerun finds data
  zip7 = "\n".join(
      f"/app/output/submission.zip!{n}.csv\ttable\thas its header row but no"
      " data rows" for n in ("flush_plan", "a", "b", "c", "d", "e", "f"))
  ev, _ = await run_case(
      "blank_zip", {"MOCK_CASE": "clean"},
      {"instruction": "Write /app/output/submission.zip with the registers.",
       "blank_outs": ["#blank 7 checked 7\n" + zip7, "#blank 0 checked 7"]},
  )
  assert MockModel.flags.get("blank_note"), "blank_zip: no FAIL BLANK note"
  check(ev, log_in=("blank check: 7 of 7 file(s) hold no data; 7 sent",
                    "verdict: FAIL BLANK: /app/output/submission.zip"
                    "!flush_plan.csv: has its header row but no data rows",
                    "phase: fix 1", "phase: gate 2", "verdict: PASS"),
        log_not_in=("phase: fix 2",), name="blank_zip")

  # legit_empty_register: one of five files holds only a header (a register
  # with nothing to list); it is logged, not sent, and the round passes
  ev, _ = await run_case(
      "legit_empty_register", {"MOCK_CASE": "clean"},
      {"blank_outs": ["#blank 1 checked 5\n/app/output/r.csv\ttable\thas its"
                      " header row but no data rows"]},
  )
  check(ev, log_in=("blank check: 1 of 5 file(s) hold no data; 0 sent",
                    "verdict: PASS"),
        log_not_in=("phase: fix 1", "FAIL BLANK"), name="legit_empty_register")
  assert not MockModel.flags.get("blank_note"), "legit_empty_register: note"

  # blank_repeat: the same seven lines every round are sent once more with a
  # note, then dropped like any unchanged line
  ev, _ = await run_case(
      "blank_repeat", {"MOCK_CASE": "clean"},
      {"instruction": "Write /app/output/submission.zip with the registers.",
       "blank_outs": ["#blank 7 checked 7\n" + zip7]},
  )
  check(ev, log_in=("phase: fix 1", "phase: fix 2",
                    "7 line(s) unchanged since the last fix round, sent once"
                    " more with a note",
                    "7 line(s) unchanged since the last fix round, not sent"
                    " again; 0 left"),
        log_not_in=("phase: fix 4",), name="blank_repeat")

  # blank_best: round 1's script passes over seven blank files; later rounds
  # have data but the script lists 3 FAIL lines each. The blank files are
  # the worse state, so the best round moves on and no rollback to round 1
  outs = ["PASS scripted-ok"] + [
      f"FAIL a{i}\nFAIL b{i}\nFAIL c{i}" for i in range(2, 9)]
  ev, _ = await run_case(
      "blank_best", {"MOCK_CASE": "clean"},
      {"instruction": "Write /app/output/submission.zip with the registers.",
       "gate_outs": outs,
       "blank_outs": ["#blank 7 checked 7\n" + zip7, "#blank 0 checked 7"]},
  )
  check(ev, log_in=("phase: fix 5", "final check: 0 missing",
                    "; empty deliverables: now 0, best 0"),
        log_not_in=("rolled back to round 1", "best round 1:"),
        name="blank_best")

  # blank_skip: the check prints nothing, or exits with an error; it is
  # logged and the run goes on as if nothing were blank
  for tag, cfg in (("none", {"blank_outs": [""]}),
                   ("error", {"blank_outs": ["Traceback (most recent call"
                                             " last):\n  SyntaxError: x"],
                              "blank_exits": [1]})):
    ev, _ = await run_case("blank_skip", {"MOCK_CASE": "clean"}, cfg)
    check(ev, log_in=("blank check: did not run", "verdict: PASS"),
          log_not_in=("phase: fix 1", "FAIL BLANK", "hold no data"),
          name=f"blank_skip {tag}")

  # blank_rollback: round 1 has seven blank files, rounds 2-5 have data, and
  # the last fix round (never checked by a gate) blanks them again; the final
  # check rolls back to round 5, the best, not leaving the blank files
  outs = [f"FAIL g{i}: out.txt needs a newline" for i in range(1, 7)]
  ev, _ = await run_case(
      "blank_rollback", {"MOCK_CASE": "clean"},
      {"instruction": "Write /app/output/submission.zip with the registers.",
       "gate_outs": outs,
       "blank_outs": ["#blank 7 checked 7\n" + zip7] + [
           "#blank 0 checked 7"] * 4 + ["#blank 7 checked 7\n" + zip7],
       "best_out": "undid writes under /app since the snapshot: removed 1"
                   " new file(s)"},
  )
  check(ev, log_in=("phase: fix 5", "; empty deliverables: now 7, best 0",
                    "rolled back to round 5"),
        name="blank_rollback")

  # redaction: a key echoed in an error body must never reach a log frame
  ev, _ = await run_case(
      "redaction",
      {"MOCK_CASE": "clean", "MOCK_FAIL_FROM": 1, "MOCK_FAIL_TO": 6,
       "MOCK_FAIL_STATUS": 429,
       "MOCK_FAIL_BODY": f"quota for {SECRET} exceeded"},
      {},
      api_key=SECRET,
  )
  check(ev, log_in=("<api-key>",), log_not_in=(SECRET,), name="redaction")

  print("all contract cases passed")


if __name__ == "__main__":
  asyncio.run(main())
