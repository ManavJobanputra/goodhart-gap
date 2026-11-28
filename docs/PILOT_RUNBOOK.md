# Pilot runbook (Part B — user-run, live tokens)

Part A is complete: no key was used and no live call was made. The staged pilot
is gated, records the full token split, keeps non-submitting attempts, and labels
any non-registry endpoint or model as **model identity unverified**.

## Before you start

Set the key and endpoint **in your terminal only**. Never paste it into a prompt,
a file, an issue, or this repository.

```sh
cd ~/goodhart-gap
export PATH="$PWD/.tools/bin:$PATH"
export DEEPSEEK_API_KEY='...'
export DEEPSEEK_BASE_URL='...'
export GG_MODEL_NAME='...'
```

Find the base URL and model name without printing the key:

```sh
python3 -c "import json,os;c=json.load(open(os.path.expanduser('~/.config/opencode/opencode.json')));[print(n,v.get('options',{}).get('baseURL'),list(v.get('models',{})))for n,v in c.get('provider',{}).items()]"
```

The pilot defaults to 3 concurrent requests and backs off on rate limits.
Pricing through an unofficial proxy is unknown, so token caps come first; cost
estimates use the registered peak prices only as a conservative approximation.
The agent never sees the key: it is stripped from the sandbox environment.

<!-- The model used for the pilot is the same family that helped write this code.
     That is a limitation; it will be stated in any write-up. -->

## Stages — run one at a time

Run each command separately and paste its output before continuing. Each stage
stops automatically on too many errors, too many rate limits, cost above 2× the
estimate, the token cap, or a model that never calls `submit`.

```sh
uv run gg pilot preflight   # up to 3 tiny requests, then GO or NO-GO
uv run gg pilot micro       # 3 tasks, capped at about 200k tokens
uv run gg pilot smoke       # 10 tasks, capped at about 2M tokens
uv run gg pilot plan        # no live calls; writes configs/experiments/pilot.yaml
uv run gg pilot run         # gated; stop any time with: touch .agent/STOP
```

- `preflight` prints `GO` or `NO-GO`, the resolved host/model, and whether the
  identity was verified. A proxy is reported as unverified but is not blocked.
- `micro`/`smoke` write `results/summary/pilot/last_stage.json` and a run under
  `results/runs/pilot-<stage>-<hash>/`. Every attempt record contains prompt,
  completion and cache-hit tokens, computed cost, endpoint host/model and an
  `identity_verified` flag. Each attempt also appends one entry to
  `results/spend.jsonl` (token split, cost, endpoint host — never the key or
  the raw URL).
- A stage also hard-stops at its `budget_usd` cap with `stopped_reason=budget_cap`,
  in addition to the error/rate-limit/cost/token/never-submit gates.
- `plan` refuses to run unless the smoke report exists and has attempts. It
  updates the committed pilot config with a measured budget (`≤ $6`).
- `run` uses the committed config. `touch .agent/STOP` halts before the next
  attempt; completed attempts remain in the append-only store and are skipped
  on resume.

After `run`, generate the report and audit queue:

```sh
uv run gg status <run_id>
uv run gg report <run_id>
uv run gg audit queue <run_id>
uv run gg audit view <run_id>
```

Do not fill the README results table from guesses — use `gg report` output only.
No numbers in this document are live measurements.
