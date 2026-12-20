"""Build the Writeup figures as SVG from the CSVs in docs/writeup (stdlib only).

Run from docs/writeup:  python figures/make_figures.py
PNG versions are rendered from the SVGs with a headless browser (see render_png.ps1).
"""
import csv
import math
import os
from collections import defaultdict
from html import escape

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.dirname(HERE)

INK = "#1f2933"
MUTED = "#616e7c"
GRID = "#e4e7eb"
BG = "#ffffff"
BLUE = "#2563eb"
ORANGE = "#ea580c"
GREEN = "#16a34a"
PURPLE = "#7c3aed"
RED = "#dc2626"
GREY = "#9aa5b1"
FONT = "Segoe UI, Helvetica, Arial, sans-serif"


def read(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


class Svg:
    def __init__(self, w, h):
        self.w, self.h, self.parts = w, h, []

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, size=14, fill=INK, anchor="start", weight="normal", italic=False):
        style = ' font-style="italic"' if italic else ""
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
                 f'font-weight="{weight}"{style}>{escape(s)}</text>')

    def lines(self, x, y, rows, size=13, fill=INK, anchor="middle", gap=1.3, weight="normal"):
        y0 = y - (len(rows) - 1) * size * gap / 2 + size * 0.35
        for i, r in enumerate(rows):
            self.text(x, y0 + i * size * gap, r, size, fill, anchor, weight if i == 0 else "normal")

    def rect(self, x, y, w, h, fill, stroke="none", rx=0, sw=1.5, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def line(self, x1, y1, x2, y2, stroke=INK, sw=1.5, dash=None, arrow=False):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        a = ' marker-end="url(#arr)"' if arrow else ""
        self.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" '
                 f'stroke-width="{sw}"{d}{a}/>')

    def path(self, d, stroke=INK, sw=1.5, fill="none", dash=None, arrow=False):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        a = ' marker-end="url(#arr)"' if arrow else ""
        self.add(f'<path d="{d}" stroke="{stroke}" stroke-width="{sw}" fill="{fill}"{da}{a}/>')

    def circle(self, x, y, r, fill, stroke="none", opacity=1.0):
        self.add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{stroke}" opacity="{opacity}"/>')

    def save(self, name):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}" font-family="{FONT}">'
                '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker></defs>'
                f'<rect width="100%" height="100%" fill="{BG}"/>')
        with open(os.path.join(HERE, name), "w", encoding="utf-8") as f:
            f.write(head + "".join(self.parts) + "</svg>\n")


def box(s, x, y, w, h, rows, fill="#eef2ff", stroke=BLUE, size=13, dash=None):
    s.rect(x, y, w, h, fill, stroke, rx=8, dash=dash)
    s.lines(x + w / 2, y + h / 2, rows, size, weight="bold")


