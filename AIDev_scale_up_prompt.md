# Extend and run the AIDev Java dependency study

Work in the existing study repository. Implement the changes, run the corrected pilot, and then run the expanded study. This request supersedes the earlier pilot-only limit on collection. Continue automatically after the checks below. Deliver actual results and reproducible code, including a clear accounting of any unfinished work.

## Research questions and scope

1. How many other production classes directly call a newly introduced Java method at merge, and how many additional classes call it 180 days later?
2. How does that subsequent caller gain relate to complexity at merge? Does the relationship differ between agent-attributed PRs and comparable PRs with no detected agent involvement?
3. As a descriptive extension, when we first observe a new caller, has the method become simpler, stayed at the same measured complexity, or become more complex? How does this look at day 180?

Use PR-level attribution throughout. Human involvement is possible in both groups. A new caller indicates reuse within the repository. It cannot establish technical debt, maintenance cost or a causal effect of AI.

## 1. Preserve the previous work and freeze the protocol

Read the current README, progress notes, pilot and follow-up reports, data dictionary, frozen AIDev v5 manifest, code, tests and audit files, including caller_audit_evidence.md, caller_audit_results.csv and human_audit_sample.csv where available. Find equivalent files if names differ. Use existing caches. Write versioned outputs separately and preserve all prior runs and review decisions.

Record the baseline commit, data revision, merge cutoff, sampling frame, branch and snapshot rules, tool versions, configuration and seed. Reconcile the initial 83 methods and 415 scheduled observations with the latest follow-up cohort. Keep the 55 audit questions on 52 signatures separate from cohort counts. Build a row-level crosswalk from old to revised decisions, including methods wrongly screened out upstream. If an input is unavailable, describe precisely which checks it affects and complete independent work.

Before the expanded run, save the rules below in a versioned protocol and executable configuration. Label later deviations, give reasons and rerun affected rows. Apply the same rules to both PR origins.

## 2. Correct production scope at both ends of every call

Classify source files by module and source set at each pinned revision. Use Maven/Gradle metadata, configured roots and repository layout. Examine ambiguous modules using source evidence. Exclude tests, fixtures, test resources containing Java, examples, demos, benchmarks, generated and vendored code. Keep production code in unconventional roots when supported. Record rule, evidence and classification for each file. Keep uncertain cases visible and propagate relevant coverage uncertainty to caller bounds.

Apply the filter to focal declarations and caller classes, including baseline callers. Record transitions out of production scope separately from deletion. Exclude the SpotBugs spotbugsTestCases module, including src/java. Verify A16, A17, A26, A30, A36, A40, A47 and A53 leave the production sample while A22 remains a production validation control. Apply general rules across repositories. Never hard-code outcomes by audit ID. Replace the six affected zero-gain review slots using the original sampling procedure and document any shortfall. Preserve the original sheet.

## 3. Separate genuine introductions from trivial methods

Compare the actual integrated tree with its pre-integration tree. Preserve the existing checks for edits, moves, renames, extractions and other refactorings. Revisit exclusions based only on identical short bodies. If the old declaration remains, a matching return statement alone cannot establish relocation. Verify A19 and A20 as new production declarations before applying the triviality rule.

Use this conservative, syntax-tree-based definition at merge for methods with bodies. Flag the exact reason.

- An empty body.
- A single return of a literal, including null, or a resolved compile-time constant.
- A simple getter whose only statement directly returns a field of the declaring class.
- A simple setter whose only statement directly assigns its sole parameter to such a field.

Ignore comments and redundant parentheses. Require no additional logic or calls. Keep one-line calculations, delegated calls, validation, conversions, conditional returns and throwing methods unless an independent eligibility rule excludes them. Flag unresolved triviality and retain those cases in the main analysis. Show their number. Do not use line count, method name or cyclomatic complexity alone. Treat declarations without executable bodies separately under the existing eligibility rules.

Exclude confirmed trivial introductions from the main analysis. Track them through follow-up for a sensitivity analysis including them. Apply this exclusion only to focal methods. An invocation inside a trivial production method still counts toward the enclosing class's dependency. Keep cohort membership fixed at merge even if a method later becomes trivial or more complex. Report exclusion counts by reason, origin and repository.

## 4. Remeasure complexity and callers together

Use the same integrated branch history and snapshot selection at days 0, 30, 60, 90 and 180. Record target date, actual commit, time and source link. Allow repeated trees when no changes occurred. Verify that history covers the intended window. Track method and caller identities through evidenced moves, renames and signature changes. Distinguish deletion, reintroduction, ambiguous identity, missing history, parse failure and source-scope change. Never fill a missing measurement with zero.

At every observed snapshot recompute non-comment body lines, cyclomatic complexity, maximum nesting depth and parameter count using the same metric definitions and tool version. Document exactly which constructs contribute. Use cyclomatic complexity as the primary structural measure and retain the others separately. Record body hash, visibility, declaring-type accessibility and method role. Test unchanged bodies and known increases and decreases.

Count distinct other production classes making ordinary direct calls to the compile-time declaration. Keep the existing named nested-class policy. Resolve receiver and overload. Exclude same-class calls, method references and inferred runtime dispatch. Keep override relations separate. Test the BlueMapHook/MapHook example. Preserve evidence for incomplete resolution.

At each follow-up t store confirmed callers L(t) and a conservative set of possible callers U(t), including confirmed callers. Compute the following when the required sets are trustworthy.

