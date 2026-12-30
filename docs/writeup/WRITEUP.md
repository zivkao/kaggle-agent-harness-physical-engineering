Commit: `424e7c9feb0785fadade552c60d21c7f5c3878d7`

# PLE Solo Harness: plan, work, check with scripts, fix within a budget

**TL;DR.** One open model (Gemma 4 26B) plays every role in a plan → work → check → fix loop. The checks that matter are run by the harness, not the model. They open every named deliverable, compare it with the task's template, check IFC/DXF/Python files, and flag blank files.

On the 29 dev tasks, the frozen harness:

- delivered all 29, and every task ended with a `done` frame;
- recovered from every HTTP 400 (5 context overflows), lost no call and finished inside the time limit;
- scored a local dev mean of **0.0717**, with 20 tasks above 0. Seven stock harnesses score 0.007–0.053 with the same model, under a different judge (section 4).

On 7 core tasks (one run per budget), extra compute past about 30 minutes per task bought no visible score.

## 0. How these numbers were produced

- **Agent model, local:** Gemma 4 26B A4B (Q4_K_M GGUF) on llama.cpp `llama-server`, with:
  - a 131,072-token context, flash attention and a q8_0 KV cache;
  - temperature 1.0;
  - a LiteLLM proxy in front of it, on one Windows workstation (WSL2 Ubuntu, Docker).
- **Declared model for Stage 2:** `google-cloud/gemini-4-neon`, **not** the model behind `artifacts/`. Those came from local Gemma at commit `d307628`. The submitted commit changes only `submission.yaml`: the model, `xhigh` effort and a pinned 131,072-token window. Every mean I report for this harness is from a local open model.
- **Judge, local:** the same Gemma 4 26B at temperature 1.0, through `JUDGE_MODEL`. The judge prompt for `permission-to-operate-memo` (213K tokens) overflows 128K, so that task was graded with the same weights at a 262,144-token context.
- **Judge noise:** a full offline regrade of the committed `artifacts/` (`eval/run.py --artifacts`) gave 0.0733 against 0.0717. 25 tasks were identical. 4 rubric tasks moved by up to 0.16 on byte-identical submissions. Treat any one task's local score as ±0.1.
- **Neon trial (2026-12-29):** `kit check` passed on the real model. One dev task, `emergency-spillway-check`, cut to 20 minutes, scored **0**: Neon was still working and had written no deliverable. The cap makes that unfair, but it is my only Neon score.
- **Paid APIs:** only that trial, about $5.40. All development ran on local open models.

## 1. Architecture

![architecture](figures/architecture.png)

The orchestrator is `serve.py`, on top of the starter's `taskbridge.py`. It splits each task's time budget into phases:

1. **Plan (10% of time, read-only tools).** The planner writes the plan plus two numbered lists: *source conditions* (S1..Sn) and *source discrepancies* (D1..Dn). Every later check message quotes both lists line by line.
2. **Work.** The worker gets full tools and a helper, `ple_formats.py`:
   - `inspect` reads back xlsx/docx/pdf/IFC/DXF files the way a grader would;
   - `start` begins an output from the task's own template, so keys, sheets and headers are right from the first write.
3. **Files check (no model).** If a named deliverable is missing, empty or unreadable, the worker gets one push to fix it.
4. **Check-and-fix loop (up to 5 rounds; work stops with 25% of time left).**
   - The model writes a gate script, `/tmp/ple_gate.py`, and the harness reruns that *same* script every round. A script that won't compile or crashes gets one repair. Without a usable script, a read-only verifier checks by hand.
   - The harness adds its own mechanical checks: template gaps, IFC/DXF format, `.py` compile, and blank files.
   - An unchanged FAIL line is resent once. Format and missing-file lines are always resent.
   - When every line is stuck, a read-only review (at most 2) looks for new gaps.
   - Fix rounds go to the same worker conversation, each capped at 12.5% of the task's time.
5. **Best snapshot and final check.** The harness keeps the version with the fewest gaps (missing, blank, format/template, script FAIL lines) and rolls back if the last fix made it worse.

Every model call has:

- a 1,200 s timeout with resend;
- a wrap-up message with `tool_choice=none` when a step runs out of time;
- "minutes left" on tool results;
- blocked repeats of an identical write;
- a pushback when a reply only *promises* work.

## 2. Engineering reasoning: each part targets a measured failure

I logged 84 numbered experiments. Each component traces to dev evidence:

| Component | Failure it targets |
|---|---|
| Numbered S/D lists | The gate ignored a prompt-only "check the source conditions" (EXP-062/063). |
| Harness-checked named files | The gate printed 14 PASS lines for a `.docx` that was never written, and the task scored 0 (EXP-029). |
| Gate as a reusable script | Free-form verdicts drifted between rounds. |
| Mechanical format checks | Gates passed files the grader could not open, and malformed IFC/DXF (EXP-030/045). |
| Resend cap + review round | Stuck FAIL lines used up whole fix rounds (EXP-037/039, EXP-051/052). |
| Best snapshot + rollback | Later fix rounds broke better earlier versions. |
| 12.5% per-round cap | 8–9 runaway rounds used 66% of fix-round model time (EXP-070). |
| Blank-file check (last change) | gpt-oss-20b shipped header-only CSVs that its own gate passed (EXP-080/082). |

Two rules held throughout:

- **Generic only.** No task-name logic; the harness never reads grading files.
- **Degrade, don't crash.** A check that cannot run is skipped, a failed call is retried, and the best snapshot is kept.

## 3. Insight and failure analysis

![failure breakdown](figures/failure_breakdown.png)

Final run (EXP-083), per grader type:

| Grader type | Tasks | Mean | Zero scores |
|---|---:|---:|---:|
| Rubric (LLM judge) | 14 | 0.111 | 1 |
| Scripted checks | 12 | 0.031 | 8 |
| Checks + judge | 3 | 0.052 | 0 |

I classified every zero from the grader's own output files (`metrics.json`, `grade.json`):

- **Format (2).**
  - The IFC site model's elements have no body geometry.
  - The MEP routing `solution.py` has an unterminated string.
- **Format or content (1).** In the MV conveyance study, 5 designs were "missing or unparseable".
- **Content (3).**
  - The routing-offset model is clash-free but routes 0 mm.
  - The device takeoff is valid but scores 0.
  - The judge cited a wrong mesh parameter in the LES memo.
- **Engineering (1).** The wind diaphragm design is not feasible in all scenarios.
- **Invalid, cause not visible (2).** Heat rejection and cooling-water flush. Cooling-water scored 0.047 in an earlier run.

What I take from this:

1. **Judge tasks carry the score; scripted tasks set the floor.** A mostly right memo earns partial credit. In a scripted task, one unreadable file or failed gate zeroes everything. Those tasks are mostly geometry and optimisation.
2. **The harness can still pick the wrong "best".** In MEP routing the harness's own check flagged `SYNTAX: line 24` in `solution.py`. The final check then rolled back to the round with the fewest gaps, which still held that error, and the grader could not run it. A file that won't run should outrank a schema gap. I found this too late to ship.
3. **A model's self-check is not a check.** Moving checks into code that opens the files removed the "PASS over nothing" failures. Yet code checks only see form: after the blank-file check sent gpt-oss's empty takeoff back, it filled the table with `UNKNOWN`/0 and still scored 0 (EXP-082).
4. **Local scores are noisy.** One rubric task moved 0.16 on the same submission. Repeat runs of a task differ by up to 0.1. So I judged a change by the 29-task mean, and by whether the failure type it targeted disappeared, not by single-task scores.

## 4. Cross-model generalizability

![cross model](figures/cross_model.png)

EXP-080 ran **gpt-oss-20b** (MXFP4, local, 131K context) on all 29 dev tasks. The only switches were `model_api` and the base URL. The judge was the same local Gemma. Its commit, `7181cab`, is the submitted loop minus the blank-file check that this run motivated. The Gemma side is EXP-083.