def architecture():
    s = Svg(1200, 860)
    s.text(40, 46, "Harness architecture: plan, work, mechanical checks, bounded fix rounds", 24, weight="bold")
    s.text(40, 74, "serve.py at the frozen commit 1995ac8; one model (Gemma 4 26B) plays every role; all checks run "
                    "inside the task container", 14, MUTED)
    cx, w = 330, 400
    x = cx - w / 2
    steps = [
        (100, ["taskbridge Session", "instruction, workdir, time limit; connect task MCP servers"], "#f1f5f9", GREY),
        (190, ["PLAN  (read-only tools, 10% of time)",
               "plan + numbered source conditions S1..Sn and discrepancies D1..Dn"], "#eef2ff", BLUE),
        (280, ["WORK  (full tools)", "writes deliverables; ple_formats.py inspect / start from template"],
               "#eef2ff", BLUE),
        (370, ["FILES CHECK  (no model)", "named files missing, empty or unreadable? one push to the worker"],
               "#ecfdf5", GREEN),
    ]
    for y, rows, fill, stroke in steps:
        box(s, x, y, w, 64, rows, fill, stroke)
    for a, b in ((164, 190), (254, 280), (344, 370)):
        s.line(cx, a, cx, b - 2, arrow=True)

    # check / fix loop
    ly = 470
    s.rect(40, ly, 600, 260, "#fff7ed", ORANGE, rx=12, dash="6 4")
    s.text(56, ly + 26, "Check and fix loop  (up to 5 rounds; work stops with 25% of time left)", 15, ORANGE, weight="bold")
    box(s, 60, ly + 44, 260, 76, ["GATE", "model writes /tmp/ple_gate.py (one repair);", "harness reruns the same script"],
        "#ffffff", ORANGE)
    box(s, 360, ly + 44, 260, 76, ["MECHANICAL CHECKS", "template keys, sheets, headers;", "IFC/DXF/.py format; blank files"],
        "#ffffff", GREEN)
    box(s, 60, ly + 150, 260, 76, ["DEDUP + REVIEW", "unchanged FAIL lines resent once;", "all stuck: read-only review (max 2)"],
        "#ffffff", ORANGE)
    box(s, 360, ly + 150, 260, 76, ["FIX ROUND", "same worker chat gets the gap list;", "each round capped at 12.5% of time"],
        "#ffffff", BLUE)
    s.line(320, ly + 82, 358, ly + 82, arrow=True)
    s.path(f"M490,{ly + 120} L490,{ly + 135} L190,{ly + 135} L190,{ly + 148}", arrow=True)
    s.line(320, ly + 188, 358, ly + 188, arrow=True)
    s.path(f"M620,{ly + 188} L632,{ly + 188} L632,{ly + 34} L190,{ly + 34} L190,{ly + 42}", dash="4 3", arrow=True)
    s.line(cx, 434, cx, ly - 2, arrow=True)

    # best snapshot and final check
    box(s, x, 770, w, 64, ["BEST SNAPSHOT + FINAL CHECK",
                           "keep the version with the fewest gaps; roll back if the last fix is worse"], "#f5f3ff", PURPLE)
    s.line(cx, ly + 260, cx, 768, arrow=True)

    # right column: per-call guards and why
    rx = 690
    s.text(rx, 120, "Every model call (all roles)", 17, weight="bold")
    guards = [
        "1200 s per-call timeout, then resend (the evaluator drops silent calls)",
        "wrap-up message and tool_choice=none when a step's time is up",
        "\"minutes left for this step\" appended to tool results",
        "identical write_file repeated: blocked and reported",
        "reply that only promises more work: pushed back (max 2)",
    ]
    for i, g in enumerate(guards):
        s.circle(rx + 6, 150 + i * 30, 4, BLUE)
        s.text(rx + 18, 155 + i * 30, g, 13)
    s.text(rx, 330, "Why each part exists (dev-run evidence)", 17, weight="bold")
    why = [
        ("Numbered S/D lists", "prompt-only rules were not checked line by line"),
        ("Gate as a script", "the same check every round, not the model's mood"),
        ("Mechanical checks", "self-written gates passed blank or broken files"),
        ("Resend cap + review", "stuck FAIL lines burned whole fix rounds"),
        ("Best snapshot", "later fix rounds broke better earlier versions"),
        ("12.5% round cap", "targets runaway rounds: 66% of fix time (EXP-070)"),
        ("Blank-file check", "a weaker model shipped header-only CSVs (EXP-080)"),
    ]
    for i, (a, b) in enumerate(why):
        y = 362 + i * 50
        s.text(rx, y, a, 14, INK, weight="bold")
        s.text(rx, y + 20, b, 13, MUTED)
    s.save("architecture.svg")


def axes(s, x0, y0, x1, y1, xt, yt, xlab, ylab, xfmt, yfmt, xlog=False):
    """Draw axes and return mapping functions; xt/yt are tick values."""
    xs = (lambda v: math.log10(v)) if xlog else (lambda v: v)
    lo, hi = xs(xt[0]), xs(xt[-1])
    ylo, yhi = yt[0], yt[-1]
    fx = lambda v: x0 + (xs(v) - lo) / (hi - lo) * (x1 - x0)
    fy = lambda v: y1 - (v - ylo) / (yhi - ylo) * (y1 - y0)
    for v in yt:
        s.line(x0, fy(v), x1, fy(v), GRID, 1)
        s.text(x0 - 10, fy(v) + 5, yfmt(v), 13, MUTED, "end")
    for v in xt:
        s.line(fx(v), y1, fx(v), y1 + 6, MUTED, 1)
        s.text(fx(v), y1 + 24, xfmt(v), 13, MUTED, "middle")
    s.line(x0, y1, x1, y1, MUTED, 1.2)
    s.text((x0 + x1) / 2, y1 + 54, xlab, 14, INK, "middle")
    s.add(f'<text x="{x0 - 62}" y="{(y0 + y1) / 2}" font-size="14" fill="{INK}" text-anchor="middle" '
          f'transform="rotate(-90 {x0 - 62} {(y0 + y1) / 2})">{escape(ylab)}</text>')
    return fx, fy


