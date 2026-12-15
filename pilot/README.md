# AIDev Java feasibility pilot

The frozen empirical exports are in `data/`. Read `PILOT_REPORT.md` for the cohort, attrition and endpoint coverage. Read `DATA_DICTIONARY.md` before using partial caller counts.

## Reproduce and resume

Run from the study workspace. The pilot used Python 3.10, PyArrow 21.0.0, Git, curl, the GitHub CLI and OpenJDK 26.0.1. The manifest records installed versions. The public API requests are GETs. GitHub CLI authentication can use an existing read-only login. Keep credentials in the CLI credential store or the process environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install pyarrow==21.0.0
export PILOT_JDK=/path/to/jdk-26.0.1
.venv/bin/python pilot/screen.py
.venv/bin/python pilot/collect.py --limit 1
.venv/bin/python pilot/extract.py
.venv/bin/python pilot/collect.py --limit 11
.venv/bin/python pilot/extract.py
.venv/bin/python pilot/certify.py
.venv/bin/python pilot/test_pilot.py
.venv/bin/python pilot/validate.py
```

Use the same interpreter for each step. On this host `python3` already has PyArrow and the extractor defaults to a Homebrew path named openjdk@25 that reports javac 26.0.1. Public HTTPS access is needed for initial collection. Extraction, fixtures and validation run offline after collection. An interrupted run can restart at the same command. Single-writer use is intended. Do not run two collection or extraction jobs simultaneously against the same export directory. The first `--limit` selects a prefix of the fixed queue. Rerunning a smaller prefix rewrites the cohort exports for that prefix.

The local ignored `.cache/` holds revision metadata, positional byte ranges, paginated API responses, branch histories, compiler results and completed PR records. Per-tree and per-PR outputs are replaced after successful extraction. Empirical CSVs and source links can be shared without the mirrors, API bodies or Java source. Preserve the cache for an exact replay of mutable GitHub metadata. A fresh retrieval can differ if public PR evidence has been edited or Git objects are no longer advertised. Keep `data/frozen_tips.json` for revision selection.

## Sampling and attribution

AIDev-pop repository IDs join to PR repo IDs. Rank eligible repositories and PRs separately by ascending hex SHA-256 of UTF-8 `42:<decimal ID>`. Require a nonfork Java project with a merged timestamp before April 1, 2026 UTC. Main-branch integration is checked after sampling. Five repository slots, three agent PR slots each and two comparison candidate slots per anchor are upper bounds. Nearby merges come from paginated GitHub search restricted to repository and default branch. The code verifies the exact 30-day interval in seconds and cutoff after a date-range query. Rank by absolute merge-time distance, then local PR number. Screen both nearest candidates, retain pair links and deduplicate observations. No refill follows exclusions. Neither method metrics nor subsequent history participates in selection.

GitHub issue IDs for PRs correspond to the sampled AIDev IDs. The pull endpoint's numeric ID and repository-local number are retained separately. Candidate screening reads the complete frozen full-index ID column, including all row groups. Compare author type, known bot patterns, branch, title, body, commit messages and author names against the disclosed patterns in collect.py. Broad agent mentions can reject PRs that only discuss AI. Undisclosed assistance can remain. The original label applies to PR provenance. All line-level authorship remains unknown.

## Extraction rules

- Git first-parent membership and merged PR metadata anchor the landed revision. Two-parent merges must have the PR head as second parent. Single-parent integration requires ordered commit or patch identities, or equality of the aggregate branch patch and integrated patch. Patch equivalence does not identify the button used on GitHub. Unverified integration is excluded.
- Select tracked regular Java files across the tree. Path components in `EXCLUDED`, test filename suffixes, generated headers, module descriptors and package descriptors are filtered by extract.py. This convention-based production boundary can miss unconventional fixture, generated or vendored code and misclassify production files. Module is inferred from the path before `src/`.
- Javac parses selected files together and attempts symbol attribution with an empty project classpath and annotation processing disabled. No project builds, hooks from project checkouts or project scripts are required. Imported libraries, generated code, dynamic dispatch beyond compile-time targets, reflection and non-Java callers are outside coverage. Distinct production source sets or modules can expose conflicting declarations in a combined compilation.
- Concrete method declarations with bodies are candidates. Constructors and abstract methods cannot be focal methods. Calls in constructors and class initializers can contribute class-level edges. Erased parameter types distinguish overloads. Javac binary type names distinguish nested types. Synthetic declarations without source locations are skipped. Anonymous type ordinals can drift.
- Compare the complete pre/post declaration inventories. Retain edits in the refactoring table. Quarantine exact body matches anywhere in the old tree, removed declarations with the same owner/name, removed implementations with token-sequence similarity of at least 0.75 and approximate length agreement, and contiguous extractions from changed old methods. These screening rules prioritize specificity. Copied boilerplate can be excluded, and heavily rewritten moves or extractions can escape detection. A stable-key match across snapshots can miss removal followed by reintroduction.
- Source lines count lines with a non-comment token in the body including braces. Lexical body hashing removes whitespace and comments and preserves identifiers and literals. Complexity starts at one and adds if, loops, catch, ternary, short-circuit operators and nondefault case labels (one per case AST). Nesting is maximum depth of these control structures, also counting try, switch and synchronized, excluding boolean operators and case labels. Nested method bodies have separate counters. Lambdas contribute to the enclosing method. A switch arm with multiple labels is one case. These are extract-specific metrics. Cognitive complexity, duplication and outgoing coupling have no validated implementation in this pilot.
- Day zero uses the landed tree. Follow-up uses UTC merge timestamp plus the target days, scanning the frozen first-parent chain newest first down to the introduction. Require later history covering the target. Committer time proxies branch availability. Reused revisions are valid. Matching bodies establish equality only at measured snapshots.
- Calls belong to javac's selected declaration. Self-recursion is excluded and method references are kept separate. Counts deduplicate call sites by caller method, class or package. For growth, compare distinct external caller identities and align supported top-level class renames via Git path evidence. Ambiguous identity or incomplete compilation withholds the endpoint. Conclusive removal currently requires a missing declaration and a deletion-only production diff removing the original file. Other disappearances remain ambiguous.

## Certifying an external-class count

The initial symbol pass preserves partial edges. A separate parse-only AST visitor inventories all ordinary invocations of each focal name before type attribution. The visitor records the lexical declaring class. Local and anonymous classes with uncertain names veto a proof involving them. A method reference cannot count as an ordinary invocation.

For each focal method, the set of external classes containing a same-name invocation bounds the possible caller set from above. A resolved edge with a source-checked receiver supplies a witness from below. When these sets and the observed set coincide, the external-class count is exact within the selected production sources, even when unrelated attribution fails. An empty upper bound can prove zero. Candidate names alone never create edges. The proof requires complete parsing and the same file count in both passes. The shared file-selection rules remain a coverage assumption. Certifying external classes leaves the other caller counts partial.

The pinned witness ledger covers the single Pulsar introduction and the retained agent introduction with a detected external caller in BentoBox. Replaying the ledger applies only at its exact revisions. Its availability varies by method. The certificate favors methods with distinctive names or no external candidate sites. The report uses the original cohort as the denominator.

Four source-inspected extraction candidates are recorded in data/review_decisions.csv. The extractor also compares a new implementation with substantial matching token sequences in surviving, edited methods, and checks like-named declarations in related removed types. The table is an input to reproduction. Independent human adjudication is pending. Changed return types alone preserve Java overload identity. Endpoint equality does not establish continuous presence, unchanged implementation or continuous identity of all callers.
