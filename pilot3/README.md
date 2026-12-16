# Pilot 3: automated extraction, positive-control recall, 20-repository sample

This directory implements the pilot-3 instructions. It reads `../pilot/` and `../pilot2/` only. Each stage starts by checking `../pilot/REPLAY_SHA256.txt` and `FROZEN_PILOT2_SHA256.txt` (pilot-2 hashes recorded before pilot 3 began), and stops if any earlier output has changed. Findings are in `PILOT_3_REPORT.md`; field definitions are in `DATA_DICTIONARY.md`.

## Run order

On the pilot host, use `/opt/homebrew/opt/python@3.10/bin/python3.10`, which has PyArrow 21.0.0, with javac 26.0.1 (the pilot-1 `PILOT_JDK` default). Run every command from `pilot3/`.

```sh
PY=/opt/homebrew/opt/python@3.10/bin/python3.10
$PY test_pilot3.py                                       # fixtures (synthetic; not empirical)
# Section 1: frozen 83-method cohort, fully automated
$PY cohort83.py p2auto ../pilot2/.cache p2auto_p2trees   # pilot-2 rules minus AUDITED/witnesses, pilot-2 evidence
$PY cohort83.py p3     ../pilot2/.cache p3_p2trees       # general single-pass rules, pilot-2 evidence
$PY cohort_trees.py e transitive                         # pilot-3 evidence (Evidence3 + transitive classpath), 22 trees
$PY cohort83.py p3 .cache/trees p3_p3trees e-e3-2-       # general rules, pilot-3 evidence
# Section 4: 20-repository sample
$PY sample3.py                                           # frozen screen, seed-42 order, queue (20 repos x <=5 agent PRs)
$PY collect3.py                                          # GitHub metadata (GET, cached), tips, integration verification
$PY stage_intro.py agent                                 # introductions + snapshot plans
$PY comp3.py                                             # widened +/-180-day comparison screen (<=30 candidates, stop at 2)
$PY stage_intro.py comparison                            # comparison introductions + plans
# Section 2: positive controls
$PY controls3.py                                         # independent diff-based search, selection
# Sections 2-4: evidence and measurement
$PY measure_sample3.py agent comparison                  # trees, RQ1a/RQ1b, override flags, control recall
# Section 5-6
$PY audit3.py                                            # human_audit_sample.csv: 55 rows incl. 30 zero-gain, all pending_human_review
$PY tables3.py                                           # report tables
$PY archive3.py                                          # review archive (derived tables and notes only)
```

## Repository access and safety

- **Original five repositories:** `git clone --shared` of the frozen pilot-1 mirrors. Objects are read through git alternates, so pilot-1 mirrors are never written. PR heads needed for squash verification are fetched into the pilot-3 clone only.
- **New repositories:** blobless single-branch clones (`--filter=blob:none`). Only the production Java blobs of each analysed tree are fetched, in batches by object ID. Branch tips are frozen in `data/frozen_tips3.json` when a repository is first cloned.
- **Never run:** checkouts, hooks (`core.hooksPath=/dev/null`), builds, Gradle/Maven, annotation processors (`-proc:none`) or project scripts.
- **Dependencies:** jars and POMs come from Maven Central and from repositories the project itself declares. Each file is SHA-1 checked against the repository's published checksum and logged with its SHA-256 in `.cache/artifacts.log`. Javac reads the jars only as class files.
- **GitHub:** read-only `gh api --method GET` calls through the existing CLI login, cached in `.cache/gh-*.json`. Pilot-1 and pilot-2 caches are read first. No credential is written to a file or log.
- **Offline replay:** set `PILOT3_OFFLINE=1` to forbid new artifact downloads once the cache is warm.
