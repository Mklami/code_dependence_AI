# Feasibility pilot

## 2026-12-14 — Intake

The local study repository has no commits or tracked files. The configured GitHub remote advertised no branch heads. No research task was visible in the conversation or available from a connected document session. The investigator has been asked to supply the protocol.

| Collection stage | Status | Count |
| --- | --- | --- |
| Repositories screened | Pending protocol | 0 |
| Repositories selected | Pending protocol | 0 |
| Methods extracted | Pending protocol | 0 |
| Method histories validated | Pending protocol | 0 |

These counts record work performed. They provide no evidence about the availability of eligible repositories or methods.

## Decisions and open questions

- Defer sampling and eligibility judgments until the task specifies the pilot. Choosing a convenience sample now could change the population under study.
- Keep attribution evidence separate from maintainability measurements. The study makes no directional assumption about code quality.
- Defer statistical hypothesis testing as requested.
- The missing task is the outstanding investigator input. Its definitions of AI attribution, dependence, method evolution and validation determine which observations can answer the research questions.

## Remaining work

Recover the protocol, record operational definitions, implement checkpointed collection and extraction, execute the pilot, and validate records against repository history. Report stage counts and exclusion reasons, limitations, field definitions and representative method histories alongside the feasibility assessment.

## Frozen inputs and initial screen

Recovered AIDev_pilot_prompt.md. The v5 revision is b8dc67df93e7c11f6f20c84129db7232eb1ec253. Projected reads verified 25,402 unique repository IDs and 361,296 unique PR IDs, all joined. Java accounts for 909 projects and 10,853 PRs. Requiring an explicit nonfork leaves 892 projects and 10,724 PRs. Requiring a pre-cutoff merge timestamp leaves 554 projects and 7,385 PRs before branch verification. SHA-256 of seed 42 and stable ID determined the order. Five repository slots yield eleven agent candidate slots. The first is PeerBanHelper #1309.

## Origin and integration

Checked eleven sampled agent PRs, two nearest candidates per anchor and 32 distinct PRs after deduplication. In these records, AIDev uses the GitHub issue ID for the PR, which differs from the pull endpoint's numeric ID. Verified this against GitHub issue/search records, retained both IDs and screened all candidate issue IDs against the actual full-index ID column (7,685,281 rows). Thirteen distinct comparison candidates had automation, index or explicit AI evidence. Fifteen PRs had a verified range. Three landed SHAs were absent from the frozen default branch first-parent chain and one agent PR targeted a different branch. The initial pair yielded no verifiable method observations. Both groups continued within the prespecified budget.

## Extractor checks in progress

Javac parses Git blobs from each integrated tree and attributes calls with annotation processing disabled. Missing build dependencies cause partial resolution. Save observed edges but withhold counts claimed to be complete on erroneous trees. Five local fixture tests passed, including a real multi-commit rebase equivalent, merge, squash, overloaded calls, method references, caller turnover, removal and history boundaries. Real source audits and denominator checks follow extraction.

## Completed pilot and final verification

- Executed all five seeded repository attempts and eleven agent attempts. The 687 pre-cap window links produced 22 comparison attempts, 21 distinct comparison candidates, 13 provenance exclusions, seven verified candidate links and two links with method-producing PRs on both sides of the same anchor. Two attempts beside the off-branch anchor were explicitly flagged ineligible.
- Recovered 15 integration ranges across four repositories. Nine PRs had production Java paths, six yielded methods. Final cohort is **9 agent-attributed and 74 comparison introductions**, with private and apparent zero-caller methods retained. The API-ID crosswalk, full-index checks, branch tips, exclusions and sampling caps are exported.
- Compared old/new declarations across files. Source inspection found three parser wrappers and one JSON conversion that moved previously inline operations into helpers. A token comparison against surviving edited methods also detected an extracted request helper. The 115 edited or refactoring candidates remain available for review.
- Recorded four baseline quality measures for all 83 methods. Collected 415 status rows from 22 distinct trees and 517 focal site rows. Whole-tree attribution resolved 72.2% of 1,703,133 invocation observations. Classpaths and generated dependencies remained incomplete; global clean-compilation coverage was zero.
- Added a parse-only upper bound on external caller classes, with pinned receiver evidence for two positive examples. Verified 51/83 endpoint changes (8/9 agent, 43/74 comparison), all zero gains. Kept 32 unknown. Whole-tree coverage and focal external completeness are separate fields.
- Nine synthetic fixture tests and 17 empirical integrity checks passed. The source audit has 27 entries. Replayed the pipeline offline and verified identical file hashes across all 29 data exports. Report, dictionary, data, representative histories, source pointers and run commands are in pilot/.
- No statistical testing or matching was conducted. Independent human review has not been performed.