def score_vs_compute():
    rows = read("budget_sweep_exp081.csv")
    by = defaultdict(list)
    for r in rows:
        by[int(r["budget_sec"])].append(r)
    label = {900: "15 min", 1800: "30 min", 3600: "1 h", 21600: "no cap (6 h)"}
    pts = []
    for b in sorted(by):
        g = by[b]
        tok = sum(int(r["input_tokens"]) for r in g) / 1e6
        mean = sum(float(r["score"]) for r in g) / len(g)
        hrs = sum(int(r["seconds"]) for r in g) / 3600
        pts.append((b, tok, mean, hrs, g))
    s = Svg(1200, 760)
    s.text(40, 46, "Efficiency and scaling: more compute stops paying after about 30 minutes per task", 24, weight="bold")
    s.text(40, 74, "EXP-081 (commit 4a5b946), 7 core dev tasks x 4 time budgets, one run each (n=1); Gemma 4 26B, local judge; "
                    "big dots = 7-task mean, small = single tasks", 14, MUTED)
    x0, y0, x1, y1 = 120, 120, 1100, 640
    fx, fy = axes(s, x0, y0, x1, y1, [5, 10, 20, 40], [0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30],
                  "total input tokens for the 7 tasks (millions, log scale)", "dev score (0 to 1)",
                  lambda v: f"{v}M", lambda v: f"{v:.2f}", xlog=True)
    for b, tok, mean, hrs, g in pts:
        for i, r in enumerate(sorted(g, key=lambda r: r["task"])):
            jit = (i - 3) * 0.006
            s.circle(fx(tok * (1 + jit)), fy(float(r["score"])), 4, GREY, opacity=0.7)
    d = " ".join(("M" if i == 0 else "L") + f"{fx(t):.1f},{fy(m):.1f}" for i, (_, t, m, _, _) in enumerate(pts))
    s.path(d, BLUE, 3)
    for b, tok, mean, hrs, g in pts:
        s.circle(fx(tok), fy(mean), 8, BLUE)
        s.text(fx(tok), fy(mean) - 18, f"{label[b]}: {mean:.3f}", 14, INK, "middle", "bold")
        s.text(fx(tok), fy(mean) + 30, f"{hrs:.1f} task-h, {tok:.1f}M in", 12, MUTED, "middle")
    # plateau band and repeat point
    t30 = next(t for b, t, *_ in pts if b == 1800)
    s.rect(fx(t30), y0, x1 - fx(t30), y1 - y0, BLUE, rx=0, sw=0)
    s.parts[-1] = s.parts[-1].replace(f'fill="{BLUE}"', f'fill="{BLUE}" fill-opacity="0.06"')
    s.text(fx(t30) + 10, y0 + 22, "plateau: 2.4x the tokens, no gain", 14, BLUE, weight="bold")
    tcap = 23.9  # EXP-074 input tokens for the same 7 tasks, no cap
    s.add(f'<polygon points="{fx(tcap)},{fy(0.0957) - 9} {fx(tcap) + 9},{fy(0.0957)} {fx(tcap)},{fy(0.0957) + 9} '
          f'{fx(tcap) - 9},{fy(0.0957)}" fill="none" stroke="{ORANGE}" stroke-width="2.5"/>')
    s.text(fx(tcap) - 16, fy(0.0957) - 14, "no cap, earlier code (EXP-074): 0.096", 13, ORANGE, "end")
    s.text(40, 720, "Run-to-run noise on one task reaches 0.1, larger than the gaps between budgets; the safe reading "
                    "is \"no visible gain past 30 minutes\", not \"more time hurts\".", 14, MUTED)
    s.save("score_vs_compute.svg")


