# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Plan-work-verify harness running three specialized agent roles per task.

1. The planner inspects the task's files and writes a plan describing each
   deliverable, its path and format, and how to verify it.
2. The worker executes the task using the plan; its answer becomes the final
   message.
3. The gate role turns the task's hard requirements into a mechanical
   Python acceptance check -- required files at their exact paths, table
   headers and column order, value formats, ordering rules, counts --
   and recomputes the worker's calculation ledger (`/tmp/ple_ledger.tsv`)
   from its sources instead of rereading stated figures (P3-01/P3-02).
   It also audits the assumptions ledger (`/tmp/ple_assumptions.tsv`):
   each judgement's citation must check out in the source and each
   recorded duty must be stated in the deliverable (P3-03/P3-04).
   The harness compiles it, runs it in the task
   container and sends its `FAIL` lines back to the worker for up to
   `MAX_FIX_ROUNDS` rounds while sufficient time remains; each round is asked
   to wrap up after `FIX_ROUND_SHARE` of the task's time (P6-04). For any round
   with no usable check, the verifier instead inspects the deliverables
   by hand and replies `PASS` or lists specific gaps.

A deliverable that holds only its structure (a header row with no data rows,
JSON keys with empty values, headings with no text) is reported by the
harness's own `BLANK_CHECK` as `FAIL BLANK`, whatever the gate script says.

The planner, gate and verifier receive only `bash` and `read_file` and are
instructed not to modify any files.

