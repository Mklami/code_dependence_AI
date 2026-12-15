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