- **Score.** On the 26 tasks graded under both models, the mean was **0.0573 vs 0.0639** (90% of Gemma). gpt-oss scored higher on 6, lower on 10, and equal on 10. On `pre-application-capacity-response` it reached 0.359, against 0.103.
- **Cost.** On the 27 tasks it ran, it used 21.9 task-hours and 161M input tokens, against 34.1 h and 257M for Gemma.
- **Errors.** None at the call level.

The loop transfers across model families. What changes with the model is how much the mechanical checks must catch.

**Same model, other harnesses.** The PLE leaderboard (dev set, read 2026-12-29) lists Gemma 4 26B on the same 29 tasks:

| Harness | Dev mean |
|---|---:|
| **This harness** (1 run, local Gemma judge) | **0.072** |
| openhands | 0.053 |
| agy | 0.052 |
| opencode | 0.040 |
| claude-code | 0.035 |
| pi | 0.033 |
| hermes | 0.029 |
| codex | 0.007 |

The leaderboard averages three runs judged by Claude Opus 5.5; mine is one run judged by local Gemma, so the gap is suggestive, not proven.

**Why Neon for Stage 2.** On that leaderboard the model moves the score far more than the harness: Neon scores 0.450–0.525 on the hidden tasks across the seven, Gemma 0.007–0.045.

## 5. Efficiency and scaling

![score vs compute](figures/score_vs_compute.png)

EXP-081 ran the 7 core dev tasks under four time budgets, one run each, at `4a5b946` (the loop before the blank-file check):

| Budget | 7-task mean | Input tokens |
|---|---:|---:|
| 15 min | 0.078 | 7.5M |
| 30 min | 0.093 | 12.3M |
| 1 h | 0.082 | 17.6M |
| No cap | 0.057 | 29.4M |

- **The plateau.** It sits at about 30 minutes: going from 30 minutes to no cap spends 2.4× the tokens for no gain.
- **Noise.** An earlier no-cap run on older code scored 0.096 with 23.9M tokens (EXP-074). I read this as no visible gain (n=1), not harm.

Across harness versions on all 29 tasks:

| Run | Input tokens | Task-hours | Mean |
|---|---:|---:|---:|
| EXP-039 | 99.1M | 13.3 | 0.0673 |
| EXP-070+078 | 230.7M | 37.3 | 0.0672 |
| EXP-083 | 263.1M | 34.7 | 0.0717 |

That is about 2.7× the tokens for +0.004. Most of those tokens bought reliability, not score.

Final-run cost (EXP-083):

- about 1.2 task-hours per task;
- 95% of input tokens served from the prompt cache;
- 6.33M output tokens.

For score × cost, the cheap levers are the phase shares (`PLAN_SHARE`, `CHECK_SHARE`, `FIX_ROUND_SHARE`) and early stopping. A 30-minute cap would roughly halve cost on these 7 tasks. I kept the full budget because hidden tasks may need it. The heaviest dev task used 29.4M tokens, under the 100M cap; the pinned window keeps Neon's 1M context from inflating that.

## 6. Limitations

- The harness has no full run on its declared model, and its checks were tuned on small models' failures.
- In the Neon trial, both wrap-up calls came back empty (cause unconfirmed). In the final Gemma run, 6 of 29 tasks reached a wrap-up, all long ones, so long Neon tasks may lose a step's answer.
- Most comparisons are single local runs at temperature 1.0, graded by a local judge, not the official one.
- IFC routing and site-model tasks stayed at or near 0 throughout.
- `kit check` warns that `permission-to-operate-memo` has an empty `final_message.md`. Its deliverable is present and graded.
- Four tasks' `wiki_dump.sql` contain an RSA key that the task's own Wiki.js container generated. Editing them would break the artifacts manifest.

## 7. Reproduce

```
git clone https://github.com/zivkao/kaggle-agent-harness-physical-engineering entry && git -C entry checkout 424e7c9feb0785fadade552c60d21c7f5c3878d7
uv run python -m kit check ../entry --env-file ../local.env --rebuild
uv run python eval/run.py --artifacts ../entry --env-file ../local.env
```

Per-task data is in `docs/writeup/tasks083.csv`, `budget_sweep_exp081.csv` and `crossmodel_gptoss20b.csv`. The experiment log is `docs/EXPERIMENTS.md`.