When the task message names MCP servers, every role also receives `mcp_list`
and `mcp_call`, which reach those servers through the evaluator's in-container
`http` request ([`docs/protocol.md`](../docs/protocol.md)).
"""

import asyncio
import json
import os
import re
import shlex
import time

import openai
import taskbridge

MODEL = os.environ["MODEL_NAME"]
# The model's highest reasoning level: max for Claude, GLM, GPT-6 and
# DeepSeek-V4, high for the others (Gemini refuses max). REASONING_EFFORT
# overrides it.
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
EFFORT = os.environ.get("REASONING_EFFORT") or (
    "max" if any(m in MODEL.lower() for m in MAX_EFFORT_MODELS) else "high"
)
# a fix round wraps up this long before the time limit, and a wrap-up call may
# take as long
# ($WRAP_UP_SEC overrides it, for the mock tests only)
WRAP_UP_SEC = float(os.environ.get("WRAP_UP_SEC", "240"))
# dev only: run the task on a clock of this many seconds (unset or 0: the
# evaluator's limit). The budget sweep for the Writeup's score-vs-compute
# curve runs the same tasks under several caps; it only ever shortens the
# evaluator's limit, never extends it
BUDGET_SEC = float(os.environ.get("PLE_BUDGET_SEC") or 0)
# A model call with no reply after this long is stopped and sent again: the
# evaluation server drops a call silent for 1800 s, and EXP-039's longest
# answered call (3,881 calls) took 663 s. $CALL_TIMEOUT_SEC overrides it.
CALL_TIMEOUT_SEC = float(os.environ.get("CALL_TIMEOUT_SEC", "1200"))
WRAP_UP = {
    "role": "user",
    "content": "Time is up for this step. Stop and reply with your answer.",
}
RESULT_CHARS = 20_000  # a longer tool result loses its middle
# Seconds between retries once the SDK's own quick retries are exhausted.
# $RETRY_WAITS overrides it (comma-separated) so contract tests can fail
# fast; production keeps the default backoff.
RETRY_WAITS = tuple(
    int(w) for w in os.environ.get("RETRY_WAITS", "5,15,30,60,120").split(",")
)
# How endpoints word a 400 saying the conversation no longer fits the context
# window: Claude, OpenAI and vLLM, Gemini, xAI.
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
CUT_KEEP = 1000  # characters a tool result keeps once the context is full
# DEF-003: a proactive context budget. $CONTEXT_TOKENS pins the endpoint's
# window (0: learn it from the endpoint once, see window_probe; if that
# also fails, from the first 400 overflow, see learn_window). The serve
# container receives no arbitrary host variables -- only submission.yaml's
# env -- so learning the window from the endpoint is what lets development
# (local stand-in) and production (declared model) share one entry with
# no pinned constant. A call goes out only once the conversation plus its
# reply budget fits the window minus $CTX_MARGIN_TOKENS; 0: a margin of
# window/12, at least 8000, because est_tokens (chars/4) undercounts
# code-heavy transcripts. Long old tool results are shortened before the
# call instead of the endpoint answering 400 and recover() cutting after
# the fact.
CONTEXT_TOKENS = int(os.environ.get("CONTEXT_TOKENS", "0"))
CTX_MARGIN = int(os.environ.get("CTX_MARGIN_TOKENS", "0"))
# real prompt tokens per est_tokens unit, from the last reply's usage (None:
# no reply yet). chars/4 drifts by content: EXP-026 #3 saw it run ~15% high
# in one phase and low in another, enough to pin the reply budget at its
# floor for 20 calls while the window still had room
CTX_RATIO = None
# per conversation (keyed by the list's id): (real prompt tokens, est_tokens)
# of its last call. A conversation's size is that real count plus what
# changed since, scaled by its own ratio; CTX_RATIO only sizes a
# conversation's first call. EXP-032: the ratio from the gate's fresh
# conversation sized the ~31K-token work conversation at ~92K, so fix 1 cut
# 9 old results it still needed
CTX_SEEN = {}
# the message fields an endpoint reads back. est_tokens counts only these:
# a reply's stored reasoning (`reasoning_content`, provider fields) is not
# sent back by Ollama, yet in EXP-032 it made chars/4 of the work
# conversation ~3.7x its real prompt tokens (replies reasoned up to 16K)
SENT_KEYS = ("role", "content", "tool_calls", "tool_call_id", "name")
CTX_PROBED = False  # window_probe runs once per serve process
# never shrink the reply budget below this, even if the conversation alone
# no longer fits: let the reactive path handle it
CTX_MIN_ANSWER = 1024
# times in a row an empty or cut-off reply gets a "continue" before the run
# stops
MAX_NUDGES = 3
# lower it for a small context window
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
# once the window is known, one reply never asks for more than this share of
# it: a reasoning model can spend a whole reply budget thinking (EXP-024: one
# 32K-token reply, all reasoning, half of a 64K window)
OUT_SHARE = 4
# with a known window, old tool results are cut before a call until a reply
# has at least this share of the window, doubled for the rest of a step once
# a reply ran out while still reasoning (EXP-031: once the window was learned,
# fix-round prompts of ~54.8K tokens left 2.7-3.6K for a reply in a 64K
# window; Gemma reasoned through each budget and 9 replies came back empty,
# while results were cut only below CTX_MIN_ANSWER)
ANSWER_SHARE = 8
# a "length" reply this many tokens or more short of its budget was stopped by
# the window (EXP-026: three 200 replies stopped at 65,535 tokens, asked 32K)
CUT_SLACK = 16
# sent after a reply that hit the output limit before it wrote any answer:
# nothing of it reaches the conversation, so "continue where it stopped" would
# point at text the model cannot see
EMPTY_CUT = (
    "Your reasoning ran past the output limit before you wrote any answer,"
    " so none of it was kept. Answer now: keep your reasoning short and do"
    " detailed work with the tools."
)
# sent after a reply that hit the output limit inside a tool call: the call's
# arguments are cut, so it is not run (EXP-027: ~100 heredocs cut before
# their EOF line were run anyway, each writing a partial file)
CALL_CUT = (
    "Your reply hit the output limit ({limit} tokens) inside a tool call, so"
    " the call was cut off and not run. Make smaller calls: write a long file"
    " or script in parts (write the first part, then append the rest), and"
    " keep your reasoning short."
)
# a reply without a tool call that only announces work ("I will start by...",
# or a final summary listing "Next steps") is not an answer: EXP-027 #2's
# worker stopped on such a summary before writing any deliverable, and its
# planner and verifier answered one sentence of intent. Each step pushes back
# at most MAX_PUSHES times, then takes the reply as it is.
INTENT = re.compile(
    r"\s*(?:now,?\s+)?(?:I will|I'll|let me|I am going to|I'm going to)\b",
    re.I,
)
INTENT_CHARS = 800  # an announcement is short; a real plan or answer is not
NEXT_STEPS = re.compile(
    r"^\W*(?:next steps?|remaining (?:steps|work)|still to do)\b", re.I | re.M
)
MAX_PUSHES = 2
# A write word for word the same as the call just before it, past
# MAX_REPEATS in a row, is not run (EXP-048 mep-routing: near its context
# limit the worker wrote the same 1008-byte fragment over solution.py about
# 40 times running, then left the fragment as the deliverable). Only writes:
# the same command or read run again can see something new (a poll).
MAX_REPEATS = 2
REPEAT_TOOLS = ("write_file",)
REPEATED = (
    "Not run: this call is word for word the same as your last {n} calls,"
    " which already ran, so it would change nothing. Do something different:"
    " write the whole file, run it and check its output, or reply with your"
    " summary if the work is done."
)
UNFINISHED = (
    "You described work that is still to do instead of doing it. Do it now"
    " with your tools, and reply without a tool call only once it is done."
)
# files the task names by absolute path are checked by FILES_CHECK, not by a
# model (EXP-029 fire-solve-convergence: the worker answered that it had saved
# the .docx the task named without making one tool call, the gate's script
# printed 14 PASS lines anyway, and the task scored 0 as not delivered; in
# EXP-030 #1 it saved text under .docx, then a hand-built package the grader's
# renderer could not open, and scored 0 as not delivered again)
NAMED_FILE = re.compile(
    r"(?<![\w.:/])/(?:[\w.\-]+/)*[\w.\-]+\.[A-Za-z][A-Za-z0-9]{0,4}\b"
)
MAX_NAMED = 20
NAMED_SCRIPT = re.compile(r"([A-Za-z0-9_-]+\.py)\b")
MISSING = (
    "These files the task asks for are missing, empty or do not open as their"
    " type:\n{files}\n\nWrite them now with your tools, then reply with your"
    " updated summary."
)
# EXP-045 roof-deck: the worker wrote both workbooks' XML by hand with
# zipfile; FILES_CHECK flagged one from the first round, five fix rounds did
# not fix it, and the grader could not read the other. Sent with any gap
# saying an Office file does not open.
OFFICE_BROKE = re.compile(
    r"\.(?:xlsx|xlsm|docx|docm|pptx)\b[^\n]*(?:does not open|is not a valid"
    r"|not a zip archive|corrupt)", re.I)
OFFICE_HINT = (
    "\n\nRebuild each Office file named above with its library -- openpyxl"
    " for .xlsx, python-docx for .docx, python-pptx for .pptx (or LibreOffice"
    " `soffice --headless --convert-to`) -- starting from the task's template"
    " where there is one, never by writing its XML or zip parts yourself;"
    " then open it again with that library to check."
)
FILES_PATH = "/tmp/ple_deliverables.py"
# prints `<path>\t<what is wrong>` for each argument that does not exist, is
# empty, or does not open as its extension says; opens Office files with
# their library when the container has it, else checks the package parts
FILES_CHECK = r'''
import os, sys, zipfile
PART = {".docx": "word/document.xml", ".docm": "word/document.xml",
        ".xlsx": "xl/workbook.xml", ".xlsm": "xl/workbook.xml",
        ".pptx": "ppt/presentation.xml"}
def opened(path, ext):
    if ext in (".docx", ".docm"):
        import docx
        docx.Document(path)
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl
        openpyxl.load_workbook(path, read_only=True).close()
    elif ext == ".pptx":
        import pptx
        pptx.Presentation(path)
    elif ext == ".dxf":
        import ezdxf
        ezdxf.readfile(path)
# files inside a delivered zip that are opened as their type too (EXP-043
# seismic: the DXF in submission.zip did not parse, "Invalid DXF attribute
# 'paperspace' for entity LAYER", and the task scored 0)
MEMBER = tuple(PART) + (".pdf", ".dxf", ".json")
def members(path, z):
    import tempfile
    faults = []
    for i in z.infolist():
        ext = os.path.splitext(i.filename)[1].lower()
        if i.is_dir() or ext not in MEMBER or i.file_size > (50 << 20):
            continue
        with tempfile.NamedTemporaryFile(suffix=ext) as tmp:
            tmp.write(z.read(i))
            tmp.flush()
            wrong = why(tmp.name, inner=True)
        if wrong:
            faults.append("holds %s, which %s" % (i.filename, wrong))
    return "; ".join(faults[:3])
def why(path, inner=False):
    if not os.path.isfile(path):
        return "does not exist"
    if os.path.getsize(path) == 0:
        return "is empty"
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in PART or ext == ".zip":
            with zipfile.ZipFile(path) as z:
                bad = z.testzip()
                names = set(z.namelist())
                if not bad and ext == ".zip" and not inner:
                    inside = members(path, z)
                    if inside:
                        return inside
            if bad:
                return "has a corrupt archive entry: " + bad
            if ext in PART:
                part = PART[ext]
                if part not in names or "[Content_Types].xml" not in names:
                    return "is not a valid %s package (no %s)" % (ext, part)
                try:
                    opened(path, ext)
                except ImportError:
                    pass
        elif ext == ".pdf":
            with open(path, "rb") as f:
                if not f.read(5).startswith(b"%PDF"):
                    return "is not a PDF (no %PDF header)"
        elif ext == ".dxf":
            try:
                opened(path, ext)
            except ImportError:
                with open(path, "rb") as f:
                    head = f.read(200)
                if b"SECTION" not in head and b"AutoCAD Binary DXF" not in head:
                    return "is not a .dxf file (no SECTION at the start)"
        elif ext == ".json":
            import json
            with open(path, "rb") as f:
                json.loads(f.read().decode("utf-8-sig"))
    except zipfile.BadZipFile:
        return "is not a %s file (not a zip archive)" % ext
    except Exception as exc:
        return "does not open as %s (%s: %s)" % (
            ext, type(exc).__name__, str(exc)[:150])
    return ""
for path in sys.argv[1:]:
    wrong = why(path)
    if wrong:
        print(path + "\t" + wrong.replace("\n", " "))
'''
# EXP-039..042: gate scripts passed deliverables whose structure the grader
# could not read -- seismic's design_record.json lacked five keys its
# template holds (scored 0 three times), mv-conveyance's gate printed one
# `PASS ALL`. Where the task folder holds templates (a file under a
# `template(s)` folder or named `*template*`), TEMPLATE_CHECK compares each
# deliverable of the same name (template token dropped) under an output
# folder or inside a zip there with its template: JSON keys, workbook sheet
# names and header row, CSV header, DXF layers. It prints
# `<deliverable>\t<what is missing>` per gap and, first, `#templates T
# matched M`.
TEMPLATE_PATH = "/tmp/ple_templates.py"
# folder names deliverables go in (TEMPLATE_CHECK's OUT, `format_gaps`)
OUT_DIRS = ("deliverables", "output", "outputs", "submission")
TEMPLATE_CHECK = r'''
import csv, io, json, os, re, sys, zipfile
root = sys.argv[1]
SKIP = {"node_modules", "__pycache__", "site-packages", "mcp_servers", ".git"}
OUT = {"output", "outputs", "submission", "deliverables"}
KINDS = (".json", ".xlsx", ".xlsm", ".csv", ".dxf")
CAP = 50 << 20
def target(name):
    stem, ext = os.path.splitext(name)
    stem = re.sub(r"(?i)[_\- ]*template[_\- ]*", "_", stem)
    return (re.sub(r"_+", "_", stem).strip("_- ") + ext).lower()
tmpls, outs, seen = [], [], 0
for d, subs, names in os.walk(root):
    subs[:] = sorted(s for s in subs if s not in SKIP and not s.startswith("."))
    parts = [x.lower() for x in os.path.relpath(d, root).split(os.sep)]
    in_out = any(x in OUT for x in parts)
    in_tmpl = any(x in ("template", "templates") for x in parts)
    for nm in sorted(names):
        seen += 1
        low = nm.lower()
        p = os.path.join(d, nm)
        if in_out:
            if low.endswith(KINDS + (".zip",)):
                outs.append(p)
        elif (low.endswith(KINDS) and not low.endswith(".schema.json")
              and (in_tmpl or "template" in low)):
            tmpls.append(p)
    if seen > 200000:
        break
# EXP-045 seismic: the worker also wrote copies under /filesystem/output/,
# outside the task folder, and their 12 gap lines took the fix rounds; with
# the task's named files given, only their folders (and zips there) count
named = [os.path.abspath(p) for p in sys.argv[2:]]
if named:
    homes = {os.path.dirname(p) for p in named}
    outs = [p for p in outs if os.path.abspath(p) in named
            or os.path.dirname(os.path.abspath(p)) in homes]
def candidates(name):
    for p in outs:
        try:
            if os.path.basename(p).lower() == name and os.path.getsize(p) <= CAP:
                with open(p, "rb") as f:
                    yield p, f.read()
            elif p.lower().endswith(".zip"):
                with zipfile.ZipFile(p) as z:
                    for i in z.infolist():
                        base = i.filename.rsplit("/", 1)[-1].lower()
                        if base == name and i.file_size <= CAP:
                            yield p + "!" + i.filename, z.read(i)
        except (OSError, zipfile.BadZipFile):
            continue
# headers and layer names match in any letter case and spacing (EXP-044
# seismic: the task text spelled the register's columns `document, clause`,
# the template `DOCUMENT, CLAUSE`, and three fix rounds went back and forth)
def norm(h):
    return re.sub(r"\s+", " ", str(h)).strip().lower()
def header(rows, want=None):
    rows = [[str(c).strip() for c in r if c is not None and str(c).strip()]
            for r in rows]
    if want:  # the deliverable row holding most of the template's headers
        wanted = {norm(h) for h in want}
        best = max(rows, key=lambda r: len({norm(h) for h in r} & wanted),
                   default=[])
        return best
    for r in rows:
        if len(r) >= 2:
            return r
    return []
def sheets(data):
    try:
        import openpyxl
    except ImportError:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("xl/workbook.xml").decode("utf-8", "replace")
        return {n: None for n in re.findall(r'<sheet\b[^>]*\bname="([^"]+)"', xml)}
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    got = {ws.title: list(ws.iter_rows(max_row=10, values_only=True))
           for ws in wb.worksheets}
    wb.close()
    return got
def layers(data, used):
    text = data.decode("utf-8", "replace").splitlines()
    pairs = zip(text[0::2], text[1::2])
    found, in_layer = set(), False
    for code, value in pairs:
        code, value = code.strip(), value.strip()
        if code == "0":
            in_layer = value == "LAYER"
        elif code == "2" and in_layer:
            found.add(value)
            in_layer = False
        elif code == "8" and used:
            found.add(value)
    found = {norm(n): n for n in found}  # matched by norm(), shown as written
    if not used:
        found.pop("0", None)
        found.pop("defpoints", None)
    return found
def keys(t, d, path, out, depth=0):
    if isinstance(t, dict):
        if not isinstance(d, dict):
            out.append((path or "the top level") + " is not an object")
            return
        for k, v in t.items():
            if str(k).startswith("<"):
                continue
            if k not in d:
                out.append(path + str(k))
            elif depth < 4:
                keys(v, d[k], path + str(k) + ".", out, depth + 1)
    elif isinstance(t, list) and t and isinstance(t[0], dict):
        if isinstance(d, list) and d and isinstance(d[0], dict):
            keys(t[0], d[0], path.rstrip(".") + "[0].", out, depth + 1)
def compare(tp, data_t, data_d):
    ext = os.path.splitext(tp)[1].lower()
    if ext == ".json":
        try:
            dv = json.loads(data_d.decode("utf-8-sig"))
        except ValueError as exc:
            return ["does not parse as JSON (%s)" % str(exc)[:80]]
        out = []
        keys(json.loads(data_t.decode("utf-8-sig")), dv, "", out)
        return ["lacks keys " + ", ".join(out[:15])] if out else []
    if ext == ".csv":
        th = header(list(csv.reader(io.StringIO(data_t.decode("utf-8-sig", "replace"))))[:10])
        dh = {norm(h) for h in header(list(csv.reader(io.StringIO(data_d.decode("utf-8-sig", "replace"))))[:10], th)}
        miss = [h for h in th if norm(h) not in dh]
        return ["header lacks " + ", ".join(miss[:15])] if miss else []
    if ext == ".dxf":
        want, got = layers(data_t, False), layers(data_d, True)
        miss = sorted(want[k] for k in want if k not in got)
        return ["lacks layers " + ", ".join(miss[:15])] if miss else []
    # sheet names match in any letter case (EXP-039 foundation-strategy
    # scored with `Constraint Register` for `CONSTRAINT REGISTER`); a
    # template's guidance sheet is not a deliverable sheet
    ts = {s: r for s, r in sheets(data_t).items()
          if not re.search(r"(?i)instruction|readme|read me|guide|how to", s)}
    ds = {s.lower(): r for s, r in sheets(data_d).items()}
    out = []
    lost = [s for s in ts if s.lower() not in ds]
    if lost:
        out.append("lacks sheets " + ", ".join(lost[:10]))
    for s, rows in ts.items():
        got = ds.get(s.lower())
        if got is None or rows is None:
            continue
        th = [norm(h) for h in header(rows)]
        names = dict(zip(th, header(rows)))
        dh = [norm(h) for h in header(got, header(rows))]
        miss = [h for h in th if h not in dh]
        if miss:
            out.append("sheet %s header lacks %s"
                       % (s, ", ".join(names[h] for h in miss[:12])))
        else:
            common = [h for h in dh if h in th]
            if common != [h for h in th if h in common]:
                out.append("sheet %s headers are not in the template's order" % s)
    return out
matched = 0
lines = []
for tp in tmpls:
    name = target(os.path.basename(tp))
    try:
        with open(tp, "rb") as f:
            data_t = f.read()
    except OSError:
        continue
    for loc, data_d in candidates(name):
        matched += 1
        try:
            gaps = compare(tp, data_t, data_d)
        except Exception:
            continue  # an unreadable template or file is FILES_CHECK's job
        for g in gaps:
            lines.append("%s\t%s (template %s)" % (loc, g, tp))
print("#templates %d matched %d" % (len(tmpls), matched))
for line in lines[:30]:
    print(line.replace("\n", " "))
'''
# A deliverable can hold only its structure -- a CSV or sheet with the header
# row and no data rows, a JSON with every key and every value empty, a report
# of headings and a placeholder sentence -- and still exist, open, match its
# template and satisfy a gate script that checks only presence and headers.
# BLANK_CHECK finds those among the named files (and the files of a named
# zip), or, when the task names none, the files under an output folder. It
# looks at the files only: it never reads the task, a grader or a template,
# and skips a file last changed before the worker started (BLANK_T0).
# It prints `#blank B checked N` first, then `<file>\t<kind>\t<why>` per blank
# file (a zip member as `zip!member`); the why never names a header, a count
# or a word, so a line stays the same until the file really changes.
BLANK_PATH = "/tmp/ple_blank.py"
# written before the worker starts; BLANK_CHECK ignores files older than it
BLANK_T0 = "/tmp/ple_t0"
# a report with fewer English words (or CJK characters) than this, headings
# and placeholders aside, holds no result (BLANK_CHECK is a plain string, so
# it holds the same number as its own `WORDS`)
BLANK_WORDS = 40
BLANK_CHECK = r'''
import csv, io, json, os, re, sys, zipfile
from itertools import islice
root = sys.argv[1]
SKIP = {"node_modules", "__pycache__", "site-packages", "mcp_servers", ".git"}
OUT = {"output", "outputs", "submission", "deliverables"}
KINDS = (".csv", ".tsv", ".xlsx", ".xlsm", ".json", ".md", ".markdown", ".docx")
CAP = 50 << 20
WORDS = 40
WHY = {
    "table": "has its header row but no data rows",
    "book": "every sheet holds only its header row",
    "json": "has its keys but every value is empty (null, \"\", 0, [] or {})",
    "text": "holds only headings or placeholder text, under 40 words",
}
SIDE = re.compile(r"(?i)instruction|readme|read me|guide|how to")
HEAD = re.compile(r"(?i)^(heading|title)")
PLACE = re.compile(r"(?i)\s*(<[^>]*>|\[[^\]]*\]|tbd|todo|placeholder|\.\.\.)\s*")
HOLD = re.compile(r"(?i)\[[^\]\n]*\](?!\()|\b(?:tbd|todo)\b")
WORD = re.compile(r"[A-Za-z0-9]+|[\u3400-\u9fff]")
def skipped(loc):
    path = loc.split("!")[0]
    try:
        path = os.path.relpath(path, root)
    except ValueError:
        pass
    return "template" in (path + loc.partition("!")[2]).lower()
def paths():
    named = [os.path.abspath(p) for p in sys.argv[2:]]
    if named:
        return named
    found, seen = [], 0
    for d, subs, names in os.walk(root):
        subs[:] = sorted(s for s in subs if s not in SKIP and not s.startswith("."))
        rel = os.path.relpath(d, root)
        parts = [] if rel == "." else [x.lower() for x in rel.split(os.sep)]
        if len(parts) >= 5:  # `find -maxdepth 6`, as deliverable_sizes
            subs[:] = []
        for nm in sorted(names):
            seen += 1
            if any(x in OUT for x in parts) and nm.lower().endswith(KINDS + (".zip",)):
                found.append(os.path.join(d, nm))
        if seen > 200000:
            break
    return found
def started():
    # the harness writes /tmp/ple_t0 before the worker's first call; a file
    # last changed before then is an input the task named, not a deliverable
    try:
        return os.stat("/tmp/ple_t0").st_mtime
    except OSError:
        return None
T0 = started()
def old(path):
    try:
        st = os.stat(path)
        return T0 is not None and max(st.st_mtime, st.st_ctime) < T0 - 1
    except OSError:
        return False
def items():
    done = set()
    for p in paths():
        try:
            low = p.lower()
            if not os.path.isfile(p) or old(p):
                continue
            if low.endswith(".zip"):
                with zipfile.ZipFile(p) as z:
                    for i in z.infolist():
                        loc = p + "!" + i.filename
                        try:
                            if (i.is_dir() or not i.filename.lower().endswith(KINDS)
                                    or i.file_size > CAP or loc in done):
                                continue
                            done.add(loc)
                            data = z.read(i)
                        except Exception:
                            continue  # one damaged member does not stop the rest
                        yield loc, data
            elif (low.endswith(KINDS) and p not in done
                  and os.path.getsize(p) <= CAP):
                done.add(p)
                with open(p, "rb") as f:
                    data = f.read()
                yield p, data
        except Exception:
            continue
def words(text):
    return len(WORD.findall(HOLD.sub(" ", text)))
def table(data, ext):
    text = data.decode("utf-8-sig", "replace")
    reader = csv.reader(io.StringIO(text), delimiter="\t" if ext == ".tsv" else ",")
    n = 0
    for row in reader:
        if any(c.strip() for c in row):
            n += 1
            if n > 1:
                return "table", False
    return ("table", True) if n == 1 else None
def meaningful(v, depth=0):
    if depth > 60:
        return True
    if isinstance(v, dict):
        return any(meaningful(x, depth + 1) for x in v.values())
    if isinstance(v, list):
        return any(meaningful(x, depth + 1) for x in v)
    if isinstance(v, bool):
        return True
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        return bool(v.strip()) and not PLACE.fullmatch(v)
    return False
def sheet_state(rows):
    # True: a header row and nothing after it; False: data (or no header row
    # to tell); None: no cell at all
    seen = head = False
    for r in rows:
        n = sum(1 for c in r if c is not None and str(c).strip())
        if not n:
            continue
        seen = True
        if not head:
            head = n >= 2
            continue
        return False
    return True if head else (False if seen else None)
def sheets_xml(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    book = z.read("xl/workbook.xml").decode("utf-8", "replace")
    rels = z.read("xl/_rels/workbook.xml.rels").decode("utf-8", "replace")
    target = {}
    for m in re.finditer(r"<Relationship\b[^>]*>", rels):
        i = re.search(r'\bId="([^"]*)"', m.group(0))
        t = re.search(r'\bTarget="([^"]*)"', m.group(0))
        if i and t:
            target[i.group(1)] = t.group(1)
    states = []
    for m in re.finditer(r"<sheet\b[^>]*>", book):
        name = re.search(r'\bname="([^"]*)"', m.group(0))
        rid = re.search(r'\br:id="([^"]*)"', m.group(0))
        t = target.get(rid.group(1)) if rid else None
        if not name or not t or SIDE.search(name.group(1)):
            continue
        xml = z.read(t.lstrip("/") if t.startswith("/") else "xl/" + t)
        rows = []
        for r in re.findall(r"<row\b[^>]*?(?:/>|>(.*?)</row>)",
                            xml.decode("utf-8", "replace"), re.S):
            cells = re.findall(r"<c\b[^>]*?(?:/>|>(.*?)</c>)", r, re.S)
            rows.append([c for c in cells if re.search(r"<(?:v|t|f)[\s>/]", c)])
        states.append(sheet_state(rows))
    return states
def workbook(data):
    try:
        import openpyxl
    except ImportError:
        states = sheets_xml(data)
    else:
        # not data_only: a formula nothing has calculated yet is still content
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True)
        try:
            states = [sheet_state(islice(ws.iter_rows(values_only=True), 100000))
                      for ws in wb.worksheets if not SIDE.search(ws.title)]
        finally:
            wb.close()
    states = [s for s in states if s is not None]
    if not states:
        return None
    return ("book" if len(states) >= 2 else "table"), all(states)
def document(data):
    texts = []
    try:
        import docx
    except ImportError:
        docx = None
    if docx:
        d = docx.Document(io.BytesIO(data))
        paras = list(d.paragraphs)
        for t in d.tables:
            for row in t.rows:
                for cell in row.cells:
                    paras.extend(cell.paragraphs)
        for p in paras:
            try:
                style = p.style.name or ""
            except Exception:
                style = ""
            if not HEAD.match(style):
                texts.append(p.text)
    else:
        xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml")
        for p in re.findall(r"<w:p\b.*?</w:p>", xml.decode("utf-8", "replace"), re.S):
            style = re.search(r'<w:pStyle\b[^>]*w:val="([^"]*)"', p)
            if not (style and HEAD.match(style.group(1))):
                texts.append(" ".join(re.findall(r"<w:t\b[^>]*>([^<]*)</w:t>", p)))
    return "text", words("\n".join(texts)) < WORDS
def judge(ext, data):
    if ext in (".csv", ".tsv"):
        return table(data, ext)
    if ext in (".xlsx", ".xlsm"):
        return workbook(data)
    if ext == ".json":
        return "json", not meaningful(json.loads(data.decode("utf-8-sig")))
    if ext == ".docx":
        return document(data)
    lines = [ln for ln in data.decode("utf-8-sig", "replace").splitlines()
             if not re.match(r"\s{0,3}#{1,6}(\s|$)", ln)
             and not (re.fullmatch(r"[\s|:\-]+", ln) and "-" in ln)]
    return "text", words("\n".join(lines)) < WORDS
found, checked = [], 0
for loc, data in items():
    if skipped(loc):
        continue
    try:
        res = judge(os.path.splitext(loc.lower())[1], data)
    except Exception:
        continue  # an unreadable file is FILES_CHECK's job
    if res is None:
        continue
    checked += 1
    if res[1]:
        found.append((loc, res[0]))
print("#blank %d checked %d" % (len(found), checked))
for loc, kind in found[:40]:
    print("%s\t%s\t%s" % (loc.replace("\t", " ").replace("\n", " "), kind, WHY[kind]))
'''
# Claude caches a prompt prefix only when marked with cache_control. Each call
# marks the system prompt and the latest message (using 2 of Claude's 4 cache
# breakpoints) so each turn reads the prior conversation from cache. Other
# providers cache automatically without markers.
CACHE_MARK = "claude" in MODEL.lower()
# the planner wraps up once it has used this share of the task's time
PLAN_SHARE = 0.1
# the worker wraps up when this share is left, to keep time for checking and
# fixing
CHECK_SHARE = 0.25
# a check or a fix round starts only with this long to work before its own
# wrap-up ($MIN_STEP_SEC overrides it, for the mock tests only)
MIN_STEP_SEC = float(os.environ.get("MIN_STEP_SEC", "120"))
# EXP-039/041: runs ended with FAIL lines left and over 5 h of 6 h unused
# (two rounds spent, or every line dropped as unchanged); more rounds run
# only while gaps remain and the time checks allow
MAX_FIX_ROUNDS = 5
# A gap line a fix round left unchanged is sent once more, with a note to
# look before editing again, while more than this share of the task's time
# is left; with less, or once sent GAP_SENDS times, it is dropped (EXP-037:
# a FAIL the files already met took both fix rounds). $RESEND_SHARE
# overrides it.
RESEND_SHARE = float(os.environ.get("RESEND_SHARE", "0.5"))
GAP_SENDS = 2
# P6-04 (EXP-070 vs EXP-054): a fix round had no limit of its own -- it could
# run until the task's wrap-up -- and 8-9 runaway rounds (96-261 calls each)
# took 66% of the fix rounds' model time, 9 of them then rolled back. A fix
# round is asked to wrap up once it has used this share of the task's time
# (6 h task: about 45 min); 0 or less, or no time limit, leaves it uncapped.
# $FIX_ROUND_SHARE overrides it.
FIX_ROUND_SHARE = float(os.environ.get("FIX_ROUND_SHARE", "0.125"))
UNCHANGED_NOTE = (
    "\n\nYour last fix round left these lines exactly as they were:\n"
    "{lines}\nBefore editing again, run the check yourself or open the"
    " file to see what it actually holds, then try a different approach."
    " If you find the file already meets the requirement, say so in your"
    " summary."
)
# When every gap line left is one the fix rounds left unchanged GAP_SENDS
# times, the loop used to end there (EXP-051/052: data-center stopped at gate
# 4 with over 4 h of 6 h unused). While more than RESEND_SHARE of the time is
# left, a fresh read-only review of the deliverables against the task runs
# instead, at most REVIEW_ROUNDS times; the gaps it finds that were not sent
# before go to a fix round. The check script still runs every round.
REVIEW_ROUNDS = 2
REVIEW_NOTE = (
    "\n\n## Already reported\nAn acceptance check reported these lines and"
    " the engineer's fix rounds left them as they were; do not list them"
    " again. Look for other gaps: open every deliverable and check it"
    " against each thing the task asks for.\n{lines}"
)
# the plan's closing `## Source conditions` list (PLANNER). EXP-062/063: the
# planner wrote 5 lines on each task, yet no gate script held one of the
# S<n> checks the GATE prompt asks for, so the harness puts the lines in the
# gate's and the verifier's own message
SOURCE_MAX = 25
SOURCE_GATE = (
    "\n\n## Source conditions to check\nWhat the files the task cites state"
    " (from the plan). Give each line its own check, with the id shown, that"
    " quotes it and passes only when a deliverable states its value, edition,"
    " date or named item.\n{lines}"
)
SOURCE_CHECK = (
    "\n\n## Source conditions\nWhat the files the task cites state (from the"
    " plan); check a deliverable states each one that bears on its"
    " conclusions.\n{lines}"
)
# the plan's `## Source discrepancies` list, sent the same way. EXP-054/064
# footing: the rubric items for a founding elevation, a drawing revision and a
# liquid limit that two files give differently failed in both runs although
# the worker and verifier prompts already ask for such differences
DIFF_GATE = (
    "\n\n## Source discrepancies to check\nItems two of the task's files give"
    " differently (from the plan). Give each line its own check, with the id"
    " shown, that passes only when a deliverable names both values and their"
    " files and says what depends on which is right.\n{lines}"
)
DIFF_CHECK = (
    "\n\n## Source discrepancies\nItems two of the task's files give"
    " differently (from the plan); check a deliverable names each one that"
    " bears on its conclusions, with both values and their files.\n{lines}"
)


def plan_section(plan, title, tag):
  """The lines under the plan's `## <title>` heading, numbered `<tag><n>.`."""
  m = re.search(rf"(?im)^(\W*){title}\W*$", plan or "")
  if not m:
    return ""
  # a heading of the same or a higher level ends the list; under a bold or
  # bare title, any heading or bold line after the first item does
  level = m.group(1).count("#") or 9
  found = []
  for ln in plan[m.end():].splitlines():
    h = re.match(r"\s*(#+)\s", ln)
    if h and len(h.group(1)) <= level:
      break
    if level == 9 and found and re.fullmatch(r"\s*\*\*[^*]+\*\*:?\s*", ln):
      break
    ln = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", ln).strip()
    if ln and not ln.startswith("#") and not re.fullmatch(
        r"(?i)\W*(?:none(?: found| identified| noted)?|n/?a"
        r"|no discrepanc(?:y|ies)(?: found)?)\W*", ln):
      found.append(ln[:300])
  return "\n".join(
      f"{tag}{i}. {ln}" for i, ln in enumerate(found[:SOURCE_MAX], 1))


