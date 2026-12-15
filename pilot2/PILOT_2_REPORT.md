# Follow-up pilot: measuring new external callers

**All 19 initially caller-positive methods now have an exact day-180 count of gained external calling classes, up from 2 of 19.** This holds for all 83 introductions in the frozen cohort (up from 51) and for all 415 method-days. Every count is zero. No introduction gained an external calling class at day 180 or at any sampled follow-up. The extractor detected the one real gain that could be established independently: an existing BentoBox method, `Util.resetHealth(Player)`, used as a positive control outside the cohort. Six of the nine agent-attributed methods had a realistic opportunity for cross-class use. Only one agent PR out of three has viable comparisons, as in the first pilot.

| Lead question | Pilot 1 | Follow-up |
|---|---:|---:|
| Initially caller-positive methods with an exact day-180 gain count | 2 / 19 | **19 / 19** |
| Agent-attributed methods with a cross-class opportunity (non-private, accessible type, not anonymous or local) | — | **6 / 9** |
| Independently established real gain detected by the extractor | none available | **1 / 1** (control, outside cohort) |
| Agent PRs that yield methods and have a viable comparison PR | 1 / 3 | **1 / 3** |

Two decisions underlie these results. The first pilot's outputs are unchanged and are hash-verified on every run. The cohort, the 22 Git trees and the source scope are as originally frozen. Nothing was sampled, matched or tested statistically. More callers would indicate reuse or dependency reach, not maintenance cost, and PR origin does not establish method authorship.

## 1. Baseline reproduced

The cross-tabulation in the follow-up instructions matches the pilot-1 rows exactly ([baseline.csv](data/baseline.csv)).

| External callers witnessed at merge | Verified day-180 gain count | Unknown | Total |
|---|---:|---:|---:|
| None witnessed | 49 | 15 | 64 |
| At least one witnessed | 2 | 17 | 19 |
| All | 51 | 32 | 83 |

Of 415 method-days, 156 were incomplete in pilot 1 and 45 had an unresolved call bearing the focal name. All 45 are among the 156. The remaining 111 incomplete method-days had no such call ([missing_cross_tab.csv](data/missing_cross_tab.csv)). The exported pilot-1 fields show three distinct causes rather than one:

| Why pilot 1 withheld the method-day | Method-days |
|---|---:|
| **A.** Every class in the parse-only upper bound already had a resolved edge, but the compilation had errors and no pinned source witness existed. | 50 |
| **B.** The upper bound held classes whose same-name calls javac had resolved to *other* declarations (for example `Dialog#show()`). The parse-only bound ignored bindings because compiler recovery symbols were not trusted. | 61 |
| **C.** At least one same-name call was unresolved. | 45 |
| **Total** | **156** |

For the 32 unknown methods, [unknown_reasons.csv](data/unknown_reasons.csv) gives the exact cause at each endpoint, the residual classes, the rule counts and a pinned source link. At day 180, the 17 caller-positive unknowns broke down into 10 of type A, 2 of type B and 5 of type C. The 15 zero-witnessed unknowns broke down into 11 of type B and 4 of type C.

**Every cause-C site came from a library missing from the empty classpath:** ControlsFX (`PopOver`, `NotificationPane`, `Notifications`), Apache HttpComponents (`EntityUtils`) and `javafx-web`. Compiler recovery produced no conflicting evidence: no accepted site contradicted the receiver hierarchy. Module gaps were addressed with module-scoped compilation in 49 runs. Identity mismatches did not arise: every observed caller class in all 415 method-days mapped to a merge-time identity, including one confirmed package move (`OnlineReactionMatch`).

## 2. What changed in the extractor

The original resolver is retained as `baseline_binding` on every site. The follow-up ran in two stages, and both are kept.

**Stage A**, before this session, added several pieces:

- module-scoped attribution with all source roots on the source path
- the JDK release taken from the build files
- verified OpenJFX jars
- a parse-only census of every same-name site
- L/U sets with lineage-tracked class identities
- a rule excluding a site when two independent bindings agree on another exact receiver
- five assistant-inspected receiver patterns for #3249/#3250