## Remaining work and investigator decisions

The requested engineering pilot is complete. Before scaling, improve classpath resolution and independently adjudicate source scope, introductions and caller identities. Decide whether to include private methods in cross-class comparisons, how to establish historical main-branch status, and whether to broaden the comparison search in a future preregistered run. The certified endpoint preferentially covers zeros, and only one agent PR provided method-producing comparisons. See pilot/PILOT_REPORT.md for denominators, operating costs and the recommendation.

## 2026-12-15 — Follow-up pilot (AIDev_followup_pilot.md)

Work lives in `pilot2/`. The first pilot's outputs are unchanged, and every run checks them against `pilot/REPLAY_SHA256.txt`. The cohort stays frozen: 83 methods, 415 method-days, 22 trees, original source scope.

- **Baseline reproduced exactly.** The cross-tab is 49/15 for methods with no witnessed caller at merge and 2/17 for those with one. Of the 156 incomplete method-days, 45 had unresolved same-name calls. The remaining 111 split into 50 where every upper-bound class was already witnessed but uncertified (compilation errors, no pinned witness) and 61 where same-name calls had resolved to other declarations. All 45 unresolved cases trace to libraries missing from the classpath (ControlsFX, HttpComponents, javafx-web).
- **Stage A (earlier session).** Added module-scoped binding, OpenJFX jars, L/U sets with lineage-tracked class identities, audited receiver patterns, a diff search, a BentoBox `Util.resetHealth` positive control and the comparison rescreen. Exact day-180 counts rose to 77/83 (16/19 caller-positive). Outputs are kept in `pilot2/data/stage_a/`.
- **Final stage (this session).**
  - Fixed the dependency model: Groovy scripts, map coordinates, convention-plugin bundles, test configurations skipped. Direct jars are fetched from Maven Central with SHA-1 verification and read by javac as class files only. mzmine bind errors fell by 87%.
  - Added a receiver-hierarchy relation to the bind pass and an exclusion rule for non-denotable (anonymous/local) focal types. Seven fixture tests pass.
  - Result: **83/83 exact, 19/19 caller-positive, 415/415 method-days with L = U**. Every gain is 0 at day 180 and at every sampled follow-up. No previously verified count changed.