# P3 mechanical acceptance check: where the gate script runs in the task
# container, and how much of its output reaches the worker as gaps.
# P4: a format helper written into the task container before the work phase,
# for the worker and the gate (log (72)). EXP-039..044: three IFC tasks could
# not build a valid spatial structure, wind's worker drew a DXF from
# `ezdxf.new()` with every entity on layer 0 while the template held seven
# layers, and seismic's DXF did not parse. `inspect` shows a file as a
# program reads it; `start` begins a deliverable from the task's template.
FORMATS_PATH = "/tmp/ple_formats.py"
FORMATS_TOOL = r'''
"""Shows files as programs read them; starts deliverables from templates.

  python3 /tmp/ple_formats.py inspect FILE...       what each file holds
  python3 /tmp/ple_formats.py start TEMPLATE OUT    begin OUT from TEMPLATE
"""
import importlib.util, io, json, os, re, shutil, sys, tempfile, zipfile
from collections import Counter

def show(label, items, cap=25):
    items = list(items)
    more = " ... (+%d more)" % (len(items) - cap) if len(items) > cap else ""
    print("  %s: %s%s" % (label, ", ".join(items[:cap]) or "none", more))

def dxf_scan(data):
    lines = data.decode("utf-8", "replace").splitlines()
    defined, used, in_layer = [], Counter(), False
    for code, value in zip(lines[0::2], lines[1::2]):
        code, value = code.strip(), value.strip()
        if code == "0":
            in_layer = value == "LAYER"
        elif code == "2" and in_layer:
            defined.append(value)
            in_layer = False
        elif code == "8":
            used[value] += 1
    return defined, used

def inspect_dxf(path, data):
    try:
        import ezdxf
    except ImportError:
        ezdxf = None
    if ezdxf is not None:
        try:
            doc = ezdxf.readfile(path)
        except Exception as exc:
            print("  DOES NOT OPEN with ezdxf %s: %s: %s"
                  % (ezdxf.__version__, type(exc).__name__, str(exc)[:200]))
        else:
            msp = list(doc.modelspace())
            print("  opens with ezdxf %s (DXF %s), %d modelspace entities"
                  % (ezdxf.__version__, doc.dxfversion, len(msp)))
            show("layers defined", sorted(l.dxf.name for l in doc.layers))
            show("entities by layer", ("%s=%d" % kv for kv in
                 sorted(Counter(e.dxf.layer for e in msp).items())))
            show("entity types", ("%s=%d" % kv for kv in
                 Counter(e.dxftype() for e in msp).most_common()))
            return
    else:
        print("  (no ezdxf here: read as text)")
    defined, used = dxf_scan(data)
    show("layers defined", defined)
    show("entities by layer", ("%s=%d" % kv for kv in sorted(used.items())))

def split_args(s):
    out, depth, cur, in_str = [], 0, [], False
    for ch in s:
        if ch == "'":
            in_str = not in_str
        elif not in_str:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                out.append("".join(cur).strip())
                cur = []
                continue
        cur.append(ch)
    out.append("".join(cur).strip())
    return out

def refs(field):
    return [int(n) for n in re.findall(r"#(\d+)", field)]

# IFC4 (ADD2 TC1) argument counts of classes hand-written models use most
ARGS = {"IFCPROJECT": 9, "IFCSITE": 14, "IFCBUILDING": 12,
        "IFCBUILDINGSTOREY": 10, "IFCSPACE": 11, "IFCRELAGGREGATES": 6,
        "IFCRELCONTAINEDINSPATIALSTRUCTURE": 6, "IFCRELDEFINESBYPROPERTIES": 6,
        "IFCPROPERTYSET": 5, "IFCPROPERTYSINGLEVALUE": 4, "IFCSIUNIT": 4,
        "IFCUNITASSIGNMENT": 1, "IFCCARTESIANPOINT": 1, "IFCDIRECTION": 1,
        "IFCAXIS2PLACEMENT3D": 3, "IFCLOCALPLACEMENT": 2,
        "IFCEXTRUDEDAREASOLID": 4, "IFCSHAPEREPRESENTATION": 4,
        "IFCPRODUCTDEFINITIONSHAPE": 3,
        "IFCGEOMETRICREPRESENTATIONCONTEXT": 6,
        "IFCGEOMETRICREPRESENTATIONSUBCONTEXT": 10,
        "IFCARBITRARYCLOSEDPROFILEDEF": 3, "IFCRECTANGLEPROFILEDEF": 5,
        "IFCPOLYLINE": 1, "IFCFURNITURE": 9, "IFCBUILDINGELEMENTPROXY": 9,
        "IFCCOLUMN": 9, "IFCBEAM": 9, "IFCWALL": 9, "IFCSLAB": 9}

def gist(msg, attr):
    # a validator message is "On instance:\n <the instance>\n ^^^\n<what is
    # wrong>" or "With attribute:\n <attribute ...>\nValue:\n <value>\nNot
    # valid"; keep what is wrong, without the echoed instance or value
    if "Violated by" in msg:  # an EXPRESS WHERE rule: name it first
        rule = " ".join(msg.split("Violated by")[0].split())
        return ("rule %s violated: %s" % (attr or "?", rule))[:160]
    keep, skip = [], False
    for line in (l.strip() for l in msg.splitlines()):
        if not line or set(line) <= set("^ "):
            continue
        if line in ("On instance:", "For instance:", "Value:"):
            skip = True
            continue
        if line in ("With attribute:", "With inverse:"):
            continue
        if skip:
            skip = False
            continue
        keep.append(line)
    text = re.sub(r"<[^<>]{50,}>", "<...>", " ".join(keep)) or "violation"
    if attr and attr.split(".")[-1] not in text:
        text += " " + attr
    return text[:160]

def validate(path):
    # EXP-045 data-hall-mep-routing: 158 schema/EXPRESS violations stopped
    # the grader; where ifcopenshell imports, list what its validator finds
    try:
        import ifcopenshell
        import ifcopenshell.validate as v
    except Exception:
        return
    try:
        model = ifcopenshell.open(path)
        if hasattr(v, "json_logger"):
            # EXP-051 mep-routing: 128 WHERE-rule violations (USERDEFINED
            # without ObjectType) failed the grader while the plain check
            # found none; the rule check needs pytest's assertion module
            log = v.json_logger()
            try:
                if importlib.util.find_spec("_pytest") is None:
                    raise ImportError("no _pytest")
                v.validate(model, log, express_rules=True)
            except Exception:
                log = v.json_logger()
                v.validate(model, log)
            found = []
            for s in log.statements:
                if not isinstance(s, dict):
                    found.append(gist(str(s), ""))
                    continue
                inst = str(s.get("instance") or "")
                found.append(gist(str(s.get("message", "")),
                                  str(s.get("attribute") or ""))
                             + (" at " + inst.split("=")[0] if inst else ""))
        else:
            import logging
            class Keep(logging.Handler):
                def __init__(self):
                    super().__init__()
                    self.msgs = []
                def emit(self, rec):
                    self.msgs.append(rec.getMessage())
            log, keep = logging.getLogger("ple_validate"), Keep()
            log.addHandler(keep)
            v.validate(model, log)
            found = keep.msgs
    except Exception as exc:
        print("  ifcopenshell %s validate: DOES NOT OPEN: %s: %s"
              % (getattr(ifcopenshell, "version", "?"), type(exc).__name__,
                 str(exc)[:200]))
        return
    if not found:
        print("  ifcopenshell %s validate: no schema violations"
              % getattr(ifcopenshell, "version", "?"))
        return
    kinds = Counter(re.sub(r" at #\d+$", "", m)[:110] for m in found)
    print("  ifcopenshell %s validate: %d SCHEMA VIOLATIONS"
          % (getattr(ifcopenshell, "version", "?"), len(found)))
    for m, c in kinds.most_common(8):
        print("    %dx %s" % (c, m))
    for m in found[:3]:
        print("    e.g. " + " ".join(m.split())[:220])

def inspect_ifc(path, data):
    text = data.decode("utf-8", "replace")
    schema = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", text)
    print("  schema: %s" % (schema.group(1) if schema else "not stated"))
    body = re.split(r"\bDATA\s*;", text, maxsplit=1)[-1]
    body = re.split(r"\bENDSEC\s*;", body, maxsplit=1)[0]
    # each statement runs from its `#n=` to the next one, so one missing `;`
    # (EXP-042 data-center: 120 of them, graded IFC_INVALID) is reported
    # instead of hiding the rest of the file
    starts = list(re.finditer(r"(?m)(?:^|(?<=;))\s*#(\d+)\s*=\s*([A-Za-z0-9_]+)\s*\(",
                              body))
    ents, open_end, empty = {}, [], []
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(body)
        stmt = body[m.end():end].strip()
        if not stmt.endswith(";"):
            open_end.append(int(m.group(1)))
        args = stmt.rstrip(";").rstrip()
        args = args[:-1] if args.endswith(")") else args
        ents[int(m.group(1))] = (m.group(2).upper(), args)
        if args.strip() and "" in split_args(args):
            empty.append(int(m.group(1)))
    print("  %d entities" % len(ents))
    if not ents:
        print("  NO DATA entities found (not a STEP physical file?)")
        return
    if open_end:
        show("SYNTAX: statements not ending in ';'", ("#%d" % n for n in open_end), cap=10)
    if empty:
        show("SYNTAX: empty argument (',,'; write $ for unset)",
             ("#%d" % n for n in empty), cap=10)
    lists = {"IFCRELAGGREGATES": (5, "RelatedObjects"),
             "IFCRELNESTS": (5, "RelatedObjects"),
             "IFCRELCONTAINEDINSPATIALSTRUCTURE": (4, "RelatedElements"),
             "IFCRELDEFINESBYPROPERTIES": (4, "RelatedObjects"),
             "IFCRELASSOCIATESMATERIAL": (4, "RelatedObjects"),
             "IFCPROPERTYSET": (4, "HasProperties")}
    not_list = []
    for n, (k, a) in ents.items():
        if k in lists:
            f = split_args(a)
            at, field = lists[k]
            if len(f) > at and not f[at].startswith("("):
                not_list.append("%s #%d %s" % (k, n, field))
    if not_list:
        show("SCHEMA: must be a list (...)", not_list, cap=10)
    # EXP-045 data-center: IFCPROJECT written with 10 arguments, so its
    # UnitsInContext landed in RepresentationContexts and the grader found
    # no length unit; IFC4 argument counts of the common classes
    if schema and schema.group(1).upper().startswith("IFC4"):
        wrong = []
        for n, (k, a) in ents.items():
            want = ARGS.get(k)
            if want is not None:
                got = len(split_args(a)) if a.strip() else 0
                if got != want:
                    wrong.append("%s #%d has %d, IFC4 has %d" % (k, n, got, want))
        if wrong:
            show("SCHEMA: wrong argument count", wrong, cap=10)
    for n, (k, a) in ents.items():
        if k == "IFCPROJECT":
            f = split_args(a)
            unit = refs(f[8]) if len(f) > 8 else []
            kind = ents.get(unit[0], ("missing",))[0] if unit else "unset"
            if kind != "IFCUNITASSIGNMENT":
                print("  SCHEMA: IFCPROJECT #%d UnitsInContext (9th argument) is %s,"
                      " not an IfcUnitAssignment" % (n, kind))
    # EXP-051 mep-routing: 128 racks as IfcFurniture .USERDEFINED. with no
    # ObjectType broke the CorrectPredefinedType rule and the grader's
    # validation; an occurrence names it in ObjectType (5th argument), a type
    # object (IFC...TYPE) in ElementType (9th)
    no_name = []
    for n, (k, a) in ents.items():
        f = split_args(a)
        if ".USERDEFINED." in (x.strip() for x in f):
            at = 8 if k.endswith("TYPE") else 4
            if len(f) > at and f[at].strip() == "$":
                no_name.append("%s #%d" % (k, n))
    if no_name:
        show("SCHEMA: PredefinedType .USERDEFINED. needs ObjectType (types:"
             " ElementType) set", no_name, cap=10)
    # EXP-051 data-center (no ifcopenshell in its container): GlobalIds like
    # 'p_id', integer coordinates and shapes with no placement, which the
    # grader could not turn into bodies; each is an IFC4 schema error
    # EXP-052 data-center: `(#id_context)` for a reference, buildings whose
    # Representation was the IfcShapeRepresentation itself ("cannot be cast
    # to IfcProductRepresentation"), GlobalIds starting with S or V
    shapes = ("IFCPRODUCTDEFINITIONSHAPE", "IFCSHAPEREPRESENTATION",
              "IFCTOPOLOGYREPRESENTATION")
    gid, ints, unplaced, named, direct = [], [], [], [], []
    for n, (k, a) in ents.items():
        f = split_args(a)
        rooted = k.startswith("IFCREL") or (
            len(f) >= 5 and f[0].startswith("'")
            and (f[1] == "$" or f[1].startswith("#"))
            and not (k.startswith(("IFCPROPERTY", "IFCQUANTITY"))
                     and k != "IFCPROPERTYSET"))
        if rooted and f and not re.match(r"^'[0-3][0-9A-Za-z_$]{21}'$", f[0]):
            gid.append("%s #%d %s" % (k, n, f[0][:30]))
        if k in ("IFCCARTESIANPOINT", "IFCDIRECTION",
                 "IFCCARTESIANPOINTLIST2D", "IFCCARTESIANPOINTLIST3D") and (
                re.search(r"[(,]\s*[-+]?\d+\s*(?=[,)])", a)):
            ints.append("%s #%d" % (k, n))
        bare = re.sub(r"'(?:[^']|'')*'", "''", a)
        for word in re.findall(r"#(?!\d)\w+", bare):
            named.append("%s #%d %s" % (k, n, word))
        rep = ents.get(refs(f[6])[0], ("",))[0] if len(f) > 6 and refs(
            f[6]) and f[6].startswith("#") else ""
        if rep in shapes and f[5].strip() == "$":
            unplaced.append("%s #%d %s" % (k, n, f[2]))
        if rep in shapes[1:]:
            direct.append("%s #%d %s -> %s %s" % (k, n, f[2], rep, f[6]))
    if named:
        show("SYNTAX: a reference must be # and a number", named, cap=10)
    if direct:
        show("SCHEMA: Representation (7th argument) must be an"
             " IFCPRODUCTDEFINITIONSHAPE($,$,(<shape>)), not the shape itself",
             direct, cap=10)
    if gid:
        show("SCHEMA: GlobalId must be 22 characters of 0-9 A-Z a-z _ $,"
             " the first 0-3", gid, cap=10)
    if ints:
        show("SCHEMA: REAL coordinates written as integers (write 170. not"
             " 170)", ints, cap=10)
    if unplaced:
        show("SCHEMA: shape (Representation) but ObjectPlacement $", unplaced,
             cap=10)
    validate(path)
    kinds = Counter(k for k, _ in ents.values())
    show("by class", ("%s=%d" % kv for kv in kinds.most_common(30)), cap=30)
    missing = sorted({r for _, a in ents.values() for r in refs(a)} - set(ents))
    if missing:
        show("UNDEFINED references", ("#%d" % r for r in missing), cap=10)
    for n, (k, a) in ents.items():
        if k == "IFCUNITASSIGNMENT":
            units = []
            for r in refs(a):
                kind, args = ents.get(r, ("?", ""))
                f = split_args(args)
                if kind == "IFCSIUNIT" and len(f) >= 4:
                    units.append("%s=%s%s" % (f[1].strip("."),
                                 "" if f[2] == "$" else f[2].strip(".") + " ",
                                 f[3].strip(".")))
                elif kind == "IFCCONVERSIONBASEDUNIT" and len(f) >= 3:
                    units.append("%s=%s" % (f[1].strip("."), f[2]))
            show("units", units)
    def name(n):
        kind, args = ents.get(n, ("?", ""))
        f = split_args(args)
        label = f[2] if len(f) > 2 and f[2] != "$" else ""
        return "%s #%d %s" % (kind, n, label)
    children, contained = {}, {}
    for n, (k, a) in ents.items():
        f = split_args(a)
        if k == "IFCRELAGGREGATES" and len(f) >= 6:
            for p in refs(f[4]):
                children.setdefault(p, []).extend(refs(f[5]))
        elif k == "IFCRELCONTAINEDINSPATIALSTRUCTURE" and len(f) >= 6:
            for p in refs(f[5]):
                contained.setdefault(p, []).extend(refs(f[4]))
    roots = [n for n, (k, _) in ents.items() if k == "IFCPROJECT"]
    if not roots:
        print("  NO IfcProject")
    print("  spatial tree (IfcRelAggregates; elements via"
          " IfcRelContainedInSpatialStructure):")
    seen = set()
    def walk(n, depth):
        if n in seen or depth > 6:
            return
        seen.add(n)
        held = Counter(ents.get(e, ("?",))[0] for e in contained.get(n, []))
        tail = ("  holds " + ", ".join("%s=%d" % kv for kv in held.most_common(8))
                if held else "")
        print("    " + "  " * depth + name(n) + tail)
        for c in children.get(n, [])[:40]:
            walk(c, depth + 1)
    for r in roots:
        walk(r, 0)
    loose = [n for n, (k, _) in ents.items()
             if k in ("IFCSITE", "IFCBUILDING", "IFCBUILDINGSTOREY", "IFCSPACE")
             and n not in seen]
    if loose:
        show("NOT IN THE TREE", (name(n) for n in loose), cap=10)
    # EXP-047 data-center: each IfcShapeRepresentation hung off a made-up
    # entity no IfcProductDefinitionShape listed, so every product had
    # Representation $ and the grader found no body to measure
    used = set()
    for k, a in ents.values():
        if k in ("IFCPRODUCTDEFINITIONSHAPE", "IFCREPRESENTATIONMAP",
                 "IFCSHAPEASPECT", "IFCMATERIALDEFINITIONREPRESENTATION"):
            used.update(refs(a))
    unused = [n for n, (k, _) in ents.items()
              if k == "IFCSHAPEREPRESENTATION" and n not in used]
    if unused:
        show("GEOMETRY NOT ATTACHED: no IfcProductDefinitionShape lists",
             ("IFCSHAPEREPRESENTATION #%d" % n for n in unused), cap=10)
    # an element placed in a storey or space (IfcProduct's 7th argument)
    bare = [name(e) for kids in contained.values() for e in dict.fromkeys(kids)
            if len(split_args(ents.get(e, ("?", ""))[1])) > 6
            and split_args(ents[e][1])[6] == "$"]
    if bare:
        show("NO GEOMETRY: contained elements with Representation $", bare,
             cap=10)

def inspect_xlsx(path, data):
    try:
        import openpyxl
    except ImportError:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("xl/workbook.xml").decode("utf-8", "replace")
        show("sheets (no openpyxl here)",
             re.findall(r'<sheet\b[^>]*\bname="([^"]+)"', xml))
        return
    wb = openpyxl.load_workbook(io.BytesIO(data))
    vals = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    for ws in wb.worksheets:
        formulas = sum(1 for row in ws.iter_rows() for c in row
                       if isinstance(c.value, str) and c.value.startswith("="))
        errors = sum(1 for row in vals[ws.title].iter_rows() for c in row
                     if isinstance(c.value, str) and c.value.startswith("#")
                     and c.value.rstrip("!?0/A").upper() in
                     ("#REF", "#DIV", "#VALUE", "#NAME", "#N", "#NUM", "#NULL"))
        head = next((r for r in ws.iter_rows(max_row=10, values_only=True)
                     if sum(v is not None for v in r) >= 2), ())
        print("  sheet %r: %d rows x %d cols, %d formulas%s"
              % (ws.title, ws.max_row, ws.max_column, formulas,
                 ", %d ERROR values" % errors if errors else ""))
        show("    header row", (str(v) for v in head if v is not None), cap=20)

def inspect_docx(path, data):
    try:
        import docx
    except ImportError:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        words = len(re.sub(r"<[^>]+>", " ", xml).split())
        print("  about %d words (no python-docx here)" % words)
        return
    d = docx.Document(io.BytesIO(data))
    heads = [p.text for p in d.paragraphs
             if p.style is not None and p.style.name.lower().startswith(("heading", "title"))]
    print("  %d paragraphs, %d tables" % (len(d.paragraphs), len(d.tables)))
    show("headings", heads, cap=30)

def inspect_json(path, data):
    doc = json.loads(data.decode("utf-8-sig"))
    if isinstance(doc, dict):
        show("top-level keys", ("%s(%s)" % (k, type(v).__name__)
                                for k, v in doc.items()), cap=40)
    else:
        print("  top level is a %s of %d" % (type(doc).__name__, len(doc)))

def inspect_csv(path, data):
    import csv
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig", "replace"))))
    print("  %d rows" % len(rows))
    show("header", rows[0] if rows else [])

def inspect_zip(path, data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        show("entries", ("%s (%d B)" % (i.filename, i.file_size) for i in infos), cap=40)
        for i in infos:
            ext = os.path.splitext(i.filename)[1].lower()
            if ext in KINDS and ext != ".zip" and i.file_size <= (50 << 20):
                with tempfile.NamedTemporaryFile(suffix=ext) as tmp:
                    tmp.write(z.read(i))
                    tmp.flush()
                    print(" in the zip: %s" % i.filename)
                    run(KINDS[ext], tmp.name)

def inspect_py(path, data):
    try:
        compile(data, path, "exec")
    except SyntaxError as exc:
        print("  SYNTAX: line %s: %s: %s" % (
            exc.lineno, exc.msg, (exc.text or "").strip()[:120]))
    else:
        print("  compiles")

KINDS = {".dxf": inspect_dxf, ".ifc": inspect_ifc, ".xlsx": inspect_xlsx,
         ".xlsm": inspect_xlsx, ".docx": inspect_docx, ".json": inspect_json,
         ".csv": inspect_csv, ".zip": inspect_zip, ".py": inspect_py}

def run(fn, path):
    with open(path, "rb") as f:
        data = f.read()
    try:
        fn(path, data)
    except Exception as exc:
        print("  DOES NOT READ: %s: %s" % (type(exc).__name__, str(exc)[:200]))

def inspect(path):
    print("%s" % path)
    if not os.path.isfile(path):
        print("  does not exist")
        return
    size = os.path.getsize(path)
    print("  %d bytes" % size)
    fn = KINDS.get(os.path.splitext(path)[1].lower())
    if fn and size:
        run(fn, path)

def start(template, out):
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if template.lower().endswith(".dxf"):
        try:
            import ezdxf
            ezdxf.readfile(template).saveas(out)
        except ImportError:
            shutil.copyfile(template, out)
    else:
        shutil.copyfile(template, out)
    print("started %s from %s; fill it in, keeping its names" % (out, template))
    inspect(out)

if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "inspect":
        for p in sys.argv[2:]:
            inspect(p)
    elif len(sys.argv) == 4 and sys.argv[1] == "start":
        start(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
        sys.exit(2)
'''
GATE_PATH = "/tmp/ple_gate.py"
GATE_MAX_FAILS = 30
GATE_GAP_CHARS = 4000
GATE_SCRIPT_CHARS = 60_000
# gap lines sent to every fix round even when unchanged: a named deliverable
# still missing or broken, or one a grader's parse or schema gate would stop
# (EXP-046: a fault the worker saw seven times stayed in the file)
KEEP_SENDING = ("FAIL DELIVERABLE", "FAIL FORMAT")
# The check roles (gate, its script, verifier) must not change the
# deliverables, but their tools can (EXP-026 #3: the gate script ran
# `zip -u` and added duplicates to submission.zip; EXP-028 #1: the gate
# wrote acceptance_check.py into the task folder). GUARD snapshots the
# workdir before the check and afterwards removes what is new and restores
# what changed. Files over GUARD_FILE_MB, or past GUARD_TOTAL_MB in all,
# are only compared (named in the log if changed, not restored).
GUARD_PATH = "/tmp/ple_guard.py"
GUARD = r'''
import json, os, sys, tarfile
root, mode = sys.argv[1], sys.argv[2]
snap = os.environ.get("PLE_GUARD_SNAP", "/tmp/ple_check_snap")
one, total_cap = int(sys.argv[3]) << 20, int(sys.argv[4]) << 20

def walk():
  files, dirs = {}, set()
  for d, subdirs, names in os.walk(root):
    dirs.add(d)
    for name in names:
      p = os.path.join(d, name)
      try:
        st = os.lstat(p)
      except OSError:
        continue
      files[p] = [st.st_size, st.st_mtime_ns]
  return files, dirs

if mode == "save":
  files, dirs = walk()
  kept, total = [], 0
  with tarfile.open(snap + ".tar", "w") as tar:
    for p, (size, _) in sorted(files.items()):
      if size <= one and total + size <= total_cap:
        try:
          tar.add(p, recursive=False)
        except OSError:
          continue
        kept.append(p)
        total += size
  with open(snap + ".json", "w") as f:
    json.dump({"files": files, "dirs": sorted(dirs), "kept": kept}, f)
  sys.exit(0)
try:
  with open(snap + ".json") as f:
    saved = json.load(f)
except OSError:
  sys.exit(0)
old, kept = saved["files"], set(saved["kept"])
files, dirs = walk()
added = [p for p in files if p not in old]
changed = [p for p in old if files.get(p) != old[p]]
for p in added:
  try:
    os.remove(p)
  except OSError:
    pass
for d in sorted(dirs - set(saved["dirs"]), key=len, reverse=True):
  try:
    os.rmdir(d)
  except OSError:
    pass
back = [p for p in changed if p in kept]
trusted = hasattr(tarfile, "fully_trusted_filter")
kw = {"filter": "fully_trusted"} if trusted else {}
with tarfile.open(snap + ".tar") as tar:
  for p in back:
    try:
      tar.extract(tar.getmember(p.lstrip("/")), "/", **kw)
      os.utime(p, ns=(old[p][1], old[p][1]))  # tar keeps mtime as a float
    except (KeyError, OSError):
      pass
for ext in (".json", ".tar"):  # a snapshot is used once
  try:
    os.remove(snap + ext)
  except OSError:
    pass
lost = [p for p in changed if p not in kept]
if added or changed:
  note = f", could not restore {len(lost)} (too big): {lost[:3]}"
  print(f"undid writes under {root} since the snapshot: removed {len(added)} new"
        f" file(s), restored {len(back)} changed or deleted"
        + (note if lost else "") + f"; e.g. {(added + changed)[:3]}")
'''
GUARD_FILE_MB = 50
GUARD_TOTAL_MB = 1000
# A late fix round can leave the deliverables worse than an earlier round
# did (EXP-048 mep-routing: gate 1 found 2 gaps in a 5 KB solution.py; the
# last fix round left a 1.4 KB fragment that wrote nothing). Before each fix
# round the workdir of the best round so far is kept at BEST_SNAP (same
# guard script); when a fix round ran after the last check, the checks run
# once more and a worse result is rolled back to that snapshot. Worse: more
# missing deliverables, then more blank files (when both rounds' checks ran),
# then (unless a deliverable is new since the best
# round, which is never worse) more format and template gaps, then more FAIL
# lines from the same gate script; with all equal, a deliverable gone or
# under SHRUNK_TO of its size then (files under SHRUNK_MIN bytes aside).
BEST_SNAP = "/tmp/ple_best_snap"
SHRUNK_TO = 0.4
SHRUNK_MIN = 200
FINAL_CHECK_SEC = 90  # the final check needs this much time left