**Final stage**, this session, made two changes.

1. **Dependency model.** The model had read only Kotlin build scripts. It now also reads Groovy `build.gradle` (string and map coordinates) and convention-plugin `findBundle`/`findLibrary` lookups, and skips test configurations. Each declared direct dependency with a concrete version is fetched from Maven Central, checked against the published SHA-1, and read by javac as class files only (`-proc:none`). No project code ran. mzmine went from 35 to 473 resolved coordinate-rows across its seven trees. Total bind-pass errors fell by 87% in mzmine (188,909 → 25,363) and 21% in Pulsar (155,316 → 123,444). BentoBox was unchanged (84,760), because its Kotlin script interpolates versions and uses about 20 non-Central repositories ([dependencies.csv](data/dependencies.csv), [module_runs.csv](data/module_runs.csv)).
2. **Receiver-hierarchy rule.** A compile-time declaration is looked up only in the receiver's static type and its supertypes. For each site, the bind pass now reports whether that type, or for an unqualified call any enclosing class or matching static import, is the focal type or a subtype of it. "No" is reported only when every supertype closure is free of error types. It is withheld when the receiver comes from an implicitly typed local of erroneous origin. A site is excluded only on a "no", and an accepted site that receives a "no" is downgraded to *possible* as a conflict. None occurred. Separately, methods of anonymous or local classes are excluded outside their top-level class, because those types cannot be named there.

The rule moved 447 sites from *possible* to *exclude*, the anonymous-type rule 64, and the library rule five more. Two checks support the hierarchy rule:

- **Independent text check.** In the pinned trees, `StartupSplash` is `public final class` with no supertype, and nothing extends `GroupableTreeView` or `GroupableTreeCell`.
- **Hand-checked sample.** A seeded sample of 30 moved sites was checked against source and against a text search for subtypes, independently of the compiler. All 30 are consistent ([hierarchy_sample.csv](data/hierarchy_sample.csv)).

Seven synthetic fixture tests pass. They cover the bounds against brute-force enumeration of every feasible set, lineage through deletion and reintroduction, and every outcome of the hierarchy relation, including unresolved receivers, `var` locals with erroneous initializers and broken supertype chains. The fixtures are not empirical observations.

## 3. Paired before-and-after comparison (same 83 methods)

Each cell shows methods with an exact day-180 gain count. No count verified in pilot 1 changed ([paired_methods.csv](data/paired_methods.csv), [paired_summary.csv](data/paired_summary.csv)).

| Stratum | Methods | Pilot 1 | Stage A | Final | Gain > 0 |
|---|---:|---:|---:|---:|---:|
| **Agent-attributed** | 9 | 8 | 9 | 9 | 0 |
| — caller witnessed at merge | 1 | 1 | 1 | 1 | 0 |
| — none witnessed | 8 | 7 | 8 | 8 | 0 |
| **No detected agent (comparison)** | 74 | 43 | 68 | 74 | 0 |
| — caller witnessed at merge | 18 | 1 | 15 | 18 | 0 |
| — none witnessed | 56 | 42 | 53 | 56 | 0 |
| Public | 43 | 15 | 38 | 43 | 0 |
| Protected | 1 | 0 | 0 | 1 | 0 |
| Package-private | 3 | 1 | 3 | 3 | 0 |
| Private | 36 | 35 | 36 | 36 | 0 |
| mzmine #3250 (comparison) | 57 | 31 | 53 | 57 | 0 |
| mzmine #3249 (comparison) | 16 | 11 | 14 | 16 | 0 |
| mzmine #3253 (agent) | 2 | 2 | 2 | 2 | 0 |
| BentoBox #2834 (agent) | 5 | 5 | 5 | 5 | 0 |
| BentoBox #2884 (agent) | 2 | 1 | 2 | 2 | 0 |
| Pulsar #24512 (comparison) | 1 | 1 | 1 | 1 | 0 |
| **All** | **83** | **51** | **77** | **83** | **0** |
| Method-days with L = U | 415 | 259 | 385 | 415 | — |

