# MarketHarness

An offline test harness for market research decisions. Give a reviewer a snapshot of the evidence available at a deadline, check its proposal, and save the result alongside any simulated fill.

The first experiment asks whether a late earnings estimate can influence a decision and whether retrying after a crash can create a second position. It uses fictional data and a deterministic reviewer. No broker, model, network access or API key is required.

## Run it

Use Python 3.10+ from the repository root. The only dependencies are in the standard library.

```sh
python3 -m marketharness run first
python3 -m marketharness inspect first
python3 -m marketharness run stale --scenario stale
python3 -m marketharness run missing --scenario missing
python3 -m unittest -v
```

Acme is a fictional company. A morning estimate gives it a 62% chance of reporting quarterly revenue above $1 billion. A revision raises that to 91%. The revision was issued two minutes before the cutoff but arrived three minutes after it. Another estimate concerns a different question.

| Scenario | What the reviewer sees | Decision | Paper result |
| --- | --- | --- | --- |
| `base` | Morning estimate | 62% | One unit at $0.56 |
| `stale` | Morning estimate | 62% | Quote too old, no fill |
| `missing` | No eligible estimates | Abstain | No fill |

The saved receipt includes the full input snapshot for debugging. Only eligible estimates reach the reviewer. Times are Unix seconds, probabilities use basis points, and a price tick is $0.0001. The example simulates a single $1 binary contract with a two-minute quote lifetime. It omits fees, slippage and depth.

## What to trust

- [Decision logic](marketharness/core.py) checks every estimate shown to the reviewer, even if the final citation is valid. The reviewer can cite an estimate or abstain. Code decides whether to simulate a fill.
- [Storage](marketharness/store.py) writes the decision and optional fill together in SQLite. A retry with the same run ID and inputs returns the saved receipt. Different inputs require a new ID.
- [Tests](tests/) cover late evidence, invalid references, concurrent retries and abrupt worker exits on both sides of a commit. The guarantee applies to one local database and a stable run ID.

Runs stay in `.marketharness/runs.db` by default. Use `python3 -m marketharness --db path/to/runs.db run first` to isolate an experiment. Inspection opens the database read-only.

## Next experiment

Compare two reviewers on the same frozen inputs. Start with cases where estimates conflict or evidence is missing. Measure unsupported decisions and unnecessary abstentions before choosing a model or connecting a paper broker.