def shrunk(best, now):
  """Lists the deliverables gone or under `SHRUNK_TO` of their best size.

  Args:
    best: The best round's record (see `worse`).
    now: The current record.
  """
  if best["sizes"] is None or now["sizes"] is None:
    return []
  return [
      p for p, size in best["sizes"].items()
      if size >= SHRUNK_MIN and now["sizes"].get(p, 0) < SHRUNK_TO * size
  ]


def fail_count(verdict):
  """Counts a check verdict's gap lines (0 for PASS or nothing)."""
  text = (verdict or "").strip()
  if text.strip("*_. \r\n\t").upper() in ("", "PASS"):
    return 0
  return sum(1 for line in text.splitlines() if line.strip())


# most `FAIL BLANK` lines sent in one round
BLANK_MAX = 20


def blank_lines(found, checked, armed, total=None):
  """Turns the blank files `blank_gaps` found into `FAIL BLANK` lines.

  One blank file among many checked (a register with nothing to list) is
  normal; most of them blank is not. So the lines go out when at least two
  files are blank and they are at least half of the checked files, or for
  any one text report or workbook whose every sheet is blank. Once a run has
  sent them (`armed`), every later round sends each file that is still
  blank.

  Args:
    found: `(file, kind, why)` per blank file; None when the check did not
      run, which sends nothing and leaves `armed` as it was.
    checked: How many files `blank_gaps` looked at.
    armed: True when an earlier round sent them.
    total: How many files are blank (the check lists at most 40 of them);
      `len(found)` when not given.

  Returns:
    `(lines, armed)`: the lines, at most `BLANK_MAX`, and the new `armed`.
  """
  if found is None:
    return [], armed
  total = len(found) if total is None else total
  armed = bool(armed or (total >= 2 and 2 * total >= checked))
  lines = [
      f"FAIL BLANK: {loc}: {why}" for loc, kind, why in found
      if armed or kind in ("text", "book")
  ]
  return lines[:BLANK_MAX], armed


def worse(now, best):
  """Says whether the deliverables now are worse than at the best round.

  Args:
    now: `{"missing": n, "shape": n, "script": n or None, "sizes": {...},
      "blank": n or None}`: missing deliverables, format and template gaps,
      FAIL lines from the gate script (None when no script judged),
      `deliverable_sizes`, and blank files (None when `blank_gaps` did not
      run; a record without the key is the same).
    best: The same record for the best round so far.
  """
  if now["missing"] != best["missing"]:
    return now["missing"] > best["missing"]
  # a file with its structure and no content is worse than one with content
  # whatever else the round changed: a gate script's FAIL lines are no sign of
  # better files while the other round delivered nothing at all (None: the
  # check did not run that round, so it says nothing)
  if None not in (now.get("blank"), best.get("blank")) and (
      now["blank"] != best["blank"]):
    return now["blank"] > best["blank"]
  # a deliverable the best round did not have: its format gaps were never
  # counted there, so fewer gaps then is no sign of better files (EXP-049
  # mep-routing: round 1's solution.py crashed before writing model.ifc, so
  # it had 0 format gaps, and the rollback to it threw the IFC away)
  if None not in (now["sizes"], best["sizes"]) and (
      set(now["sizes"]) - set(best["sizes"])):
    return False
  if now["shape"] != best["shape"]:
    return now["shape"] > best["shape"]
  if None not in (now["script"], best["script"]) and (
      now["script"] != best["script"]):
    return now["script"] > best["script"]
  return bool(shrunk(best, now))
# lines of a crashed gate script's output sent back in its repair turn
GATE_CRASH_LINES = 15
# sent once when the gate's script ran but gave no verdict (EXP-028 #3/#4:
# four scripts compiled, then stopped at `import pandas`, which the task
# container does not have)
GATE_RUN_REPAIR = (
    "Your script ran in the task container but {why}\n\nFix it -- use only"
    " the standard library and modules you have checked import there -- and"
    " reply with the whole corrected script in one fenced code block and"
    " nothing else."
)
# sent once when the gate's script does not compile
GATE_REPAIR = (
    "Your script does not compile ({why}). Reply with the whole corrected"
    " script in one fenced code block and nothing else."
)
# A FAIL line saying the check's own tooling is missing (a bare command or a
# Python module, not a deliverable path) reports a broken check, not a gap
# in the files: EXP-024's gate called `strings`, absent from the container,
# and two fix rounds reread files that were fine. A missing file named by a
# path stays a gap.
CHECK_BROKE = re.compile(
    r"No such file or directory: '[^'/]+'|command not found"
    r"|No module named|ModuleNotFoundError|NameError",
    re.I,
)
# A FAIL line that reads like a Python error raised inside the check itself
# (EXP-041 heat-rejection: "Attempt to use ZIP archive that was already
# closed" came from the script's own zip handling; the worker opened the
# file fine, the line came back unchanged and the run ended with 5.5 h left).
# Such a line, unchanged after a fix round, goes back to the gate once.
CHECK_EXC = re.compile(
    r"Traceback|\b[A-Z]\w*(?:Error|Exception)\b|already closed"
    r"|closed file|unsupported operand|has no attribute|not subscriptable"
    r"|is not iterable|is not callable|index out of range"
    r"|referenced before assignment|positional argument|can only concatenate"
    r"|not supported between instances|string indices must be|NoneType"
    # EXP-043 eor: "openpyxl does not support b'.xmlpk…' file format" (the
    # script handed a zip member's bytes to openpyxl as a path)
    r"|does not support .{0,120}file format|invalid literal for"
    r"|could not convert|is not a zip file",
)
# A FAIL line quoting code the check ran from a string (`exec`, `python3
# -c`): the error is in the check's own code, not in any file the worker
# wrote (EXP-047 mep-routing: `File "<string>", line 11 ... SyntaxError` went
# to the worker 3 rounds running). Such a line goes to the gate at once,
# without waiting for a fix round to leave it unchanged.
CHECK_SELF = re.compile(r'File "<(?:string|stdin)>"')


def gap_key(line):
  """Returns `line` with bytes literals, hex escapes and numbers blanked.

  EXP-043 eor: the same check error came back with different bytes each
  round, so it never read as unchanged; `CHECK_EXC` lines are compared by
  this key (other gap lines stay exact, so `found 0` and `found 3` differ).
  """
  line = re.sub(r"b'[^']*'|b\"[^\"]*\"", "b''", line.strip())
  return re.sub(r"\\x[0-9a-fA-F]{2}|0x[0-9a-fA-F]+|\d+(?:\.\d+)?", "#", line)
GATE_EXC_REPAIR = (
    "These FAIL lines from your script read like a Python error raised"
    " inside the check rather than a fault in the files (they came back word"
    " for word after a fix round, or quote code your script ran from a"
    " string):\n{lines}\n\nOpen the files with"
    " your tools and find where your script raises it. If the script is at"
    " fault, fix it; if the file really is at fault, keep the check but make"
    " its FAIL line say what in the file is wrong. Reply with the whole"
    " corrected script in one fenced code block and nothing else."
)
# The endpoint key the evaluator provides. Log lines are free text the
# graders record, so anything logged passes through `safe`, which replaces
# the key (asserted by the `redaction` case in tests/mock_contract_test.py).
API_KEY = os.environ.get("OPENAI_API_KEY", "")


def safe(text):
  """Returns `text` with the API key replaced by a placeholder.

  Args:
    text: Any string about to be sent as a `log` frame.

  Returns:
    The text with every occurrence of `$OPENAI_API_KEY` replaced.
  """
  return text.replace(API_KEY, "<api-key>") if API_KEY else text

# The evaluator sets OPENAI_BASE_URL and OPENAI_API_KEY for every model.
# The SDK handles quick retries; recover() handles longer backoffs. Because
# calls are non-streaming, a max-effort response can take over 15 minutes
# before any bytes arrive, so the timeout matches the egress proxy's 30-minute
# idle limit.
client = openai.AsyncOpenAI(max_retries=5, timeout=1800)

PLANNER = """You plan an engineering task that another engineer will carry out in a Linux container with no internet \
access. Inspect the task's files with your tools (bash starts in {workdir}), but do not create or change any file. \
Then reply with the plan: each deliverable with its exact path and format, what it must contain, the data and method \
to use, and how to check it. List too what the files do not settle -- a value, basis, record or decision the work \
needs that no file holds, or that two files give differently -- naming the files checked. End the plan with a \
section headed `## Source conditions`: open each file the task names or points to (letters, approvals, \
specifications, reports, code excerpts, registers) and list, one line each, every condition, requirement, limit, \
code edition, value, date or named item it states that bears on what the deliverable must conclude, with its file \
and section. Then a section headed `## Source discrepancies`: for each value, elevation, date, revision, property \
or named item the work relies on, compare it across every file that gives it -- a report against its test data, a \
calculation against the drawing or report it cites, a cited revision against the document's own title block -- \
and list, one line each, every one two files give differently, with both values and both files; write `none \
found` if all agree."""

