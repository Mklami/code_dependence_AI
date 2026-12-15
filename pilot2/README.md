# Follow-up pilot: can new external callers be measured?

This directory implements `AIDev_followup_pilot.md`. It reads the frozen first-pilot exports and caches in `../pilot/` and never writes there. Results, limits and the recommendation are in `PILOT_2_REPORT.md`. Field definitions are in `DATA_DICTIONARY.md`.

## Reproduce

Run from `pilot2/` with the interpreter that has PyArrow 21.0.0 (on the pilot host: `/opt/homebrew/opt/python@3.10/bin/python3.10`) and the first pilot's JDK (javac 26.0.1; set `PILOT_JDK` if it is not at the default path).

```sh
PY=/opt/homebrew/opt/python@3.10/bin/python3.10
$PY common.py          # verify pilot-1 SHA-256 inventory; reproduce baseline cross-tabs
$PY trees.py           # 22 trees: parse-only site census + module-scoped bind pass (cached per tree)
$PY measure.py         # site decisions, L/U sets, bounds, coverage, unknown reasons
$PY validate2.py       # diff search, validation sheet, sensitivity, strata, integrity checks
$PY comparisons.py     # comparison screen (GitHub API GETs; cached)
$PY test_followup.py   # bounds, lineage, receiver-hierarchy and classification fixtures
$PY report_tables.py   # paired before/after tables used in the report
$PY archive.py         # review archive of derived tables and notes
```

`trees.py` fetches each declared direct compile dependency with a concrete version from Maven Central over HTTPS. It verifies the published SHA-1, caches the jar under `.cache/m2/` and logs its SHA-256 to `.cache/artifacts.log`. Javac only reads these jars as class files (`-proc:none`, `-implicit:none`). No repository build script, plugin, annotation processor or test runs. Set `PILOT2_OFFLINE=1` to forbid network access after the cache is warm. `fx_jars.py` is the earlier, OpenJFX-only stager and is kept for provenance; `trees.py` now subsumes it.

A tree analysis is reused only if its stored `version` equals `trees.VERSION`. Bumping the version forces a rebuild. Every stage is restartable: outputs are written to a temporary file and renamed. `comparisons.py` reuses the frozen pilot-1 API cache before it calls GitHub, and `gh` uses the existing CLI login. No credential is written to files or logs.

## Stages kept for comparison

- `../pilot/data/`: the original pilot (unchanged; checked against `../pilot/REPLAY_SHA256.txt` on every run).
- `data/stage_a/`: the first follow-up pass (module-scoped binding, OpenJFX jars, audited receiver patterns, L/U bounds), before the receiver-hierarchy rule and the corrected dependency model.
- `data/`: the final follow-up pass.
