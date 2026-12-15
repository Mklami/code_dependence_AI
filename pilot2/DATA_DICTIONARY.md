# Follow-up pilot data dictionary

This dictionary supplements `../pilot/DATA_DICTIONARY.md`. The join keys are unchanged: `method_id` (introduction ID), `day` (0, 30, 60, 90, 180), `sha` (the snapshot revision from `../pilot/data/snapshots.csv`) and `pr`/`number` (repository-local PR number). The cohort is fixed at 83 methods, with 415 method-days across 22 trees. The validation control `control-resetHealth` appears only in `control_bounds.csv`, `site_evidence.csv` and `validation_cases.csv`, never in cohort tables. Empty cells mean unknown. They never mean zero.

## Conventions

- **Estimand.** Direct ordinary invocations in the selected production Java files whose compile-time declaration is the focal method. Method references, reflection, non-Java callers and runtime dispatch targets are outside it.
- **External class.** A caller type (top-level, member, local or anonymous) other than the focal declaring type. Local classes are written `path|owner`. Stable identities are written `basePath|baseOwner` in the merge-time tree.
- **L (lower set).** Classes with at least one site whose decision is `accept`.
- **U (upper set).** Classes with at least one site whose decision is `accept` or `possible`. U is reported only when the tree parsed completely with no unnamed invocations (`safe`). `L ⊆ U` is asserted for every row.
- **Bounds at day t.** `min_gained = |L_t − U_0|` and `max_gained = |U_t − L_0|`, both over stable identities. If identities cannot be aligned, `max_gained` falls back to `|U_t|`. `exact_count` is set only when the two bounds coincide. `any_gain` is True when the minimum is at least 1 and False when the maximum is 0. Otherwise it is unknown.

## Site decisions (`site_evidence.csv`)

| action | reason | Basis |
|---|---|---|
| exclude | same declaring class | Internal call, not external. |
| exclude | outside private lexical nest | A private method is inaccessible outside its top-level class. |
| exclude | incompatible fixed arity | The argument count cannot match a non-varargs focal declaration. |
| exclude | focal type anonymous/local; not denotable outside its top-level class | No expression elsewhere can have that static type. |
| exclude | other exact source receiver and declaration; agreeing bindings | Both symbol passes select one other repository declaration on an exact receiver with a unique arity. |
| exclude | exact library receiver and selected library declaration under pinned classpath | The receiver and declaration are both a library type, with clean arguments. |
| exclude | resolved receiver/enclosing type hierarchy excludes focal declaring type | **New in the final pass.** The bind pass reports `receiver_hierarchy=no`. |
| accept | exact source receiver and unique arity; agreeing bindings | Both passes select the focal signature on an exact source receiver. |
| accept | source-inspected receiver at frozen site | A pilot-1 pinned witness. |
| accept | source-inspected typed receiver/argument pattern with two agreeing bindings | An assistant-inspected receiver form (`measure.AUDITED`), rechecked textually at every revision. |
| accept | imported explicit static receiver; sole source overload and agreeing bindings | Static call through an explicit import. |
| possible | (various) | Not excluded, not confirmed. The class enters U only. |
| possible | conflict: accepted binding but receiver hierarchy excludes focal type | Contradictory evidence. The site is withheld from L. |

`receiver_hierarchy` takes one of three values:

- `sub`: the resolved static receiver type, or for an unqualified call any lexically enclosing class or matching static import, is the focal type or a subtype of it.
- `no`: none of these types is the focal type or a subtype, and every type's supertype closure is free of error types and completion failures.
- `?`: the relation cannot be established. Causes include an error-typed receiver, an error in the receiver expression, an implicitly typed local (`var`, implicit lambda parameter) whose origin contains an error, an unresolved static import, or a non-denotable focal type.

The rule relies on Java's member lookup. A compile-time declaration is found only in the receiver's static type and its supertypes, and a library class cannot extend a repository class. Every site carries `baseline_binding` (pilot-1 empty-classpath javac), `module_binding` (module-scoped pass with the pinned classpath), `receiver`, `decl_source`, `diagnostic` (an error inside the invocation span), `clean_args`, `class_id` and `identity_rule` (lineage to the merge-time class), and a pinned `source` link.

