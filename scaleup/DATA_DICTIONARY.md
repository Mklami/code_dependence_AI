# Scale-up data dictionary (protocol v1)

All tables are CSV with a header row. An empty cell means unknown or not applicable. Zero is never used for a missing value. Identity sets are JSON lists. A caller-class identity is `path|binary.Owner$Nested`, using the day-0 path and type of the class.

## Frame and selection (`data/`)

| Table | One row per | Key columns |
|---|---|---|
| `frame_repositories.csv` | candidate repository (554) | `position` (processing order), `rank` (seed-42 order), `batch`, `repo_id`, `repo`, `agent_prs`, `pilot1_repository`, `pilot3_repository` |
| `frame_prs.csv` | candidate agent PR (7,385) | `rank`, `batch`, `repo`, `pr_id` (AIDev id = GitHub issue id), `number`, `agent`, `merged_at`, `html_url` |
| `manifest_scaleup.json` | run | dataset revision and file oids, counts, rejection counts, reconciliation flags, tool versions, config sha256, baseline commit |
| `frozen_tips.json` | repository | frozen branch, tip sha, `frozen_utc`, source (pilot or scale-up) |
| `run_state.json` | batch runner | remaining queue, running, failures, free disk, cache size, resume command |

## Per repository (`data/repos/<owner>__<name>/`)

| Table | One row per | Columns |
|---|---|---|
| `DONE.json` | repository | status, counts, seconds, clone size |
| `agent_prs.csv` | frame agent PR | GitHub metadata (`url`, `merged_at`, `branch`, `post`, `author`, `author_type`, `head`, `additions`, `deletions`, `files`, `commits`), provenance signals (`signals`, `bot`, `commit_authors`, `trailers`, `mixed_evidence`), `pre`, `strategy`, `integration_evidence`, `reason` (empty = verified) |
| `comparison_screen.csv` | screened comparison candidate (once per repository) | `pr_id` (issue id from search), `number`, `aidev_index_hit`, verification columns as above, `reason`, `status` (eligible / trivial-only / ineligible), `first_anchor` |
| `comparison_links.csv` | anchor × candidate, plus one summary row per anchor | `anchor`, `candidate`, `rank`, `seconds` (absolute merge-time distance), `candidate_status`, `selected_main`, `selected_inclusive`, `reused`; summary rows: `status` (two eligible / pool exhausted / search failed), `pool`, `processed`, `eligible`, `inclusive` |
| `stages.csv` | verified PR, agent or comparison | `reason`, `production_files_changed`, `nonproduction_files_changed`, `methods_production`, `methods_nontrivial`, `methods_trivial`, `methods_unresolved_triviality`, `methods_scope_uncertain`, `set_aside`, `nonfocal_new_methods` (JSON by scope class), `large_pr` (>20 production methods), `followup_commits` (first-parent commits from merge to +180 days) |
| `set_aside.csv` | new signature not counted as an introduction | `path`, `signature`, `reason`, `prior` (matched earlier declaration), `trivial` |
| `methods.csv` | introduced declaration in a production or scope-uncertain file | `method_id` = sha256(repo_id, post, path, signature); `signature` = `Owner#name(erased source parameter types)`; `owner`, `name`, `path`, `line`, `endline`, `flags`, `params`, `arity`, `varargs`; metrics at merge (`nloc`, `complexity` = cyclomatic, `nesting`, `parameters`); `body_hash`, `ntokens`; `trivial` (parse-time triviality, `trivial:<reason>` / `nontrivial` / `unresolved:<reason>`); `scope`, `scope_rule`, `scope_evidence`; `duplicate_of_retained`; `denotable`, `type_flags`, `type_kind`, `outer`; `origin`, `pr_id`, `number`, `pre`, `post`, `merged_at`; `measured` (agent methods and selected comparison methods) |
| `snapshots.csv` | measured method × day (5 rows) | `target_date`, `sha`, `commit_time`, `status`, `mapping`, `path`, `line`, `signature_t`, `scope_t`, `visibility`, `type_access`, `denotable`, `static`, `override`, `overridden`, `closure`, `role`, `nloc`, `complexity`, `nesting`, `parameters`, `body_hash`, `body_changed`, `trivial_parse`, `trivial_resolved` (javac); identity sets `L`, `U` (empty = unknown), `L_unmapped`, `U_unmapped`; `n_L`, `n_U`, `complete`, `unmapped`, `uncertainty`, `exclusions`, `acceptances` (rule tallies); bounds as stored at run time (`gained_*`, `lost_*`, `net_*`; the analysis recomputes them); `source` (pinned link) |
| `sites.csv.gz` | same-name invocation site × method × day | `action` (accept / possible / exclude), `reason`, `caller`, `caller_path`, `caller_scope`, `line`, `binding`, `receiver`, `receiver_hierarchy`, `diagnostic`, `clean_args`, `class_id`, `identity_rule`, `source` |
| `trees.csv` | analysed revision | `status`, `owners`, `seconds`, `candidates`, `source_files`, `syntax`, `jars`, `release`, `bind_errors`, `failed_modules`, `scope` (JSON counts by class) |
| `file_scope.csv.gz` | file × distinct classification over the analysed revisions | `path`, `cls`, `rule`, `evidence`, `module`, `root`, `source_set`, `revisions`, `first_revision` |

