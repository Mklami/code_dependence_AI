# Scale-up protocol, version 1

This protocol is frozen before the expanded run. The executable configuration is [config_v1.json](config_v1.json). Its SHA-256 is recorded in `data/manifest_scaleup.json`. Later changes are listed under [Deviations](#deviations) with a reason and the rows they affect.

## Baseline

| Item | Value |
|---|---|
| Study repository commit at start | `454d311e99d4fa420c8c1df8ca6f38865bff7f8d` |
| Dataset | `hao-li/AIDev`, revision `b8dc67df93e7c11f6f20c84129db7232eb1ec253` (AIDev v5) |
| Merge cutoff | merged before 2026-04-01T00:00:00Z |
| Follow-up | days 0, 30, 60, 90, 180 after merge; history through 2026-09-30 |
| Seed | 42; repository order sha256("42:&lt;repo_id&gt;") ascending |
| Frame | AIDev `pull_request` rows in non-fork Java repositories merged before the cutoff: 7,385 PRs in 554 repositories (reconciled with pilot 1) |
| Tools | Python 3.10, PyArrow 21.0.0, javac 26.0.1 (`-proc:none -implicit:none`), git 2.39.5, GitHub CLI (read-only GET) |
| Prior outputs | pilot/, pilot2/, pilot3/ are hash-verified on every run (`su.frozen_check`) and never written |

## Selection

1. **Repository order.** Batch 1 is ranks 21–30, previously unprocessed and run as an operational check. Batch 2 is ranks 1–20, the pilot repositories. They are processed once, flagged, and their clones also serve validation. Ranks 31–554 then follow in batches of 10. The order was fixed before any scale-up outcome was seen.
2. **Agent PRs.** Every frame PR is included; there is no per-repository cap. A PR is verified when all of the following hold:
   - the GitHub PR exists, its URL and number match AIDev, and its commit list is complete;
   - it is merged into the repository's frozen default branch before the cutoff;
   - its landed commit is on the frozen first-parent chain;
   - its integration is verified as a merge, an ordered patch identity, or an aggregate squash, using the pilot-1 `integration` rule;
   - the frozen history covers merge + 180 days.

   Every rejection is logged with its reason. *Deviation from pilot:* identity is checked by URL and number instead of the issues endpoint, which saves one API call per PR.
3. **Comparison PRs.** These are screened for every agent PR that yields at least one production method, trivial or not.
   - **Candidate pool:** merged PRs in the same repository and the same verified target branch, within ±30 days of the anchor's merge (GitHub search, with windows over 1,000 results split).
   - **Order:** absolute merge-time distance, then PR number.
   - **Exclusions, in order:** AIDev index hit (`all_pull_request` id), AI/automation metadata (pilot-1 signal and bot rules), failed verification, failed introduction.
   - **Main selection:** the first two candidates with at least one nontrivial production method.
   - **Inclusive selection:** the first two candidates with any production method; this set is used for the trivial-inclusive sensitivity.
   - **Bookkeeping:** there is no attempt cap. Exhausted pools and reused links are logged. Each candidate is screened once per repository, and each unique method is counted once.
   - **Timing:** selection uses integration-time information only.

## Production scope (section 2)

`scope.py` classifies every Java file at every analysed revision. It uses build metadata (module roots, Maven `sourceDirectory`/`testSourceDirectory`/build-helper, Gradle `sourceSets`), then repository layout (`src/<set>/<lang>`), then source evidence: package-derived roots, generated-code headers, and the share of test-framework imports in unconventional roots. Each file is recorded with its class, rule and evidence.

| Class | Counted as caller | Focal declaration |
|---|---|---|
| production | yes (confirmed if binding is clean) | main analysis |
| uncertain | upper bound only | reported separately; sensitivity |
| test, test_resource, fixture, example, benchmark, generated, vendored, build_output, build_logic, resource, non_type | never | never |

The rules are general. Directory or module names are split into camelCase/separator tokens. A token from the test, fixture, example, benchmark, generated, vendored or build-logic vocabularies excludes the file. Ambiguous tokens such as mock, perf, stress or external make it uncertain. For example, `spotbugsTestCases` splits into spotbugs/test/cases and is excluded as test. Package segments below a production root make a file uncertain (test-like names) or exclude it (generated/vendor). Test-like file names outside a test source set are uncertain. Nothing depends on audit IDs.

## Introductions and triviality (section 3)

- Only the PR's changed Java files are parsed, pre and post. A new declaration is a concrete method with a body whose signature is absent from the pre versions of the changed files.
- **Preserved pilot checks:** existing declaration edited or moved; rewritten declaration in a related type; signature change; edited move or rename; partial extraction; extraction; duplicate signature.
- **New check:** duplicate type declaration in another source root.
- **Revised identical-body rule:** an identical body counts as relocation evidence only when the matched pre-existing declaration was removed or edited in the same PR. A copy of a retained, unchanged declaration is flagged `duplicate_of_retained` and stays included.
- **Trivial methods** (syntax tree; comments and redundant parentheses ignored; no further logic or calls):
  - empty body;
  - a single `return` of a literal, including null and ±numeric literals;
  - a single `return` of a javac-resolved compile-time constant;
  - a getter whose only statement returns a field declared in the declaring class;
  - a setter whose only statement assigns its sole parameter to such a field.
- **How triviality is applied:**
  - The parse-time label is used for screening. The final label prefers javac resolution at day 0 (row Z).
  - Unresolved cases stay in the main analysis and are counted.
  - Confirmed trivial methods are excluded from the main analysis but measured throughout, for the inclusive sensitivity.
  - The rule applies only to focal methods; a call from inside a trivial method still counts for its class.
  - Cohort membership is fixed at merge.

## Measurement (section 4)

- **Snapshots.** Day 0 is the landed commit. Day d is the last commit on the frozen first-parent chain at or before merge + d days. Repeated trees are allowed when nothing changed. A snapshot is missing only if the freeze predates the target. *Deviation from pilot:* pilot 1 also required a commit after the target.
- **Census.** Candidate files are the production and uncertain files whose text contains the method name as a whole word. No other file can hold an ordinary invocation of that name. They are parsed and then bound module by module, with the whole non-test source tree on the source path and the resolved compile classpath (pilot-3 resolver: Maven/Gradle, catalogs, Kotlin variables, BOMs, transitive compile scope, SHA-1-verified jars).
- **Metrics at every observed snapshot.** These are the same definitions and tool version as pilot 3:
  - Body lines without comments.
  - Cyclomatic complexity: 1 plus each `if`, `for`, enhanced `for`, `while`, `do`, `catch`, `?:`, `&&`, `||` and labelled `case`. Decisions inside lambdas count toward the enclosing method. Methods of anonymous or local classes are measured on their own and are not counted toward the enclosing method.
  - Maximum nesting depth: `if`, loops, `catch`, `?:`, `switch`, `try` and `synchronized`.
  - Parameter count.
  - Also recorded: body hash, visibility, declaring-type accessibility, role (override/implementation, interface, static, instance) and triviality.
- **Status at each snapshot.** One of:
  - present;
  - reintroduced (present after an earlier absence);
  - absent (no production declaration of the name and no identity match);
  - left production scope (the day-0 file is now non-production);
  - ambiguous identity;
  - parse failure;
  - tree analysis failed;
  - missing history.

  A missing measurement is never filled with zero.
- **Identity.** A method is found at each snapshot, in order, by the same signature, a unique identical body, or a unique same-owner same-name declaration. Each snapshot is chained from the last located one.
- **Callers.** Callers are other production classes (named nested classes count separately) whose ordinary invocations bind to the compile-time focal declaration. They are accepted only with:
  - a clean binding to that declaration;
  - a receiver that is a subtype of the declaring type;
  - an error-free supertype closure;
  - no same-arity overload;
  - a production caller file.

  Same-class calls, method references and runtime dispatch are excluded. Override relations are kept separately (`override`, `promoted_to_override`). Caller identities across snapshots use lineage: first-parent blame of the declaration line, or a continuous rename with two preserved method bodies.
- **Bounds.** L(t) is the set of confirmed callers. U(t) is the set of possible callers, including the confirmed ones. Unmapped classes are handled soundly.
  - Gained: min |L(t)∖U(0)| (plus forced unmapped classes), max |U(t)∖L(0)|.
  - Lost: min max(0, |L(0)∖U(t)| − unmapped), max |U(0)∖L(t)|.
  - Net: interval from the two counts.
  - An exact value requires equal bounds. A gain is confirmed when the minimum is above zero, and no gain is confirmed when the maximum is zero.
- **Primary outcome.** The exact count of new caller classes present at day 180 relative to merge. Also reported: bounds, binary gain, lost, net, and any gain at a sampled follow-up.
- **Trajectories.** For confirmed gains, complexity is compared at merge, at the prior sampled point, at the first observed gain and at day 180. Changes within one interval are concurrent; no order is inferred.

## Validation gates (section 5)

The original cohort, the pilot-3 sample and the 15 positive controls are rerun before expansion. Results are compared with `inputs/caller_audit_results.csv`, a source-reviewed, AI-assisted audit still pending human review. Each comparison is classed as exact match, compatible interval, unknown or contradiction.

Gates:
- regression tests pass;
- bounds are valid;
- no contradiction with verified source evidence is left unexplained;
- the extractor positively detects (min ≥ 1) known gains, both controls and audited gains.

Expansion is never conditioned on group differences or on agent gain counts.

## Analysis (section 6)

Analysis is descriptive first. Denominators, missingness and exclusions are reported by origin, repository, visibility, baseline callers and baseline complexity. Uncertain outcomes get worst-case and best-case gain fractions. For RQ2, overlap is checked first. If events and overlap allow, a cluster-aware model is fitted (a logistic interaction of baseline cyclomatic complexity × origin with repository-clustered bootstrap). Otherwise only descriptive estimates are given. Sensitivity checks:
- including trivial methods;
- externally accessible methods only;
- excluding pilot repositories;
- removing dominant PRs or repositories (mzmine #3250 named in advance).

## Deviations

| # | Stage | Deviation | Reason | Rows affected |
|---|---|---|---|---|
| D1 | selection | Agent-PR identity checked by URL and number, not the issues endpoint | API budget for the full frame | all agent PRs |
| D2 | snapshots | Repeated trees allowed; pilot-1 "commit after target" requirement dropped | protocol §4 ("allow repeated trees when no changes occurred") | inactive repositories |
| D3 | introductions | Parse completeness required for changed files and candidate files, not whole trees | whole-tree parse blocked PRs for unrelated files (pilot 3: jbang #2431) | PRs with unrelated syntax errors |
| D4 | introductions | Identical-body exclusion limited to removed/edited declarations | protocol §3 (A19, A20) | former "identical pre-existing implementation" rows |
| D5 | bounds | Lower bound on gained callers: an unmapped confirmed caller may re-identify any day-0 possible caller not confirmed present at t (`U0∖L_t`; pilot 3 used `U0∖U_t`) | found by the brute-force soundness test; pilot-3 formula could overstate the minimum | all bounds; recomputed in analysis from stored identity sets |
| D6 | introductions | Token-similarity ("edited move or rename") and containment ("extraction") relocation checks need ≥12 body tokens inside the braces; name-based checks are unchanged | protocol §3 (short bodies); in validation, 64 of 86 similarity set-asides were trivial bodies, e.g. A20 `isCustom(){return false;}` matched to an unrelated removed getter | validation reruns and batch 1 rerun; earlier outputs moved to `data/superseded/` |
