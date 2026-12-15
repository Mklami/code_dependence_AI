# Prepare a pilot dataset for a study of dependencies on agent-contributed Java code

You are the research engineer for a short empirical software engineering paper. Implement and run the data preparation pilot in this workspace. Deliver working code, real observations, a reproducible selection log and a feasibility report. A plan alone is insufficient. Read the repository instructions and inspect existing work first. Reuse relevant files, preserve existing work and keep new study files together.

## What we are trying to find out

A complicated method can remain untouched while more classes start calling it. We want to see how often this happens and whether the pattern differs by PR origin.

- RQ1. How do dependencies on new production methods introduced through agent-attributed PRs evolve during the first 180 days after merge?
- RQ2. How does dependency growth vary with maintainability indicators at introduction, and does that relationship differ for comparable methods in PRs with no detected agent involvement?

The unit of analysis is a newly introduced production Java method. The unit of attribution is the merged PR. Keep the two distinct throughout. More callers can reflect useful reuse. They do not establish poor design, greater maintenance effort or a causal effect of AI.

This task covers feasibility and data collection only. Defer significance tests, final matching, claims about technical debt, and the optional analysis of subsequent maintenance costs.

Start with one agent PR and one comparison PR in the same repository. Take them through the entire pipeline before expanding to the remaining pilot budget. Prioritize a traceable end-to-end result over additional metrics. If comparison data are unavailable, still exercise the agent side. Keep a short progress log as you work.

## 1. Freeze the inputs and screen candidate projects