The binary diagnostic (at least one new class) is known for 83 of 83 methods, and all values are False. Gain at any sampled follow-up (days 30, 60, 90, 180) is also False for all 83, so no gain appeared and disappeared between sampled points. The bounds remain the primary measure. In every row, `min_gained = max_gained = 0` ([coverage_by_method.csv](data/coverage_by_method.csv), [caller_bounds.csv](data/caller_bounds.csv)).

Among the 19 caller-positive methods, 12 lower sets rest on two agreeing compiler bindings to an exact source receiver. The other 7 rest on assistant source inspection: 5 audited receiver patterns, each also with agreeing bindings, and 2 pinned pilot-1 witnesses. Independent human review of those 7 is pending.

## 4. The nine agent-attributed methods

| Method (PR) | Visibility | Witnessed callers at merge | Day-180 gain | Note |
|---|---|---:|---:|---|
| `XMLUtils.newSecureDocumentBuilderFactory()` (mzmine #3253) | public static | 0 | 0 | Utility. Pilot 1 set aside three sibling wrappers from the same PR as possible extractions; this method was retained. |
| `XMLUtils.newSecureSAXParserFactory()` (#3253) | public static | 0 | 0 | |
| `BlueMapHook.getBlueMapAPI()` (BentoBox #2884) | public | 0 | 0 | |
| `BlueMapHook.createMarkerSet(String,String)` (#2884) | public | 0 | 0 | Became an override of a new abstract `MapHook` method by day 180. See below. |
| `GitHubRepository.getLatestTagName()` (BentoBox #2834) | public | 1 (`WebManager`) | 0 | |
| `WebManager.isNewerVersion(String,String)` (#2834) | package-private | 0 | 0 | |
| `WebManager.checkForUpdates(GitHubWebAPI)`, `printUpdateBanner`, `parseIntSafe` (#2834) | private | 0 | 0 | No cross-class opportunity outside nested types. |

Five methods are public, one is package-private, none is protected and three are private. All declaring types are public top-level classes, and no visibility changed within 180 days. The six non-private methods have a cross-class opportunity. None overrode an inherited declaration at merge. Among the 74 comparison methods, 39 have a cross-class opportunity, but 11 of these are overrides (for example `toString`, `layoutChildren`), whose supertype-typed callers bind elsewhere. That leaves 28 with a direct-call opportunity ([opportunity.csv](data/opportunity.csv)).

**BlueMapHook.createMarkerSet(String,String) rechecked.** At merge this was BlueMapHook's own public method returning `MarkerSet`. By day 180 BentoBox had introduced an abstract `MapHook` declaring `void createMarkerSet(String,String)`. `BlueMapHook` and `DynmapHook` now extend it, and `MapManager` calls `hook.createMarkerSet(id, label)` on a `MapHook` receiver. Under the compile-time estimand this is a call to `MapHook`, not to the focal method. Both binding passes agree, and the rule correctly excludes it. The two `DynmapHook` sites that pilot 1 left unresolved are `markerAPI.createMarkerSet(…)` with four arguments on the Dynmap API, which cannot match the two-parameter focal method. The day-180 count is therefore exactly zero. Even so, the method's runtime reach grew: it became the BlueMap implementation behind a polymorphic call. **The estimand does not register reuse through a newly introduced supertype.** [MapManager at day 180](https://github.com/BentoBoxWorld/BentoBox/blob/7365a73ca32e49b59ad18cfa65299f6af1531c4a/src/main/java/world/bentobox/bentobox/managers/MapManager.java#L56) · [MapHook](https://github.com/BentoBoxWorld/BentoBox/blob/7365a73ca32e49b59ad18cfa65299f6af1531c4a/src/main/java/world/bentobox/bentobox/api/hooks/MapHook.java#L36)

## 5. Does the extractor miss real gains?

**Independent diff search.** For each PR, every added production Java line between the merge tree and each follow-up tree that lexically contains a focal name followed by `(` was compared with the extractor's site decisions ([diff_search.csv](data/diff_search.csv)).

| Added line with a focal name | Lines | Extractor decision |
|---|---:|---|
| Invocation starting on the line | 557 | 550 excluded by a named rule, 7 accepted |
| Continuation of a multi-line call | 19 | Mapped to the owning site; all excluded (arity, anonymous type, library or hierarchy) |
| Method declaration | 195 | Not an invocation |
| Comment or javadoc | 25 | Not an invocation |
| Unexplained | 0 | — |

Of the 7 accepted sites, one is a cohort method. `MainWindowController` added another call to `GroupableTreeView.getSelectedItems()`, but it was already a caller at merge, so no new calling class appeared. The other six belong to the control. **No added line in any follow-up tree creates a new external calling class for any of the 83 methods,** which agrees with the extractor's zeros.

**Validation sample.** The cohort has no real positive case, so ordinary existing methods in the same repositories serve as controls, kept out of every cohort estimate ([validation_cases.csv](data/validation_cases.csv), [control_bounds.csv](data/control_bounds.csv)).

- **Real gain.** `Util.resetHealth(Player)` already existed at BentoBox #2834's merge. Its callers at merge were `AdminDeleteCommand`, `IslandTeamInviteAcceptCommand`, `IslandsManager` and `PlayersManager`. By day 30 the existing class `NewIsland` imports `Util` and calls `Util.resetHealth(user.getPlayer())`. The extractor accepts the site, and the class keeps its identity through lineage. The bounds are [1,1] at days 30, 60, 90 and 180, and the diff search found the same line. A new site added in `PlayersManager` by day 90 is correctly not counted as a new class.
- **Stable caller.** `AdminDeleteCommand` calls `resetHealth` at both endpoints; accepted at both.
- **Class moved between packages.** `OnlineReactionMatch` moved packages, and lineage preserved its identity.
- **Same-name calls to different declarations.** `MapManager` → `MapHook`, `DynmapHook` → the Dynmap API with four arguments, and an overload with a different argument count. All excluded.
- **Receiver-hierarchy exclusions.** One per affected method, five in all, each consistent with the independent subtype text search.

All agreements come from assistant source inspection. **Independent human adjudication has not been performed.** Sensitivity to real gains rests on one positive case. Synthetic fixtures cannot substitute for more.

## 6. Introduction sensitivity

A diff-only screen flags 49 of the 74 comparison introductions and none of the nine agent introductions ([introduction_sensitivity.csv](data/introduction_sensitivity.csv)):

- 47 belong to the mzmine #3250 list-to-tree rewrite, where a semantic predecessor may exist under another name.
- 2 have a removed predecessor with the same name and parameter count.

All rows stay in the cohort. Because every count is zero, dropping the flagged rows would leave 34 methods, all with zero gain, and would remove nothing that drives the result. Whether #3250's methods are new implementations needs independent adjudication before any comparative use.

## 7. Comparison availability in the original projects

Each agent anchor that yielded methods was rescreened. The rescreen used integration-time information only, the frozen AIDev full index with the issue-ID crosswalk, the same branch and cutoff, and the ±30-day window. Up to 20 candidates per anchor were processed in order of merge-time distance, stopping at two eligible PRs with a new production method ([comparison_screen.csv](data/comparison_screen.csv)).

| Agent anchor | Candidates processed | In AIDev index | Automation/AI metadata | Eligible with methods | Profile overlap pairs |
|---|---:|---:|---:|---:|---:|
| mzmine #3253 (2 methods) | 2 | 0 | 0 | 2 (#3249: 16, #3250: 57) | 0 |
| BentoBox #2884 (2 methods) | 20 (exhausted) | 18 | 2 | 0 | — |
| BentoBox #2834 (5 methods) | 20 (exhausted) | 19 | 1 | 0 | — |

**One of three agent PRs has viable comparisons, the same as in pilot 1.** BentoBox's neighbourhood is saturated with agent PRs: 37 of the 40 nearest candidates are themselves AIDev-indexed. For #3253, no comparison method matches the agent methods on visibility, static role and witnessed initial caller count (public static, zero callers). Relaxing the static role would allow matches, for example with 22 public instance methods with zero callers in #3250. #3250 alone contributes 57 of the 74 comparison methods and 47 of the 49 sensitivity flags. These candidates remain outside the 83-method extraction comparison.

## 8. Operating cost

On this host, rebuilding all 22 tree analyses took 173 s, including first-time downloads. Measurement took 8 s, validation 13 s, the comparison rescreen 4 s from cached API responses, the paired tables 2 s and the tests 1 s. The follow-up cache uses 272 MiB, of which 230 MiB is 125 fetched jars, with 26 recorded misses (snapshots, private artifacts and plugins). The tables use 11 MiB, including a 5.4 MiB stage-A copy. The 1.5 GiB first-pilot cache was reused read-only. The review archive [pilot2_review_archive.zip](pilot2_review_archive.zip) contains derived tables and notes only. [Reproduction](README.md) · [Dictionary](DATA_DICTIONARY.md)

## 9. Remaining limitations

1. **Sensitivity to real gains rests on one positive case,** in an existing method outside the cohort. The cohort itself contains no gain, so performance on gains for newly introduced methods is not yet observed.
2. **7 of the 19 caller-positive lower sets rely on assistant source inspection.** The five `AUDITED` receiver patterns are written per method and cannot scale. A larger sample needs either a general rule or human adjudication.
3. **The dependency classpath is partial.** It covers direct dependencies only, with no transitive resolution. `EntityUtils`, for example, lives in httpcore. Pulsar's BOM-managed and intra-project versions are unresolved. BentoBox's Kotlin-interpolated, non-Central dependencies are not modeled. The hierarchy rule closed the gaps here because the residual receivers were resolvable. In other repositories, unresolved library receivers would remain *possible*.
4. **Estimand boundaries.** Calls through a supertype, method references, reflection, non-Java callers and calls from other repositories are excluded by design. The BlueMapHook case shows that runtime reach can grow while the direct-call count stays at zero.
5. **The rule's trust conditions.** The hierarchy relation trusts any non-error static type that javac assigns to an explicitly typed receiver. Override status in the opportunity table is a textual `@Override` proxy.
6. **Sampled snapshots.** Snapshots are taken at days 0, 30, 60, 90 and 180. A caller added and removed between two sampled points would be missed.
7. **Concentration and scope.** 73 of 74 comparison methods come from two mzmine PRs merged 47 minutes apart. The production-source boundary remains convention-based, as in pilot 1.

## 10. Recommendation

**The extractor answers the question for methods that already have a caller.** All 19 are exact, the receiver-hierarchy exclusions agree with independent checks, a real gain in an existing method is detected, and the diff search finds no missed new calling class. On those grounds, **a larger, fixed-budget feasibility sample for a descriptive RQ1 is justified.** The zero growth seen here is a possible finding to preserve, not evidence of a defect. Across the six agent and 28 comparison methods with a direct-call opportunity, no new external class appeared within 180 days.

This pilot used workload caps, assistant inspection and a cohort dominated by one comparison PR. Four of its choices should not carry into the final study unchanged:

- **Prespecify a positive-control set before scaling.** Sample existing methods with diff-search-detected new calling classes from the seeded repositories, independently of cohort outcomes, so that sensitivity rests on more than one case.
- **Replace the per-method audited patterns** with a general rule, or route those sites to the independent reviewer along with the #3250 introductions.
- **Extend the dependency model** to transitive resolution from published POMs, Gradle Kotlin variables and the declared non-Central repositories. Track the share of sites settled by each rule.
- **Decide whether reuse through a newly introduced supertype** (BlueMapHook) should be recorded as a secondary measure. The primary estimand is unchanged.

**RQ2 is not supported at scale by the same-repository ±30-day design.** Only one agent PR in three found comparisons. In BentoBox, the nearest 20 neighbours were nearly all agent PRs, and the one viable pair has no method-level profile overlap. Before collecting more, the investigator should decide, and preregister, whether to widen the comparison window, allow comparisons from other repositories, or relax the matching profile. A descriptive RQ1 stands without comparisons. It can report the distribution of external-class gains for agent-attributed methods, by visibility and opportunity, with comparisons as context only.
