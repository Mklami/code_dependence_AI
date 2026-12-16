# Pilot-3 data dictionary

This dictionary extends `../pilot/DATA_DICTIONARY.md` and `../pilot2/DATA_DICTIONARY.md`. Empty cells mean unknown, never zero. Boolean cells hold `True`, `False` or empty (unknown).

## Keys and identities

- **`method_id`, frozen cohort.** The pilot-1 ID.
- **`method_id`, new sample.** SHA-256 of `[repo_id, post SHA, path, signature]`.
- **Signature.** `owner#name(params)`, where `owner` is the binary-style type name. Anonymous and local classes are named `Enclosing$N` or `Enclosing$NName` in source order (an approximation of javac's naming) and are marked `denotable=false`. `params` is the parameter source text, erased of generics and annotations, with varargs written `[]`. It is parse-only, so it differs from pilot 1's attributed erasure. Pilot-3 identities are never compared with pilot-1 identities.
- **`pr_id`.** The GitHub issue ID, which equals the AIDev PR ID. `number` is the repository-local PR number. `github_pull_id` is the pull-endpoint ID.
- **Caller-class identity.** `basePath|baseOwner` in the merge-time tree, mapped through first-parent lineage (the pilot-2 rules).

## Site rules (pilot-3 general extractor, `measure3.classify` variant `p3`)

| action | reason | basis |
|---|---|---|
| exclude | same declaring class | Internal call. |
| exclude | outside private lexical nest | A private method is inaccessible there. |
| exclude | incompatible fixed arity | The argument count cannot match a non-varargs declaration. |
| exclude | focal type anonymous/local; not denotable outside its top-level class | No expression elsewhere can have that static type. |
| exclude | resolved receiver/enclosing type hierarchy excludes focal declaring type | The receiver's static type (or, for an unqualified call, an enclosing class or static import) has an error-free supertype closure that does not include the focal type. |
| accept | clean binding to focal declaration; receiver subtype; sole same-arity declaration | No diagnostic in the call; error-free argument types; receiver hierarchy `sub`; the selected declaration matches the focal declaration by source file and declaration line; no same-name same-arity sibling in the focal type. |
| possible | receiver hierarchy undetermined | Error-typed or untrusted receiver, or an unresolved supertype. |
| possible | diagnostic or error-typed argument in call | |
| possible | clean binding to focal but same-arity overloads exist | |
| possible | clean binding to another declaration; overload/override not independently checked | |
| possible | no binding at parse-only offset | The module bind pass failed or did not reach the site. |

The `p2auto` variant is pilot 2's rule set without the five `AUDITED` patterns and the two manual witnesses. It still requires agreement with the pilot-1 whole-tree binding, so it applies only to the frozen cohort.

## Section 1 tables

| File | Contents |
|---|---|
| `cohort83_<config>.csv` | One row per frozen method. Configurations: `p2auto_p2trees`, `p3_p2trees`, `p3_p3trees`. Fields: `L0`/`U0` (day-0 lower/upper caller counts), `min_gained`, `max_gained`, `exact`, `binary` (day 180), `ever_gain`, residual and rule tallies, `override_day0`/`override_day180`, `promoted_to_override` and `promoted_new_supertypes`. |
| `cohort83_<config>_sites.csv` | Every same-name site with its decision and reason, binding, receiver hierarchy, caller identity and pinned link. |
| `t1_cohort_coverage.csv` | Exact coverage of the 83 methods under each configuration, including the pilot-2 final reference. |
| `t1_rule_counts.csv` | Site decisions by rule (`p3_p3trees`). |
| `t1_cohort_override.csv` | Frozen-cohort methods with any override evidence. |
| `t_dependencies.csv` | Per analysed tree: JDK release, jars, coordinates by resolver rule (`rule_literal`, `rule_catalog`, `rule_gradle-variable`, `rule_pom-property`, `rule_pom-managed`, `rule_bom`, `rule_transitive`), available and unavailable artifacts, bind-pass errors, failed modules and seconds. |

## Section 4 tables

| File | Contents |
|---|---|
| `manifest3.json` | Dataset revision, seed, cutoff, history end, caps, versions and screen counts. |
| `selection3.csv` | Repository ranks (`attempt` / `repository_cap`, `original_pilot`) and agent PRs (`attempt` / `agent_PR_cap`, `in_pilot1_queue`). |
| `queue3.csv`, `frozen_tips3.json` | Queued agent PRs; frozen default-branch tips. Original repositories reuse the pilot-1 tips. |
| `agent_prs.csv` | Collection and verification per agent PR. Includes provenance evidence (signals, bot, trailers, `mixed_evidence`), integration strategy, `pre`/`post`, and `reason` (empty means verified). |
| `stages_<kind>.csv` | Final disposition per PR: `reason`, production files changed, method count, and `large_pr` (more than 20 methods). |
| `methods_<kind>.csv` | Introductions: identity, location, modifiers, metrics (`nloc`, `complexity`, `nesting`, `arity`), body hash, `denotable`. |
| `refactoring_<kind>.csv` | Declarations set aside by the pilot-1 refactoring/extraction screen or as duplicate signatures. |
| `plan_<kind>.csv` | Snapshot revision per method and day. The pilot-1 rule is the last frozen first-parent commit at or before merge + d days; empty means unobservable. |
| `comparison_screen3.csv` | Every processed comparison candidate (rank, distance in seconds, AIDev index hit, provenance, integration, methods, reason). |
| `comparison_anchors3.csv` | Per anchor: in-window candidates found, final search radius, candidates processed, eligible count and stop reason. |
| `trees3.csv` | Per analysed tree: status, files, syntax errors, jars, release, bind errors, failed modules and seconds. |
| `rq1_observations.csv` | Method-day rows: status (`present`, `ambiguous`, `absent (…)`, `unobservable (…)`), mapping rule, visibility, type access, override status, L/U (stable identities), completeness, rule tallies, bounds and pinned link. |
| `rq1_sites.csv` | Site decisions for every method-day. |
| `rq1_methods.csv` | One row per introduction. RQ1a is `day0_L`, `day0_U`, `day0_exact` and `day0_any_external`. RQ1b is `min_gained`, `max_gained`, `exact_gained`, `any_gain_180` and `ever_gain` (any of days 30–180). Opportunity is `cross_class_opportunity` (non-private method, non-private declaring-type chain, denotable type) and `direct_call_opportunity` (the same, plus no override at merge). Secondary: `override_day0`/`override_day180` (`yes`: overrides a resolved supertype method or carries `@Override`; `no`: error-free closure and no overridden method; `?` otherwise), `promoted_to_override` and `promoted_new_supertypes` (overridden types at day 180 absent from the day-0 supertype closure). |
| `t3_rq1.csv` | RQ1a/RQ1b rates by origin and stratum, with and without large PRs. Rates are `numerator/known`. |
| `t4_pr_concentration.csv` | Methods per PR; `large` means more than 20. |

## Section 2 tables

| File | Contents |
|---|---|
| `control_candidates.csv`, `controls.csv` | Every candidate from the independent diff search, and the selected controls (rule in the `controls3.py` docstring). `expected_min_files` and `expected_exact_files` come from text and parse-only inventories only. |
| `controls_result.csv` | Extractor class-level bounds and file-level projection, `detected` (minimum ≥ 1), `bounds_contain_expected`, `exact_correct`, and residual reasons at both endpoints. |

## Section 5 table

`human_audit_sample.csv` has one row per audit item: stratum, pinned links, extractor outputs, rule reasons and the reviewer's question. `human_verdict` and `human_notes` are blank, and `review_status` is `pending_human_review` on every row. Zero-gain rows (A26–A55) also fill `github_search` (GitHub code search for the name; current default branch, needs login), `day180_tree`, `git_grep_day180` (command for the pinned day-180 commit), `same_name_sites_day180` (JSON counts of day-180 same-name sites by action/rule), `site_pointers_day180` (JSON list, up to six `action | reason | caller class | pinned link`, hierarchy exclusions first) and `pr_share` (eligible zero-gain methods in that PR). These columns are blank for other strata.
