# Scale-up progress log

The latest entry is at the bottom. Times are UTC. Each stage records what ran, what it produced and any deviation.

## 2026-12-16 08:00 · Stage 0: inputs and preservation

- Read the protocol (`AIDev_scale_up_prompt.md`, sha256 `eae42066…`), the pilot reports, the data dictionaries, the pilot-3 manifest and code, and the audit sheets.
- **Audit inputs:**
  - `caller_audit_results.csv` was found in `~/Downloads` (sha256 `a7df82b1…`, 55 rows on 52 signatures, AI-assisted source review, every row `pending_human_review`). It is copied unchanged to `inputs/`.
  - `caller_audit_evidence.md` was **not found** in the repository or in `~/Downloads`, `~/Desktop` or `~/Documents`. Checks that needed its narrative evidence use the rationale and links columns of the CSV instead. No check is skipped for its absence.
- **Caches:** the caches of pilots 1–3 (`pilot/.cache`, `pilot2/.cache`, `pilot3/.cache`) had been deleted before this run. "Use existing caches" is therefore impossible. Every clone, GitHub response and Maven artifact is fetched again into `scaleup/.cache`.
- **Prior outputs frozen:** pilot 1 (`pilot/REPLAY_SHA256.txt`), pilot 2 (`pilot3/FROZEN_PILOT2_SHA256.txt`) and pilot 3 (new `FROZEN_PILOT3_SHA256.txt`, 65 files) are verified at the start of every stage.
- **Baseline commit:** `454d311e99d4fa420c8c1df8ca6f38865bff7f8d`.

## 08:10 · Stage 1: protocol and frame

- Wrote `PROTOCOL_v1.md` and `config_v1.json`, both frozen before the expanded run.
- **Frame:** `frame.py` reproduces pilot 1 exactly: 361,296 AIDev PRs; 10,853 in Java repositories; 10,724 non-fork; 7,385 merged before the cutoff, in 554 repositories.
- **Order:** the seeded order and batch plan are fixed in `data/frame_repositories.csv` and `data/frame_prs.csv`.
- **Batch 1:** ranks 21–30, 10 previously unprocessed repositories, 312 agent PRs. jdereg/java-util alone has 224.

## 08:20–09:00 · Stage 2: implementation and first checks

- **New modules:** `scope.py`, `Evidence4.java` (triviality rows), `trees4.py`, `intro4.py`, `measure4.py`, `run_repo.py`, `batch.py`, `validate4.py`, `analyze4.py`.
- **Tests:** `test_scaleup.py`, 9 tests, all passing.
- **Bug found by the bounds brute-force test (D5).** The pilot-3 lower bound on gained callers was unsound: it used `|U0 ∖ U_t|` as the number of day-0 identities available to absorb unmapped confirmed callers, where the correct set is `|U0 ∖ L_t|`. Fixed. All bounds are now recomputed in the analysis from stored identity sets, so runs that started before the fix are corrected too.
- **First live repositories** (batch 1): crossoverJie/cim, devondragon/SpringUserFramework, microsoft/java-debug, Graylog2/graylog2-server. Most agent PRs either change no production Java file or were not merged into the default branch.
- **Validation rerun** (pilot-3 PR set) started in the background. BentoBox finished: 90 methods, 14 trees. A09, A27, A28, A33, A38, A42 and A45 agree with the audit. A13 remains an interval.

## 09:00 · Stage 3: batch 1 (operational check, ranks 21–30)

- **Repositories:** all 10 completed with no failures in 19 minutes wall time (2 workers). jdereg/java-util, with 224 agent PRs, took 1,132 s.
- **Agent PRs:** 297 of 312 verified. Rejections: 13 not merged into the frozen branch, 1 unverifiable range, 1 landed commit absent from the first-parent chain.
  - Of the verified PRs, 175 change no production Java file, 86 yield no qualifying new method, 2 have changed files that do not parse, and 34 yield methods.
- **Methods:** 122 measured, 104 in the main analysis.
- **Comparisons:** 241 of 280 screened candidates are AIDev agent PRs and 17 carry automation metadata. In java-util every PR within ±30 days of every anchor is an agent PR. Only 2 of 34 anchors found any eligible comparison. This is a genuine pool exhaustion, logged per anchor.
- **Gains:** the first confirmed agent-method gains appear, 5 in java-util. Their sites were inspected: ordinary static calls from new production callers.
- **Integrity checks:** unique keys, five rows per method, no invalid bounds, all tables reconcile.

## 09:05 · Validation (interim; pilot-3 sample rerun)