- **Checks.** Every added line in the diff search is explained (796 lexical hits; no missed new calling class). A seeded sample of 30 hierarchy exclusions is consistent with an independent subtype text search. The positive control is detected at [1,1] from day 30. Validation is by assistant source inspection; independent human review is pending.
- **BlueMapHook.createMarkerSet.** It became an override of a new abstract `MapHook` by day 180. `MapManager` calls it polymorphically, so runtime reach grew while the compile-time estimand correctly counts zero.
- **Comparisons.** Still 1 of 3 agent PRs (mzmine #3253 → #3249, #3250). The two BentoBox anchors each used all 20 candidates; 37 of the 40 were AIDev-indexed agent PRs. There is no exact method-profile overlap.
- **Cost.** About 3.4 minutes of incremental runtime, with a 272 MiB follow-up cache (230 MiB of fetched jars).

### Open decisions for the investigator

1. Whether to approve a fixed-budget feasibility sample for a descriptive RQ1. Prerequisites:
   - a prespecified real positive-control set
   - human or general-rule replacement of the per-method audited patterns
   - transitive and non-Central dependency resolution
2. Whether reuse through a newly introduced supertype is recorded as a secondary measure.
3. How to redesign comparisons for RQ2 before collecting more: a wider window, other repositories, or a relaxed profile. Preregister the choice.
4. Who performs independent human adjudication of the validation sheets and the #3250 introductions.

See `pilot2/PILOT_2_REPORT.md`.

## 2026-12-15 — Pilot 3 (automated scalability, positive-control recall, 20-repository sample)

Work lives in `pilot3/`. Every stage checks the pilot-1 and pilot-2 outputs by SHA-256 (`pilot3/FROZEN_PILOT2_SHA256.txt` was recorded before pilot 3 began). Both are unchanged.

- **Section 1: fully automated extractor.** No `AUDITED` patterns and no manual witnesses. On the frozen cohort it scores 83/83 exact and 19/19 caller-positive, with 0 gains.
  - On pilot-2 evidence, pilot 2's rules minus the per-method ones give 81/83, and the new general rules give 82/83.
  - The new evidence collector (`Evidence3`) matches the selected declaration by source line and records override evidence.
  - Two defects found by tests and checks were fixed before any result was used: missed varargs declarations, and the language level (mzmine read as release 8).
  - The resolver now handles Gradle variables, Maven POM chains and BOMs, declared repositories, SNAPSHOT metadata and transitive dependencies. Transitive resolution cuts cohort bind errors by 39%, but coverage was already 83/83 with direct dependencies alone.
- **Section 2: positive controls.** An independent diff search over 27 windows found 828 candidates; 15 existing methods were selected from 9 repositories.
  - Results: recall 14/15, exact bounds 12/15, and all 15 bounds contain the expected count. The one miss stays unresolved at [0, 3] because of error-typed arguments.
  - Two flaws were found and fixed. New caller classes without lineage had been dropped from the lower bound; a sound counting rule replaced this and is tested by brute force. The expectation rule had treated moved files as new callers; it now follows git renames and fully qualified class names. The first-run outputs are kept as `*_run1.csv`.
- **Section 3: `promoted_to_override`.** One promoted method in the frozen cohort (BlueMapHook.createMarkerSet, new supertype `MapHook`). One among agent methods (the same method) and one among comparisons (an existing supertype newly declaring the method).
- **Section 4: 20-repository sample.** The screen reproduces pilot 1. 60 agent PRs gave 43 verified PRs, 11 PRs yielding methods, 154 agent methods, and 5 repositories yielding methods.
  - RQ1a among cross-class agent methods: 36/105 had an external caller at merge.
  - RQ1b among cross-class agent methods: 0/100 gained an external calling class at day 180 or at any follow-up.
  - Comparison context: 8/116 gained, all in questdb.
  - Day-180 exact coverage: 132/154 agent and 188/200 comparison methods.
  - Comparisons (±180 days, ≤30 candidates, stop at 2): 7/11 anchors have at least one, 5/11 have two; 10 comparison PRs give 200 methods. BentoBox anchors failed because nearby PRs are mostly agent PRs.
  - Six PRs with more than 20 methods supply 276 of the 354 methods.
- **Section 5.** `human_audit_sample.csv` has 55 rows, all `pending_human_review`: the original 25 (sized by judgment within the protocol's 25–30) plus 30 zero-gain agent rows, balanced across PRs (max 4 per PR), with verification pointers.
- **Cost.** About 1.5 hours of incremental compute. 2.5 GiB of cache (blobless clones kept questdb at 198 MiB).

### Open decisions for the investigator

1. Adjudicate the 55-row audit before any scale-up.
2. Provide storage (about 70 GB projected for 554 repositories) or approve per-repository cleanup.
3. Prespecify how PRs with more than 20 methods enter the estimates.
4. Decide whether RQ2 stays same-repository and descriptive, or uses a preregistered cross-repository design.

See `pilot3/PILOT_3_REPORT.md`.

## Scale-up (protocol v1), started 2026-12-16

- **Where things are:** all work is in `scaleup/`, with a detailed running log in `scaleup/PROGRESS_SCALEUP.md`. Pilot 1–3 outputs are hash-verified by every script; pilot 3 is now frozen in `scaleup/FROZEN_PILOT3_SHA256.txt`.
- **Protocol:** `scaleup/PROTOCOL_v1.md` and `scaleup/config_v1.json` were frozen before the expanded run. Deviations D1–D6, each with a reason, are listed in the protocol.
- **Frame:** reconciled with pilot 1, at 7,385 agent PRs in 554 repositories. The seeded order and batch plan are in `scaleup/data/frame_repositories.csv`.
- **Status:** batch 1 (ranks 21–30) was run as an operational check and then rerun after rule D6. Validation reruns of the cohort, the pilot-3 sample and the 15 controls are complete or in progress. The expansion over ranks 31–554 is running in resumable batches (`scaleup/batch.py`). Batch 2 (the pilot repositories) follows the validation rerun.