- Use [hao-li/AIDev](https://huggingface.co/datasets/hao-li/AIDev) at tag `v5`, starting with the AIDev-pop tables `repository.parquet` and `pull_request.parquet`. Resolve and record the dataset commit hash, schemas, join keys, retrieval date, selected columns and file identities. Verify actual columns and join cardinality. Keep repository ID, PR ID and repository-local PR number distinct. Prefer projected Parquet reads. Avoid a full dataset download.
- Use PRs merged before 2026-04-01 00:00 UTC. Reserve repository history through 2026-09-30 UTC for follow-up. Keep this configuration explicit and identical across groups. Count only PRs with a confirmed merge into the main development branch. Use GitHub and Git history to verify facts missing from AIDev. An absent patch in AIDev does not imply an empty change.
- First count the available projects and PRs in each screening step. Use Java as the primary repository language for this pilot and confirm production Java changes from the integrated diff. Record inaccessible, forked, duplicate and nonqualifying projects. Do not select on later activity, method survival, complexity or caller growth.
- For a manageable first run, order eligible candidate repositories reproducibly using a fixed seed of 42 and stable IDs. Attempt up to 5 repositories, up to 3 agent PRs per repository and up to 2 candidate comparison PRs per agent PR. Use a deterministic order and log attempts, exclusions and any sampling caps. These are engineering budgets, not a sample-size justification. Include all eligible methods in the selected PRs. Report any shortfall.

## 2. Establish PR origin and select comparisons

- Preserve the original AIDev agent label. Record observable evidence such as PR author type, head branch, agent signatures and commit trailers. Flag mixed contributions, conflicting evidence and uncertain cases. A PR label cannot establish who wrote each line.
- Retrieve merged comparison candidates from GitHub in the same repository, on the same branch and within 30 days on either side of each sampled agent PR, respecting the same cutoff. Paginate and cache metadata. Screen out known bots, automation, AIDev-listed PRs and explicit AI attribution. Check the full v5 PR index for candidate IDs using selective reads if feasible. Record which checks actually ran. Treat incomplete screening as uncertain.
- Use `agent_attributed`, `no_detected_agent` and `uncertain`. Preserve rejected candidates and reasons. Deduplicate PRs, keeping a mapping of possible pairs. Prefer the nearest eligible merges in time, breaking ties by PR number. Do not require a comparison to retain a valid agent observation for RQ1.
- Keep PR size, change purpose with evidence or `unknown`, method visibility, static status, package, module and initial caller counts for later matching. Do not assume v5 provides task labels. Never use follow-up measurements to choose comparisons.

## 3. Recover what actually landed

Use the [GitHub pull request API](https://docs.github.com/en/rest/pulls/pulls) and local Git objects. For every PR, store the URL, merge timestamp, branch, verified pre-integration and post-integration SHAs, integration strategy and evidence.

- For a regular merge, compare the first parent with the merge commit. For a confirmed squash, compare the squashed commit with its parent. For a rebase, identify the entire integrated range and compare the parent of the first integrated commit with the last one. A single parent alone does not establish a squash. Quarantine unverifiable ranges. Do not substitute the latest PR head for the integrated tree.
- Parse pre- and post-integration Java declarations with an AST-based tool. Include concrete production methods with bodies. Exclude tests, fixtures, examples, generated and vendored code, constructors and abstract declarations under documented rules. Keep private methods and zero-caller methods. For cross-class comparisons, distinguish private methods from externally accessible ones.
- Compare declarations across files. Separate edits, moves, renames, signature changes and extracted methods from genuinely new implementations. Keep refactoring-derived and ambiguous cases in a separate table for review. Use [RefactoringMiner](https://github.com/tsantalis/RefactoringMiner) or an equivalent documented technique.
- Assign an immutable introduction ID using repository ID, integrated SHA, source path, fully qualified declaring type, method name and parameter types. Save source locations, a normalized body hash preserving identifiers and literals, and the mapping to each later signature. Never identify overloaded methods by name alone.

## 4. Measure the new methods and their callers

For each introduction, record executable or non-comment source lines with an explicit definition, cyclomatic complexity, maximum nesting depth and parameter count. Also collect cognitive complexity, duplication and outgoing coupling when supported by a validated extractor. Record versions, rule IDs, settings, missing values and reasons. Keep continuous values. If using smell flags, use pre-existing documented cutoffs and report them separately. Do not invent a composite spaghetti score or tune thresholds to these data.

Reconstruct the integrated tree at day 0 and main-branch snapshots at days 30, 60, 90 and 180 after the UTC merge time. Use the last verified first-parent revision at or before each target, starting from the integrated revision, and record the selection rule, actual SHA and timestamp. Reuse a tree when no new commits landed and coverage is verified. Missing history is an unknown observation.

- Resolve direct method invocations to their compile-time declarations across all production Java source roots, using [JavaParser with symbol resolution](https://github.com/javaparser/javaparser) or equivalent. Count an ordinary virtual call against its compile-time declaration. Do not infer all possible runtime targets. Record method references separately. Exclude self-recursion from caller counts. Never substitute text matches for resolved calls.
- Save individual caller-to-callee edges and distinct counts of calling methods, classes, external classes and packages. An external class is a different declaring type within the repository. Repeated calls from the same class count once for that measure. Track renames and moves on both sides so they do not appear as new dependencies.
- At each snapshot record whether the focal method is present, confirmed removed, ambiguous or unobservable. Separately record moves, renames, body changes and current quality indicators. A matching body at two snapshots only establishes equality at those snapshots. Check intervening commits before calling it untouched throughout.
- Record parse coverage, resolved and unresolved invocations, and plausible unresolved references to focal methods. Document coverage limitations for non-Java callers, reflection and dynamic dispatch. Use null for unknown counts. Keep partial observations flagged. Never replace deletion or failed extraction with zero callers.

The main measure is the number of distinct external production classes calling a method at day 180 that did not call it at merge. For comparable observations, save the caller sets, counts gained and lost, net change and whether at least one new caller is present. For example, a change from callers A and B to B and C means one gained, one lost and zero net change. Keep this distinct from ever gaining a caller at any sampled point. Report excluded and missing observations against the entire original cohort.

## 5. Deliver and verify

Use a small runnable pipeline with documented dependencies, configuration, cache and restart support. Keep credentials out of files and logs. Use read-only public repository access. Avoid running project-supplied scripts on the host. Retain derived records and source pointers without redistributing entire source trees.

Supply these outputs in CSV or Parquet with a data dictionary and stable join keys.

| Output | Required contents |
|---|---|
| `manifest.json` | Dataset revision, cutoff dates, seed, tool versions, configuration, frozen repository tips |
| `selection` | Repository and PR candidates, stage, origin evidence, eligibility and exclusion reasons |
| `pull_requests`, `comparison_candidates` | Integration metadata and candidate pair links |
| `methods`, `refactoring_candidates` | Introduction IDs, source locations, baseline metrics, mapping evidence |
| `snapshots`, `call_edges`, `growth` | One status row per method and target day, resolved edges and derived changes |
| `audit_sample.csv` | Traceable examples from both groups with links to exact revisions, expected and observed results and review status |
| `PILOT_REPORT.md`, `README.md` | Feasibility findings, limitations, exact commands to reproduce and resume |

Test merge, squash and multi-commit rebase handling. Include small local fixtures covering overloads, repeated call sites, a changed caller set with constant count, renames, deletion, no new commits and missing history. Check unique IDs, valid joins, five status rows per method and agreement between edges and counts. Run the tests.

Inspect a small reproducible sample of real introductions and caller changes against source. Include ambiguous cases and apparent zero-caller cases. Separate automated checks from cases awaiting human review. Never claim human validation.

In the report, lead with the number of repositories, PRs and methods available in each group. Show attrition by reason, comparison availability, quality metric coverage, the share with reliable 180-day observations, caller-resolution coverage, observed variation in caller growth, runtime and disk use. Show two traceable method histories if available, including a counterexample to the expected pattern when one exists.

End with a recommendation on whether to scale, revise the design or improve extraction first. Distinguish choices made for this pilot from decisions for the final study. Do not silently expand the sample, switch languages or relax screening. If access or tooling blocks any stage, finish independent work, test the pipeline on clearly separated fixtures, identify the exact blocker and give the next runnable command. Never report fixtures as empirical observations.
