# Feasibility of following callers of agent-contributed Java methods

**The pilot recovered 9 method introductions from 3 agent-attributed PRs in 2 repositories, and 74 from 3 comparison PRs in 2 repositories.** Three distinct repositories contributed methods. Of 83 introductions, 51 have a verified day-180 external-caller result within the selected production Java sources. All 51 gained zero external calling classes. The 32 remaining results are unknown. Coverage favors methods for which external calls can be ruled out, so the observed zeros cannot estimate the prevalence of caller growth.

| Stage | Agent-attributed | No detected agent | Uncertain comparison |
|---|---:|---:|---:|
| Distinct PRs attempted | 11 | 8 | 13 |
| Verified integration ranges | 8 | 7 | 0 |
| Integrated diffs with production Java paths | 6 | 3 | 0 |
| PRs yielding introductions | 3 | 3 | 0 |
| Repositories yielding introductions | 2 | 2 | 0 |
| Introductions | 9 | 74 | 0 |
| Verified day-180 change | 8/9 (88.9%) | 43/74 (58.1%) | — |
| Unknown day-180 change | 1 | 31 | — |

**RQ1 is feasible for individual audited method histories. RQ2 needs better caller resolution and comparison support before scaling.** Only one agent PR yielded methods alongside a candidate comparison that also yielded methods. That agent PR contributed two methods and its two comparison candidates contributed 73. A single interface-replacement PR contributed 57 of them. Matching, hypothesis testing, maintenance costs and causal interpretation are deferred.

## How PRs reached the cohort