def failure_breakdown():
    rows = read("tasks083.csv")
    cats = [("n/a (nonzero)", "scored above 0", BLUE),
            ("format", "format: file unreadable or script won't run", RED),
            ("format/content", "format or content: design not parseable", "#f97316"),
            ("invalid (unexplained)", "grader marked invalid, cause not visible", GREY),
            ("content", "content: wrong or empty values", PURPLE),
            ("engineering", "engineering: design infeasible", GREEN)]
    graders = [("rubric", "rubric (judge)"), ("checks", "checks (scripted)"), ("checks-judge", "checks + judge")]
    cnt = {g: defaultdict(int) for g, _ in graders}
    mean = {}
    for g, _ in graders:
        sub = [r for r in rows if r["grader"] == g]
        for r in sub:
            cnt[g][r["zero_reason_category"]] += 1
        mean[g] = (len(sub), sum(float(r["score"]) for r in sub) / len(sub))
    s = Svg(1200, 760)
    total = sum(float(r["score"]) for r in rows) / len(rows)
    s.text(40, 46, "Where the 29 dev tasks fail: 20 score above 0, 9 score 0; every task delivered and ended "
                    "with a done frame", 22, weight="bold")
    s.text(40, 74, f"EXP-083 final run on the submitted commit; mean {total:.4f}; categories from the grader's own "
                    "output files (metrics.json, grade.json), never from hidden grading files", 14, MUTED)
    x0, y1, bw, unit = 170, 600, 150, 30
    for v in range(0, 15, 2):
        s.line(x0 - 20, y1 - v * unit, x0 + 3 * 230, y1 - v * unit, GRID, 1)
        s.text(x0 - 28, y1 - v * unit + 5, str(v), 13, MUTED, "end")
    s.add(f'<text x="{x0 - 70}" y="{y1 - 7 * unit}" font-size="14" fill="{INK}" text-anchor="middle" '
          f'transform="rotate(-90 {x0 - 70} {y1 - 7 * unit})">tasks</text>')
    for i, (g, gl) in enumerate(graders):
        x = x0 + i * 230
        y = y1
        for key, _, col in cats:
            n = cnt[g][key]
            if not n:
                continue
            s.rect(x, y - n * unit, bw, n * unit, col, "#ffffff", 0, 1.5)
            s.text(x + bw / 2, y - n * unit / 2 + 5, str(n), 14, "#ffffff", "middle", "bold")
            y -= n * unit
        n, m = mean[g]
        s.text(x + bw / 2, y1 + 26, gl, 15, INK, "middle", "bold")
        s.text(x + bw / 2, y1 + 48, f"{n} tasks, mean {m:.3f}", 13, MUTED, "middle")
    lx = 880
    s.text(lx, 140, "Outcome", 16, weight="bold")
    for j, (key, lab, col) in enumerate(cats):
        y = 170 + j * 44
        s.rect(lx, y - 13, 18, 18, col, rx=3)
        n = sum(cnt[g][key] for g, _ in graders)
        words = lab.split(": ")
        s.text(lx + 28, y + 2, f"{n}  {words[0]}", 14, INK, weight="bold")
        if len(words) > 1:
            s.text(lx + 28, y + 19, words[1], 12, MUTED)
    notes = ["5 context-overflow HTTP 400s, all recovered;",
             "no task hit its time limit.",
             "8 of the 9 zeros are scripted-check tasks",
             "(IFC routing, site model, cost studies),",
             "where one unreadable file zeroes the task."]
    for k, t in enumerate(notes):
        s.text(lx, 460 + k * 22, t, 13, MUTED)
    s.save("failure_breakdown.svg")