## Analysis (`data/analysis/<source>/`)

| Table | Content |
|---|---|
| `method_outcomes.csv` | One row per measured method. Includes the main/inclusive flags; final triviality (javac where resolved); day-0 callers (`day0_L`, `day0_U`, `day0_exact`, `day0_any_external`); day-180 `gained_*`/`lost_*`/`net_*` with exact values and `gain_180` (True/False/empty = unknown); `any_followup_gain`, `first_gain_day`; survival (`followup_complete`, `lost_to_followup`); complexity at day 0, the prior point, the first gain and day 180, with trajectory categories; override promotion; opportunity flags; `cc_band` (1, 2–3, 4–9, ≥10, fixed before analysis). |
| `bounds_by_day.csv` | Recomputed bounds for each method and follow-up day. |
| `selection_flow.csv` | Counts at every selection stage, by origin and reason. |
| `exclusions.csv` | Exclusions by origin, repository and reason (scope, trivial by reason, unresolved, set aside, new non-production methods). |
| `t_rq1.csv`, `t_rq1_by_repository.csv` | Main-analysis summaries by origin and stratum, with worst/best-case gain fractions for uncertain outcomes. |
| `t_rq1b_distribution.csv` | Exact day-180 gain counts (0, 1, 2, 3+, unknown). |
| `t_survival.csv` | Day-180 status and first non-present status. |
| `t_rq3_trajectories.csv` | Complexity at merge, the prior point, the first observed gain and day 180, for every method with a confirmed gain. |
| `t_rq2_overlap.csv`, `t_rq2_model.json` | Overlap descriptives, and the interaction model or the reason it was not fitted. |
| `t_sensitivity.csv` | The main summary under each sensitivity restriction. |
| `t_concentration.csv` | The largest PR and repository contributions. |
| `caller_identities.csv.gz` | Method × day × caller class (accept/possible), with identity and rule. |
| `checks.json` | Key uniqueness, five rows per method, bound validity, and reconciliation flags. |

## Validation (`data/validation/`)

| Table | Content |
|---|---|
| `<set>/<repo>/…` | The same per-repository tables for the reruns of the pilot-1 cohort (`cohort`) and the pilot-3 sample (`pilot3`). Methods carry `v1_introduced` (False = an earlier pilot method that v1 no longer introduces; still measured for paired coverage). |
| `controls/controls_result.csv` | The 15 pilot-3 positive controls: class-level and file-level gained bounds, `detected` (minimum ≥ 1), declaration scope. |
| `crosswalk.csv` | Each pilot method and each new v1 introduction, with its old and v1 decisions. |
| `paired_coverage.csv` | Exact-outcome coverage and confirmed gains, before (pilot 3) and after (v1), for the 83 cohort methods, the 19 caller-positive methods, the pilot-3 sample by origin, and the pilot-3 confirmed gains. |
| `audit_comparison.csv` | Each of the 55 audit rows against v1: exact match, compatible interval, unknown or contradiction, with positive detection of audited gains. |

## Review sheets (`data/`)

| Table | Content |
|---|---|
| `review_sheet_v1.csv` | Blinded, seeded review sample from the expansion. Every row is `pending_human_review`. |
| `review_key_v1.csv` | The automated labels for each `audit_id`. Keep it apart from the reviewer. |
| `human_audit_sample_v1_replacements.csv` | Replacements for the six pilot-3 zero-gain slots that left the production sample. The original sheet in `pilot3/` is unchanged. |
