# Production build 8c95ef14 versus main

Production (https://entelim.org/version) reports build id `8c95ef14`.

## Resolution

- `git rev-parse 8c95ef14^{commit}` gives `8c95ef1411903b18f1ba73dadc96505ae311a762`.
  The prefix is unambiguous. No deploy record under `.github`, `deploy` or `docs` mentions it, and the only tag is `demo`.
- Commit subject: "Merge pull request #990: search element lists by title when a type has no name field" (2026-12-05).
- Branches containing it: `origin/ci/browser-jobs-on-own-runners`, `origin/fix/element-list-search-test-lint`, `origin/fix/keyed-gap-layer`, `origin/fix/register-verifier-org-marker`, `origin/ui/shadcn-rebuild`.
- origin/main at time of analysis: `f506c7d7ca38f52363c9d2bcac50a7a5060c28fe` (#1000).

## Ancestry

- `git merge-base --is-ancestor 8c95ef14 origin/main` exits **1**. Production is not an ancestor of main.
- Merge base: `355a5c6c5b0ecca296caf4b75038a8a1dca9a6fe` (2026-10-23).
- `git rev-list --count origin/main..8c95ef14` = **4037** commits that main lacks
  (2831 non-merge, 1206 merges, 562 on the first-parent line).
- Main has 12 commits since the merge base that production lacks.
- `git diff --shortstat origin/main 8c95ef14`: 3331 files, +540114 / -106947 lines.

## Themes (by commit subject and by path)

| Theme | Evidence |
|---|---|
| shadcn stylesheet rebuilds | 115 commits "Rebuild the stylesheet from every template on the branch", 14 "Merge the current line in, with the stylesheet and its manifest rebuilt" |
| Component substrate (macros, Tier 1 tokens, element detail labels) | 25 `macro` commits, 22 "Component substrate: four shadcn macros..." commits, 5 `shadcn` commits |
| Merges of `ui/shadcn-rebuild` into `ui/mg3-*` and `ui/vcat*` branches | about 70 merge commits (arb, archimate, archimate-crud, implementation-planning, applications, vcat01m/vcat02b) |
| Fixes | 18 `fix`, 4 `search`, 7 `journey`, 8 `test`, 5 `feat` prefixed commits |
| Smoke tests | `tests/smoke`: 582 files, about 103k changed lines |
| Templates and static assets | `app/templates`: 663 files, about 70k lines; `app/static`: 252 files |
| Modules and services | `app/modules`: 400 files; `app/services`: 120 files; `app/models`: 67 files; `migrations`: 60 files |
| Generated design inventories | `docs/component-inventory.json` (about 126k lines), `docs/design-map.json` (about 49k lines) |

## Why no 800-line PRs were opened

The full difference is about 650k changed lines across 4037 commits. Under the 800-line limit that is roughly 800 or more pull requests, and
the commits are heavily interleaved (stylesheet rebuilds and merges of the same branch), so cherry-picks conflict and cannot be split cleanly by theme.
The stated constraints (one PR per group, under 800 lines each, nothing skipped) cannot all hold. No cherry-pick branches were created.
Options: merge `ui/shadcn-rebuild` and the related branches through their own reviewed PRs, or relax the size limit for generated and rebuilt files.
