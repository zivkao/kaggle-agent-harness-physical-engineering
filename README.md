# PLE Solo Harness

An agent harness for the Kaggle hackathon [Google - Agent Harness on Physical-Engineering's Last Exam](https://www.kaggle.com/competitions/physical-engineerings-last-exam). One open model (Gemma 4 26B) plays every role in a plan → work → check → fix loop. The checks that decide what gets fixed are run by the harness, not the model.

## Submission

| Item | Value |
|---|---|
| Submission commit | `424e7c9feb0785fadade552c60d21c7f5c3878d7` |
| Branch / tag | [`release-neon`](https://github.com/zivkao/kaggle-agent-harness-physical-engineering/tree/release-neon) / `submission-neon` |
| Declared model | `google-cloud/gemini-4-neon` (`submission.yaml`) |
| Model behind `artifacts/` | local Gemma 4 26B, at `d307628` (branch `release`, tag `submission-exp083`) |
| Contents | harness frozen at `1995ac8`, plus `artifacts/` from the final 29-task dev run (EXP-083) |

The submission commit changes only `submission.yaml` since `d307628`: the declared model, its reasoning effort and a pinned context window. `main` holds the same harness plus later documentation, with the development `submission.yaml`. Use the `release-neon` branch or its tag to reproduce the submission. Checksums and verification are in [docs/RELEASE.md](docs/RELEASE.md).

## Results on the 29 public dev tasks

- All 29 tasks delivered their outputs, and every run ended with a `done` frame.
- Local dev mean **0.0717**, with 20 tasks above 0. An offline regrade of the committed `artifacts/` gave 0.0733.
- Scores come from a local Gemma 4 26B judge at temperature 1.0, not the official grader. Treat any one task's score as ±0.1.
- These scores come from local Gemma 4 26B, not from the declared model. The only Neon runs are a passing `kit check` and one dev task cut to 20 minutes, which wrote no deliverable and scored 0.
- Apart from that Neon trial (about $5.40), all development ran on local open models (llama.cpp `llama-server` behind a LiteLLM proxy).

The full write-up, with failure analysis, cross-model results (gpt-oss-20b) and a compute budget sweep, is [docs/writeup/WRITEUP.md](docs/writeup/WRITEUP.md).

## How it works

![architecture](docs/writeup/figures/architecture.png)

`serve.py` splits each task's time budget into phases:

1. **Plan** (10% of time, read-only tools). The plan includes numbered source conditions and discrepancies, which every later check quotes.
2. **Work.** Full tools, plus a helper that reads back xlsx/docx/pdf/IFC/DXF files and starts outputs from the task's own templates.
3. **Files check** (no model). Missing, empty or unreadable deliverables get one push to fix.
4. **Check-and-fix loop** (up to 5 rounds). The model writes a gate script once, and the harness reruns it every round. The harness adds its own checks: template gaps, IFC/DXF format, `.py` compile and blank files.
5. **Best snapshot.** The version with the fewest gaps is kept; a fix that makes things worse is rolled back.

Every model call has a timeout with resend, a forced wrap-up when time runs out, and a block on repeated identical writes. A check that cannot run is skipped rather than crashing the task.

## Repository layout

| Path | What it is |
|---|---|
| `serve.py` | The harness: phases, checks, fix rounds, snapshots |
| `taskbridge.py` | Task bridge from the official `plan-verify` starter |
| `submission.yaml`, `requirements.txt` | Build and serve config read by the competition kit |
| `artifacts/` | Final dev-run outputs (on `release` and `release-neon` only) |
| `tests/` | Mock contract tests and the fault / injection suite (`p7_mock_test.py`) |
| `docs/EXPERIMENTS.md` | Log of the 84 numbered experiments behind each design choice |
| `docs/writeup/` | Write-up, figures and per-task CSVs |
| `docs/RELEASE.md` | Release note, checksums and verification |

## Reproduce

Requires the official competition repo [google-research/ple](https://github.com/google-research/ple), Docker, `uv`, and a `local.env` placed outside both repositories (template: [local.env.example](local.env.example)). Run in WSL2 or Linux:

```bash
git clone https://github.com/zivkao/kaggle-agent-harness-physical-engineering entry
git -C entry checkout 424e7c9feb0785fadade552c60d21c7f5c3878d7
cd ple    # the official repo, next to entry/
uv run python -m kit check ../entry --env-file ../local.env --rebuild
uv run python eval/run.py --artifacts ../entry --env-file ../local.env
```

The first command builds and smoke-tests the harness. The second regrades the committed `artifacts/` without rerunning the tasks.

## Development notes (中文)

開發過程的文件以中文撰寫：[progress.md](progress.md)（進度與日誌）、[DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md)（開發書）、[SETUP.md](SETUP.md)（環境建置）、[docs/ENVIRONMENT.md](docs/ENVIRONMENT.md)、[docs/INCIDENTS.md](docs/INCIDENTS.md)。

## License

Apache 2.0, see [LICENSE](LICENSE). `taskbridge.py` and the starter structure come from Google's official `plan-verify` starter.