The frozen AIDev v5 popular-project tables contained 25,402 repositories and 361,296 PRs. Every PR joined to one repository. The screen identified 909 Java repositories with 10,853 PRs, then 892 nonfork Java repositories with 10,724 PRs. Requiring a pre-April 2026 merge timestamp left 554 repositories with 7,385 PRs before branch verification. All five seeded repository attempts were accessible. The dataset repository dispositions were 24,493 non-Java, 17 confirmed forks, 338 without a qualifying merge, 549 outside the cap and 5 attempted. Repository IDs and case-folded repository names were unique. The frozen schemas, keys, stage counts and file identities are available in the [manifest](data/manifest.json) and [selection statistics](data/selection_statistics.csv). [Pinned AIDev source](https://huggingface.co/datasets/hao-li/AIDev/tree/b8dc67df93e7c11f6f20c84129db7232eb1ec253)

The eleven anchors generated 687 in-window candidate links before the comparison cap. The two nearest per anchor produced 22 attempts covering 21 distinct comparison PRs. Each candidate was checked against the 7,685,281-row full v5 PR index. In these records the dataset PR ID corresponds to the GitHub issue ID for the PR. The pull endpoint returns a different numeric ID. Using that ID without a crosswalk would miss known agents. Two default-branch comparison attempts beside PeerBanHelper #1287 failed the same-branch check because the anchor targeted master. Both remain visible as ineligible links. Seven links had two verified ranges on the same branch, covering four anchors. [Candidate links](data/comparison_candidates.csv) · [GitHub pull API](https://docs.github.com/en/rest/pulls/pulls)

| Distinct PR final disposition | Count |
|---|---:|
| Index, automation or explicit AI evidence on comparison candidate | 13 |
| Integrated change had no production Java path | 6 |
| Yielded at least one introduction | 6 |
| Reported landed SHA absent from frozen first-parent chain | 3 |
| Production Java changed without a qualifying new implementation | 3 |
| Agent PR targeted another branch | 1 |
| **Total** | **32** |

PeerBanHelper #1309 and comparison #1303 both stopped at first-parent verification in the initial attempt. DataDog #294 had a verified integration but only benchmark and supporting changes. Nine verified ranges were regular merges, four matched ordered PR commits or patches, and two matched an aggregate squash patch. Every retained method is anchored to the landed tree. All eleven AIDev agent labels had observable evidence of possible mixed participation, such as a user-type commit identity or a coauthor trailer. The labels describe PR origin. [PR evidence](data/pull_requests.csv) · [Final dispositions](data/extraction_stages.csv)

| Repository | Agent PRs yielding methods | Comparison PRs yielding methods |
|---|---|---|
| BentoBoxWorld/BentoBox | #2884 (2), #2834 (5) | — |
| mzmine/mzmine | #3253 (2) | #3249 (16), #3250 (57) |
| apache/pulsar | — | #24512 (1) |

## Introductions, quality and attribution coverage

The declaration comparison retained 83 introductions and set aside 115 edited or potentially refactoring-derived declarations. These included 71 existing declarations, 19 possible edited moves or renames, 15 identical previous implementations, five possible rewrites in related types, and five potential extractions. Four extraction decisions include separate before-and-after source evidence. For example, mzmine callers already created XML documents inline before a new wrapper centralized the operation. Counting that wrapper as an independent introduction would import existing dependencies into the baseline. Independent adjudication remains important for the extensive mzmine UI rewrite. [Refactoring candidates](data/refactoring_candidates.csv) · [Source decisions](data/review_decisions.csv)

All 83 introductions have non-comment body lines (3–70), cyclomatic complexity (1–16), maximum nesting (0–4), and parameter count (0–3). Thirty-six are private. They remain available for analyses of internal calls. Their opportunity to gain external classes differs from that of public methods. Cognitive complexity, duplication and outgoing coupling are unavailable for all 83. The rule definitions and missing-value conventions are in the [data dictionary](DATA_DICTIONARY.md).

The 415 scheduled observations all mapped to present declarations at the five target days, across 22 distinct Git snapshots. The compiler parsed 41,427 of 41,427 selected file-revision instances. Across distinct snapshots, javac resolved 1,229,688 of 1,703,133 ordinary invocations (72.2%). Each snapshot had compiler errors with the isolated classpath. Forty-five method-day rows had unresolved calls with the focal name. The focal edge table holds 502 direct invocation sites and 15 method references across method-days. Repeated sites are retained and class counts deduplicated. At day zero the extractor witnessed zero external classes for 64 methods, one for 18 and two for one. [Snapshots](data/snapshots.csv) · [Resolved focal sites](data/call_edges.csv)

A second AST pass examined every ordinary invocation before symbol attribution. For each focal name it found the set of external types that could possibly contain a call. We certified zero when that upper bound was empty. For two methods, source inspection confirmed an actual resolved call from every type in the upper bound at each snapshot. This established 249 exact zero method-days and 10 exact one-class method-days. The other 156 method-days retain null complete counts. The proof covers direct invocations in the selected Java files. Possible calls from other languages, downstream projects, reflection or generated runtime code fall outside the estimand. [Source witnesses](data/source_witnesses.csv)

At day 180, 49 methods had verified empty caller sets at both endpoints, and two retained the same single verified external class. All 51 also had no verified gain at any of the four follow-ups. The 32 incomplete endpoints remain in the denominator. The partially resolved external sets showed no observed turnover either, but incomplete sets can conceal both gains and losses. Six methods had a different body hash at day 180. Equality at sampled points gives no evidence about edits subsequently reverted between them. [Growth records](data/growth.csv)

## Three traceable histories

| PR and focal method | Days 0, 30, 60, 90, 180 | Source interpretation |
|---|---|---|
| BentoBox #2834, agent-attributed, GitHubRepository.getLatestTagName() | **1, 1, 1, 1, 1** verified external classes | WebManager explicitly constructs a GitHubRepository and invokes the zero-argument method. The five source snapshots retain the same normalized body and caller. |
| Pulsar #24512, comparison, TopicPolicies.isDelayedDeliveryMaxDelayInMillisSet() | **1, 1, 1, 1, 1** verified external classes | PersistentTopicsBase calls the method on a local variable declared as TopicPolicies. The declaration moves from line 131 to line 197 with the same normalized body. |
| BentoBox #2884, agent-attributed, BlueMapHook.createMarkerSet(String,String) | **Unknown at all five points**, zero witnessed each time | The implementation changes by day 30 and the body shrinks from five to four non-comment lines by day 180. A new same-name site in MapManager resolves to the MapHook declaration. Two DynmapHook calls remain unresolved in the full symbol pass. Counting method-name occurrences would suggest a spurious gain for BlueMapHook. |

The first two histories illustrate stable dependencies in both groups. The third shows why a changing implementation and an apparent new caller require separate evidence. All fifteen observations have pinned source links. [Method histories](data/method_histories.csv) · [BentoBox caller at day 180](https://github.com/BentoBoxWorld/BentoBox/blob/7365a73ca32e49b59ad18cfa65299f6af1531c4a/src/main/java/world/bentobox/bentobox/managers/MapManager.java#L56)

## Validation and operating cost

Nine local fixture tests passed. They cover Git merge, squash and multi-commit rebase ranges, overloads, virtual dispatch, repeated sites, references, caller turnover at constant count, caller and focal renames, deletion, unchanged revisions, missing follow-up and unresolved same-name sites. Separately, 17 empirical integrity checks covered 2,417 assertions with zero failures, including key uniqueness, joins, calendar reconstruction, all five rows per method, edge-to-count agreement and null preservation. An offline replay reproduced all 29 data files byte for byte. The [SHA-256 inventory](REPLAY_SHA256.txt) identifies this release. Source inspection and automated corroboration are identified in the 27-row audit. Independent human validation is pending. [Fixture results](FIXTURE_RESULTS.txt) · [Empirical checks](data/validation_results.csv) · [Source audit](data/audit_sample.csv)

The first complete five-repository extraction pass took about 4 minutes 53 seconds with some trees already cached. Final extraction from cached tree analyses took 17 seconds. Rebuilding the parse-only certificates took 29 seconds. Replaying the five pipeline stages from completed checkpoints took about 6 seconds. The working cache occupied approximately 1.56 GiB, including mirrors, duplicate development caches and fixture intermediates. Shareable tables occupied approximately 2.6 MiB on disk. Range reads cached 54,854,956 bytes of Parquet input, including 47,229,766 bytes for the full-index column and its metadata. These are local pilot measurements. [Reproduction instructions](README.md)

## Recommendation

**Improve extraction before expanding the sample.** RQ1 has traceable histories and an explicit completeness test, but that test preferentially certifies methods with no candidate external sites. RQ2 has little within-project overlap and no observed variation in the certified growth outcome. More observations collected with the same filters could reproduce both limitations.

For the next pilot, resolve module-specific dependency classpaths without executing project code, then validate a prespecified mix of positive, zero and unresolved caller sets against source. Have an independent reviewer adjudicate rewritten and extracted implementations in both groups. Decide whether historical default-branch evidence, generated sources and nested-class access belong in the final scope, and specify how private methods enter cross-class comparisons. Decide the comparison search budget before examining outcomes. More callers can represent useful reuse. The present data support no claim about comparative code quality, technical debt or the causal effect of agent involvement.