## Tables

| File | Grain | Contents |
|---|---|---|
| `baseline.csv` | cell | Reproduction of the pilot-1 cross-tab: day-0 witnessed external caller (`baseline_positive`) × verified day-180 count (`exact`). |
| `missing_cross_tab.csv` | cell | Pilot-1 method-days by `incomplete` × `same_name_unresolved`. |
| `unknown_reasons.csv` | method × endpoint (0, 180) | For the 32 pilot-1 unknowns. `old_obstacle` is the exact pilot-1 reason derived from its exported fields. `residual_classes` is `U − L` now. `site_reasons`, `exclusions` and `acceptances` count site decisions by reason. `evidence_needed` gives the next step. |
| `caller_bounds.csv` | method-day (415) | L, U (local and stable), visibility, declaring type access, `type_chain` (nesting), `outer_type`, `unmapped_sites`, uncertainty/exclusion/acceptance counts, bounds and the pinned source. |
| `control_bounds.csv` | control-day (5) | The same fields for the existing method `Util.resetHealth(Player)` in BentoBox. |
| `coverage_by_method.csv` | method (83) | Endpoint coverage. `old_exact` is pilot 1's `comparable` flag. `new_exact` is the final day-180 exact count. Also bounds, `binary` (day 180), `ever_gain` (any of days 30–180), visibility at days 0 and 180, and `visibility_changed`. |
| `coverage_strata.csv` | stratum | Coverage by origin, repository, PR, visibility and baseline caller presence. |
| `paired_methods.csv`, `paired_summary.csv` | method / stratum | Pilot 1, stage A and final exact status side by side for the same 83 methods. `agrees` checks that no previously verified count changed. |
| `opportunity.csv` | method (83) | `cross_class_opportunity` (non-private method in a non-private type that is not anonymous or local). `direct_call_opportunity` additionally requires that the method does not override an inherited declaration at merge. `override_day0`/`override_day180` use a textual proxy: `@Override` within six lines above the declaration. |
| `hierarchy_sample.csv` | site (30) | Seeded (42) sample of sites that the receiver-hierarchy rule moved from *possible* to *exclude*. Gives the site text, the count of subtypes of the focal type found by an independent text search of the pinned tree, and `independent_check`. |
| `diff_search.csv` | added line × name | Independent search: every added production Java line between the merge tree and each follow-up tree that lexically contains `focalName(`. `lexical_kind` classifies the line: invocation starts on it, multi-line call starting N lines earlier (mapped to that site), method declaration, comment/javadoc, string literal, or unexplained. `site_decision`, `reason` and `caller_class_id` give the extractor's decision for the mapped site, or `lexical hit only`. |
| `validation_cases.csv` | case | Review sheet with expected result, extractor output, before/after source links and agreement. `review` states that adjudication is by assistant source inspection and that independent human review is pending. |
| `introduction_sensitivity.csv` | method (83) | Diff-only flags for possibly misclassified introductions (same-name/arity removed predecessors, the #3250 list-to-tree rewrite). All rows are retained. |
| `comparison_screen.csv` | candidate attempt | Up to 20 candidates per method-yielding agent anchor, in order of merge-time distance. Fields include frozen-index hit, eligibility, rejection reason, integration range and method-profile `overlap` (visibility, static role, witnessed initial caller count). |
| `dependencies.csv` | tree × coordinate | Declared direct compile coordinates, with status `cached` (local Maven/Gradle cache), `fetched` (Maven Central, SHA-1 verified) or `unavailable: <reason>`, plus the jar SHA-256. |
| `module_runs.csv` | tree × module | Bind-pass files, parsed units, syntax errors and total compiler errors per module. |
| `stage_a/` | — | The same tables from the first follow-up pass, before the hierarchy rule and the dependency-model fix. |