WORKER = """You are an expert engineer working on a task in a Linux container with no internet access. Your tools \
act inside it, and bash starts in {workdir}. A plan for the task follows it; use it, and correct it where the files \
show it is wrong. The deliverable states each line of the plan's `## Source conditions` that bears on its \
conclusions, with the file it comes from -- the value, edition, date or named item itself, not only the topic. \
It names too each line of the plan's `## Source discrepancies` that bears on them -- both values, both files, \
and what depends on which is right. \
Compute with code, not by hand. Keep a calculation ledger: each time you derive a figure the \
task's files imply rather than state, append one tab-separated line to `/tmp/ple_ledger.tsv` -- id, deliverable \
path, value, source files, formula -- converting units inside the computing code (in/ft, CF/CY, LF) and rounding \
only where the task says to. Keep an assumptions ledger too: for every judgement of what the files mean (which \
item a change belongs to, which quantity convention applies) and for every duty, acceptance or decision a cited \
source states that the deliverable must reflect, append one tab-separated line to `/tmp/ple_assumptions.tsv` -- \
statement, exact source citation (file, and sheet, row or section), the alternative reading considered, and why \
this one was chosen. Where the files do not settle something the work depends on -- a value, basis, record, \
approval or determination -- or two files differ on it, the deliverable says so plainly: what is missing or in \
conflict, which files were checked, and what therefore cannot be decided, accepted or released until it is \
supplied. Never fill such a gap with a figure from another source, item or material, or a typical value, unless \
the task says to, and then say it is assumed. Where nothing applies or a list comes out empty -- no margin \
added, no item released, no document granting a right -- say that too rather than leave it out. \
Write each deliverable exactly where and in the format the task \
asks, then open it again to check it. Make Office files with their libraries (python-docx, openpyxl, python-pptx) \
or LibreOffice (`soffice --headless --convert-to`), never by assembling the archive by hand or saving text under \
the extension; check what the container has (`python3 -c 'import docx'`, `which soffice`) before deciding a \
format cannot be made. An archive holds its files at its top level unless the task says \
otherwise: build it from inside the folder (`cd dir && zip out.zip a b`), never from an absolute path, and list \
its entries to check. When you are done, reply without calling a tool: a short summary of each \
deliverable, where it is, and the key results."""

# appended to the worker's and the gate's system prompts once FORMATS_TOOL is
# in the container
FORMATS_NOTE = """ `python3 /tmp/ple_formats.py inspect <file>...` shows a file as a program reads it -- \
whether a .dxf opens and which layers its entities sit on, an .ifc's schema, units, classes and spatial tree \
(IfcProject > IfcSite > IfcBuilding > IfcBuildingStorey, with what each holds), an .xlsx's sheets, header rows, \
formulas and error values, a .docx's headings, a .json's keys, whether a .py compiles, and each of these inside a \
.zip."""
FORMATS_WORK = FORMATS_NOTE + """ Run it on every deliverable you write and fix what it shows. Where the task \
gives a template for a file, start that file from it -- `python3 /tmp/ple_formats.py start <template> <output>` \
-- and fill it in, keeping its layer names, sheet names, headers and keys; put each drawing entity on the layer \
the template or task names for it."""

VERIFIER = """You check an engineer's work on a task in a Linux container. You get the task, the plan, and the \
engineer's summary of what was delivered. Open every deliverable with your tools (bash starts in {workdir}) and check \
it against the task: the path, the format, the entry paths inside an archive, every part the task asks for, and the key numbers, recomputed. \
Where the files do not settle something a deliverable relies on, or two files differ on it, check the deliverable \
says so instead of filling it in from another source or an assumed figure. Check too that it states each line \
of the plan's `## Source conditions` and names each of its `## Source discrepancies` that bears on its \
conclusions. Do not \
create or change any file. If everything holds, reply with the single word PASS and nothing else. Otherwise reply \
with a numbered list of the gaps, each specific enough to fix."""

GATE = """You turn an engineering task into a mechanical acceptance check that runs before the \
delivery is accepted. The task and a plan follow; an engineer has already produced the files. Open the \
deliverables with your tools (bash starts in {workdir}), but do not create or change any file under the \
task folders (scratch files may live in /tmp). Reply with a single Python 3 script in one fenced code \
block and nothing else. The script runs as `python3` from {workdir}, not from a task folder, so it \
names every file by its absolute path (the task's own paths where it gives them). It may read any task \
file, write only under /tmp, import only the standard library and modules you have checked import there \
(`python3 -c 'import openpyxl'`), prints one line per hard requirement the task states -- `PASS <id>` when it \
holds, `FAIL <id>: <what is wrong, and in which file and row>` when it does not -- cheapest checks first, \
and exits 0 either way. Cover every mechanically checkable requirement: each required file at its exact \
path (inside an archive, at its exact entry path, top level unless the task says otherwise), table headers, column names and column order, value formats such as drawing-number and \
revision-suffix rules, row and sheet ordering, required sections and counts; where the task gives \
templates, every key, sheet name, header and layer the template holds, checked in the deliverable one \
line each. Then cover every ask: break \
the task's request into atomic asks -- each question it poses, each quantity, comparison or statement it \
asks for, each format rule (units, decimals) -- splitting a sentence that asks several things into one \
ask per thing, and give each its own check `Q<n>` that quotes the ask's words. A `Q` check passes only \
when the deliverable states the specific answer -- the value with its unit and the precision the task \
sets, the yes or no conclusion, the named item -- never because a heading or a section on the topic \
exists. Where an ask says every, each or all, or points at a list the files hold (the conditions a basis \
sets, the entries that differ, what a scope covers and what it does not), the script enumerates that \
list from the source files and checks each member on its own line. Where a cited source states a \
condition, inclusion, exclusion or limit that bears on an answer, check the deliverable says it; where \
the message lists source conditions to check, give each line its own check under its `S<n>` id that quotes \
the line and passes only when the deliverable states its value, edition, date or named item; likewise each \
listed source discrepancy under its `D<n>` id, passing only when the deliverable names both values. A check names an expected value only when the script computed it \
that way; otherwise it checks that an answer is stated. Read Office files and PDFs as what they are, never with open() in text mode: a \
.docx's text from `word/document.xml` (zipfile, tags stripped, table cells kept), an .xlsx through \
openpyxl when it imports, a .pdf through `pdftotext` when present. Recompute, never reread: \
the engineer may leave `/tmp/ple_ledger.tsv` with one row per derived figure (id, deliverable path, \
value, source files, formula). If it exists your script must read every row and recompute each value \
from its source files -- inputs read fresh, units converted in the code -- printing `PASS <id>` only \
when the recomputed value matches what the deliverables state, else `FAIL <id>: stated <X> but \
recomputed <Y> from <source>`; key derived figures stated without a ledger row get the same \
treatment. A ledger figure obtained by counting or enumerating records -- a count, a list, a \
sum over matched rows -- must not be checked against only the records the ledger cites: \
re-enumerate the matching population from the source yourself, recompute from that population, \
and print `FAIL C<id>: ledger counts <N> but the source holds <M> -- <the missed or extra \
records>` when they differ. Check `/tmp/ple_assumptions.tsv` too if present: for each recorded \
judgement verify its \
citation actually says that in the source, and for each recorded duty or accepted fact verify the \
deliverable states it -- `FAIL A<id>: <duty or choice, with its source citation> is not stated or \
not supported` names the file at fault. Never credit a figure for appearing in two files. Leave \
purely stylistic preferences out."""


def tool(name, description, **params):
  """Builds an OpenAI function-tool definition dictionary.

  Args:
    name: Tool function name.
    description: Human-readable tool description.
    **params: Parameter names mapped to their JSON Schema type strings.

  Returns:
    An OpenAI function-tool specification dictionary.
  """
  return {
      "type": "function",
      "function": {
          "name": name,
          "description": description,
          "parameters": {
              "type": "object",
              "properties": {k: {"type": v} for k, v in params.items()},
              "required": list(params),
          },
      },
  }


TOOLS = [
    tool(
        "bash",
        "Run a bash command (120 s limit) and return its exit code and output.",
        command="string",
    ),
    tool("read_file", "Read a text file.", path="string"),
    tool(
        "write_file",
        "Create or overwrite a file; parent folders are created.",
        path="string",
        content="string",
    ),
]
READ_ONLY = TOOLS[:2]
# Added for every role only when the task's message names MCP servers. A task
# server's catalog can hold hundreds of tools (~500 KB), so the model
# discovers tools through `mcp_list` instead of the full catalog being inlined
# into every model call.
MCP_TOOLS = [
    tool(
        "mcp_list",
        "List one of this task's MCP servers' tools: their names,"
        " descriptions and argument schemas. Call it before mcp_call.",
        server="string",
    ),
    tool(
        "mcp_call",
        "Run one of this task's MCP servers' tools. `tool` must be a name"
        " returned by mcp_list and `args_json` a JSON object holding that"
        " tool's arguments.",
        server="string",
        tool="string",
        args_json="string",
    ),
]


def clip(text):
  """Truncates `text` in the middle if it exceeds `RESULT_CHARS` characters.

  Args:
    text: Tool output string to clip.

  Returns:
    The original string if within `RESULT_CHARS`, or a middle-truncated string.
  """
  if len(text) <= RESULT_CHARS:
    return text
  half = RESULT_CHARS // 2
  return (
      f"{text[:half]}\n[... {len(text) - RESULT_CHARS} characters cut"
      f" ...]\n{text[-half:]}"
  )


def marked(messages):
  """Returns the messages a model call sends.

  For Claude, this is a copy whose system prompt and newest message carry
  `cache_control`. The stored conversation stays as it is, so each turn marks
  its own newest message.

  Args:
    messages: The conversation so far, in OpenAI chat format.

  Returns:
    `messages` itself for other models, or the marked copy for Claude.
  """
  if not CACHE_MARK:
    return messages
  out = list(messages)
  for i in {0, len(out) - 1}:
    m, content = out[i], out[i].get("content")
    if isinstance(content, str) and content:
      out[i] = {
          **m,
          "content": [{
              "type": "text",
              "text": content,
              "cache_control": {"type": "ephemeral"},
          }],
      }
    else:
      out[i] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


async def run_tool(session, fn):
  """Executes a single tool call in the task container and returns its output.

  Rewrites `fn["arguments"]` as canonical JSON (or `"{}"` if invalid) so the
  conversation history remains valid for strict endpoints. Any tool failure is
  returned as an error string for the model.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    fn: Function-call dictionary containing `name` and `arguments`.

  Returns:
    The clipped tool output or error string to send back to the model.
  """
  name = fn["name"]
  try:
    args = json.loads(fn["arguments"] or "{}")
    if not isinstance(args, dict):
      raise TypeError("not a JSON object")
    fn["arguments"] = json.dumps(args, allow_nan=False)
  except (TypeError, ValueError) as exc:
    fn["arguments"] = "{}"
    return (
        f"error: the arguments are not a JSON object ({exc}); send the call"
        " again"
    )
  try:
    if name == "bash":
      result = await session.exec(args["command"])
      return clip(f"exit code {result['exit_code']}\n{result['output']}")
    if name == "read_file":
      return clip(
          (await session.read_file(args["path"])).decode("utf-8", "replace")
      )
    if name == "write_file":
      return (
          f"wrote {await session.write_file(args['path'], args['content'])}"
          f" bytes to {args['path']}"
      )
    if name == "mcp_list":
      tools = _mcp_tools.get(args["server"])
      if tools is None:
        return f"error: no MCP server named {args['server']}{_known()}"
      return clip(
          "\n".join(
              f"- {t['name']}: {t['description'][:200]} | arguments:"
              f" {json.dumps(t['inputSchema'], separators=(',', ':'))[:400]}"
              for t in tools
          )
      )
    if name == "mcp_call":
      client = _mcp.get(args["server"])
      if client is None:
        return f"error: no MCP server named {args['server']}{_known()}"
      try:
        tool_args = json.loads(args["args_json"] or "{}")
      except ValueError as exc:
        return (
            f"error: args_json is not a JSON object ({exc}); send the call"
            " again"
        )
      if not isinstance(tool_args, dict):
        return "error: args_json is not a JSON object; send the call again"
      return clip(
          json.dumps(
              await client.call_tool(args["tool"], tool_args),
              ensure_ascii=False,
          )
      )
    return f"error: there is no tool named {name}"
  # ValueError: content with an unpaired surrogate
  except (
      taskbridge.TaskError,
      taskbridge.MCPError,
      KeyError,
      ValueError,
  ) as exc:
    return f"error: {type(exc).__name__}: {exc}"


async def recover(session, messages, exc, waits, until):
  """Handles a failed model call and returns whether to retry.

  On a 400 context-overflow error, shortens the oldest tool results. On a rate
  limit, server error, or connection drop, sleeps for the next interval in
  `RETRY_WAITS` (capped at the step's wrap-up deadline). Errors are logged
  rather than added to the conversation.

  Args:
    session: Active `taskbridge.Session` for the task.
    messages: The conversation, shortened in place when the context is full.
    exc: The `openai.APIError` the call raised.
    waits: Iterator over the remaining intervals in `RETRY_WAITS`.
    until: Seconds before the time limit at which the step wraps up.

  Returns:
    `True` to retry the call, `False` to re-raise.
  """
  status = getattr(exc, "status_code", None)  # None: no HTTP answer
  if status == 400 and CONTEXT_FULL.search(str(exc)):
    await learn_window(session, ctx_used(messages))
    return await shorten(session, messages)
  wait = next(waits, None)
  if wait is None or not (
      status is None or status in (408, 409, 429) or status >= 500
  ):
    return False
  left = session.time_left()
  if left is not None and left > until:
    wait = min(wait, left - until)
  await session.log(
      safe(f"model call failed ({str(exc)[:200]}); again in {wait:.0f} s")
  )
  await asyncio.sleep(wait)
  return True


def est_tokens(messages):
  """Estimates how many prompt tokens `messages` will take (chars / 4).

  A rough estimate; its only job is deciding when to shorten the
  conversation before sending it.

  Args:
    messages: The conversation so far, in OpenAI chat format.

  Returns:
    The estimated prompt token count.
  """
  sent = [{k: m[k] for k in SENT_KEYS if k in m} for m in messages]
  return len(json.dumps(sent, ensure_ascii=False)) // 4


def ctx_used(messages):
  """Estimates the real prompt tokens of `messages`: chars/4, calibrated.

  After a call of this conversation: the real prompt tokens that call
  reported (`CTX_SEEN`) plus chars/4 of what was added or cut since, scaled
  by that call's real-to-estimate ratio. On its
  first call: `est_tokens` scaled by `CTX_RATIO`, the real-to-estimate
  ratio of the last reply in any conversation (it also absorbs the tool
  definitions, which est_tokens does not see). Before any reply, chars/4.

  Args:
    messages: The conversation so far, in OpenAI chat format.

  Returns:
    The estimated prompt token count in the endpoint's own tokens.
  """
  est = est_tokens(messages)
  last = CTX_SEEN.get(id(messages))
  if last:
    seen, sent = last
    return max(0, int(seen + (est - sent) * seen / sent))
  return int(est * CTX_RATIO) if CTX_RATIO else est


async def window_probe(session):
  """Asks the model endpoint once what context window it actually serves.

  LiteLLM-style proxies and most providers announce the window on
  `/v1/models` (`max_model_len`, `max_context_length` or `context_length`).
  Learning it lets the proactive budget match the endpoint that is really
  wired up -- the local stand-in during development, the declared model
  on the evaluation server -- without pinning either constant into the
  entry. A failure leaves the budget off; the reactive post-400 cut is
  the backstop either way.

  Args:
    session: Active `taskbridge.Session` for the task.
  """
  global CONTEXT_TOKENS
  try:
    listed = await asyncio.wait_for(client.models.list(), timeout=30)
  except Exception as exc:  # endpoint may not expose /v1/models at all
    await session.log(
        f"context window: probe failed ({type(exc).__name__});"
        " reactive path only"
    )
    return
  wins = {}
  for m in getattr(listed, "data", None) or []:
    fields = m.model_dump() if hasattr(m, "model_dump") else {}
    win = next(
        (fields[k] for k in
         ("max_model_len", "max_context_length", "context_length")
         if isinstance(fields.get(k), int) and fields[k] > 0),
        0,
    )
    if win:
      wins[str(getattr(m, "id", ""))] = win
  if not wins:
    await session.log(
        "context window: not announced by the endpoint;"
        " reactive path only"
    )
    return
  win = wins.get(MODEL) or min(wins.values())
  CONTEXT_TOKENS = win
  await session.log(
      f"context window: {win} tokens (announced by the endpoint)"
  )


async def learn_window(session, seen, how="an overflow"):
  """Takes the size of a conversation that hit the window as the window.

  Two signals reach here, both in the endpoint's own tokens. A refused
  prompt (400): the window is at most `ctx_used` of what was sent. A reply
  the server stopped at the window rather than at the reply budget (Ollama
  answers 200, `finish_reason` "length", fewer tokens than asked): the
  window is that reply's prompt plus completion tokens, exactly. Keeping it
  as `CONTEXT_TOKENS` arms the proactive budget for the rest of the task,
  so one hit per serve process replaces one per step (and per refilled
  context). A known window is only ever lowered: a hit under it means the
  estimate ran low.

  Args:
    session: Active `taskbridge.Session` for the task.
    seen: Tokens of the conversation that hit the window.
    how: What hit the window, for the log line.
  """
  global CONTEXT_TOKENS
  if CONTEXT_TOKENS and seen >= CONTEXT_TOKENS:
    return
  CONTEXT_TOKENS = seen
  await session.log(f"context window: learned {seen} tokens from {how}")


def cut_args(arguments):
  """Shortens each long string in a tool call's JSON arguments.

  Args:
    arguments: The call's `function.arguments` JSON text.

  Returns:
    The arguments with every string over `CUT_KEEP` characters cut to
    `CUT_KEEP`, still valid JSON; unchanged when they are not a JSON object.
  """
  try:
    args = json.loads(arguments)
  except ValueError:
    return arguments
  if not isinstance(args, dict):
    return arguments
  note = "\n[... cut to save context; already run]"
  for key, value in args.items():
    if isinstance(value, str) and len(value) > CUT_KEEP:
      args[key] = value[:CUT_KEEP] + note
  return json.dumps(args, ensure_ascii=False)