- Minimum gained = `|L(t) ∖ U(0)|` (confirmed at follow-up and impossible at merge).
- Maximum gained = `|U(t) ∖ L(0)|` (possible at follow-up and unconfirmed at merge).
- An exact count requires equal bounds or equivalent verified evidence. A positive minimum confirms a gain. A zero maximum confirms no gain. Otherwise the binary outcome is unknown.

The primary outcome remains the exact count of new classes present at day 180 relative to merge. Also report bounds, binary gain, lost classes, net change and gains observed at any sampled follow-up. Keep deletions and unresolved histories separate. For A08 expect one gain, one loss and zero net change. Keep file-based controls A21–A25 separate from class-based results.

For each method with a confirmed gain, compare complexity at merge, the prior sampled point, the first observed gain and day 180. Flag earlier uncertain observations. Describe changes within the same interval as concurrent observations. Do not infer which event came first. Use baseline complexity for RQ2 and reserve later complexity for trajectories.

## 5. Validate, then expand automatically

Rerun the original cohort and the latest pilot with the revised pipeline. Report paired coverage before and after correction, including the original 19 methods with witnessed callers at merge. Compare extractor results against the independent audit evidence, distinguishing exact matches, compatible intervals, unknowns and contradictions. Check the eight gain cases, valid zero cases, positive controls, exclusions and caller turnover. Draw a fresh, seeded review sample from the expansion across both origins, gains, zeros, ambiguous cases and filter decisions. Provide pinned evidence and a reviewer sheet blinded to automated labels where possible. Preserve pending human adjudication. The stratified audit cannot estimate population accuracy or prevalence.

Fix reproducible errors and rerun affected tests before scaling the faulty component. Require passing regression tests, valid bounds and no unexplained contradictions with verified source evidence. Explicitly report how many known gains the extractor positively detects. An interval containing the expected gain is insufficient evidence of detection. If it cannot detect any independently established real gain or systematically certifies only zero-caller cases, repair it before expanding caller extraction. Continue independent screening and metric collection. Never condition expansion on finding a group difference or a minimum number of agent gains.

Target the entire eligible frozen Java frame. Retain PRs yielding only trivial methods for the inclusive sensitivity analysis and screen their comparisons too. Reconcile the original 554 candidate repositories and 7,385 candidate PRs before branch verification. These are screening counts. Keep original eligibility and merge cutoff, verify integration and full follow-up, and log every rejection. Create a deterministic seeded repository order before examining outcomes. Start with 10 previously unprocessed repositories as an operational check, then continue in resumable batches through the frame. The first batch is a workload check, not a sample-size justification. Include eligible pilot cases once and flag them for a sensitivity analysis excluding pilot repositories.

For each eligible agent PR, screen same-repository, same verified target branch comparisons within ±30 days using the frozen AIDev index, verified issue-ID mapping and existing automation checks. Order by absolute merge-time distance, then PR number. Seek up to two eligible comparison PRs yielding nontrivial methods. Retain screened trivial-only PRs so the inclusive sensitivity run can repeat the same selection with trivial methods eligible. Retire the pilot's 20-attempt cap. Log exhausted pools and unmatched anchors. Preserve links when a comparison is reused and count each unique method once in descriptive totals. Select comparisons using only integration-time information. Preserve unpaired agents for RQ1.

Cache by repository and tree, checkpoint progress, respect API limits and available storage, and use static inspection without running untrusted builds or annotation processors. If capacity is exhausted, save the remaining queue, exact resume command, resource use and achieved coverage. Distinguish partial results from full-frame results.

## 6. Analyse and deliver

Report denominators, missingness and exclusions by origin, repository, visibility, baseline caller presence and baseline complexity. Show exact-count distributions and the fraction with a confirmed gain. For surviving eligible methods show how the gain fraction changes if all uncertain outcomes were zero versus positive. Report survival and losses to follow-up separately. Show how many methods gained a caller while complexity decreased, stayed equal or increased.

For RQ2 assess overlap in accessibility, method role, baseline fan-in and size within comparable PRs. Show within-project patterns and development activity during follow-up. If supported, estimate how the association between continuous baseline complexity and caller gain differs by PR origin using a direct interaction or equivalent contrast. Account for methods clustered in PRs and repositories, reused controls and unequal project contributions. Give effect sizes and uncertainty. If overlap, resolution, independent repositories or events are insufficient, give descriptive estimates and explain what remains unidentified. Avoid post hoc complexity cutoffs. Check sensitivity to including trivial methods, restricting to externally accessible methods, excluding pilot repositories, and removing dominant PRs or repositories, especially mzmine #3250.

Deliver a concise SCALE_UP_REPORT.md, a data dictionary, versioned protocol, runnable code and tests, plus a compact archive of derived tables and logs. Include the selection flow, file classifications, introduction decisions, matched links, method-by-snapshot metrics, caller identities and bounds, method-level outcomes, audit discrepancies and pending human review sheet. Check key uniqueness, five scheduled rows per eligible method, valid bounds and reconciliation of all summary counts to the tables. Keep credentials, mirrors and raw source trees out of the archive.

End with actual numbers processed, what changed after filtering, how reliably caller gains can be measured, what each research question can support and any remaining work. Report genuine low or zero growth as observed. Never replace missing outcomes with assumed negatives.
