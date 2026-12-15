# Can we measure new callers reliably?

Continue in the existing study repository. Read PILOT_REPORT.md, PROGRESS.md if present, DATA_DICTIONARY.md, the frozen manifest and the extraction code. Implement and run this follow-up using the existing caches. Preserve the first pilot and its outputs. Write the follow-up to a separate directory and record commands and versions. If a required input is missing, identify it, finish independent work and say exactly which checks remain incomplete.

## Scope

Keep the original question. When a new production Java method enters the repository through an agent-attributed PR, which other production classes begin calling it within that repository? Does this pattern vary with maintainability at introduction and PR origin?

First determine whether the extractor can answer the question for methods that already have a caller. Do not launch a large collection, change languages, extend the follow-up window, run hypothesis tests or search for a positive result. PR origin does not establish method authorship. Caller growth measures reuse or dependency reach. It does not establish maintenance cost.

## 1. Reproduce the previous numbers and diagnose the missing observations

Use the same frozen revisions, 83 method IDs, 415 scheduled observations, 22 Git trees and original source scope for the initial comparison. Reproduce the baseline before changing any logic. Preserve the difference between zero witnessed callers and a verified empty set.

The report implies the following cross-tabulation. Verify it from the rows and explain any discrepancy. Never force the results to match.

| External callers witnessed at merge | Verified day-180 gain count | Unknown | Total |
|---|---:|---:|---:|
| None witnessed | 49 | 15 | 64 |
| At least one witnessed | 2 | 17 | 19 |
| All | 51 | 32 | 83 |

The verified column denotes a known number of gained classes, including zero. The original report found zero gains in every verified row.

- For all 32 unknowns record the exact obstacle at each endpoint. Start with the 17 methods with at least one observed external caller at merge. Show a source pointer and the evidence that would resolve each uncertainty.
- Reconcile the 156 incomplete method-days with the 45 method-days that had unresolved calls bearing the focal name. Cross-tabulate both indicators. Explain when a resolved call to a different declaration leaves a same-name candidate in the upper bound. Check for compiler recovery, module gaps, missing dependencies and identity mismatches. Do not assume a single cause.
- Break down coverage by PR origin, PR, repository, visibility and baseline caller presence. Show how many of the nine agent-associated methods are private, package-private, protected or public. Record the declaring type's accessibility, nested-class relationships and any visibility changes. Keep all methods in the audit.

## 2. Improve the evidence for caller identity

Keep the original estimand of direct ordinary invocations to compile-time Java declarations within selected production sources. Keep method references separate. Track caller identities across moves and renames, including cases where the class name stays the same but identity changes. Do not infer an implementation-specific call from an interface reference.

- Retain the original resolver as a baseline. First inspect whether its existing evidence can safely rule out unrelated same-name calls. Improve module-specific source roots, JDK/language level and dependency classpaths from available metadata and caches. Record dependency versions and unresolved artifacts. Do not execute untrusted repository build scripts or annotation processors on the host.
- Preserve unresolved candidates. A compiler recovery symbol is insufficient proof. Record evidence for every newly accepted or excluded edge. If class identity or search coverage is unreliable, do not certify absence.
- Recheck BentoBox #2884, BlueMapHook.createMarkerSet(String,String). A call bound to MapHook cannot by itself prove a direct call to the BlueMapHook implementation. Diagnose the unresolved DynmapHook calls separately.
- Keep the original method cohort fixed for measuring extraction improvement. In a separate sensitivity table flag incorrectly classified introductions, especially the large mzmine #3250 rewrite. Never silently drop uncertain rows.

## 3. Distinguish a known gain from an exact count

At merge and each follow-up, store a lower set L of confirmed external calling classes and an upper set U of all plausible external calling classes, including confirmed callers. Only use an upper set to rule out a caller if it is demonstrably conservative for the selected source scope. Record the evidence and stable class IDs. If the upper set cannot be constructed safely, leave its dependent conclusions unknown.

At day 180, derive these bounds for classes present at day 180 but absent at merge.

- Minimum number gained = count the classes in L180 that are absent from U0.
- Maximum number gained = count the classes in U180 that are absent from L0.
- A confirmed new caller is enough to establish a gain even if the exact number is unknown. A valid maximum of zero establishes no gain. Otherwise the binary result remains unknown. An exact count requires coincident bounds or equivalent independently verified evidence.

For example, if A was the only possible caller at merge and B definitely calls the method at day 180, at least one class was gained. Uncertainty about a third class need not erase that result.

Test these bounds on fixtures with known ground truth. Check that every lower set is contained in the corresponding upper set. Treat missing source coverage, ambiguous history and deletion separately. Never treat absence of a resolved call as proof of zero. Keep the original exact gain count as the primary measure. Report the binary result separately as a feasibility diagnostic. Distinguish gain observed at any sampled follow-up from gain still visible at day 180.

## 4. Check whether the extractor misses real gains

For the same source trees, use an independent diff-based search for added invocation sites between merge and follow-up. Inspect the receiver, declaring type, overload and old caller identity against pinned source. A new invocation site in an existing caller class is not a new calling class.

Use a separate validation sample of ordinary existing Java methods from the same repositories if the 83 introductions have no checkable positive example. Include known gains if found, stable callers, same-name calls to different overloads or types, renames and uncertain cases. Keep these controls out of all cohort estimates. Synthetic fixtures alone cannot validate performance on real gains. If no real positive control can be established, state that limitation.

Save a review sheet with exact source links, independently derived expectations, extractor output and discrepancies. Leave independent human adjudication pending unless an actual reviewer performed it.

## 5. Test comparison availability using the original projects

The first pilot limited attempts to two candidates per anchor before establishing eligibility. For each original agent PR that yielded a new method, revisit the existing candidate pool using only information available at integration. Require the same repository, same verified target branch, original merge cutoff and original plus or minus 30-day window. Check PR IDs against the frozen AIDev index with the verified issue-ID crosswalk. Preserve automation and attribution screening.

Process up to 20 distinct candidates per anchor in order of absolute merge-time distance, breaking ties by PR number. Stop at two eligible comparison PRs with a new production method or at exhaustion of that budget. This is a pilot workload cap. Log attempts and rejection reasons. Do not use later caller outcomes to choose comparisons. Report how many PRs have plausible method-level overlap in visibility, role and initial caller count. Quantify the contribution of mzmine #3250 separately. Keep these new candidates out of the 83-method extraction comparison.

## 6. What to return

- PILOT_2_REPORT.md with paired before-and-after tables for the same 83 methods, a separate comparison-screening table, and a short recommendation.
- coverage_by_method.csv, unknown_reasons.csv, caller_bounds.csv, validation_cases.csv, comparison_screen.csv and an updated data dictionary.
- Reproducible code, tests, frozen configuration, commands, logs, incremental runtime and disk use. Preserve the original outputs.
- One small archive of derived tables and notes for review without repository mirrors, credentials or raw source trees.

Lead with the number of initially caller-positive methods now measurable out of 19, the number of agent-attributed methods with realistic opportunity for cross-class use, whether the extractor detected independently established gains, and how many agent PRs now have viable comparisons. Report the nine agent methods separately from the 74 comparison methods.

Recommend a larger, fixed-budget feasibility sample only if real gains can be detected and coverage is credible among already-called methods. Otherwise identify the remaining measurement problem. If comparison support alone is weak, explain whether a descriptive RQ1 is viable on its own. Preserve a genuinely low growth rate as a possible finding.