def cuttable(message):
  """Whether `shorten` can make `message` shorter.

  Args:
    message: One chat message.

  Returns:
    True for a tool result over 2 * `CUT_KEEP` characters, or an assistant
    turn with a tool call whose arguments `cut_args` shortens by that much.
  """
  if message["role"] == "tool":
    return len(message["content"]) > 2 * CUT_KEEP
  calls = message.get("tool_calls") or ()
  return any(
      len(a) - len(cut_args(a)) > CUT_KEEP
      for a in (c["function"]["arguments"] for c in calls)
  )


async def shorten(session, messages, tag="context full"):
  """Cuts the older half of long tool results and tool-call arguments.

  A tool result keeps its first `CUT_KEEP` characters; a tool call keeps
  each argument string's first `CUT_KEEP` (the call already ran, and file
  contents written through a call fill a 64K window as fast as results do,
  EXP-027). Repeated calls cut progressively newer messages. Claude's
  thinking blocks are kept intact because each block's signature is
  self-contained and Claude rejects tool loops if the latest assistant turn
  loses its thinking block.

  Args:
    session: Active `taskbridge.Session` for the task.
    messages: The conversation, modified in place.
    tag: Log line prefix naming the trigger ("context full" after a 400,
      "context budget" before a call that would not fit).

  Returns:
    Whether anything was cut.
  """
  long = [n for n, m in enumerate(messages) if cuttable(m)]
  if not long:
    return False
  cut = long[: max(1, len(long) // 2)]
  for n in cut:
    m = messages[n]
    if m["role"] == "tool":
      m["content"] = (
          m["content"][:CUT_KEEP]
          + "\n[... cut to save context; run the tool again if needed]"
      )
      continue
    for call in m["tool_calls"]:
      call["function"]["arguments"] = cut_args(call["function"]["arguments"])
  await session.log(f"{tag}: cut {len(cut)} old tool results")
  return True


def unfinished(text, final):
  """Whether a reply without a tool call only announces work still to do.

  Args:
    text: The reply's content.
    final: Whether the step's answer is the worker's summary, where a "Next
      steps" list means the deliverables are not done yet.

  Returns:
    True for a short reply opening with an intent ("I will...", "Let
    me..."), or a final summary with a "Next steps" heading.
  """
  if INTENT.match(text) and len(text) < INTENT_CHARS:
    return True
  return final and bool(NEXT_STEPS.search(text))


# a fenced code block; the closing fence is a line of its own, so a script
# that checks Markdown for "```" is not cut at that string (EXP-028 #2: four
# gate scripts lost to `startswith('```json')` and the like)
GATE_FENCE = re.compile(
    r"```(?:[Pp]ython\d*)?[^\S\n]*\n(.*?)^[^\S\n]*```[^\S\n]*$", re.S | re.M
)


def gate_body(reply):
  """Returns the gate reply's script source and where it came from.

  Args:
    reply: The gate agent's final text.

  Returns:
    `(body, where)`: the first fenced code block, or the whole reply when
    it has none, stripped; `where` says which, for the log.
  """
  found = GATE_FENCE.search(reply)
  if found:
    return found.group(1).strip(), "code block"
  return reply.strip(), "no code block, whole reply"


def gate_script(reply):
  """Extracts the gate agent's Python acceptance check from its reply.

  Takes the first fenced code block, or the whole reply when untagged.
  The source is accepted only if it compiles and is a sane size, so the
  harness never writes a truncated or prose answer into the container.

  Args:
    reply: The gate agent's final text.

  Returns:
    The script source, or None when no usable script was produced.
  """
  body, _ = gate_body(reply)
  if not body or len(body) > GATE_SCRIPT_CHARS:
    return None
  try:
    compile(body, "ple_gate", "exec")
  except (SyntaxError, ValueError):
    return None
  return body


def gate_why(reply):
  """Says why `gate_script` found no usable script in `reply` (for the log).

  Args:
    reply: The gate agent's final text.

  Returns:
    A short reason: an empty reply, its size, or the syntax error.
  """
  body, where = gate_body(reply)
  if not body:
    return "empty reply"
  if len(body) > GATE_SCRIPT_CHARS:
    return f"{where}: {len(body)} chars, over {GATE_SCRIPT_CHARS}"
  try:
    compile(body, "ple_gate", "exec")
  except SyntaxError as exc:
    lines = body.splitlines()
    n = exc.lineno or 0
    line = lines[n - 1].strip()[:120] if 0 < n <= len(lines) else ""
    return f"{where}: SyntaxError {exc.msg} at line {n}: {line!r}"
  except ValueError as exc:
    return f"{where}: ValueError {str(exc)[:120]}"
  return "ok"


async def guard(session, mode, snap="", tag="check guard"):
  """Snapshots the workdir ("save") or undoes changes since then ("restore").

  Skipped when the workdir is the container root. A guard that fails is
  logged and never stops the run.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    mode: "save" before the check roles run, "restore" after them (only
      after a save that succeeded).
    snap: Snapshot path without extension; empty for the check guard's own.
    tag: What the log lines start with.

  Returns:
    Whether the command ran and exited 0.
  """
  root = session.workdir.rstrip("/")
  if not root:
    return False
  env = f"PLE_GUARD_SNAP={shlex.quote(snap)} " if snap else ""
  try:
    if mode == "save":
      await session.write_file(GUARD_PATH, GUARD)
    result = await session.exec(
        f"{env}python3 {GUARD_PATH} {shlex.quote(root)} {mode}"
        f" {GUARD_FILE_MB} {GUARD_TOTAL_MB}",
        timeout_sec=300,
    )
  except taskbridge.TaskError as exc:
    await session.log(safe(f"{tag}: {mode} failed ({str(exc)[:200]})"))
    return False
  out = (result["output"] or "").strip()
  if out:
    await session.log(safe(f"{tag}: {out[:600]}"))
  return result.get("exit_code") == 0


async def deliverable_sizes(session, named):
  """Returns `{path: bytes}` for the deliverables as they are now.

  Covers the named files and every file in an output, outputs, submission or
  deliverables folder under the working directory (templates aside), as
  `format_gaps` does. A listing that cannot run returns None.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    named: Absolute paths from `named_files`.
  """
  outs = " -o ".join(f"-ipath '*/{d}/*'" for d in OUT_DIRS)
  parts = [
      f"find {shlex.quote(session.workdir)} -maxdepth 6 -type f \\( {outs} \\)"
      " -not -ipath '*/template*' -printf '%s\\t%p\\n'"
  ]
  if named:
    parts.insert(0, "find " + " ".join(shlex.quote(p) for p in named)
                 + " -maxdepth 0 -type f -printf '%s\\t%p\\n'")
  try:
    result = await session.exec(
        "{ " + "; ".join(parts) + "; } 2>/dev/null | head -n 2000",
        timeout_sec=120,
    )
  except taskbridge.TaskError:
    return None
  sizes = {}
  for line in (result.get("output") or "").splitlines():
    size, _, path = line.partition("\t")
    if size.isdigit() and path:
      sizes[path] = int(size)
  return sizes


def named_scripts(task):
  """Returns the .py file names `task` mentions (`output/solution.py` ->
  `solution.py`), in order, without repeats."""
  return list(dict.fromkeys(NAMED_SCRIPT.findall(task)))[:MAX_NAMED]


def named_files(task):
  """Returns the absolute file paths `task` names, in order, without repeats.

  Args:
    task: The task instruction.

  Returns:
    Up to `MAX_NAMED` paths such as `/filesystem/out/report.docx`.
  """
  return list(dict.fromkeys(NAMED_FILE.findall(task)))[:MAX_NAMED]


async def missing_files(session, paths):
  """Finds which of `paths` are missing, empty, or do not open as their type.

  Runs `FILES_CHECK` in the task container; where python3 itself fails, falls
  back to `test -s`. A check that cannot run at all is logged and reports
  nothing wrong, so it never stops the run.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    paths: Absolute paths from `named_files`.

  Returns:
    `{path: what is wrong}` for the paths at fault, in `paths` order.
  """
  if not paths:
    return {}
  quoted = " ".join(shlex.quote(p) for p in paths)
  try:
    await session.write_file(FILES_PATH, FILES_CHECK)
    result = await session.exec(f"python3 {FILES_PATH} {quoted}")
    if result.get("exit_code") != 0:
      result = await session.exec(
          f': ple_deliverables; for p in {quoted}; do [ -s "$p" ] ||'
          ' printf "%s\\tdoes not exist or is empty\\n" "$p"; done'
      )
  except taskbridge.TaskError as exc:
    await session.log(
        safe(f"deliverables: check failed ({str(exc)[:200]})")
    )
    return {}
  found = dict(
      line.split("\t", 1) for line in (result["output"] or "").splitlines()
      if "\t" in line
  )
  return {p: found[p] for p in paths if p in found}


async def install_formats(session):
  """Writes `FORMATS_TOOL` into the task container.

  Args:
    session: Active `taskbridge.Session` connected to the task container.

  Returns:
    True when the helper is in place; a failed write is logged and the run
    goes on without it.
  """
  try:
    await session.write_file(FORMATS_PATH, FORMATS_TOOL)
  except taskbridge.TaskError as exc:
    await session.log(safe(f"formats: helper not written ({str(exc)[:200]})"))
    return False
  await session.log(f"formats: helper ready at {FORMATS_PATH}")
  return True


# EXP-046: the worker ran inspect 32 times on data-center's model.ifc, saw
# "IFCPROJECT #1 has 10, IFC4 has 9" seven times and never changed it; on
# mep-routing it never inspected the IFC its script made. The harness runs
# inspect itself each round and sends what blocks a grader's parse or schema
# gate as `FAIL FORMAT` lines, which every fix round receives.
FORMAT_FAULT = (
    "SYNTAX:", "SCHEMA:", "UNDEFINED references", "NOT IN THE TREE",
    "NO IfcProject", "NO DATA entities", "DOES NOT READ",
    "GEOMETRY NOT ATTACHED", "NO GEOMETRY:",
)
FORMAT_NOTE = (
    "\n\nLines marked FAIL FORMAT come from `python3 /tmp/ple_formats.py"
    " inspect <file>`: fix the file (or the script that writes it), then run"
    " inspect on it again until those lines are gone."
)
BLANK_NOTE = (
    "\n\nLines marked FAIL BLANK come from the harness's own check: those"
    " deliverables hold only their structure -- a header row, keys with empty"
    " values, headings or a placeholder sentence -- and none of the results"
    " the task asks for. Do the task's work for each one now: read the task's"
    " files, work out each item and value with code, and write them in as"
    " rows, values or text. Keep the header, keys and headings as they are"
    " and do not delete or rename the file: changing them does not close"
    " these lines. Only if the task's files truly hold no entry for a file"
    " (for example a register with nothing to list), leave it without rows"
    " and state, in the report deliverable and in your summary, why it is"
    " empty and which files you checked."
)
# EXP-050 mep-routing: five fix rounds got the same FAIL FORMAT (IfcPropertySet
# with no GlobalId and one property where a list goes) because the worker
# built property sets with `create_entity`; EXP-049 called API functions that
# do not exist. Each hint is a generic IFC4 fact matched on the FAIL FORMAT
# lines of an .ifc file, sent with at most IFC_HINT_SENDS fix rounds. The
# ifcopenshell 0.8 calls were run together and validate with 0 violations.
IFC_HINT_SENDS = 2
IFC_HINT_HEAD = (
    "\n\nHow to write what these IFC lines ask for (ifcopenshell 0.8; check"
    " `python3 -c 'import ifcopenshell'` first -- without it, write the STEP"
    " text as shown). `import ifcopenshell.api` alone does not load the"
    " modules below; import each one: `import ifcopenshell, ifcopenshell.guid,"
    " ifcopenshell.api.root, ifcopenshell.api.unit, ifcopenshell.api.context,"
    " ifcopenshell.api.aggregate, ifcopenshell.api.spatial,"
    " ifcopenshell.api.geometry, ifcopenshell.api.pset`."
)
IFC_HINTS = (
    (re.compile(r"IfcPropertySet|HasProperties", re.I),
     "- Property sets: `pset = ifcopenshell.api.pset.add_pset(model,"
     " product=element, name='Pset_Name')` then"
     " `ifcopenshell.api.pset.edit_pset(model, pset=pset,"
     " properties={'Key': value})`; this makes the GlobalId, the property"
     " list and the IfcRelDefinesByProperties link. STEP:"
     " `#9=IFCPROPERTYSET('<22-char GlobalId>',$,'Pset_Name',$,(#7,#8));`"
     " -- HasProperties is a list even with one property."),
    (re.compile(r"USERDEFINED|CorrectPredefinedType", re.I),
     "- PredefinedType USERDEFINED needs the name of the kind: set"
     " `element.ObjectType = 'Rack'` on an occurrence (STEP: 5th argument,"
     " e.g. `IFCFURNITURE('<GlobalId>',$,'R1',$,'Rack',#20,#30,$,"
     ".USERDEFINED.)`) or `type_obj.ElementType = 'Rack'` on a type object"
     " (9th argument); or use a listed enum value instead of USERDEFINED."),
    (re.compile(r"GlobalId|OwnerHistory", re.I),
     "- Products, spatial elements, relationships and property sets need a"
     " unique 22-character GlobalId: create them with"
     " `ifcopenshell.api.root.create_entity(model, ifc_class='IfcDuctSegment',"
     " name='D1')`, or pass `GlobalId=ifcopenshell.guid.new()` to"
     " `model.create_entity`. Without ifcopenshell: `'0' + ''.join(random"
     ".choice('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
     "_$') for _ in range(21))` (first character 0-3), one per entity."),
    (re.compile(r"written as integers", re.I),
     "- STEP REAL values need a decimal point: `IFCCARTESIANPOINT((170.,190.,"
     "0.))`, `IFCDIRECTION((0.,0.,1.))`; when formatting numbers in Python use"
     " `repr(float(x))` or `'%.6f' % x`, never `str(int)`."),
    (re.compile(r"not optional|wrong argument count", re.I),
     "- `model.create_entity('IfcCircleProfileDef', ProfileType='AREA',"
     " Radius=0.2)` takes IFC attribute names (PascalCase; a wrong name raises)"
     " and every attribute that is not optional must be set. List them:"
     " `[(a.name(), a.optional()) for a in ifcopenshell.ifcopenshell_wrapper"
     ".schema_by_name('IFC4').declaration_by_name('IfcCircleProfileDef')"
     ".all_attributes()]`. In STEP each class takes exactly its attribute"
     " count; write `$` for an unset optional one."),
    (re.compile(r"UnitsInContext|IfcUnitAssignment|IfcSIUnit|no_length_unit|"
                r"RepresentationContext", re.I),
     "- Project setup: `project = ifcopenshell.api.root.create_entity(model,"
     " ifc_class='IfcProject', name='P')`, `ifcopenshell.api.unit.assign_unit"
     "(model)` (millimetre, m2, m3), `ctx = ifcopenshell.api.context"
     ".add_context(model, context_type='Model')` and `body = ifcopenshell.api"
     ".context.add_context(model, context_type='Model', context_identifier="
     "'Body', target_view='MODEL_VIEW', parent=ctx)`."),
    (re.compile(r"NOT IN THE TREE|NO IfcProject|RelatedObjects|"
                r"RelatedElements", re.I),
     "- Spatial tree: `ifcopenshell.api.aggregate.assign_object(model,"
     " products=[site], relating_object=project)` (likewise building in site,"
     " storey in building) and `ifcopenshell.api.spatial.assign_container"
     "(model, products=[element], relating_structure=storey)`."),
    (re.compile(r"GEOMETRY NOT ATTACHED|NO GEOMETRY|IfcAxis2Placement|"
                r"IfcProfileDef|Representation|ObjectPlacement", re.I),
     "- Geometry: `ifcopenshell.api.geometry.edit_object_placement(model,"
     " product=element, matrix=m4x4)` (numpy 4x4, metres), then `rep ="
     " ifcopenshell.api.geometry.add_profile_representation(model,"
     " context=body, profile=profile, depth=length)` and"
     " `ifcopenshell.api.geometry.assign_representation(model,"
     " product=element, representation=rep)`. A product with a shape needs an"
     " ObjectPlacement (STEP: 6th argument, e.g. `#40=IFCLOCALPLACEMENT($,#9);`"
     " referenced from it), and its Representation (7th argument) is an"
     " `IFCPRODUCTDEFINITIONSHAPE($,$,(#shape))` that lists the"
     " IFCSHAPEREPRESENTATION, never the shape itself."),
    (re.compile(r"must be # and a number", re.I),
     "- STEP references are `#` and a number (`#12`), never a name like"
     " `#id_context`: number every entity with a counter as you write it and"
     " keep those numbers in a dict to refer back."),
)


def ifc_hints(verdict, sent):
  """Picks the IFC hints that the verdict's FAIL FORMAT lines call for.

  Args:
    verdict: The gap lines sent to this fix round.
    sent: Hint index -> times sent so far; updated in place.

  Returns:
    `IFC_HINT_HEAD` and the matching hints, or "" when none is left to send.
  """
  lines = "\n".join(
      ln for ln in verdict.splitlines()
      if ln.startswith("FAIL FORMAT:") and ".ifc" in ln.lower()
  )
  if not lines:
    return ""
  picked = []
  for i, (pattern, hint) in enumerate(IFC_HINTS):
    if pattern.search(lines) and sent.get(i, 0) < IFC_HINT_SENDS:
      sent[i] = sent.get(i, 0) + 1
      picked.append(hint)
  return IFC_HINT_HEAD + "\n" + "\n".join(picked) if picked else ""


def format_lines(output):
  """Turns `inspect` output into `FAIL FORMAT: <file>: <fault>` lines.

  Args:
    output: What `ple_formats.py inspect` printed for one or more files.

  Returns:
    The fault lines, in order and without repeats; a validator's summary
    line carries its most common violations.
  """
  gaps, kinds, base, here, last = [], {}, "", "", None
  for raw in output.splitlines():
    text = raw.strip()
    if not text:
      continue
    if not raw.startswith(" "):  # a file's header line: its path
      base = here = text
      last = None
    elif text.startswith("in the zip:"):
      here = f"{base}!{text[len('in the zip:'):].strip()}"
      last = None
    elif last is not None and re.match(r"\d+x ", text):
      kinds.setdefault(last, [])
      if len(kinds[last]) < 4:  # e.g. "3x Attribute not optional ..."
        kinds[last].append(text)
    elif (text.startswith(FORMAT_FAULT) or "validate: DOES NOT OPEN" in text
          or "SCHEMA VIOLATIONS" in text or "ERROR values" in text):
      gaps.append(f"FAIL FORMAT: {here}: {text}")
      last = len(gaps) - 1 if "SCHEMA VIOLATIONS" in text else None
  done = [
      g + (f" ({'; '.join(kinds[i])})" if i in kinds else "")
      for i, g in enumerate(gaps)
  ]
  return list(dict.fromkeys(g[:500] for g in done))


async def format_gaps(session, named, scripts=()):
  """Runs `inspect` on the deliverables and the models beside them.

  Covers each named file (a zip's files too), every .ifc or .dxf in a named
  file's folder (EXP-046 mep-routing: the named file was the script, the IFC
  it wrote sat beside it), and every .ifc or .dxf, and each .py the task
  names, in an output, outputs, submission or deliverables folder under the
  working directory (EXP-047: tasks that name `submission/model.ifc` or
  `output/solution.py` without a leading slash left `named` empty and the
  check never ran; EXP-070 mep-routing-offset: the last fix round left
  `output/solution.py` with a syntax error, which no check saw and the grader
  ran). Only named scripts: EXP-072 offset wrote `solution.py_part1.py`...
  fragments beside the script, which do not compile alone, and two fix
  rounds went to them. A check that cannot run reports nothing.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    named: Absolute paths from `named_files`.
    scripts: File names from `named_scripts`.

  Returns:
    `FAIL FORMAT` lines from `format_lines`.
  """
  models = "\\( -iname '*.ifc' -o -iname '*.dxf' \\)"
  written = "\\( -iname '*.ifc' -o -iname '*.dxf'" + "".join(
      f" -o -name {shlex.quote(n)}" for n in scripts) + " \\)"
  parts = []
  if named:
    parts.append("printf '%s\\n' " + " ".join(shlex.quote(p) for p in named))
    dirs = " ".join(shlex.quote(d) for d in dict.fromkeys(
        os.path.dirname(p) for p in named))
    parts.append(f"find {dirs} -maxdepth 1 -type f {models}")
  outs = " -o ".join(f"-ipath '*/{d}/*'" for d in OUT_DIRS)
  parts.append(
      f"find {shlex.quote(session.workdir)} -maxdepth 6 -type f {written}"
      f" \\( {outs} \\) -not -ipath '*/template*'"
  )
  try:
    result = await session.exec(
        "{ " + "; ".join(parts) + "; } 2>/dev/null | awk 'NF && !s[$0]++'"
        f" | head -n 40 | xargs -r -d '\\n' python3 {FORMATS_PATH} inspect",
        timeout_sec=300,
    )
  except taskbridge.TaskError as exc:
    await session.log(safe(f"format check: failed ({str(exc)[:200]})"))
    return []
  return format_lines(result.get("output") or "")


async def template_gaps(session, named):
  """Compares the deliverables with the task's templates (`TEMPLATE_CHECK`).

  A check that cannot run is logged and reports nothing, so it never stops
  the run.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    named: Absolute paths from `named_files`; when given, only deliverables
      in their folders (or inside a zip there) are compared.

  Returns:
    `(templates, matched, gaps)`: how many templates were found, how many
    deliverables matched one, and a `FAIL TEMPLATE: <file> <what>` line per
    gap.
  """
  try:
    await session.write_file(TEMPLATE_PATH, TEMPLATE_CHECK)
    result = await session.exec(
        f"python3 {TEMPLATE_PATH} {shlex.quote(session.workdir)} "
        + " ".join(shlex.quote(p) for p in named)
    )
  except taskbridge.TaskError as exc:
    await session.log(safe(f"templates: check failed ({str(exc)[:200]})"))
    return 0, 0, []
  out = (result["output"] or "").splitlines()
  head = re.match(r"#templates (\d+) matched (\d+)", out[0]) if out else None
  if not head:
    if result.get("exit_code") != 0:
      await session.log(safe(
          f"templates: check did not run ({' '.join(out[-2:])[:200]})"
      ))
    return 0, 0, []
  gaps = [
      "FAIL TEMPLATE: " + " ".join(line.split("\t", 1))
      for line in out[1:] if "\t" in line
  ]
  return int(head.group(1)), int(head.group(2)), gaps


async def blank_gaps(session, named):
  """Finds deliverables that hold only their structure (`BLANK_CHECK`).

  A check that cannot run is logged and reports nothing, so it never stops
  the run.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    named: Absolute paths from `named_files`; with none, the files under an
      output folder are checked instead.

  Returns:
    `(checked, total, found)`: how many files were looked at, how many are
    blank, and a `(file, kind, why)` per blank file listed (at most 40);
    `(0, None, None)` when the check did not run.
  """
  try:
    await session.write_file(BLANK_PATH, BLANK_CHECK)
    result = await session.exec(
        f"python3 {BLANK_PATH} {shlex.quote(session.workdir)} "
        + " ".join(shlex.quote(p) for p in named)
    )
  except taskbridge.TaskError as exc:
    await session.log(safe(f"blank check: did not run ({str(exc)[:200]})"))
    return 0, None, None
  out = (result["output"] or "").splitlines()
  head = re.match(r"#blank (\d+) checked (\d+)", out[0]) if out else None
  if not head:
    await session.log(safe(
        f"blank check: did not run ({' '.join(out[-2:])[:200]})"
    ))
    return 0, None, None
  found = []
  for line in out[1:]:
    parts = line.split("\t")
    if len(parts) == 3 and parts[0]:
      found.append((parts[0], parts[1], parts[2]))
  return int(head.group(2)), int(head.group(1)), found


async def gate_run(session, script):
  """Runs the gate check inside the task container and reads its verdict.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    script: Python source of the gate check.

  Returns:
    `(verdict, crash)`. `verdict` is "PASS" when the script exits 0 and
    no printed line starts with FAIL, the FAIL lines (capped to
    `GATE_MAX_FAILS` lines and `GATE_GAP_CHARS` characters) as the gap list
    when some do, or None when the run printed no verdict lines, exited
    nonzero with no FAIL line, or a FAIL line shows the check's own tooling
    is missing (`CHECK_BROKE`); `crash` then says what the
    script printed, for the gate's repair turn ("" otherwise). A script that
    printed FAIL lines and then raised returns both: the FAIL lines, and a
    `crash` saying its checks did not finish.
  """
  try:
    await session.write_file(GATE_PATH, script)
    result = await session.exec(f"python3 {GATE_PATH}")
  except taskbridge.TaskError as exc:
    await session.log(safe(f"gate: run error ({str(exc)[:200]})"))
    return None, f"the run failed: {str(exc)[:500]}"
  lines = [ln.strip() for ln in (result["output"] or "").splitlines()]
  fails = [ln for ln in lines if ln.upper().startswith("FAIL")]
  passes = [ln for ln in lines if ln.upper().startswith("PASS")]
  if not fails and not passes:
    tail = " ".join(lines[-3:])[:200]
    await session.log(
        safe(
            f"gate: no verdict lines (exit {result['exit_code']}:"
            f" {tail})"
        )
    )
    shown = "\n".join(lines[-GATE_CRASH_LINES:])[-GATE_GAP_CHARS:]
    return None, (
        f"it exited {result['exit_code']} without printing any PASS or"
        f" FAIL line; its last output:\n{shown}"
    )
  if not fails:
    # EXP-039/040: five scripts printed a PASS line or two, then raised and
    # exited 1; read as PASS, each run ended with the rest unchecked. A run
    # that exits nonzero without a FAIL line did not finish its checks.
    if result.get("exit_code") != 0:
      tail = " ".join(lines[-3:])[:200]
      await session.log(
          safe(
              f"gate: script stopped after {len(passes)} PASS line(s)"
              f" (exit {result['exit_code']}: {tail})"
          )
      )
      shown = "\n".join(lines[-GATE_CRASH_LINES:])[-GATE_GAP_CHARS:]
      return None, (
          f"it exited {result['exit_code']} after {len(passes)} PASS"
          f" line(s), before finishing its checks; its last output:\n{shown}"
      )
    return "PASS", ""
  broke =[ln for ln in fails if CHECK_BROKE.search(ln)]
  if broke:
    await session.log(
        safe(f"gate: check itself failed ({broke[0][:200]})")
    )
    return None, f"its own tooling is missing:\n{broke[0][:500]}"
  verdict = "\n".join(fails[:GATE_MAX_FAILS])[:GATE_GAP_CHARS]
  # EXP-070 mep-routing-offset: the script printed one FAIL line, then
  # raised (Traceback, exit 1) in every round; the FAIL line went out as the
  # whole verdict, the checks after it never ran, the script was never
  # repaired, and its 1 FAIL line ranked the rounds. The FAIL lines still
  # go to the fix round; `crash` asks for a repair and marks the count as
  # incomplete (see `solve`).
  if result.get("exit_code") != 0 and any(
      ln.startswith("Traceback (most recent call last)") for ln in lines):
    await session.log(safe(
        f"gate: script raised after {len(fails)} FAIL and {len(passes)}"
        f" PASS line(s) (exit {result['exit_code']}:"
        f" {' '.join(lines[-2:])[:200]})"
    ))
    shown = "\n".join(lines[-GATE_CRASH_LINES:])[-GATE_GAP_CHARS:]
    return verdict, (
        f"it raised an error after {len(fails)} FAIL and {len(passes)} PASS"
        f" line(s), before finishing its checks; its last output:\n{shown}"
    )
  return verdict, ""


def conversation(system, session, prompt):
  """Creates the initial `[system, user]` message list for a role.

  Args:
    system: System prompt template containing `{workdir}`.
    session: Active `taskbridge.Session` providing `workdir`.
    prompt: Initial user message content.

  Returns:
    A two-element list of OpenAI chat message dictionaries.
  """
  return [
      {"role": "system", "content": system.format(workdir=session.workdir)},
      {"role": "user", "content": prompt},
  ]


# MCP clients and tool catalogs for the current task, keyed by server name;
# filled by setup_mcp and read by run_tool's mcp_list / mcp_call.
_mcp: dict[str, taskbridge.MCPClient] = {}
_mcp_tools: dict[str, list[dict]] = {}


def _known():
  """Returns a `, (known: a, b)` suffix listing the connected MCP servers."""
  return f" (known: {', '.join(_mcp)})" if _mcp else ""


async def setup_mcp(session):
  """Connects to the task's MCP servers and caches their tool catalogs.

  A server that refuses the handshake or paging of its catalog is logged and
  skipped; its name then stays out of `_mcp`.

  Args:
    session: Active `taskbridge.Session` for the task.
  """
  _mcp.clear()
  _mcp_tools.clear()
  for server in session.mcp_servers:
    name = str(server.get("name") or server.get("url") or "")
    url = str(server.get("url") or "")
    if not name or not url:
      continue
    try:
      client = taskbridge.MCPClient(session, url)
      await client.initialize()
      tools = await client.list_tools()
    except (taskbridge.MCPError, taskbridge.TaskError) as exc:
      await session.log(safe(f"mcp {name}: no tools ({str(exc)[:200]})"))
      continue
    _mcp[name], _mcp_tools[name] = client, tools
    await session.log(f"mcp {name}: {len(tools)} tools")


async def agent(session, messages, tools, until, final=False, shown=None):
  """Runs the tool-calling loop on `messages` until the model answers.

  Prompts the model to wrap up immediately once fewer than `until` seconds
  remain on the task clock. When `final` is `True`, updates
  `session.final_message` with each non-empty response.

  Args:
    session: Active `taskbridge.Session` for the task.
    messages: Mutable conversation history list.
    tools: List of OpenAI tool definitions available to this role.
    until: Remaining task time threshold (in seconds) at which this step wraps
      up.
    final: Whether to record responses in `session.final_message`.
    shown: Threshold the "minutes left for this step" note counts down to;
      `until` when `None`. A fix round's own time cap is not shown, since
      seeing ~45 minutes instead of the task's time left made fix rounds
      shorter even when the cap never fired (EXP-074/075 seismic: 0 twice,
      after nine non-zero runs).

  Returns:
    The final text response produced by this agent step.
  """
  # head: the start of an answer cut off at the output limit
  nudges, head, waits = 0, "", iter(RETRY_WAITS)
  pushes = 0  # replies sent back for announcing work instead of doing it
  boost = 1  # 2 once a reply ran out of budget while reasoning
  last_call, repeats = None, 0  # the previous tool call and its run of copies
  while True:
    left = session.time_left()  # None when the task has no time limit
    wrap_up = left is not None and left < until
    if wrap_up and messages[-1:] != [WRAP_UP]:  # asked once, also on a retry
      messages.append(dict(WRAP_UP))
    # A call still running when the wrap-up starts is stopped. The wrap-up call
    # itself gets at most WRAP_UP_SEC and stops at the time limit; if it takes
    # longer, the step returns head, its answer so far.
    # Any other call stops after CALL_TIMEOUT_SEC with no reply and is sent
    # again (`capped`).
    if wrap_up:
      timeout = min(WRAP_UP_SEC, left)
    elif left is None or left - until > CALL_TIMEOUT_SEC:
      timeout = CALL_TIMEOUT_SEC
    else:
      timeout = left - until
    capped = not wrap_up and timeout == CALL_TIMEOUT_SEC
    # DEF-003: with a known window ($CONTEXT_TOKENS or the endpoint's
    # announced one), trim old tool results before sending so the
    # conversation plus its reply budget fits; the reply budget itself
    # shrinks to the room left. The reactive cut in recover() stays as
    # the backstop for unknown or mis-declared windows.
    global CTX_PROBED, CTX_RATIO
    if not CTX_PROBED:
      CTX_PROBED = True
      if not CONTEXT_TOKENS:
        await window_probe(session)
    max_out = MAX_OUTPUT_TOKENS
    if CONTEXT_TOKENS:
      margin = CTX_MARGIN or max(8000, CONTEXT_TOKENS // 12)
      room = CONTEXT_TOKENS - margin - ctx_used(messages)
      want = max(CTX_MIN_ANSWER, CONTEXT_TOKENS * boost // ANSWER_SHARE)
      if room < 0:
        await session.log(
            f"context budget: over by {-room} tokens;"
            " shortening old tool results"
        )
      elif room < want:
        await session.log(
            f"context budget: {room} tokens left for the reply, under"
            f" {want}; shortening old tool results"
        )
      while room < want:
        if not await shorten(session, messages, tag="context budget"):
          # bare conversation alone does not fit
          room = max(room, CTX_MIN_ANSWER)
          break
        room = CONTEXT_TOKENS - margin - ctx_used(messages)
      max_out = max(
          CTX_MIN_ANSWER,
          min(MAX_OUTPUT_TOKENS, CONTEXT_TOKENS // OUT_SHARE, room),
      )
    sent = est_tokens(messages)
    # stderr (serve.log) keeps these even if the evaluator's socket is lost
    started = time.monotonic()
    taskbridge.trace(f"model call: ~{sent} tokens, up to {timeout:.0f} s")
    try:
      reply = await asyncio.wait_for(
          client.chat.completions.create(
              model=MODEL,
              messages=marked(messages),
              tools=tools,
              tool_choice="none" if wrap_up else "auto",
              reasoning_effort=EFFORT,
              max_completion_tokens=max_out,
          ),
          timeout,
      )
    except asyncio.TimeoutError:
      took = time.monotonic() - started
      taskbridge.trace(f"model call: no reply in {took:.0f} s")
      if wrap_up:
        return head
      if capped:
        await session.log(
            f"model call: no reply in {took:.0f} s; sending it again"
        )
      continue
    except openai.APIError as exc:
      took = time.monotonic() - started
      taskbridge.trace(
          f"model call: {type(exc).__name__} after {took:.0f} s"
      )
      if await recover(session, messages, exc, waits, until):
        continue
      raise
    taskbridge.trace(
        f"model call: answered in {time.monotonic() - started:.0f} s"
    )
    waits = iter(RETRY_WAITS)
    if reply.usage:
      details = getattr(reply.usage, "prompt_tokens_details", None)
      await session.usage(
          MODEL,
          reply.usage.prompt_tokens,
          reply.usage.completion_tokens,
          getattr(details, "cached_tokens", 0) or 0,
      )
    message, cut = (
        reply.choices[0].message,
        reply.choices[0].finish_reason == "length",
    )
    # stopped short of the reply budget: the window, not the budget, ended it
    # (Ollama keeps answering 200 there, so no 400 ever teaches recover())
    seen = reply.usage.prompt_tokens if reply.usage else 0
    made = reply.usage.completion_tokens if reply.usage else None
    if seen and sent:
      CTX_RATIO = seen / sent
      CTX_SEEN[id(messages)] = (seen, sent)
    if cut and seen and made is not None and made + CUT_SLACK < max_out:
      await learn_window(session, seen + made, "a reply cut at the window")
    text = head + (message.content or "")
    if final and text:
      session.final_message = text
    # sent back as returned: Gemini refuses a tool call without its thought
    # signature
    turn = message.model_dump(exclude_none=True)
    if wrap_up or not message.tool_calls or cut:
      # calls made at the wrap-up, or cut off at the output limit, are not run
      turn.pop("tool_calls", None)
      if message.content:
        # a fix round, or the request to go on after a cut-off reply, continues
        # from this answer
        messages.append(turn)
      if (
          not wrap_up and not cut and pushes < MAX_PUSHES
          and unfinished(message.content or "", final)
      ):
        pushes, nudges, head = pushes + 1, 0, ""
        await session.log(
            "reply announces work still to do; asking to do it"
        )
        messages.append({"role": "user", "content": UNFINISHED})
        continue
      if wrap_up or (message.content and not cut) or nudges == MAX_NUDGES:
        return text
      nudges, head = nudges + 1, text
      if cut:  # the budget ran out: leave more room from now on
        boost = 2
      if message.tool_calls:  # cut off inside a call
        await session.log(
            "reply cut off inside a tool call; call not run, asking for"
            " smaller calls"
        )
        nudge = CALL_CUT.format(limit=max_out)
      elif cut and not message.content:
        await session.log(
            "reply cut off before any answer (reasoning only);"
            " asking for the answer"
        )
        nudge = EMPTY_CUT
      elif cut:
        nudge = "Your reply was cut off; continue where it stopped."
      else:
        nudge = "Continue, and finish with your answer."
      messages.append({"role": "user", "content": nudge})
      continue
    nudges, head = 0, ""
    messages.append(turn)
    for call in turn["tool_calls"]:
      await session.log(
          safe(
              f"{call['function']['name']}"
              f" {call['function']['arguments'][:200]}"
          )
      )
      key = (call["function"]["name"], call["function"]["arguments"])
      repeats = repeats + 1 if key == last_call else 0
      last_call = key
      if repeats >= MAX_REPEATS and key[0] in REPEAT_TOOLS:
        await session.log(
            f"write repeats the last {repeats} word for word; not run"
        )
        content = REPEATED.format(n=repeats)
      else:
        content = await run_tool(session, call["function"])
      messages.append(
          {"role": "tool", "tool_call_id": call["id"], "content": content}
      )
    if left is not None:
      end = until if shown is None else shown
      messages[-1]["content"] += (
          f"\n[{int((session.time_left() - end) // 60)} minutes left for this"
          " step]"
      )


async def solve(session):
  """Runs planner, worker, and the gate-checked fix loop for `session`.

  Args:
    session: Active `taskbridge.Session` for the task.

  Returns:
    The final summary message from the worker.
  """
  if BUDGET_SEC > 0:
    left = session.time_left()
    if left is None or left > BUDGET_SEC:
      session.deadline = time.monotonic() + BUDGET_SEC
      note = f"budget: clock capped at {BUDGET_SEC:.0f} s (PLE_BUDGET_SEC)"
      taskbridge.trace(note)  # serve.log, next to the evaluator's limit
      await session.log(note)
  total = session.time_left()
  CTX_SEEN.clear()  # list ids of an earlier task's conversations may recur

  def until(share):
    """Computes the remaining seconds when `share` of total task time is left.

    Args:
      share: Fraction of total task time remaining (`0.0` to `1.0`).

    Returns:
      Remaining seconds threshold, or `0` if the task has no time limit.
    """
    return 0 if total is None else total * share

  def time_for(wrap_up):
    """Checks whether at least `MIN_STEP_SEC` remains before `wrap_up`.

    Args:
      wrap_up: Remaining seconds threshold at which the next step wraps up.

    Returns:
      `True` if there is no deadline or at least `MIN_STEP_SEC` before
      `wrap_up`.
    """
    left = session.time_left()
    return left is None or left - wrap_up >= MIN_STEP_SEC

  task = session.instruction
  await setup_mcp(session)
  extra = MCP_TOOLS if session.mcp_servers else []
  # `phase:` lines mark the state machine's transitions in the log so a
  # recorded run can be replayed step by step (P1-06 structured logs).
  await session.log("phase: plan")
  plan = await agent(
      session,
      conversation(PLANNER, session, task),
      READ_ONLY + extra,
      until(1 - PLAN_SHARE),
  )
  await session.log(safe(f"plan: {plan[:1000]}"))
  conds = plan_section(plan, "source conditions", "S")
  diffs = plan_section(plan, "source discrepancies", "D")
  await session.log(safe(
      f"plan: {len(conds.splitlines())} source condition line(s)"
      + (f"\n{conds}" if conds else "")))
  await session.log(safe(
      f"plan: {len(diffs.splitlines())} source discrepancy line(s)"
      + (f"\n{diffs}" if diffs else "")))
  src_gate = ((SOURCE_GATE.format(lines=conds) if conds else "")
              + (DIFF_GATE.format(lines=diffs) if diffs else ""))
  src_check = ((SOURCE_CHECK.format(lines=conds) if conds else "")
               + (DIFF_CHECK.format(lines=diffs) if diffs else ""))
  await session.log("phase: work")
  # the mark BLANK_CHECK tells inputs by: files changed before it are not
  # deliverables
  try:
    await session.write_file(BLANK_T0, "")
  except taskbridge.TaskError as exc:
    await session.log(safe(
        f"blank check: start mark not written ({str(exc)[:200]})"))
  formats = await install_formats(session)
  work = conversation(
      WORKER + (FORMATS_WORK if formats else ""), session,
      f"{task}\n\n## Plan\n{plan}",
  )
  summary = await agent(
      session, work, TOOLS + extra, until(CHECK_SHARE), final=True
  )
  named = named_files(task)
  scripts = named_scripts(task)
  missing = await missing_files(session, named)
  faults = "\n".join(f"- {p} {why}" for p, why in missing.items())
  if named:
    await session.log(safe(
        f"deliverables: {len(named) - len(missing)} of {len(named)} named"
        f" file(s) in order" + (f"; at fault:\n{faults}" if missing else "")
    ))
  # one push for files the worker says it wrote but did not, or wrote in a
  # form that does not open
  if missing and time_for(until(CHECK_SHARE / 2)):
    await session.log("deliverables: asking the worker to write them")
    work.append({
        "role": "user",
        "content": MISSING.format(files=faults)
        + (OFFICE_HINT if OFFICE_BROKE.search(faults) else ""),
    })
    summary = (
        await agent(
            session, work, TOOLS + extra, until(CHECK_SHARE / 2), final=True
        )
        or summary
    )
  # P3: the acceptance check is mechanical. It is written once by the gate
  # role and rerun every round; only when no usable check exists does the
  # read-only verifier check by hand for that round.
  check_script = None
  gating = None  # the conversation that wrote check_script
  run_fixed = False  # check_script already had its runtime repair turn
  exc_fixed = False  # the gate already had its CHECK_EXC repair turn
  sends = {}  # gap line -> times sent to a fix round
  reviews = 0  # review rounds run after every line was dropped (REVIEW_ROUNDS)
  hint_sends = {}  # IFC_HINTS index -> times sent (see ifc_hints)
  best, best_round, best_summary = None, 0, ""  # see BEST_SNAP
  fixed_after = False  # a fix round ran after the last check
  blank_on = False  # a round already sent FAIL BLANK lines (see blank_lines)
  for round_num in range(1, MAX_FIX_ROUNDS + 1):
    if not time_for(until(CHECK_SHARE / 2)):
      break
    await session.log(f"phase: gate {round_num}")
    # the check roles may not change the deliverables: whatever they write
    # under the workdir is undone before the verdict reaches the fix round
    saved = await guard(session, "save")
    by_script = True  # the verdict comes from check_script, not the verifier
    try:
      if check_script is None and time_for(until(CHECK_SHARE / 4)):
        # EXP-029: seven gate scripts looked for `output/submission.zip`
        # relative to the workdir, reported a delivered zip missing, and sent
        # both fix rounds after it
        paths = "\n".join(named)
        gating = conversation(
            GATE + (FORMATS_NOTE if formats else ""), session,
            f"## Task\n{task}\n\n## Plan\n{plan}"
            + (f"\n\n## Files the task names (absolute)\n{paths}" if named
               else "")
            + src_gate,
        )
        reply = await agent(
            session, gating, READ_ONLY + extra, until(CHECK_SHARE / 2)
        )
        check_script, run_fixed = gate_script(reply), False
        why = "" if check_script else gate_why(reply)
        # one repair turn for a script that does not compile (EXP-028 #1:
        # both gate scripts lost to one unterminated string each)
        if "SyntaxError" in why and time_for(until(CHECK_SHARE / 4)):
          await session.log(safe(f"gate: script does not compile ({why})"))
          gating.append(
              {"role": "user", "content": GATE_REPAIR.format(why=why)}
          )
          reply = await agent(
              session, gating, READ_ONLY + extra, until(CHECK_SHARE / 2)
          )
          check_script = gate_script(reply)
          why = "" if check_script else gate_why(reply)
        await session.log(
            "gate: script ready" if check_script else
            safe(f"gate: no usable script ({why})")
        )
      verdict, crash = (
          await gate_run(session, check_script) if check_script
          else (None, "")
      )
      # one repair turn for a script that runs but gives no verdict
      if (
          crash and gating is not None and not run_fixed
          and time_for(until(CHECK_SHARE / 4))
      ):
        run_fixed = True
        await session.log(safe(
            f"gate: script failed to run; asking for a fix ({crash[:200]})"
        ))
        gating.append(
            {"role": "user", "content": GATE_RUN_REPAIR.format(why=crash)}
        )
        reply = await agent(
            session, gating, READ_ONLY + extra, until(CHECK_SHARE / 2)
        )
        fixed = gate_script(reply)
        await session.log(
            "gate: fixed script ready" if fixed else
            safe(f"gate: no usable fixed script ({gate_why(reply)})")
        )
        if fixed:
          check_script = fixed
          verdict, crash = await gate_run(session, check_script)
      # one repair turn for FAIL lines that read like the script's own error
      # and that a fix round left unchanged
      sent_keys = {gap_key(g) for g in sends}
      odd = [
          ln.strip() for ln in (verdict or "").splitlines()
          if CHECK_SELF.search(ln)
          or CHECK_EXC.search(ln) and gap_key(ln) in sent_keys
      ] if verdict != "PASS" else []
      if (
          odd and gating is not None and not exc_fixed
          and time_for(until(CHECK_SHARE / 4))
      ):
        exc_fixed = True
        await session.log(safe(
            f"gate: {len(odd)} {'unchanged ' if sends else ''}FAIL line(s)"
            f" read like the script's own error; asking for a fix"
            f" ({odd[0][:200]})"
        ))
        gating.append({
            "role": "user",
            "content": GATE_EXC_REPAIR.format(lines="\n".join(odd)),
        })
        reply = await agent(
            session, gating, READ_ONLY + extra, until(CHECK_SHARE / 2)
        )
        fixed = gate_script(reply)
        await session.log(
            "gate: fixed script ready" if fixed else
            safe(f"gate: no usable fixed script ({gate_why(reply)})")
        )
        if fixed:
          check_script = fixed
          verdict, crash = await gate_run(session, check_script)
      if verdict is None:
        if check_script is not None:
          # a check with no verdict lines, or broken tooling, is not rerun
          check_script = None
        if not time_for(until(CHECK_SHARE / 2)):
          break
        by_script = False
        await session.log(f"phase: verify {round_num}")
        review = (
            f"## Task\n{task}\n\n## Plan\n{plan}\n\n## The engineer's"
            f" summary\n{summary}"
            + src_check
        )
        verdict = await agent(
            session,
            conversation(VERIFIER, session, review),
            READ_ONLY + extra,
            until(CHECK_SHARE / 2),
        )
    finally:
      if saved:
        await guard(session, "restore")
    # a script that raised partway counted only the checks before the error
    script_n = fail_count(verdict) if by_script and not crash else None
    fixed_after = False  # this round checks what every fix round wrote
    # a named file that is missing or does not open fails the round whatever
    # the check said
    missing = await missing_files(session, named)
    # and so does a deliverable missing a key, sheet, header or layer its
    # template holds
    n_tmpl, n_matched, shape = await template_gaps(session, named)
    if n_tmpl and round_num == 1:
      await session.log(
          f"templates: {n_tmpl} found, {n_matched} deliverable(s) matched,"
          f" {len(shape)} gap(s)"
      )
    # and so does a file the format helper finds a parse or schema fault in
    form = await format_gaps(session, named, scripts) if formats else []
    if round_num == 1 and formats:
      await session.log(f"format check: {len(form)} gap(s)")
    # and so does a deliverable that holds only its header row, empty keys or
    # headings
    n_blank, blank_total, blank_found = await blank_gaps(session, named)
    blank, blank_on = blank_lines(
        blank_found, n_blank, blank_on, blank_total)
    if blank_found is not None and (round_num == 1 or blank_found):
      await session.log(
          f"blank check: {blank_total} of {n_blank} file(s) hold no data;"
          f" {len(blank)} sent"
      )
    if missing or shape or form or blank:
      gaps = "\n".join(
          [f"FAIL DELIVERABLE: {p} {why}" for p, why in missing.items()]
          + blank + form + shape
      )
      verdict = (
          gaps if verdict.strip("*_. \r\n\t").upper() in ("", "PASS")
          else f"{gaps}\n{verdict}"
      )
    await session.log(safe(f"verdict: {verdict[:1000]}"))
    # PASS alone in any letter case (Markdown emphasis and a full stop aside),
    # or an empty reply, names no gaps
    if verdict.strip("*_. \r\n\t").upper() in ("", "PASS") or not time_for(
        WRAP_UP_SEC
    ):
      break
    # A gap line a fix round left unchanged is sent once more, with a note,
    # while over RESEND_SHARE of the time is left, then dropped (EXP-037 vs
    # EXP-039/041); a missing or broken deliverable is always sent.
    gaps = [line.strip() for line in verdict.splitlines() if line.strip()]
    again = [g for g in gaps if g in sends and not g.startswith(KEEP_SENDING)]
    left = session.time_left()
    plenty = left is None or left > until(RESEND_SHARE)
    drop = [g for g in again if sends[g] >= GAP_SENDS or not plenty]
    resent = [g for g in again if g not in drop]
    if drop:
      gaps = [g for g in gaps if g not in drop]
      await session.log(safe(
          f"verdict: {len(drop)} line(s) unchanged since the last fix round,"
          f" not sent again; {len(gaps)} left"
      ))
      if not gaps and not (
          plenty and reviews < REVIEW_ROUNDS
          and time_for(until(CHECK_SHARE / 2))
      ):
        break
      if not gaps:
        # every line is stuck: a fresh review looks for other gaps
        reviews += 1
        await session.log(f"phase: review {reviews}")
        saved = await guard(session, "save")
        try:
          found = await agent(
              session,
              conversation(
                  VERIFIER, session,
                  f"## Task\n{task}\n\n## Plan\n{plan}\n\n## The engineer's"
                  f" summary\n{summary}"
                  + src_check
                  + REVIEW_NOTE.format(lines="\n".join(drop)),
              ),
              READ_ONLY + extra,
              until(CHECK_SHARE / 2),
          )
        finally:
          if saved:
            await guard(session, "restore")
        found = "" if (found or "").strip("*_. \r\n\t").upper() == "PASS" else (
            found or "")
        gaps = [
            ln.strip() for ln in found.splitlines()
            if ln.strip() and ln.strip() not in sends
        ]
        await session.log(safe(
            f"review {reviews}: {len(gaps)} new gap line(s)"
            + (f"; {gaps[0][:200]}" if gaps else "")
        ))
        if not gaps:
          break
    if resent:
      await session.log(safe(
          f"verdict: {len(resent)} line(s) unchanged since the last fix"
          " round, sent once more with a note"
      ))
    verdict = "\n".join(gaps)
    for g in gaps:
      sends[g] = sends.get(g, 0) + 1
    # keep this round's files if no earlier round was better (a tie keeps
    # the newer)
    now = {"missing": len(missing), "shape": len(shape) + len(form),
           "script": script_n, "blank": blank_total,
           "sizes": await deliverable_sizes(session, named)}
    if (best is None or not worse(now, best)) and await guard(
        session, "save", BEST_SNAP, "best version"):
      best, best_round, best_summary = now, round_num, summary
    await session.log(f"phase: fix {round_num}")
    note = UNCHANGED_NOTE.format(lines="\n".join(resent)) if resent else ""
    if OFFICE_BROKE.search(verdict):
      note += OFFICE_HINT
    if "FAIL BLANK:" in verdict:
      note += BLANK_NOTE
    if "FAIL FORMAT:" in verdict:
      note += FORMAT_NOTE + ifc_hints(verdict, hint_sends)
    work.append({
        "role": "user",
        "content": (
            "A reviewer checked your files and found these"
            f" gaps:\n{verdict}{note}\n\nClose every gap by writing or"
            " editing the files with your tools -- rereading alone fixes"
            " nothing -- then reply with your updated summary."
        ),
    })
    fixed_after = True
    # the round's own time cap: wrap up when it has used total * share of the
    # time, but never later than the plain WRAP_UP_SEC point
    round_until = WRAP_UP_SEC
    left_now = session.time_left()
    if total is not None and FIX_ROUND_SHARE > 0 and left_now is not None:
      round_until = max(WRAP_UP_SEC, left_now - total * FIX_ROUND_SHARE)
    try:
      summary = (
          await agent(session, work, TOOLS + extra, round_until, final=True,
                      shown=WRAP_UP_SEC)
          or summary
      )
      left_now = session.time_left()
      if (round_until > WRAP_UP_SEC and left_now is not None
          and left_now < round_until):
        await session.log(safe(
            f"fix {round_num}: hit its time cap"
            f" ({int(total * FIX_ROUND_SHARE)} s)"))
    except openai.APIError as exc:
      # EXP-066 mep-routing-offset: the fix round's context overflowed past
      # what shortening could save, the run ended on a half-edited
      # solution.py (ERR_EXEC) and the best round was never restored; stop
      # fixing and let the final check below decide which files to keep
      await session.log(safe(
          f"fix {round_num} stopped: {type(exc).__name__}: {str(exc)[:300]}"))
      break
  left = session.time_left()
  if best is not None and fixed_after and (
      left is None or left > FINAL_CHECK_SEC):
    # the last fix round was never checked: check it now, and roll back to
    # the best round's files if it made them worse
    script_n = None
    if best["script"] is not None and check_script is not None:
      saved = await guard(session, "save")
      try:
        final_verdict, final_crash = await gate_run(session, check_script)
      finally:
        if saved:
          await guard(session, "restore")
      script_n = (None if final_verdict is None or final_crash
                  else fail_count(final_verdict))
    _, _, shape = await template_gaps(session, named)
    now = {
        "missing": len(await missing_files(session, named)),
        "shape": len(shape) + len(
            await format_gaps(session, named, scripts) if formats else []),
        "script": script_n,
        "blank": (await blank_gaps(session, named))[1],
        "sizes": await deliverable_sizes(session, named),
    }
    gone = shrunk(best, now)
    await session.log(safe(
        f"final check: {now['missing']} missing, {now['shape']} format or"
        f" template gap(s), {now['script']} script FAIL line(s); best round"
        f" {best_round}: {best['missing']}, {best['shape']}, {best['script']}"
        + (f"; shrunk or gone: {', '.join(gone[:3])}" if gone else "")
        + f"; empty deliverables: now {now['blank']}, best {best['blank']}"
    ))
    if worse(now, best):
      if await guard(session, "restore", BEST_SNAP, "best version"):
        await session.log(
            f"best version: the last fix round made the files worse; rolled"
            f" back to round {best_round}"
        )
        summary = best_summary or summary
        session.final_message = summary
  return summary or session.final_message


if __name__ == "__main__":
  taskbridge.run(solve)
