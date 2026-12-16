# Pilot 3: automated extraction, positive-control recall and a 20-repository sample

## Headline results

1. **Coverage is unchanged after removing the per-method rules.** With the five `AUDITED` receiver patterns and the two manual witnesses removed, the fully automated extractor still settles **83 of 83** frozen methods exactly, including **19 of 19** initially caller-positive methods. It needed two general fixes:
   - a single-pass rule that accepts a call only when its binding is fully clean, matched to the declaration by source line;
   - correct language-level detection.

   The result matches pilot 2, and no gain is found.
2. **Positive-control recall is 14 of 15.** The controls are 15 existing methods that demonstrably gained external callers within 180 days, found by an independent diff search. Twelve have exactly correct bounds, and all 15 bounds contain the independently derived count. The one miss is unresolved, not wrong: its bounds are [0, 3] because its call sites have error-typed arguments.
3. **No agent-attributed method gained a caller in the 20-repository sample.** The sample has 154 agent-attributed methods from 11 PRs in 5 repositories. Among the 105 with cross-class opportunity whose day-0 outcome is known, **36** had at least one external calling class at merge (RQ1a). **None** of the 100 with an exact day-180 outcome gained an external calling class, either at day 180 or at any sampled follow-up (RQ1b). Comparison methods gained in 8 of 116 such cases, all in questdb.
4. **Comparisons exist for 7 of 11 agent PRs that yielded methods** under the ±180-day same-repository window, and 5 of those anchors found two. The anchors with comparisons cover 62 of the 154 agent methods. Six PRs with more than 20 methods supply 276 of the 354 methods (78%).
5. **Recommendation: scale for RQ1, but only after three conditions are met.** The conditions are a completed human audit, a storage plan, and a prespecified rule for large PRs. Under the current same-repository design, the comparison yield supports RQ2 only as descriptive context. [Section 7](#7-recommendation)

Pilot-1 and pilot-2 outputs are unchanged, checked by SHA-256 on every run. No hypothesis test was run. Caller growth measures reuse, not maintenance cost, and PR origin does not establish who wrote a method.

## 1. Fully automated extraction on the frozen 83-method cohort

| Configuration | Exact /83 | Caller-positive /19 | Zero-witnessed /64 | Gains |
|---|---:|---:|---:|---:|
| Pilot 2 final (5 `AUDITED` patterns + 2 manual witnesses) | 83 | 19 | 64 | 0 |
| Pilot-2 rules without `AUDITED`/witnesses, pilot-2 evidence | 81 | 17 | 64 | 0 |
| Pilot-3 general rules, pilot-2 evidence | 82 | 18 | 64 | 0 |
| Pilot-3 general rules, pilot-3 evidence, direct dependencies only | 83 | 19 | 64 | 0 |
| **Pilot-3 general rules, pilot-3 evidence, transitive classpath** | **83** | **19** | **64** | **0** |

The production extractor (`measure3.py`, variant `p3`) contains no method-specific rule and no manual witness; a test enforces this. It also cannot use pilot 1's whole-tree binding, which does not exist for new repositories. It therefore accepts a site only when all of these hold:

- the bind pass reports no diagnostic inside the call;
- every argument type is free of errors;
- the receiver's static type has an error-free supertype closure that includes the focal type;
- the selected declaration is the focal one, matched by source file and declaration line;
- the focal type has no other method with the same name and arity.

Exclusions use the pilot-2 rules (arity, private nest, non-denotable types, receiver hierarchy). On pilot-2 evidence, the one remaining unknown was `GroupableTreeView.moveItem`. Pilot 1 had stored its signature with an unresolved `TreeItem<T>`, so the string comparison failed. Matching by declaration line removes that dependence on signature text.

Two defects surfaced and were fixed before any result was used:

- **Varargs.** The new parse-only inventory missed varargs declarations. A fixture test caught it.
- **Language level.** The resolver read `--release 8` for mzmine (from one Java-8 submodule) instead of the catalog's `jdk = { strictly = "25" }`. That produced 660 syntax errors in the bind pass and reduced coverage to 76/83. Detection now reads the catalog. A module whose bind pass fails on syntax that the parse-only pass accepted is re-bound at release 26.

**Site rules, final configuration:**

| Rule | Sites |
|---|---:|
| Excluded: incompatible fixed arity | 4,511 |
| Excluded: receiver hierarchy rules out the focal type | 759 |
| Excluded: anonymous or local focal type, not nameable outside its top-level class | 495 |
| Excluded: same declaring class | 341 |
| Accepted: clean binding to the focal declaration | 196 |
| Possible (unsettled) | 0 |

[t1_cohort_coverage.csv](data/t1_cohort_coverage.csv) · [t1_rule_counts.csv](data/t1_rule_counts.csv)

**The dependency resolver** now handles:

- Gradle catalogs, Kotlin/Groovy `val`/`def`/`extra`/`ext` variables and `gradle.properties`;
- Maven in-repository parent chains, properties, `dependencyManagement` and imported BOMs;
- repositories declared by the project, and SNAPSHOT metadata;
- compile-scope transitive dependencies from published POMs (nearest version wins, depth ≤ 4, at most 400 artifacts per tree).

Across all analysed trees, the rows of resolved coordinates were settled by these rules:

| Rule | Coordinate-rows |
|---|---:|
| `transitive` | 3,183 |
| `literal` | 933 |
| `catalog` | 826 |
| `gradle-variable` | 429 |
| `pom-managed` | 288 |
| `bom` | 205 |
| `pom-property` | 35 |

Two cases show what the new rules reach:

- **BentoBox** went from 0 jars in pilot 2 to about 36 per tree, through Gradle variables and its declared non-Central repositories. This resolves Bukkit's `Listener`, which the override evidence needs.
- **Pulsar** reaches about 329 jars per tree.

On the cohort, transitive resolution cut bind-pass errors by 39% (201,326 → 123,057). It did not change exact coverage, because the direct classpath already settled every site. [t_dependencies.csv](data/t_dependencies.csv)

## 2. Positive-control recall

**How the controls were chosen.** An independent search over 27 windows (up to two verified agent PRs in each of the 16 repositories with any) found 828 candidates. Each window runs from an agent PR's landed tree to its day-180 tree. A candidate is an existing static method in a repository type that gains a type-qualified call (`Type.m(`) from a file that did not mention `m(` at merge. Further conditions:

- the type name is unique in the repository;
- the type has no overloads of the method;
- the call resolves to that type through an explicit import or the same package;
- the expected count is derived from text and parse-only inventories only, never from the extractor.

Selection prefers cases with a defined exact expectation, in seed-42 hash order, with at most two per repository. The 15 controls come from 9 repositories, and none belongs to any cohort.

**A flaw in the first run.** The first run (`*_run1.csv`) compared caller files by path, so a class that merely moved looked like a new caller. Two controls were affected: an mzmine package move and a java-sdk module move (`mcp/` → `mcp-core/`). In both, the extractor's lineage correctly treated the class as the same one. The expectation rule was corrected for every candidate, not only these two: a file now counts as the same caller when git pairs it as a rename (≥ 50% similarity) or when its fully qualified class name already existed at merge. Selection was then rerun. Its result keeps 14 of the 15 run-1 controls.

| Control (repository) | Expected new files | Extractor [min, max], classes | Correct? |
|---|---:|---|---|
| `Unsafe.getReallocCount()` (questdb) | 1 | [1, 1] | exact |
| `Utf8s.utf8ToUtf16Z(long,Utf16Sink)` (questdb) | 2 | [2, 2] | exact |
| `BadRequestException.userAlreadyAuthorized(String)` (apollo) | 1 | [1, 1] | exact |
| `RoleUtils.buildModifyNamespacesInClusterRoleName(…)` (apollo) | 1 | [1, 1] | exact |
| `BukkitExecutor.createTask()` (SuperiorSkyblock2) | 2 | [2, 2] | exact |
| `IslandUtils.getDefaultWorldBiome(Dimension)` (SuperiorSkyblock2) | 3 | [3, 3] | exact |
| `LocalDateTimeParser.parseAnyEndingDate(String)` (mzmine) | 1 | [1, 1] | exact |
| `Precision.equalRelativeSignificance(…)` (mzmine) | 1 | [1, 2] | contains |
| `FutureUtil.unwrapCompletionException(Throwable)` (pulsar) | 16 | [12, 16] | contains; 19 sites have error-typed arguments |
| `DirectMemoryUtils.jvmMaxDirectMemory()` (pulsar) | 2 | [2, 2] | exact |
| `Utils.resolveUri(URI,String)` (java-sdk) | 1 | [1, 1] | exact |
| `ConnectorUtils.buildSdkRequest(…)` (ml-commons) | 1 | [0, 3] | **missed**; 9 sites have error-typed arguments; 96 ml-commons coordinate-rows unavailable |
| `Util.getOnlinePlayerList(User)` (BentoBox) | 2 | [2, 2] | exact |
| `Util.tabLimit(List,String)` (BentoBox) | 4 | [4, 4] | exact |
| `MethodAnnotation.fromMethodDescriptor(…)` (spotbugs) | 1 | [1, 1] | exact |

**The result: recall is 14/15.** Exact-bound accuracy is 12/15, and all 15 bounds contain the expected count. No bound contradicts the corrected expectation.

**A measurement bug found along the way.** In the first measurement, recall was only 7/15. A caller class in a newly added file has no lineage to the merge tree, so it was dropped from the lower bound. The bound now counts such a class soundly: it can stand in for at most one unmatched day-0 caller. A brute-force fixture over every consistent identity assignment checks this. The frozen-cohort results did not change.

[controls.csv](data/controls.csv) · [controls_result.csv](data/controls_result.csv) · [controls_result_run1.csv](data/controls_result_run1.csv)

## 3. Promotion to an override (secondary indicator)

The bind pass now records whether each focal declaration overrides a method of a resolved supertype, or carries `@Override`. It reports `no` only when the method's whole supertype closure is free of errors. `promoted_to_override` is true when a method was not an override at day 0 and is one at day 180. `promoted_new_supertypes` lists the overridden types that were absent from the day-0 supertype closure.

| Population | Promoted / known | Cases |
|---|---:|---|
| Frozen 83 | 1 / 83 | `BlueMapHook.createMarkerSet(String,String)` became an override of the new abstract `MapHook`; new supertype `MapHook` |
| Sample agent methods | 1 / 150 | The same BlueMapHook method (BentoBox #2884 is in both samples) |
| Sample comparison methods | 1 / 199 | `UpdateOperation.authorize()` (questdb #6887): an existing supertype newly declared the method; no new supertype |

This indicator is reported separately and does not alter the direct-call counts. [t1_cohort_override.csv](data/t1_cohort_override.csv)

## 4. The 20-repository feasibility sample

**Sample.** The screen reproduces pilot 1 exactly: 10,853 Java PRs, 10,724 non-fork, 7,385 merged before the cutoff, in 554 repositories. The sample takes the first 20 repositories in seed-42 order. Ranks 1–5 are the original pilot repositories, with the pilot-1 PRs as a prefix of their queue, and ranks 6–20 are new. Up to 5 agent PRs per repository gives 60 queued PRs. [manifest3.json](data/manifest3.json) · [selection3.csv](data/selection3.csv)

**Agent-PR attrition:**

| Stage | Original 5 repos | 15 new repos | All |
|---|---:|---:|---:|
| Agent PRs attempted | 17 | 43 | 60 |
| Not merged into the default branch | 2 | 8 | 10 |
| Landed SHA absent from the frozen first-parent chain | 3 | 4 | 7 |
| Verified integration | 12 | 31 | 43 |
| No production Java change | 4 | 17 | 21 |
| No qualifying new implementation | 4 | 6 | 10 |
| Inventory blocked by a syntax error elsewhere in the tree (jbang) | 0 | 1 | 1 |
| **PRs yielding methods** | **4** | **7** | **11** |
| **Agent methods** | **93** | **61** | **154** |
| Repositories yielding methods | 2 | 3 | 5 |

Integration strategies were 16 merges, 15 squash-equivalent and 12 rebase-equivalent. Because pilot 3 is fully automated, pilot 1's manual extraction decisions no longer apply. As a result, mzmine #3253 yields 5 methods (pilot 1: 2) and BentoBox #2834 yields 6 (pilot 1: 5). The automatic refactoring/extraction screen set aside 81 agent declarations. [agent_prs.csv](data/agent_prs.csv) · [stages_agent.csv](data/stages_agent.csv)

**RQ1a and RQ1b among agent-attributed methods.** Rates are shown as numerator/known; unknowns are kept in the denominator columns.

| Stratum | Methods | RQ1a: ≥1 external caller at merge | RQ1b: exact day-180 | Gain at day 180 | Gain at any follow-up |
|---|---:|---:|---:|---:|---:|
| All agent methods | 154 | 36/141 | 132 | 0/132 | 0/132 |
| **Cross-class opportunity** | 118 | **36/105** | 100 | **0/100** | **0/100** |
| Cross-class, without large PRs | 38 | 5/34 | 34 | 0/34 | 0/34 |
| Direct-call opportunity (no override at merge) | 60 | 35/54 | 53 | 0/53 | 0/53 |
| Override at merge | 58 | 1/51 | 47 | 0/47 | 0/47 |
| Private | 36 | 0/36 | 32 | 0/32 | 0/32 |
| Public / protected / package-private | 118 | 36/105 | 100 | 0/100 | 0/100 |
| Declaring type public | 137 | 31/124 | 115 | 0/115 | 0/115 |
| Declaring type package-private or private | 17 | 5/17 | 17 | 0/17 | 0/17 |
| Original 5 repositories | 93 | 35/88 | 81 | 0/81 | 0/81 |
| 15 new repositories | 61 | 1/53 | 51 | 0/51 | 0/51 |

**Comparison context.** Of 200 comparison methods, 48 of 199 had an external caller at merge. Eight of 190 gained at least one external calling class by day 180, all 8 among the 116 with cross-class opportunity. Every gain is in questdb, in PRs #6887, #6780, #6654 and #6300. Source inspection confirms new callers such as the newly added `QwpTudCache` and `QwpUdpReceiver`, and new users of `IntervalUtils.compileTickExpr`. [t3_rq1.csv](data/t3_rq1.csv) · [rq1_methods.csv](data/rq1_methods.csv)

**Day-180 coverage.** 132/154 agent methods (86%) and 188/200 comparison methods have an exact day-180 count. The unknowns, which stay in the denominators, break down as follows:

- 9 methods whose declaration could not be matched uniquely, mostly signature-plus-body rewrites;
- 1 method whose declaration disappeared;
- 24 still-present methods with residual sites: 9 with an unresolved receiver hierarchy, 7 bound cleanly to another declaration, and 5 with same-arity overloads.

All 91 analysed trees completed. [trees3.csv](data/trees3.csv)

**Comparison availability (RQ2).** RQ2 is decoupled from RQ1, so no agent PR was dropped for lacking a comparison. For each of the 11 anchors, the screen searched the ±180-day window, processing up to 30 nearest candidates and stopping at 2 eligible.

| Anchor repository | Anchors | ≥1 eligible | 2 eligible | Note |
|---|---:|---:|---:|---|
| questdb | 4 | 4 | 4 | Comparisons #6780 and #6705 serve two anchors each |
| mzmine | 1 | 1 | 1 | #3249, #3250 (as in pilots 1–2) |
| casbin-jcasbin | 1 | 1 | 0 | Window exhausted after 19 candidates (radius 180 days) |
| spotbugs | 2 | 1 | 0 | Both used the 30-candidate budget |
| BentoBox | 3 | 0 | 0 | 30 candidates each; nearly all AIDev-indexed or carry AI/automation metadata |
| **All** | **11** | **7** | **5** | 10 distinct comparison PRs, 200 methods |

Of the 262 candidates processed, 130 were AIDev-indexed, 68 carried AI or automation metadata, 27 had no qualifying new implementation, 21 had no production Java change and 4 had an unverifiable range. Only 12 rows were eligible. Widening the window to ±180 days helped mainly in jcasbin (its only comparison is 126 days from the anchor); elsewhere the eligible comparisons lay within 8 days. [comparison_screen3.csv](data/comparison_screen3.csv) · [comparison_anchors3.csv](data/comparison_anchors3.csv)

**Concentration.** Six of the 21 method-yielding PRs contribute more than 20 methods each, 276 of the 354 methods in total:

- **Agent:** BentoBox #2803 (80) and questdb #6910 (28), together 108 of 154 agent methods (70%).
- **Comparison:** mzmine #3250 (57), spotbugs #3979 (49), questdb #6780 (41) and questdb #6300 (21), together 168 of 200.

Without these PRs, 46 agent and 32 comparison methods remain:

- **Agent:** 34 of the 38 cross-class methods have an exact day-180 count; 0 gained.
- **Comparison:** all 17 cross-class methods have an exact count; 2 gained.

The large-PR rows are flagged in [t4_pr_concentration.csv](data/t4_pr_concentration.csv) and kept in all tables.

## 5. Human audit sample

[human_audit_sample.csv](data/human_audit_sample.csv) holds 55 rows. Each row has pinned GitHub links, extractor outputs and rule reasons, a question for the reviewer, and a blank `human_verdict`. Rows are ordered by a seed-42 hash within each stratum:

| Stratum | Rows |
|---|---:|
| Positive caller growth (all 8 cases; none are agent methods) | 8 |
| Promoted to override | 2 |
| Unknown day-180 outcome | 5 |
| Large PR (>20 methods) | 3 |
| Borderline refactoring cases set aside | 2 |
| Positive controls, including the miss | 5 |
| Zero gain, agent, cross-class opportunity (added after the first draft) | 30 |

**How the size was chosen.** The first 25 rows (A01–A25) were not sized by a calculation. The protocol asked for 25–30 rows; I took the low end and set the per-stratum quotas by judgment. The positive-growth and promoted strata are censuses, so their size is complete. The other strata are small samples meant to catch systematic errors, not to estimate an error rate. If a stratum of n rows has no errors, the 95% upper bound on its error rate is about 3/n. For all 25 rows that is about 12%; for the 8 growth rows it is about 31%.

The first draft had no row that tested the headline RQ1b result (0 of 100 agent methods with cross-class opportunity gained). Rows A26–A55 fill that gap. They come from those 100 methods and are balanced across PRs: PRs are visited in seed-42 hash order, one method per PR per round, and within a PR non-override and override methods alternate. No PR contributes more than 4 rows. BentoBox #2803 (42 of the 100) and questdb #6910 (24) supply 4 rows each, 8 of 30 in total; ten PRs are represented. The rows split 17 non-override and 13 override at merge.

For quick checking, each zero-gain row also carries:
- `site_pointers_day180`: up to six pinned links to same-name call sites the extractor saw at day 180 (one per caller class), hierarchy exclusions first because they are the likeliest place for a missed caller;
- `same_name_sites_day180`: counts of those sites by rule;
- `github_search`: a GitHub code search for the name, which needs a GitHub login and searches the current default branch, not the day-180 commit;
- `day180_tree` and `git_grep_day180`: the pinned day-180 tree and a `git grep` command for that exact commit.

Eight rows have no same-name call sites at day 180; for those, the search link and `git grep` are the only pointers.

**What a clean result would support.** Under simple random sampling, 0 errors in 30 rows would bound the false-negative rate at about 10%. These rows are capped per PR, so they are not a simple random sample of the 100: one #2803 row stands for about 10.5 methods and one #6910 row for 6. The bound is therefore roughly 10% for a PR-balanced population, and looser for the method-weighted 100.

**Note on spotbugs.** Six of the 100 zero-gain methods, and 6 of the 30 rows, are in `spotbugsTestCases/src/java/ghIssues`. These are detector test inputs that the frozen path rule counts as production code. They can hardly gain callers. I kept them, but the reviewer should note whether such sample-input sources ought to be excluded before scaling.

Every row is `pending_human_review`. No human validation has been performed.

## 6. Operating cost, reproducibility and remaining limitations

**Runtime** (incremental, on this host):

| Stage | Time |
|---|---|
| Agent-PR collection and verification | 217 s |
| Agent introductions | 135 s |
| Comparison screen | 606 s |
| Control search (final run) | 449 s |
| Frozen-cohort trees, final pass | 193 s |
| Sample measurement, first pass over 91 trees | 45 min |
| Sample measurement, re-measure from cache | under 1 min |

**Disk.** The pilot-3 cache is 2.5 GiB: 678 MiB of shared or blobless clones, 1.3 GiB of fetched jars and POMs, and 530 MiB of evidence. The tables take 85 MiB. The host had 4.6 GiB free at the start. Questdb's history, which GitHub reports at 2.3 GB, takes 198 MiB as a blobless clone. Commands are in [README.md](README.md), definitions in [DATA_DICTIONARY.md](DATA_DICTIONARY.md) and timings in `.cache/timings.log`.

**Limitations:**

1. **Small and concentrated sample.** Only 5 of 20 repositories yielded agent methods, and two PRs supply 70% of them. The RQ1b zero, 0/100 among cross-class methods, comes from 8 PRs in 5 repositories, so it cannot be read as a precise rate.
2. **Few real positive controls.** Recall rests on 15 controls from 9 repositories. All are static utility calls with type-qualified syntax, because the independent search requires that form. Instance-method gains through inheritance or interfaces are not represented among the controls.
3. **Classpaths remain partial.** For example, 96 ml-commons and 170 mzmine coordinate-rows are unavailable, often unpublished internal or SNAPSHOT artifacts. Error-typed arguments caused the one missed control and some unknown sites.
4. **The parse-only signature and naming are approximations.** Parameter types are taken as written, and anonymous classes are numbered in source order. Identity across revisions relies on declaration position, body hash and lineage. 8 agent methods and 1 comparison method could not be matched uniquely at day 180.
5. **Strict inventory rules.** A single syntax error anywhere in a tree blocks introductions (jbang #2431). The automatic refactoring screen replaced pilot 1's manual decisions, which changed two pilot-1 PR yields.
6. **Sampled snapshots.** Snapshots are taken at days 0, 30, 60, 90 and 180, so a caller added and removed between them would be missed.
7. **No human review.** The audit sheet is unadjudicated.

## 7. Recommendation

**The extraction is ready to scale for RQ1.** It is fully automated and, on the frozen cohort, reproduces pilot 2's result without any per-method rule. It detects 14 of 15 independently established real gains with sound bounds. It settles 86% of agent methods exactly at day 180 in new repositories.

**The low base rate argues for the full population, not against it.** No agent method with cross-class opportunity gained an external caller here, against 8 of 116 comparison methods, all in questdb. A rate this low can only be described with far more methods than 20 repositories provide. Applying the pilot's yield to all 554 repositories would give roughly 300 method-yielding agent PRs and several thousand methods, but there are two caveats. That figure is an extrapolation, and its realized size depends heavily on large PRs.

Scale to the full 554-repository population for RQ1 only after three conditions are met:

1. **Complete the human audit** of the 55 rows. Proceed only if the positive-growth cases, unknowns, control verdicts and zero-gain rows agree with the extractor.
2. **Plan storage.** At this pilot's rate, the full population needs about 70 GB of cache, against about 11 GiB free. It needs a dedicated volume, or deletion of clones and evidence after each repository's results are written.
3. **Prespecify a rule for large PRs** (for example, report with and without PRs over 20 methods, or weight per PR), and keep the 5-PR cap per repository.

**Comparisons improved but remain uneven.** The ±180-day window reaches 7 of 11 anchors, but it fails in agent-saturated repositories such as BentoBox and concentrates in questdb. At population scale RQ2 should be reported as descriptive, same-repository context covering only the anchors that have comparisons. A decision on cross-repository comparisons should be preregistered before any RQ2 analysis. RQ1 stands on its own.