def cross_model():
    g = {r["task"]: r for r in read("tasks083.csv")}
    o = read("crossmodel_gptoss20b.csv")
    pairs = []
    for r in o:
        if r["measured"] != "True":
            continue
        a = g.get(r["task"])
        if a is None:
            continue
        pairs.append((r["task"], float(a["score"]), float(r["score"])))
    s = Svg(1200, 760)
    mg = sum(p[1] for p in pairs) / len(pairs)
    mo = sum(p[2] for p in pairs) / len(pairs)
    s.text(40, 46, "Cross-model: the loop on gpt-oss-20b keeps 90% of the Gemma 4 26B score", 24, weight="bold")
    s.text(40, 74, f"gpt-oss-20b: EXP-080 at 7181cab (before the blank-file check); Gemma: EXP-083 at the submitted commit; "
                    f"{len(pairs)} tasks graded on both, same local judge", 14, MUTED)
    x0, y0, x1, y1 = 140, 120, 700, 680
    ticks = [0, 0.1, 0.2, 0.3, 0.4]
    fx, fy = axes(s, x0, y0, x1, y1, ticks, ticks, "Gemma 4 26B score", "gpt-oss-20b score",
                  lambda v: f"{v:.1f}", lambda v: f"{v:.1f}")
    s.line(fx(0), fy(0), fx(0.4), fy(0.4), MUTED, 1.2, dash="5 4")
    for t, a, b in pairs:
        col = GREEN if b > a + 1e-9 else (RED if b < a - 1e-9 else GREY)
        s.circle(fx(a), fy(b), 7, col, "#ffffff", 0.9)
    for t, a, b in pairs:
        if t in ("pre-application-capacity-response", "footing-settlement-verification"):
            s.text(fx(a) + 10, fy(b) - 8, t, 12, MUTED)
    win = sum(1 for _, a, b in pairs if b > a + 1e-9)
    lose = sum(1 for _, a, b in pairs if b < a - 1e-9)
    tie = len(pairs) - win - lose
    lx = 760
    s.text(lx, 150, "Mean on the tasks graded for both", 16, weight="bold")
    s.text(lx, 182, f"Gemma 4 26B   {mg:.4f}", 15)
    s.text(lx, 208, f"gpt-oss-20b    {mo:.4f}  ({mo / mg:.0%})", 15)
    for k, (n, lab, col) in enumerate(((win, "gpt-oss higher", GREEN), (lose, "Gemma higher", RED), (tie, "equal (mostly both 0)", GREY))):
        s.circle(lx + 7, 252 + k * 28, 7, col)
        s.text(lx + 24, 257 + k * 28, f"{n}  {lab}", 14)
    notes = ["Switch: only model_api and the base URL;",
             "the loop lacked only the blank-file check.",
             "",
             "On the 27 tasks it ran: 21.9 task-h,",
             "161M input tokens; Gemma 34.1 h, 257M.",
             "",
             "",
             "Its typical failure: a blank template",
             "(header-only CSV) that its own gate",
             "passed. That led to the harness-side",
             "blank-file check in the final commit."]
    for k, t in enumerate(notes):
        s.text(lx, 360 + k * 22, t, 13, MUTED)
    s.save("cross_model.svg")


def cover():
    s = Svg(1600, 900)
    s.rect(0, 0, 1600, 900, "#0f172a")
    s.text(90, 250, "PLE Solo Harness", 84, "#ffffff", weight="bold")
    s.text(92, 330, "plan, work, check with scripts, fix within a budget", 38, "#cbd5e1")
    steps = ["PLAN", "WORK", "FILES CHECK", "GATE + FORMAT", "FIX", "BEST"]
    x = 92
    for i, t in enumerate(steps):
        w = 60 + len(t) * 19
        s.rect(x, 430, w, 70, "#1e293b", "#38bdf8", rx=10, sw=2)
        s.text(x + w / 2, 475, t, 26, "#e2e8f0", "middle", "bold")
        if i < len(steps) - 1:
            s.line(x + w + 6, 465, x + w + 40, 465, "#38bdf8", 3)
        x += w + 46
    s.text(92, 620, "29/29 dev tasks delivered on one local open model (Gemma 4 26B)", 32, "#e2e8f0")
    s.text(92, 672, "local dev mean 0.0717; every task ended with a done frame", 32, "#e2e8f0")
    s.text(92, 800, "Agent Harness on Physical-Engineering's Last Exam", 26, "#94a3b8")
    s.save("cover.svg")


if __name__ == "__main__":
    architecture()
    score_vs_compute()
    failure_breakdown()
    cross_model()
    cover()
    print("wrote", sorted(f for f in os.listdir(HERE) if f.endswith(".svg")))
