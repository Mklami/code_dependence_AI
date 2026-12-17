# AIDev Java dependency study: scale-up (protocol v1)

This directory holds the expanded study. Pilot outputs in `../pilot`, `../pilot2` and `../pilot3` are read-only inputs and are hash-verified by every script. The protocol is in [PROTOCOL_v1.md](PROTOCOL_v1.md) and [config_v1.json](config_v1.json). Progress and deviations are logged in [PROGRESS_SCALEUP.md](PROGRESS_SCALEUP.md). Results are in [SCALE_UP_REPORT.md](SCALE_UP_REPORT.md), and column definitions in [DATA_DICTIONARY.md](DATA_DICTIONARY.md).

## Requirements

- Python 3.10 with pyarrow and numpy (`/opt/homebrew/opt/python@3.10/bin/python3.10`)
- JDK 25 or later (javac 26.0.1 was used)
- git 2.39 or later
- An authenticated GitHub CLI; only read-only `GET` calls are made

No build tool, project script, hook or annotation processor is ever run. javac only parses and attributes source.

## Commands

```sh
PY=/opt/homebrew/opt/python@3.10/bin/python3.10
cd scaleup
$PY test_scaleup.py                              # regression tests
$PY frame.py                                     # frame reconciliation, seeded order, manifest
$PY validate4.py run pilot3                      # rerun of the pilot-3 sample (agent + comparison PRs)
$PY validate4.py run cohort                      # rerun of the original 83-method cohort PRs
$PY validate4.py run controls                    # the 15 pilot-3 positive controls
$PY validate4.py report                          # crosswalks, paired coverage, audit comparison
$PY batch.py --batches 1 --workers 2             # first operational batch (ranks 21-30)
$PY batch.py --batches 2,3-56 --workers 3        # pilot repositories, then the rest of the frame (resumable)
$PY analyze4.py                                  # assemble and analyse the processed frame
$PY analyze4.py --source validation/pilot3       # same analysis on the validation rerun
$PY audit4.py                                    # blinded review sample from the expansion
$PY audit4.py replacements                       # replacement of the six pilot-3 zero-gain slots
$PY archive4.py                                  # compact archive of derived tables and logs
```

To resume after an interruption, run the command stored in `data/run_state.json` (`resume_command`). Finished repositories are skipped, and every GitHub response, scope map, dependency resolution and tree analysis is cached under `.cache/`. To save disk space, the clone and tree analyses of each repository are deleted once its outputs are written.

## Layout

| Path | Content |
|---|---|
| `su.py` | paths, configuration, frozen checks, cached read-only GitHub access |
| `frame.py` | stage 1: frame and order |
| `scope.py` | production-scope classifier (section 2) |
| `Evidence4.java` | javac collector: types, declarations with metrics and triviality, sites, bindings, overrides |
| `trees4.py` | blobless clones, blob batches, scope maps, per-tree evidence |
| `deps4.py` | compile-classpath resolver (pilot-3 rules) |
| `intro4.py` | introductions (section 3) |
| `measure4.py` | site rules, caller lineage, gained/lost/net bounds, locating declarations |
| `run_repo.py` | one repository end to end: verification, introductions, comparisons, measurement |
| `batch.py` | resumable, disk-aware batch runner |
| `validate4.py` | validation reruns and report |
| `analyze4.py` | outcome tables, RQ1–RQ3, sensitivity checks, integrity checks |
| `audit4.py` | review sheets |
| `archive4.py` | review archive |