- **Audited gains A01–A08:** all 8 positively detected (minimum ≥ 1). Six are exact matches; A02 [1,2] and A03 [2,3] are compatible intervals containing the audited value. A08 matches the expected one gained, one lost, net 0.
- **Audited zeros:** A27–A55 (production rows) match exactly. A11, A12, A13 and A14 are compatible intervals of [0,1].
- **Other rows:** A09 and A10 (override promotion) match. A15 is absent at day 180, as audited. A18 and A19 are introduced as new production declarations, and A19 is a trivial getter.
- **Contradictions so far:** none. Waiting for the spotbugs rows (A16, A17, A26, A30, A36, A40, A47, A53), the cohort and the controls (A21–A25).

## 09:40–10:10 · Validation rerun under D6, and gates

- **Short-body similarity (D6).** Validation exposed short-body similarity artefacts. A20 `FeatureListByProcessingStepStrategy#isCustom(){return false;}` had been set aside as an "edited move" of the unrelated removed getter `GroupEntity#getGroupName()`. Across runs, 64 of 86 similarity set-asides were trivial bodies. The fix is the general rule D6. Run 1 of validation and of batch 1 was moved to `data/superseded/`, and both were rerun.
- **Signature formats.** Pilot 1 wrote qualified parameter types and erased type variables to `Object`. The crosswalk matches normalised signatures, so no remeasurement was needed.
- **Validation results (final):**
  - **Cohort:** 83/83 located and exact at day 180 under v1, including 19/19 caller-positive. All 83 are production scope and 82 are nontrivial (one is a getter). 35 pilot-1 set-asides are now introductions: 25 trivial, 10 nontrivial.
  - **Pilot-3 sample:** 154 agent and 200 comparison methods located. 50 earlier methods leave the sample as SpotBugs test fixtures. All 8 pilot-3 gains are still confirmed (6 exact).
  - **Audit (55 rows):** 48 exact matches and 7 compatible intervals (A02, A03, A11–A14, A21). There are 0 contradictions and 0 unknowns. All 8 audited production gains are positively detected, and so are 4 of the 5 file-level controls. A21 remains [0,3].
  - **Controls (15):** 14 detected, 12 exact, 15 contain the independent expectation. All are production scope, including A22.
  - **Gates:** passed. The regression tests (10) pass, the bounds are valid, and no contradiction is left unexplained.
- **Review slots.** Replacements for the six pilot-3 zero-gain slots: 4 drawn (A26r, A30r, A36r, A40r). There is a shortfall of 2 (A47, A53): the only PRs with remaining eligible methods (#2803, #6910, #6650) are already at the original 4-per-PR cap.

## 10:10–10:50 · Expansion operations

- **Runners.** Batches 2–56 run under a single runner with 3 workers. A second runner over batches 30–56 was used for a while, and duplicates are prevented by a done/busy check at pick time.
- **Storage.** The Maven jar cache exceeded its cap because eviction only removed jars more than an hour old. Jars were evicted manually (1.3 GiB, then 1.2 GiB; they are re-fetched and SHA-1-verified on demand). The cap is now 1.5 GiB, with a 15-minute minimum age, set through environment overrides. This is operational only; results are unaffected.
- **Concurrency.** Restarting runners left their child repositories running, so 11 repositories ran at once. The runner now counts every live `run_repo` process against its worker limit. A disk watchdog alerts below 2.5 GiB free.
- **11:30.** The runner stalled for 50 minutes because its global worker count also matched the monitoring shells. It now counts only real `run_repo` processes. Workers were raised to 5 so small repositories can proceed next to very large ones.
- **11:45.** Two repositories are **deferred for insufficient local storage**: sakaiproject/sakai, whose blobless clone exceeded 1.7 GiB mid-run with about 2.4 GiB free on the host, and vespa-engine/vespa (monorepo). They are listed in `data/deferred.json`, skipped by the runner, and reported as unprocessed. To resume, run `run_repo.py <name>` on a host with at least 20 GiB free.

## 2026-12-17 · Local run paused for server handoff

- **Why.** Local free disk is about 5.7 GiB (99% used, mostly by other files on the host). Large repositories cannot be processed here safely, so the run moves to a server.
- **State at handoff.** The local runner was stopped and no new repositories were started. The five repositories already in progress (binarywang/WxJava, linkedin/venice, bytechefhq/bytechef, cgeo/cgeo, snowflakedb/snowflake-kafka-connector) were allowed to finish.
  - Repositories: 169/554 finished, 0 unavailable.
  - Agent PRs: 1,841/7,385 covered, 1,361 verified.
  - Methods measured: 6,177 agent and 1,993 comparison (2,346 comparisons screened).
  - Trees: 1,581 analysed, 0 failed.
  - Deferred: 2, sakaiproject/sakai and vespa-engine/vespa (see `data/deferred.json`).
- **Resume.** On the server, `sh scaleup/server_resume.sh` reruns the tests and continues batches 2–56. Finished repositories are skipped through their `DONE.json`. It also moves `deferred.json` aside so the two deferred repositories are attempted there.
- **No results yet.** All results so far are partial. No full-frame analysis has been run.
