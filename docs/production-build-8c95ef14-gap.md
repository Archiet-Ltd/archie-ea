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

## Real units of work inside the 4037 commits (git-only analysis)

Measured at `origin/main` f506c7d7c and build `8c95ef14`. Generated files are excluded from every line count: `app/static/css/tailwind-output.css`, `app/static/css/tailwind-output.<hash>.css`, `app/static/manifest.json`, `docs/component-inventory.json`, `docs/design-map.json`. "Lines" = added + deleted. Nothing was pushed, merged or deployed.

### Findings

- The 4037 commits are not 4037 units. `ui/shadcn-rebuild` is a single integration line; its first-parent history from `origin/main` has 562 steps: 239 direct commits and 323 merges (306 are "Merge X into ui/shadcn-rebuild"). Landing in that order reproduces build `8c95ef14` exactly.
- 695 remote branches are contained in the build and not in main. They are heavily stacked: the nearest-parent increment (below) is the real work per branch. Measured against `origin/main` each of the big stacks (`ui/mg3-*`, `ui/vcat*`, `ui/shadcn-standard*`) shows 70k to 180k lines, because each includes its whole ancestry. Five more branches contain the build itself (`ui/shadcn-rebuild` and four branches 1 to 13 commits ahead).
- `ui/mg3-*` (22 branches) land at steps 88 and 119, `ui/vcat01`, `ui/vcat01m`, `ui/vcat02b` at steps 151 and 159, each stacked on a parent branch (mg3: +290 to +44,413 lines over its parent, vcat: +14,317 to +18,716) and each merging `ui/shadcn-rebuild` back in, which inflates the parent increment. None of the mg3, vcat or shadcn branches has a pull request. They land as steps of the line, not alone.
- Net diff `origin/main...8c95ef14` excluding generated files: 466,712 lines in 3,297 files (generated files add 190,306 lines). Sum of the 562 first-parent steps: 499,742 lines (the difference is churn that cancels between steps).
- Sizing result: of 562 steps, 452 are 800 lines or fewer and 110 are over; 69 of those contain a single commit over 800 and cannot be split by commit. Packing consecutive small steps gives 298 pull requests, 110 of them over 800 (see Table 3). The decision to take option 1 with no size waiver therefore needs at least 298 pull requests.
- Open pull requests #964 and #965 (`release/main-catchup-f85a3e12e`, `release/line-to-main`) already try to land the whole line in one step (3,182 and 3,266 files, about 530k and 542k added lines, both `dirty` against main). They are the opposite of option 1 and would need closing or replacing.

### Table 2: regenerating the generated files on main

| Generated file | Regenerate with | Notes |
|---|---|---|
| `app/static/css/tailwind-output.css`, `app/static/css/tailwind-output.<8-hex>.css`, `app/static/manifest.json` | `python scripts/build_css.py` (production: minified, hashed, manifest). `--dev` for unminified, `--check` verifies the committed CSS and manifest are current (tested by `tests/test_build_css_check.py`). `package.json`: `npm run build:css` | Needs the Tailwind v3 standalone binary at `scripts/bin/tailwindcss` (or `npx tailwindcss`). Reads `tailwind.config.js` and `app/static/css/tailwind-input.css`, scans all templates, so run it once on main after the template changes land. Main has hash `ba125853`, the build has `819b4f2c`. Hashed copies and the manifest are in `.gitignore` but tracked. |
| `docs/component-inventory.json` | `python scripts/component_inventory.py` (alias `python scripts/build_component_inventory.py`) | Boots the app and reads every Jinja template and route. Both generator and freshness test (`tests/test_component_inventory_fresh.py`) already exist on main. Regenerate after the templates and routes land. |
| `docs/design-map.json` (and `docs/design/tracker.html`) | `python scripts/check_design_map.py --write` | Regenerates derived fields (extends, macros, control counts). The designed fields `block`, `spec`, `status`, `extra_macros` and the `{# design-block: ... #}` template markers are hand-written and kept. `scripts/check_design_map.py`, `docs/design-map.json`, `docs/design/tracker.html` do not exist on main. They arrive with commits `b72ec439a` and `ec18e035b` (branch `docs/design-map` and the build line), so the script must land first (it is a hand-written file, not generated), then `--write` is run. `scripts/verify.py` gate `gate_design_map` consumes it. |

### Table 1: branches (name, tip, commits not in main, changed lines, nearest parent branch increment, landing step, pull requests)

Columns: **Commits** = non-merge / all commits in `origin/main..tip`. **Lines vs main** = `git diff origin/main...tip` excluding generated files. **Parent** = nearest other branch that is an ancestor; **+commits / +lines** = non-merge commits and non-generated lines it adds over that parent (`git diff parent..tip`, so branches that merge the line back in show the merged content too). **Step** = first first-parent step of the build line that contains the tip (see Table 3); 563 means the branch is ahead of the build. **PRs** by head ref: OPEN, merged, or closed unmerged, with base branch.

| Branch | Tip | Commits | Lines vs main | Parent | +commits | +lines | Step | PRs |
|---|---|---|---|---|---|---|---|---|
| `css/css895-100415` | 09b2f91d1 | 34 / 38 | 1,651 | - | - | - | 4 | none |
| `feat/element-detail-02-owner-action` | dd47df4ad | 38 / 42 | 1,953 | `css/css895-100415` | 4 | 306 | 4 | #928 OPEN (base main) |
| `feat/element-page-answers` | 09b2f91d1 | 34 / 38 | 1,651 | - | - | - | 4 | #895 OPEN (base main) |
| `feat/safe-3a-portfolio-kanban` | 3731fae1e | 7 / 8 | 987 | - | - | - | 5 | #907 OPEN (base main) |
| `feat/safe-3b-shared-kanban` | 20d754d42 | 12 / 13 | 1,710 | `feat/safe-3a-portfolio-kanban` | 5 | 975 | 5 | #931 OPEN (base main) |
| `docs/design-map` | b9875657d | 4 / 4 | 1,765 | - | - | - | 9 | #933 OPEN (base main) |
| `fix/no-shadows-no-raw-palette-2-p` | aecd2eb91 | 9 / 11 | 829 | - | - | - | 11 | #902 OPEN (base main) |
| `feat/public-pages-role-pages` | 08a0e16b7 | 5 / 6 | 512 | `fix/role-pages-screenshots-and-nav` | 1 | 316 | 22 | #703 OPEN (base fix/role-pages-screenshots-and-nav) |
| `feat/role-pages-homepage-design` | 309d644a4 | 5 / 7 | 399 | `fix/role-pages-screenshots-and-nav` | 1 | 203 | 22 | #693 OPEN (base fix/role-pages-screenshots-and-nav) |
| `feat/role-pages-live` | f45c1984a | 11 / 20 | 3,770 | `feat/role-pages-homepage-design` | 192 | 71,807 | 22 | #899 OPEN (base main) |
| `feat/role-pages-missing-icps` | 834a60ce7 | 1 / 1 | 244 | - | - | - | 22 | #695 OPEN (base main) |
| `fix/role-pages-screenshots-and-nav` | a78a08b8d | 4 / 5 | 196 | `roles-proof-capture` | 19 | 8,815 | 22 | #691 OPEN (base main) |
| `roles-proof-capture` | bc271a703 | 4 / 4 | 197 | - | - | - | 22 | #632 closed (base main) |
| `ui/mg3-archimate-views-b-025` | 2ba37ad5e | 339 / 454 | 54,679 | `ui/nav-v3` | 78 | 11,385 | 88 | none |
| `ui/mg3-data-governance-b-050` | 638aba8a8 | 336 / 449 | 53,898 | `ui/nav-v3` | 75 | 10,604 | 88 | none |
| `ui/nav-v3` | bc336ebba | 261 / 356 | 44,164 | `feat/element-detail-02-owner-action` | 230 | 47,199 | 88 | none |
| `ui/optsec01` | 1fcd57988 | 345 / 458 | 59,338 | `ui/nav-v3` | 84 | 16,310 | 88 | none |
| `ui/onb06-sign-up-brings-the-company-in` | 878737bb7 | 543 / 730 | 109,809 | `ui/optsec01` | 198 | 54,963 | 105 | none |
| `ui/apqc02` | bc007455f | 554 / 743 | 108,937 | `ui/optsec01` | 209 | 53,841 | 119 | none |
| `ui/dash05` | 2e30e181a | 560 / 750 | 109,810 | `ui/apqc02` | 6 | 1,243 | 119 | none |
| `ui/exhibit01` | 29180d013 | 568 / 768 | 110,344 | `ui/apqc02` | 14 | 1,623 | 119 | none |
| `ui/mg3-account-a-045` | 7d52d0d7b | 569 / 771 | 110,618 | `ui/exhibit01` | 1 | 290 | 119 | none |
| `ui/mg3-account-a-046` | 7c2e02a46 | 253 / 347 | 40,244 | `feat/element-detail-02-owner-action` | 222 | 43,279 | 119 | none |
| `ui/mg3-account-b-068` | e1b77e95e | 666 / 941 | 119,668 | `ui/exhibit01` | 98 | 9,508 | 119 | none |
| `ui/mg3-analytics-b-088` | aee837057 | 420 / 568 | 73,059 | `ui/optsec01` | 75 | 15,265 | 119 | none |
| `ui/mg3-applications-c3-058` | 3003e4b61 | 402 / 544 | 69,897 | `ui/optsec01` | 57 | 12,079 | 119 | none |
| `ui/mg3-arb-b-029` | f2b6f2c07 | 403 / 543 | 70,166 | `ui/optsec01` | 58 | 12,348 | 119 | none |
| `ui/mg3-arb-b-030` | 85086f6a9 | 562 / 762 | 109,749 | `ui/apqc02` | 8 | 812 | 119 | none |
| `ui/mg3-archimate-b-037` | 602e37d34 | 594 / 809 | 111,359 | `ui/exhibit01` | 26 | 1,015 | 119 | none |
| `ui/mg3-archimate-crud-b-033` | 7ce611137 | 568 / 767 | 110,415 | `ui/apqc02` | 14 | 1,488 | 119 | none |
| `ui/mg3-architecture-assistant-b-036` | bd6040b6f | 265 / 362 | 41,369 | `feat/element-detail-02-owner-action` | 234 | 44,404 | 119 | none |
| `ui/mg3-artefact-share-b-097` | e7e9eb370 | 246 / 336 | 38,774 | `feat/element-detail-02-owner-action` | 215 | 41,809 | 119 | none |
| `ui/mg3-artefact-share-c5-098` | b2a800543 | 260 / 356 | 40,591 | `feat/element-detail-02-owner-action` | 229 | 43,626 | 119 | none |
| `ui/mg3-enterprise-genome-b-101` | cdbb9ebaf | 266 / 363 | 41,353 | `feat/element-detail-02-owner-action` | 235 | 44,388 | 119 | none |
| `ui/mg3-enterprise-genome-c2-094` | b413a9f71 | 266 / 363 | 41,378 | `feat/element-detail-02-owner-action` | 235 | 44,413 | 119 | none |
| `ui/mg3-genome-b-099` | 5f82a5e7f | 266 / 363 | 41,354 | `feat/element-detail-02-owner-action` | 235 | 44,389 | 119 | none |
| `ui/mg3-genome-c3-096` | 4a9eaabed | 266 / 363 | 41,372 | `feat/element-detail-02-owner-action` | 235 | 44,407 | 119 | none |
| `ui/mg3-implementation-planning-b-066` | 6795dffda | 592 / 811 | 111,408 | `ui/exhibit01` | 24 | 1,064 | 119 | none |
| `ui/mg3-implementation-planning-c3-056` | 636eb9df1 | 568 / 767 | 109,767 | `ui/apqc02` | 14 | 830 | 119 | none |
| `ui/mg3-oauth-a-073` | 7da9b810b | 253 / 347 | 40,213 | `feat/element-detail-02-owner-action` | 222 | 43,248 | 119 | none |
| `ui/mg3-oauth-b-091` | f04fec402 | 253 / 346 | 40,226 | `feat/element-detail-02-owner-action` | 222 | 43,261 | 119 | none |
| `ui/shell02-sidebar07` | 7516b2882 | 674 / 948 | 121,966 | `ui/exhibit01` | 106 | 12,792 | 119 | none |
| `ui/vendor01` | ccbfa590f | 345 / 457 | 60,872 | `ui/nav-v3` | 84 | 17,844 | 119 | none |
| `ui/vcat01` | 6e5c87188 | 676 / 952 | 126,646 | `ui/exhibit01` | 108 | 16,472 | 151 | none |
| `ui/vcat01m` | 5ed8070b4 | 831 / 1164 | 143,050 | `ui/vcat01` | 155 | 18,716 | 151 | none |
| `ui/acctmenu01k` | 146ee10dd | 979 / 1347 | 156,196 | `ui/vcat01m` | 148 | 13,916 | 159 | none |
| `ui/askcard01` | 42f7dd719 | 978 / 1346 | 156,035 | `ui/vcat01m` | 147 | 13,755 | 159 | none |
| `ui/charter01c` | 5f2c07131 | 952 / 1315 | 153,889 | `ui/vcat01m` | 121 | 11,491 | 159 | none |
| `ui/rc1fix` | bab774495 | 917 / 1265 | 144,983 | `ui/shell02-sidebar07` | 243 | 24,759 | 159 | none |
| `ui/vcat02b` | 1c8b0e052 | 976 / 1351 | 156,667 | `ui/vcat01m` | 145 | 14,317 | 159 | none |
| `ui/worker01x` | 68dbb6fd9 | 952 / 1314 | 153,875 | `ui/vcat01m` | 121 | 11,479 | 159 | none |
| `ui/rbac01x` | d672dfa7a | 1008 / 1393 | 159,028 | `ui/vcat02b` | 32 | 2,585 | 160 | none |
| `ui/sec02` | d672dfa7a | 1008 / 1393 | 159,028 | `ui/vcat02b` | 32 | 2,585 | 160 | none |
| `ui/conn-user01` | d9865ba97 | 1012 / 1397 | 159,705 | `ui/rbac01x` | 4 | 681 | 164 | none |
| `ui/smoke-imports01` | 54d356679 | 1010 / 1395 | 159,069 | `ui/rbac01x` | 2 | 165 | 165 | none |
| `ui/design-map-strategic01` | fe06e120d | 1016 / 1402 | 159,746 | `ui/conn-user01` | 4 | 165 | 167 | none |
| `ui/data-types01` | b3c71d2e3 | 820 / 1147 | 139,055 | `ui/sol-s5b-record` | 2 | 841 | 168 | none |
| `ui/qa111-vendors` | 2f57750f9 | 1080 / 1470 | 181,336 | `ui/shadcn-standard-3-fix` | 2 | 85 | 168 | none |
| `ui/shadcn-standard-2` | c54011468 | 969 / 1319 | 166,379 | `ui/data-types01` | 149 | 29,982 | 168 | none |
| `ui/shadcn-standard-3` | 574600ebb | 984 / 1340 | 167,861 | `ui/shadcn-standard-2` | 15 | 1,608 | 168 | none |
| `ui/shadcn-standard-3-fix` | 849e24b16 | 1078 / 1468 | 181,309 | `ui/conn-user01` | 66 | 23,604 | 168 | none |
| `ui/sol-s5a-record` | b19071e4b | 815 / 1142 | 137,107 | `ui/shell02-sidebar07` | 141 | 16,495 | 168 | none |
| `ui/sol-s5b-record` | 171cff689 | 818 / 1145 | 138,406 | `ui/sol-s5a-record` | 3 | 1,479 | 168 | none |
| `ui/prod-ai01` | a494549bd | 1016 / 1401 | 160,151 | `ui/rbac01x` | 8 | 1,145 | 169 | none |
| `ui/design-map-dedupe01` | 619bbf92d | 1017 / 1403 | 159,812 | `ui/design-map-strategic01` | 1 | 68 | 170 | none |
| `ui/qa108-tints` | f596b880f | 1013 / 1398 | 159,714 | `ui/conn-user01` | 1 | 23 | 171 | none |
| `ui/vendor-cost01` | 0be3f5c0f | 1079 / 1469 | 181,475 | `ui/shadcn-standard-3-fix` | 1 | 202 | 172 | none |
| `ui/spend-iso01` | a417924b1 | 1081 / 1471 | 181,810 | `ui/vendor-cost01` | 2 | 339 | 173 | none |
| `ui/static-gates01` | e85bb57cb | 1097 / 1493 | 182,664 | `ui/qa111-vendors` | 17 | 1,494 | 175 | none |
| `ui/data-type-grid01` | b5bde0e8b | 1099 / 1497 | 183,361 | `ui/spend-iso01` | 18 | 1,799 | 176 | none |
| `ui/alert-contrast01` | 21ee3f781 | 1080 / 1470 | 181,428 | `ui/shadcn-standard-3-fix` | 2 | 125 | 177 | none |
| `ui/persona-default01` | 86277297d | 1105 / 1504 | 183,612 | `ui/spend-iso01` | 24 | 2,056 | 179 | none |
| `ui/diagexp01` | 7fbee140b | 1106 / 1509 | 183,763 | `ui/data-type-grid01` | 7 | 420 | 180 | none |
| `ui/list-table-b11` | 2c687f6e2 | 1119 / 1526 | 185,476 | `ui/persona-default01` | 14 | 1,892 | 181 | none |
| `ui/welcome01` | 16a693c9f | 1115 / 1521 | 185,059 | `ui/persona-default01` | 10 | 1,483 | 182 | none |
| `ui/ui-contract01` | ae6013cc2 | 1108 / 1512 | 184,680 | `ui/data-type-grid01` | 9 | 1,361 | 183 | none |
| `ui/connform01` | 6843292e8 | 1125 / 1537 | 186,229 | `ui/list-table-b11` | 6 | 769 | 184 | none |
| `ui/signup02` | 2e88e35f3 | 1126 / 1540 | 186,354 | `ui/connform01` | 1 | 139 | 184 | none |
| `ui/gap-record01` | 0211b75f7 | 1125 / 1538 | 186,280 | `ui/list-table-b11` | 6 | 844 | 185 | none |
| `ui/github-app01` | 9762cebe9 | 1125 / 1536 | 187,129 | `ui/list-table-b11` | 6 | 1,675 | 186 | #939 merged (base ui/shadcn-rebuild) |
| `ui/chat-fix01` | ca67317c4 | 1125 / 1538 | 186,221 | `ui/list-table-b11` | 6 | 773 | 187 | none |
| `ui/submit02` | e8d446f0d | 1125 / 1535 | 185,654 | `ui/diagexp01` | 19 | 1,919 | 188 | none |
| `ui/kanbanfence01` | 98151fb23 | 1129 / 1545 | 186,620 | `ui/signup02` | 3 | 276 | 190 | none |
| `ui/status01` | e11489e6c | 1136 / 1555 | 188,574 | `ui/signup02` | 10 | 2,268 | 191 | none |
| `ui/deliv-wp-null01` | 3678000b7 | 1116 / 1523 | 184,914 | `ui/persona-default01` | 11 | 1,330 | 192 | none |
| `ui/agenticfence01` | c3b7ee3ce | 1148 / 1573 | 189,413 | `ui/kanbanfence01` | 19 | 2,827 | 193 | none |
| `ui/rlsseed01` | 493d78aa8 | 1133 / 1551 | 188,124 | `ui/signup02` | 7 | 1,794 | 194 | none |
| `ui/arbfence03c` | 69600a74a | 1156 / 1587 | 191,189 | `ui/agenticfence01` | 8 | 1,802 | 195 | none |
| `ui/arbfence03e` | 79b4518cd | 1157 / 1588 | 191,191 | `ui/arbfence03c` | 1 | 2 | 196 | none |
| `ui/onbchoices01e` | db3caa807 | 1161 / 1592 | 191,537 | `ui/agenticfence01` | 13 | 2,232 | 197 | none |
| `ui/onbchoices01f` | 7ec4d82c0 | 1162 / 1593 | 191,560 | `ui/onbchoices01e` | 1 | 23 | 197 | none |
| `ui/matrix-spend01` | 917d5b5e9 | 1156 / 1587 | 190,069 | `ui/agenticfence01` | 8 | 680 | 198 | none |
| `ui/tables-retire01` | f6dea71a4 | 1158 / 1589 | 191,279 | `ui/arbfence03e` | 1 | 88 | 199 | none |
| `ui/arbfence04` | d4c4a6dec | 1158 / 1589 | 191,397 | `ui/arbfence03c` | 2 | 222 | 200 | none |
| `ui/arbfence04d` | 0e5331511 | 1159 / 1591 | 191,399 | `ui/arbfence04` | 1 | 2 | 200 | none |
| `ui/chat-whatif01` | bfde92214 | 1120 / 1527 | 185,447 | `ui/persona-default01` | 15 | 1,863 | 201 | none |
| `ui/chat-whatif01d` | 36db8de8a | 1163 / 1596 | 190,742 | `ui/agenticfence01` | 15 | 1,353 | 201 | none |
| `ui/chat-whatif01e` | be6f72430 | 1164 / 1597 | 191,024 | `ui/chat-whatif01d` | 1 | 326 | 201 | none |
| `ui/chat-whatif01f` | f68d8db51 | 1165 / 1598 | 191,148 | `ui/chat-whatif01e` | 1 | 186 | 201 | none |
| `ui/deploy-zerodown01` | 3c154bda1 | 1159 / 1590 | 190,474 | `ui/agenticfence01` | 11 | 1,085 | 202 | none |
| `ui/deploy-zerodown02` | bf2b8f3b3 | 1162 / 1593 | 190,630 | `ui/deploy-zerodown01` | 3 | 230 | 202 | none |
| `ui/deploy-zerodown03` | d18f713eb | 1163 / 1594 | 190,713 | `ui/deploy-zerodown02` | 1 | 91 | 202 | none |
| `ui/deploy-zerodown04` | 3c975fb8c | 1164 / 1595 | 190,760 | `ui/deploy-zerodown03` | 1 | 53 | 202 | none |
| `ui/linetests01` | c5fa99af0 | 1168 / 1602 | 192,900 | `ui/onbchoices01f` | 6 | 1,366 | 203 | none |
| `ui/sampleremove01c` | 94941755c | 1156 / 1587 | 190,164 | `ui/agenticfence01` | 8 | 923 | 204 | none |
| `ui/sampleremove01d` | af5cadbc5 | 1157 / 1588 | 190,200 | `ui/sampleremove01c` | 1 | 66 | 204 | none |
| `ui/deliv-downgrade01` | a871917c3 | 1167 / 1601 | 192,809 | `ui/onbchoices01f` | 5 | 1,255 | 208 | none |
| `ui/linetests02` | 4e8463b61 | 1170 / 1604 | 192,955 | `ui/linetests01` | 2 | 401 | 209 | none |
| `ui/vsgrid01` | 13985e707 | 1165 / 1597 | 192,757 | `ui/onbchoices01f` | 3 | 1,203 | 210 | none |
| `ui/rc-w1-01s` | 3bcdfef75 | 1201 / 1647 | 201,369 | `ui/linetests01` | 33 | 9,239 | 213 | none |
| `ui/arbcomplete01` | c1846c1d9 | 1161 / 1594 | 191,508 | `ui/arbfence04b` | 1 | 113 | 214 | none |
| `ui/arbcomplete02` | 02417dcf7 | 1163 / 1596 | 191,684 | `ui/arbcomplete01` | 2 | 190 | 214 | none |
| `ui/arbcomplete03` | 70e1bbb6b | 1165 / 1598 | 191,869 | `ui/arbcomplete02` | 2 | 191 | 214 | none |
| `ui/arbfence03d` | 1ff6a5173 | 1158 / 1589 | 191,191 | `ui/arbfence03c` | 2 | 2 | 214 | none |
| `ui/arbfence04b` | 714b82ad0 | 1160 / 1593 | 191,399 | `ui/arbfence03d` | 2 | 222 | 214 | none |
| `ui/startup-journeys01` | 21d11809e | 1173 / 1608 | 192,867 | `ui/onbchoices01f` | 11 | 1,331 | 215 | none |
| `ui/startup-journeys02` | 44218f599 | 1175 / 1610 | 193,029 | `ui/startup-journeys01` | 2 | 180 | 215 | none |
| `ui/providx01` | 1b98cd741 | 1202 / 1649 | 196,309 | `ui/linetests02` | 32 | 3,602 | 216 | none |
| `ui/providx01b` | 701664d02 | 1205 / 1652 | 196,436 | `ui/providx01` | 3 | 145 | 216 | none |
| `ui/shadcss01` | 406fe1e18 | 1200 / 1646 | 196,077 | `ui/linetests01` | 32 | 3,427 | 217 | none |
| `ui/shadcss01b` | ad311b426 | 1202 / 1648 | 196,279 | `ui/shadcss01` | 2 | 222 | 217 | none |
| `ui/linetests03` | 55d526fee | 1171 / 1605 | 192,984 | `ui/linetests02` | 1 | 53 | 219 | none |
| `ui/tierfix01` | 50ed51a35 | 1224 / 1679 | 203,572 | `ui/rc-w1-01s` | 23 | 2,901 | 220 | none |
| `ui/adm-audit01` | 4036daaa1 | 1163 / 1594 | 191,852 | `ui/onbchoices01f` | 1 | 292 | 222 | none |
| `ui/adm-audit02` | 6273c423c | 1164 / 1595 | 192,024 | `ui/adm-audit01` | 1 | 186 | 222 | none |
| `ui/adm-audit03` | eef479293 | 1165 / 1596 | 192,068 | `ui/adm-audit02` | 1 | 44 | 222 | none |
| `ui/adm-audit03b` | db836c6fe | 1167 / 1598 | 192,177 | `ui/adm-audit03` | 2 | 139 | 222 | none |
| `ui/shadcss01c` | f72ab147d | 1203 / 1649 | 196,359 | `ui/shadcss01b` | 1 | 128 | 223 | none |
| `ui/arbexc01` | 0934d60ca | 1156 / 1587 | 190,453 | `ui/agenticfence01` | 8 | 1,064 | 224 | none |
| `ui/arbexc02` | ed01e5592 | 1169 / 1606 | 193,402 | `ui/onbchoices01f` | 7 | 1,844 | 224 | none |
| `ui/arbexc03` | 7873f1a1d | 1170 / 1607 | 193,395 | `ui/arbexc02` | 1 | 21 | 224 | none |
| `ui/arbexc04` | db2da70e4 | 1171 / 1608 | 193,424 | `ui/arbexc03` | 1 | 39 | 224 | none |
| `ui/seedroles01` | 08de93368 | 1245 / 1707 | 205,543 | `ui/tierfix01` | 21 | 1,999 | 225 | none |
| `ui/syncfence01` | d8343a8ec | 1229 / 1685 | 203,838 | `ui/providx01b` | 24 | 7,970 | 226 | none |
| `ui/onbcanvas01c-land` | 732f6fc94 | 1250 / 1716 | 207,055 | `ui/seedroles01` | 5 | 1,566 | 227 | none |
| `ui/tierfix02` | 693d52db9 | 1239 / 1698 | 204,568 | `ui/tierfix01` | 15 | 1,084 | 228 | none |
| `ui/chartrls01-land` | 392908773 | 1254 / 1721 | 207,193 | `ui/onbcanvas01c-land` | 4 | 236 | 229 | none |
| `ui/roleactions01` | 84590b397 | 1216 / 1671 | 203,496 | `ui/rc-w1-01s` | 15 | 2,515 | 230 | none |
| `ui/sjlow03-land` | 724b619d1 | 1257 / 1727 | 207,987 | `ui/chartrls01-land` | 3 | 844 | 231 | none |
| `ui/orgadmin-fixtures02-land` | 659d11522 | 1258 / 1728 | 208,073 | `ui/sjlow03-land` | 1 | 86 | 232 | none |
| `ui/signupred01-land` | a1304334b | 1259 / 1729 | 208,149 | `ui/orgadmin-fixtures02-land` | 1 | 78 | 233 | none |
| `ui/statuspub03-land` | 244c30bb6 | 1260 / 1730 | 208,226 | `ui/signupred01-land` | 1 | 77 | 234 | none |
| `ui/linered04-land` | 86c5e2aab | 1261 / 1731 | 208,234 | `ui/statuspub03-land` | 1 | 18 | 235 | none |
| `ui/linered02d-land` | 7d02d1222 | 1262 / 1732 | 208,584 | `ui/linered04-land` | 1 | 394 | 236 | none |
| `ui/openfair01c-land` | 2a1cc14eb | 1264 / 1734 | 209,922 | `ui/linered02d-land` | 2 | 1,340 | 238 | none |
| `ui/genomeans01-land` | 9d07f1ab8 | 1265 / 1735 | 209,924 | `ui/openfair01c-land` | 1 | 4 | 239 | none |
| `ui/firstans04-land` | f3e808414 | 1266 / 1736 | 210,319 | `ui/genomeans01-land` | 1 | 399 | 240 | none |
| `ui/vpc05-land` | 0d5bc1605 | 1267 / 1737 | 211,409 | `ui/firstans04-land` | 1 | 1,356 | 241 | none |
| `ui/linered03d-land` | 670c2dd46 | 1269 / 1739 | 211,796 | `ui/vpc05-land` | 2 | 431 | 243 | none |
| `ui/riskreg05-land` | 36404c1b2 | 1270 / 1740 | 212,644 | `ui/linered03d-land` | 1 | 932 | 244 | none |
| `ui/firstans06-land` | c216087cf | 1271 / 1741 | 212,927 | `ui/riskreg05-land` | 1 | 329 | 245 | none |
| `ui/wave01w-land` | e773415f1 | 1272 / 1742 | 225,281 | `ui/firstans06-land` | 1 | 12,384 | 246 | none |
| `ui/lows02-land` | 0c36dbd5b | 1274 / 1744 | 225,305 | `ui/wave01w-land` | 2 | 46 | 248 | none |
| `ui/linered05-land` | 072b15782 | 1275 / 1745 | 225,320 | `ui/lows02-land` | 1 | 15 | 249 | none |
| `ui/bpmn13-land` | 2b5510e46 | 1276 / 1746 | 228,940 | `ui/linered05-land` | 1 | 3,672 | 250 | none |
| `ui/mfagrace01k-land2` | 559a9021c | 1278 / 1748 | 231,650 | `ui/bpmn13-land` | 2 | 2,760 | 252 | none |
| `ui/acc6h2-land` | b1712ff58 | 1279 / 1749 | 232,299 | `ui/mfagrace01k-land2` | 1 | 655 | 253 | none |
| `ui/acc6a2-land` | 7d1ce2c5a | 1281 / 1751 | 234,753 | `ui/acc6h2-land` | 2 | 2,456 | 255 | none |
| `ui/dmn01g-land` | 21bb1463c | 1282 / 1752 | 238,626 | `ui/acc6a2-land` | 1 | 3,889 | 256 | none |
| `ui/rec05d-land` | 24feacc91 | 1283 / 1753 | 240,769 | `ui/dmn01g-land` | 1 | 2,153 | 257 | none |
| `ui/limits01q-land` | 6e663c61f | 1285 / 1755 | 244,795 | `ui/rec05d-land` | 2 | 4,048 | 259 | none |
| `ui/dmapfix01-land` | 377139bad | 1285 / 1755 | 240,770 | `ui/rec05d-land` | 2 | 11 | 261 | none |
| `ui/shellgate04-land` | 56e74df1e | 1288 / 1759 | 245,243 | `ui/dmapfix01-land` | 3 | 4,499 | 262 | none |
| `ui/acc6e2-land` | 953eae68b | 1290 / 1761 | 246,900 | `ui/shellgate04-land` | 2 | 1,865 | 264 | none |
| `ui/isoconsol01-land` | d288ec093 | 1290 / 1761 | 245,882 | `ui/shellgate04-land` | 2 | 639 | 266 | none |
| `ui/linered06-land` | 1df15d820 | 1292 / 1763 | 246,933 | `ui/acc6e2-land` | 2 | 47 | 267 | none |
| `ui/acc6j-land` | 483104e66 | 1293 / 1765 | 247,895 | `ui/acc6e2-land` | 3 | 995 | 269 | none |
| `ui/catfull07-land` | ac991abd8 | 1295 / 1768 | 250,088 | `ui/linered06-land` | 3 | 3,231 | 271 | none |
| `ui/acc6f4-land` | 3040435af | 1299 / 1774 | 251,566 | `ui/catfull07-land` | 4 | 1,524 | 273 | none |
| `ui/dmn01h-land` | 8c2f2d477 | 1301 / 1776 | 251,567 | `ui/acc6f4-land` | 2 | 21 | 275 | none |
| `ui/linered07-land` | 3b4c84e50 | 1303 / 1778 | 251,576 | `ui/dmn01h-land` | 2 | 9 | 277 | none |
| `ui/disabledaction01-land` | 28604c79e | 1303 / 1778 | 251,567 | `ui/dmn01h-land` | 2 | 0 | 279 | none |
| `ui/acc6g6-land` | da8240491 | 1307 / 1783 | 252,331 | `ui/disabledaction01-land` | 4 | 766 | 281 | none |
| `ui/riskband02-land` | 67ecaa9b5 | 1309 / 1785 | 252,755 | `ui/acc6g6-land` | 2 | 462 | 283 | none |
| `ui/robots02-land` | 11d4ce2a0 | 1309 / 1785 | 252,440 | `ui/acc6g6-land` | 2 | 109 | 285 | none |
| `ui/lowsvis01-land` | 4145b9bdd | 1313 / 1790 | 253,349 | `ui/riskband02-land` | 4 | 628 | 287 | none |
| `ui/lowstest01-land` | 6a2b5488e | 1315 / 1792 | 253,608 | `ui/lowsvis01-land` | 2 | 295 | 289 | none |
| `ui/scenariobtn02-land` | 7ca5b4688 | 1317 / 1794 | 253,923 | `ui/lowstest01-land` | 2 | 315 | 291 | none |
| `ui/blockmark02-land` | 88067bf81 | 1317 / 1794 | 253,814 | `ui/lowstest01-land` | 2 | 210 | 293 | none |
| `ui/acc6i4-land` | c71ac96a9 | 1319 / 1796 | 255,170 | `ui/scenariobtn02-land` | 2 | 1,501 | 294 | none |
| `ui/signupbot04-land` | daa4deb46 | 1320 / 1798 | 256,468 | `ui/blockmark02-land` | 3 | 2,660 | 296 | none |
| `ui/linered08-land` | 903442420 | 1324 / 1804 | 257,773 | `ui/signupbot04-land` | 4 | 1,617 | 298 | none |
| `ui/acc6d6-land` | f13bba221 | 1326 / 1806 | 260,479 | `ui/linered08-land` | 2 | 2,784 | 300 | none |
| `ui/ganttone05-land` | 16e81f6fe | 1326 / 1806 | 258,476 | `ui/linered08-land` | 2 | 749 | 302 | none |
| `ui/acc6b7-land` | e0eb5330c | 1330 / 1811 | 263,259 | `ui/acc6d6-land` | 4 | 3,142 | 304 | none |
| `ui/hotfixport01-land` | 4d4a157a2 | 1332 / 1813 | 263,308 | `ui/acc6b7-land` | 2 | 127 | 306 | none |
| `ui/zerofallback03-land` | 3703fc8b2 | 1334 / 1815 | 265,305 | `ui/hotfixport01-land` | 2 | 2,047 | 308 | none |
| `ui/linered09b-land` | d287a316b | 1336 / 1817 | 265,349 | `ui/zerofallback03-land` | 2 | 82 | 310 | none |
| `ui/contractsadmin02-land` | 8811369f8 | 1338 / 1819 | 265,764 | `ui/linered09b-land` | 2 | 437 | 312 | none |
| `ui/connfmt05-land` | 6e7005f18 | 1338 / 1819 | 266,330 | `ui/linered09b-land` | 2 | 1,011 | 314 | none |
| `ui/zerofallback05-land` | 6c26917b4 | 1342 / 1824 | 267,129 | `ui/connfmt05-land` | 4 | 845 | 316 | none |
| `ui/linered10-land` | 351273868 | 1344 / 1826 | 267,179 | `ui/zerofallback05-land` | 2 | 50 | 318 | none |
| `ui/linered11` | 8e0f6d3c5 | 1348 / 1830 | 267,255 | `ui/linered10-land` | 4 | 84 | 322 | none |
| `ui/journeyids01` | 2e5bf7d74 | 1346 / 1828 | 267,262 | `ui/linered10-land` | 2 | 105 | 323 | none |
| `ui/journeyids01m` | 74a4f3cdf | 1347 / 1829 | 267,262 | `ui/journeyids01` | 1 | 2 | 323 | none |
| `ui/linered11b` | bfd61df51 | 1352 / 1835 | 267,466 | `ui/linered11` | 4 | 231 | 324 | none |
| `ui/acc6c` | 88aa9e5ff | 1277 / 1747 | 213,517 | `ui/firstans06-land` | 6 | 752 | 325 | none |
| `ui/acc6c10` | a936ed5ff | 1361 / 1853 | 266,052 | `ui/acc6c9` | 4 | 530 | 325 | none |
| `ui/acc6c11` | 8e34d1e13 | 1369 / 1863 | 269,062 | `ui/acc6c10` | 8 | 3,212 | 325 | none |
| `ui/acc6c12a` | ad97407f5 | 1374 / 1870 | 270,544 | `ui/acc6c11` | 5 | 1,564 | 325 | none |
| `ui/acc6c13` | 12cef1061 | 1378 / 1875 | 270,656 | `ui/acc6c12a` | 4 | 120 | 325 | none |
| `ui/acc6c2` | 2d3c2f760 | 1286 / 1757 | 229,724 | `ui/acc6c` | 9 | 16,329 | 325 | none |
| `ui/acc6c3` | a90e394ea | 1290 / 1762 | 232,634 | `ui/acc6c2` | 4 | 3,008 | 325 | none |
| `ui/acc6c4` | 1f33b5645 | 1296 / 1769 | 239,845 | `ui/acc6c3` | 6 | 7,277 | 325 | none |
| `ui/acc6c5` | aedfb4be5 | 1309 / 1786 | 248,960 | `ui/acc6c4` | 13 | 9,535 | 325 | none |
| `ui/acc6c6` | d592caefa | 1318 / 1798 | 253,285 | `ui/acc6c5` | 9 | 4,517 | 325 | none |
| `ui/acc6c7` | 1b97bb4c4 | 1338 / 1822 | 255,599 | `ui/acc6c6` | 20 | 2,530 | 325 | none |
| `ui/acc6c8` | cc370ba1e | 1350 / 1839 | 259,869 | `ui/acc6c7` | 12 | 4,614 | 325 | none |
| `ui/acc6c9` | 91bd7eb57 | 1357 / 1848 | 265,670 | `ui/acc6c8` | 7 | 6,263 | 325 | none |
| `ui/apqc01` | 1b0e5375b | 1346 / 1828 | 267,185 | `ui/linered10-land` | 2 | 8 | 325 | none |
| `ui/iso01m` | cfad1033a | 1388 / 1887 | 271,081 | `ui/acc6c13` | 10 | 467 | 325 | none |
| `ui/linered11c` | f1463b030 | 1401 / 1908 | 271,534 | `ui/iso01m` | 13 | 501 | 328 | none |
| `ui/linered12` | 650250799 | 1346 / 1828 | 267,171 | `ui/linered10-land` | 2 | 26 | 328 | none |
| `ui/linered12b` | b94c0c476 | 1349 / 1831 | 267,358 | `ui/linered12` | 3 | 195 | 328 | none |
| `ui/linered12c` | 94d806f9b | 1387 / 1887 | 270,922 | `ui/acc6c13` | 9 | 326 | 328 | none |
| `ui/iso04` | 0a1f8814d | 1353 / 1835 | 267,309 | `ui/journeyids01m` | 6 | 95 | 329 | none |
| `ui/iso04b` | b03d04025 | 1402 / 1907 | 271,391 | `ui/iso01m` | 14 | 410 | 329 | none |
| `ui/iso05` | 9e0689625 | 1396 / 1901 | 271,333 | `ui/iso01m` | 8 | 318 | 330 | none |
| `ui/linered13` | 9ef73b8f4 | 1390 / 1892 | 271,149 | `ui/iso01m` | 2 | 124 | 331 | none |
| `ui/linered13b` | 39507fee9 | 1399 / 1905 | 271,375 | `ui/linered13` | 9 | 352 | 331 | none |
| `ui/linered18` | e5c81ffa9 | 1405 / 1912 | 271,620 | `ui/linered11c` | 4 | 104 | 332 | #951 OPEN (base ui/linered11c) |
| `ui/capmap01` | 0f38b81cd | 1410 / 1921 | 271,879 | `ui/linered11c` | 9 | 485 | 333 | #952 merged (base ui/shadcn-rebuild) |
| `ui/capmap01-land` | 3fa890d1a | 1411 / 1922 | 271,879 | `ui/capmap01` | 1 | 0 | 333 | none |
| `ui/vendorline01` | 13ef9d746 | 1385 / 1883 | 270,943 | `ui/acc6c13` | 7 | 319 | 334 | none |
| `ui/vendorline02` | 5b9a2e87c | 1400 / 1906 | 271,618 | `ui/iso01m` | 12 | 597 | 334 | none |
| `ui/vendorline03` | a01d4287e | 1402 / 1908 | 271,818 | `ui/vendorline02` | 2 | 222 | 334 | none |
| `ui/mobile01` | 220e2121f | 1397 / 1901 | 271,389 | `ui/iso01m` | 9 | 352 | 335 | none |
| `ui/navreq01` | 5e274a56e | 1338 / 1819 | 265,443 | `ui/linered09b-land` | 2 | 98 | 336 | none |
| `ui/navreq01b` | 3447070d7 | 1339 / 1820 | 265,431 | `ui/navreq01` | 1 | 14 | 336 | none |
| `ui/navreq01c` | f05ff7e58 | 1348 / 1831 | 267,273 | `ui/linered10-land` | 4 | 96 | 336 | none |
| `ui/navreq01d` | 04277256c | 1400 / 1906 | 271,444 | `ui/iso01m` | 12 | 405 | 336 | none |
| `ui/pricingupload01` | 6fd6e6c27 | 1384 / 1883 | 270,849 | `ui/acc6c13` | 6 | 215 | 338 | none |
| `ui/pricingupload02` | 03ce5f3ce | 1398 / 1903 | 271,698 | `ui/iso01m` | 10 | 657 | 338 | none |
| `ui/pricingupload03` | 27589f633 | 1399 / 1904 | 271,787 | `ui/pricingupload02` | 1 | 111 | 338 | none |
| `ui/pricingupload04` | 338789d11 | 1418 / 1934 | 272,461 | `ui/linered11c` | 17 | 1,135 | 338 | none |
| `ui/capmap02` | 090c8884d | 1421 / 1937 | 272,309 | `ui/capmap01` | 11 | 598 | 339 | none |
| `ui/capmap02b` | 688b8a85a | 1422 / 1938 | 272,310 | `ui/capmap02` | 1 | 17 | 339 | none |
| `ui/iso06` | b941f7e74 | 1398 / 1903 | 271,592 | `ui/iso05` | 2 | 259 | 340 | none |
| `ui/iso06b` | 7a1c7da00 | 1412 / 1924 | 272,450 | `ui/linered11c` | 11 | 1,002 | 340 | none |
| `ui/iso06c` | 6d16c25c8 | 1413 / 1925 | 272,583 | `ui/iso06b` | 1 | 155 | 340 | none |
| `ui/iso06d` | ff1293006 | 1414 / 1926 | 272,586 | `ui/iso06c` | 1 | 3 | 340 | none |
| `ui/iso06e` | 99f9a6ded | 1415 / 1927 | 272,672 | `ui/iso06d` | 1 | 90 | 340 | none |
| `ui/mobile03` | e830bb250 | 1403 / 1909 | 271,920 | `ui/vendorline03` | 1 | 118 | 341 | none |
| `ui/mobile03b` | ddfc0528c | 1404 / 1910 | 271,967 | `ui/mobile03` | 1 | 77 | 341 | none |
| `ui/iso07` | 0b1c87349 | 1451 / 1981 | 275,030 | `ui/capmap02b` | 29 | 2,750 | 343 | none |
| `ui/phonegrid01k` | ed394775c | 1455 / 1987 | 275,342 | `ui/iso07` | 4 | 354 | 344 | none |
| `ui/phonegrid01k2` | 2aff87451 | 1458 / 1990 | 275,361 | `ui/phonegrid01k` | 3 | 227 | 347 | none |
| `ui/jrn01c` | 51ac44530 | 1446 / 1974 | 274,070 | `ui/capmap02b` | 24 | 1,810 | 348 | #960 merged (base ui/shadcn-rebuild) |
| `ui/jrn01dk` | f87ba7197 | 1448 / 1976 | 274,336 | `ui/jrn01c` | 2 | 414 | 348 | none |
| `ui/jrn01dk2` | ce6158819 | 1451 / 1979 | 274,396 | `ui/jrn01dk` | 3 | 74 | 348 | none |
| `ui/tabs01k` | 38d517809 | 1456 / 1988 | 275,601 | `ui/iso07` | 5 | 619 | 348 | none |
| `ui/tabs01k2` | 6b1d61223 | 1460 / 1992 | 275,706 | `ui/tabs01k` | 4 | 115 | 348 | none |
| `ui/techdep01` | 738de5ae9 | 1457 / 1989 | 275,890 | `ui/iso07` | 6 | 898 | 348 | none |
| `ui/adminshell01k` | 34bae4993 | 1457 / 1989 | 275,440 | `ui/iso07` | 6 | 456 | 350 | none |
| `ui/adminshell01k2` | 7be931a10 | 1458 / 1990 | 275,584 | `ui/adminshell01k` | 1 | 144 | 350 | none |
| `ui/adminshell01k3` | dee6c6a3d | 1467 / 2000 | 276,325 | `ui/tabs01k2` | 7 | 649 | 350 | none |
| `ui/adminshell01k4` | 02c800bda | 1479 / 2015 | 277,649 | `ui/adminshell01k3` | 12 | 1,370 | 350 | none |
| `ui/eventrelay01` | fc7a0be0d | 1473 / 2007 | 277,192 | `ui/tabs01k2` | 13 | 1,532 | 350 | none |
| `ui/phonegrid01k3` | cf2df784d | 1486 / 2025 | 278,104 | `ui/adminshell01k4` | 7 | 675 | 350 | none |
| `ui/aifix01` | 7c8b1ba76 | 1499 / 2041 | 280,055 | `ui/llmds06` | 6 | 506 | 351 | none |
| `ui/llmds01` | a0abb08ee | 1404 / 1911 | 271,889 | `ui/linered11c` | 3 | 369 | 351 | none |
| `ui/llmds03` | 7da36cdb7 | 1407 / 1914 | 272,287 | `ui/llmds01` | 3 | 522 | 351 | none |
| `ui/llmds04` | 190b15f9a | 1408 / 1915 | 272,584 | `ui/llmds03` | 1 | 307 | 351 | none |
| `ui/llmds05` | 28015b870 | 1409 / 1916 | 273,399 | `ui/llmds04` | 1 | 897 | 351 | none |
| `ui/llmds06` | ff29d2954 | 1493 / 2030 | 279,551 | `ui/adminshell01k4` | 14 | 2,058 | 351 | none |
| `ui/llmenv01` | c4dd8d25f | 1471 / 2004 | 276,529 | `ui/tabs01k2` | 11 | 867 | 351 | none |
| `ui/llmenv01b` | 7084de666 | 1484 / 2020 | 279,236 | `ui/llmenv01` | 13 | 2,871 | 351 | none |
| `ui/techcost01` | 318c0e185 | 1476 / 2010 | 277,960 | `ui/tabs01k2` | 16 | 2,304 | 352 | none |
| `ui/techcost02` | 302429a9c | 1491 / 2031 | 279,238 | `ui/phonegrid01k3` | 5 | 1,142 | 352 | none |
| `ui/adminlow01` | 90ce1fd5a | 1484 / 2020 | 277,811 | `ui/adminshell01k4` | 5 | 180 | 353 | none |
| `ui/adminlow02q` | cf6068096 | 1511 / 2057 | 280,601 | `ui/aifix01` | 12 | 784 | 353 | none |
| `ui/stagetime01` | 3e23b22b1 | 1456 / 1988 | 278,411 | `ui/iso07` | 5 | 3,427 | 355 | none |
| `ui/stagetime01b` | 5e914d2f4 | 1458 / 1990 | 278,523 | `ui/stagetime01` | 2 | 128 | 355 | none |
| `ui/stagetime01c` | 5fe8a1391 | 1486 / 2024 | 281,325 | `ui/adminshell01k4` | 7 | 3,686 | 355 | none |
| `ui/stagetime02` | 0626042b4 | 1487 / 2025 | 281,347 | `ui/adminshell01k4` | 8 | 3,708 | 355 | none |
| `ui/stagetime03` | 1b9205555 | 1488 / 2028 | 281,517 | `ui/stagetime02` | 1 | 170 | 355 | none |
| `ui/stagetime04` | 29f7f572b | 1489 / 2029 | 281,548 | `ui/stagetime03` | 1 | 85 | 355 | none |
| `ui/brand01p` | 1d20d1fec | 1505 / 2050 | 280,574 | `ui/aifix01` | 6 | 787 | 356 | none |
| `ui/brand02` | d2f6be756 | 1506 / 2051 | 280,601 | `ui/brand01p` | 1 | 191 | 356 | none |
| `ui/acc7compp` | dd722141c | 1506 / 2051 | 280,578 | `ui/aifix01` | 7 | 785 | 357 | none |
| `ui/acc7miscp` | 9b2e5378d | 1512 / 2057 | 280,879 | `ui/aifix01` | 13 | 1,066 | 358 | none |
| `ui/acc7opp2` | 77f945a4a | 1509 / 2054 | 281,721 | `ui/acc7oppp` | 1 | 297 | 359 | none |
| `ui/acc7oppp` | 1e31a0f9b | 1508 / 2053 | 281,458 | `ui/aifix01` | 9 | 1,649 | 359 | none |
| `ui/acc7rec2` | 36674a9c9 | 1508 / 2053 | 280,925 | `ui/acc7recp` | 1 | 34 | 360 | none |
| `ui/acc7recp` | 02f7c2880 | 1507 / 2052 | 280,903 | `ui/aifix01` | 8 | 1,080 | 360 | none |
| `ui/acc7ans2` | f7eb2881c | 1506 / 2051 | 280,761 | `ui/acc7ansp` | 1 | 149 | 362 | none |
| `ui/acc7ansp` | 18c609542 | 1505 / 2050 | 280,628 | `ui/aifix01` | 6 | 797 | 362 | none |
| `ui/acc7inv2` | 90ddacd73 | 1506 / 2051 | 280,625 | `ui/acc7invp` | 1 | 83 | 363 | none |
| `ui/acc7invp` | 0e77f4f23 | 1505 / 2050 | 280,584 | `ui/aifix01` | 6 | 803 | 363 | none |
| `ui/brand03` | d612803ae | 1507 / 2052 | 280,629 | `ui/brand02` | 1 | 70 | 365 | none |
| `ui/brand04` | 241ea72f8 | 1509 / 2054 | 280,720 | `ui/brand03` | 2 | 119 | 365 | none |
| `ui/modland01p` | 2faed5a65 | 1506 / 2051 | 281,440 | `ui/aifix01` | 7 | 1,613 | 366 | none |
| `ui/modland02` | 1279469ed | 1510 / 2055 | 281,622 | `ui/modland01p` | 4 | 198 | 366 | none |
| `ui/modland03` | c002de88d | 1513 / 2058 | 281,665 | `ui/modland02` | 3 | 63 | 366 | none |
| `ui/acc7blog2` | 075d29539 | 1510 / 2055 | 280,752 | `ui/acc7blogp` | 3 | 94 | 367 | none |
| `ui/acc7blogp` | cb0dfc284 | 1507 / 2052 | 280,670 | `ui/aifix01` | 8 | 845 | 367 | none |
| `ui/modrec01p` | 72c584eba | 1507 / 2052 | 281,595 | `ui/aifix01` | 8 | 1,776 | 368 | none |
| `ui/modrec02` | 57c15eb35 | 1509 / 2054 | 281,621 | `ui/modrec01p` | 2 | 868 | 368 | none |
| `ui/acc8misc` | d5c65b8d0 | 1577 / 2141 | 292,670 | `ui/modland03` | 64 | 11,601 | 370 | none |
| `ui/acc8misc2` | d91bb5a30 | 1578 / 2142 | 292,956 | `ui/acc8misc` | 1 | 364 | 371 | none |
| `ui/acc8misc3` | ff4b11e76 | 1579 / 2143 | 293,005 | `ui/acc8misc2` | 1 | 77 | 372 | none |
| `ui/acc7inv3` | 8d2b93957 | 1507 / 2052 | 280,643 | `ui/acc7inv2` | 1 | 46 | 373 | none |
| `ui/acc7sim2` | eb28e4d73 | 1509 / 2054 | 281,391 | `ui/acc7simp` | 1 | 164 | 373 | none |
| `ui/acc7sim3` | d6d283146 | 1510 / 2055 | 281,468 | `ui/acc7sim2` | 1 | 115 | 373 | none |
| `ui/acc7simp` | 92ce1edae | 1508 / 2053 | 281,245 | `ui/aifix01` | 9 | 1,424 | 373 | none |
| `ui/acc8comp` | 01584f209 | 1576 / 2140 | 292,462 | `ui/modland03` | 63 | 11,423 | 373 | none |
| `ui/acc8comp2` | 08bf6f8f4 | 1577 / 2141 | 292,481 | `ui/acc8comp` | 1 | 69 | 373 | none |
| `ui/acc8cons` | 20a64cb25 | 1576 / 2140 | 292,413 | `ui/modland03` | 63 | 11,328 | 373 | none |
| `ui/acc8evid` | 2a7112326 | 1578 / 2142 | 292,435 | `ui/modland03` | 65 | 11,356 | 373 | none |
| `ui/acc8opp` | 236ca8a7d | 1576 / 2140 | 292,393 | `ui/modland03` | 63 | 11,308 | 373 | none |
| `ui/arbcr01` | 6ac3c4ca0 | 1474 / 2008 | 277,433 | `ui/tabs01k2` | 14 | 1,839 | 373 | none |
| `ui/arbcr01b` | ec6a0cc46 | 1484 / 2022 | 278,378 | `ui/adminshell01k4` | 5 | 795 | 373 | none |
| `ui/arbcr01cp` | 67bc59f18 | 1517 / 2068 | 284,773 | `ui/aifix01` | 18 | 5,014 | 373 | none |
| `ui/crchain01` | 28705395c | 1524 / 2078 | 285,138 | `ui/arbcr01cp` | 7 | 403 | 373 | none |
| `ui/crchain02` | c4304e060 | 1525 / 2079 | 285,372 | `ui/crchain01` | 1 | 256 | 373 | none |
| `ui/crchain03` | e13f591c0 | 1526 / 2080 | 285,385 | `ui/crchain02` | 1 | 17 | 373 | none |
| `ui/crchain04` | 576995ea3 | 1527 / 2081 | 285,539 | `ui/crchain03` | 1 | 158 | 373 | none |
| `ui/crref01` | 7f7eaced8 | 1489 / 2029 | 278,218 | `ui/phonegrid01k3` | 3 | 116 | 373 | none |
| `ui/crref02q` | 293dd4619 | 1509 / 2056 | 280,489 | `ui/aifix01` | 10 | 694 | 373 | none |
| `ui/sync01q` | bfd23df51 | 1506 / 2051 | 280,938 | `ui/aifix01` | 7 | 1,105 | 373 | none |
| `ui/sync02` | 0b34ff72f | 1507 / 2052 | 281,272 | `ui/sync01q` | 1 | 396 | 373 | none |
| `ui/sync03` | e3eb4a7fc | 1509 / 2054 | 281,493 | `ui/sync02` | 2 | 257 | 373 | none |
| `ui/sync04` | 654770cfd | 1510 / 2055 | 281,592 | `ui/sync03` | 1 | 145 | 373 | none |
| `ui/sync05` | edeb71f3f | 1511 / 2056 | 281,636 | `ui/sync04` | 1 | 70 | 373 | none |
| `ui/sync06` | 3b4a331be | 1578 / 2142 | 292,348 | `ui/modland03` | 65 | 11,283 | 373 | none |
| `ui/acc8misc4` | 3799df553 | 1619 / 2199 | 297,947 | `ui/acc8misc3` | 40 | 5,280 | 375 | none |
| `ui/site14` | 4c4c8a22f | 1616 / 2195 | 297,060 | `ui/acc8evid` | 38 | 4,945 | 377 | none |
| `ui/acc9cmp` | 19e110938 | 1614 / 2193 | 297,169 | `ui/acc8evid` | 36 | 5,018 | 378 | none |
| `ui/acc9cmp2` | 9a80d78a1 | 1615 / 2194 | 297,223 | `ui/acc9cmp` | 1 | 104 | 378 | none |
| `ui/acc9cmp3` | b9175daa8 | 1616 / 2195 | 297,285 | `ui/acc9cmp2` | 1 | 70 | 378 | none |
| `ui/acc9cmp4` | 7e4860dc4 | 1618 / 2197 | 297,373 | `ui/acc9cmp3` | 2 | 132 | 378 | none |
| `ui/acc9cmp5` | 203007f4e | 1619 / 2198 | 297,544 | `ui/acc9cmp4` | 1 | 171 | 378 | none |
| `ui/acc9src` | cba388ff8 | 1615 / 2194 | 297,154 | `ui/acc8evid` | 37 | 5,003 | 379 | none |
| `ui/acc9src2` | f72a9e654 | 1616 / 2195 | 297,240 | `ui/acc9src` | 1 | 196 | 379 | none |
| `ui/acc9src3` | 242ac969d | 1617 / 2196 | 297,338 | `ui/acc9src2` | 1 | 140 | 379 | none |
| `ui/acc9src4` | e94237ee4 | 1628 / 2210 | 298,487 | `ui/acc8misc4` | 9 | 644 | 379 | none |
| `ui/acc9src5` | 26063a346 | 1629 / 2211 | 298,537 | `ui/acc9src4` | 1 | 60 | 379 | none |
| `ui/acc8sim` | 83df4e44b | 1512 / 2057 | 281,831 | `ui/acc7sim3` | 2 | 409 | 380 | none |
| `ui/acc8sim10` | c236c3881 | 1643 / 2225 | 300,351 | `ui/acc8sim9` | 4 | 177 | 380 | none |
| `ui/acc8sim11` | b0034a17b | 1645 / 2227 | 300,360 | `ui/acc8sim10` | 2 | 47 | 380 | none |
| `ui/acc8sim2` | 5b86ff33f | 1513 / 2058 | 282,224 | `ui/acc8sim` | 1 | 401 | 380 | none |
| `ui/acc8sim3` | a955b5867 | 1619 / 2199 | 298,165 | `ui/acc8evid` | 41 | 6,052 | 380 | none |
| `ui/acc8sim4` | be44dec82 | 1629 / 2211 | 299,365 | `ui/acc8misc4` | 10 | 1,492 | 380 | none |
| `ui/acc8sim5` | 6323c4399 | 1632 / 2214 | 299,554 | `ui/acc8sim4` | 3 | 225 | 380 | none |
| `ui/acc8sim6` | ac5177aa1 | 1634 / 2216 | 299,719 | `ui/acc8sim5` | 2 | 201 | 380 | none |
| `ui/acc8sim7` | e926bf6c4 | 1635 / 2217 | 299,784 | `ui/acc8sim6` | 1 | 75 | 380 | none |
| `ui/acc8sim8` | ad6ea47ff | 1637 / 2219 | 299,996 | `ui/acc8sim7` | 2 | 232 | 380 | none |
| `ui/acc8sim9` | 1eddb0e58 | 1639 / 2221 | 300,228 | `ui/acc8sim8` | 2 | 320 | 380 | none |
| `ui/share01` | 4996a635b | 1615 / 2194 | 298,094 | `ui/acc8evid` | 37 | 5,941 | 381 | none |
| `ui/share03` | 845e5c598 | 1617 / 2196 | 298,322 | `ui/share01` | 2 | 304 | 381 | none |
| `ui/share04` | f5d0a249d | 1624 / 2203 | 298,518 | `ui/share03` | 7 | 468 | 381 | none |
| `ui/share05` | dc74618a5 | 1628 / 2207 | 298,732 | `ui/share04` | 4 | 470 | 381 | none |
| `ui/share06` | 0204ec43f | 1634 / 2213 | 299,027 | `ui/share05` | 6 | 323 | 381 | none |
| `ui/linered19` | 8618977b4 | 1668 / 2255 | 301,749 | `ui/acc8sim11` | 23 | 1,581 | 382 | none |
| `ui/acc9gap` | e8c74677f | 1615 / 2194 | 297,195 | `ui/acc8evid` | 37 | 5,042 | 383 | none |
| `ui/acc9gap10` | d02fc7642 | 1633 / 2212 | 300,286 | `ui/acc9gap9` | 5 | 957 | 383 | none |
| `ui/acc9gap11` | edf11d19d | 1637 / 2216 | 301,013 | `ui/acc9gap10` | 4 | 757 | 383 | none |
| `ui/acc9gap12` | ef8dc2b9c | 1640 / 2219 | 301,355 | `ui/acc9gap11` | 3 | 366 | 383 | none |
| `ui/acc9gap16` | d91dc99a9 | 1700 / 2288 | 307,303 | `ui/acc8sim11` | 55 | 7,307 | 383 | none |
| `ui/acc9gap2` | 56ef0d09d | 1616 / 2195 | 297,370 | `ui/acc9gap` | 1 | 253 | 383 | none |
| `ui/acc9gap3` | 59cc9f446 | 1617 / 2196 | 297,697 | `ui/acc9gap2` | 1 | 353 | 383 | none |
| `ui/acc9gap4` | b19d99bd5 | 1620 / 2199 | 297,967 | `ui/acc9gap3` | 3 | 294 | 383 | none |
| `ui/acc9gap5` | fedf95302 | 1622 / 2201 | 298,196 | `ui/acc9gap4` | 2 | 247 | 383 | none |
| `ui/acc9gap6` | aa3ca965b | 1624 / 2203 | 298,410 | `ui/acc9gap5` | 2 | 220 | 383 | none |
| `ui/acc9gap7` | 4fb8d1867 | 1625 / 2204 | 298,669 | `ui/acc9gap6` | 1 | 275 | 383 | none |
| `ui/acc9gap8` | 9d28f5ece | 1626 / 2205 | 298,961 | `ui/acc9gap7` | 1 | 308 | 383 | none |
| `ui/acc9gap9` | 781e3ddd0 | 1628 / 2207 | 299,467 | `ui/acc9gap8` | 2 | 552 | 383 | none |
| `ui/docdelete01` | 92c235dad | 1730 / 2321 | 309,736 | `ui/acc9gap16` | 30 | 2,677 | 384 | none |
| `ui/docdelete02` | 37e520233 | 1731 / 2322 | 309,923 | `ui/docdelete01` | 1 | 221 | 385 | none |
| `ui/ckeditorrm01` | ea4d247ef | 1661 / 2248 | 303,193 | `ui/acc8sim11` | 16 | 2,955 | 386 | none |
| `ui/compview02` | 5de0fbb9c | 1667 / 2254 | 302,415 | `ui/acc8sim11` | 22 | 2,189 | 386 | none |
| `ui/llmds02` | 57889263e | 1663 / 2250 | 301,666 | `ui/acc8sim11` | 18 | 1,482 | 386 | none |
| `ui/onboard01` | 689836922 | 1637 / 2221 | 299,471 | `ui/acc9src5` | 8 | 958 | 386 | none |
| `ui/onboard02` | c7555ddc8 | 1640 / 2224 | 299,718 | `ui/onboard01` | 3 | 283 | 386 | none |
| `ui/onboard05` | 4da30d756 | 1678 / 2266 | 303,202 | `ui/acc8sim11` | 33 | 3,046 | 386 | none |
| `ui/prodpage01` | d6513b580 | 1638 / 2222 | 300,450 | `ui/acc9src5` | 9 | 1,931 | 386 | none |
| `ui/prodpage02` | 1578a7951 | 1640 / 2224 | 300,810 | `ui/prodpage01` | 2 | 410 | 386 | none |
| `ui/prodpage03` | 4e91fd0dd | 1643 / 2227 | 301,049 | `ui/prodpage02` | 3 | 253 | 386 | none |
| `ui/slotfix01` | 06c410747 | 1661 / 2248 | 301,539 | `ui/acc8sim11` | 16 | 1,311 | 386 | none |
| `ui/docdelete03` | d907d678c | 1771 / 2370 | 316,301 | `ui/docdelete02` | 40 | 6,556 | 387 | none |
| `ui/modelgraph03` | 64b9748d0 | 1664 / 2251 | 303,123 | `ui/acc8sim11` | 19 | 2,897 | 388 | none |
| `ui/appedit01` | 44b5d7ac0 | 1662 / 2249 | 302,441 | `ui/acc8sim11` | 17 | 2,211 | 390 | none |
| `ui/appedit06` | 506465c74 | 1764 / 2358 | 315,722 | `ui/acc9gap16` | 64 | 8,759 | 390 | none |
| `ui/share07` | 7f94343ed | 1682 / 2270 | 303,870 | `ui/acc8sim11` | 37 | 3,820 | 391 | none |
| `ui/sysmlpage03` | 554484e29 | 1683 / 2272 | 304,012 | `ui/acc8sim11` | 38 | 3,970 | 392 | none |
| `ui/sysmlpage04` | 2f6156d6b | 1772 / 2372 | 316,493 | `ui/acc9gap16` | 72 | 9,618 | 392 | none |
| `ui/onboard06` | 89e3684ec | 1701 / 2291 | 305,346 | `ui/onboard05` | 23 | 2,332 | 393 | none |
| `ui/proddiag02` | ec3584a83 | 1777 / 2377 | 318,000 | `ui/docdelete03` | 6 | 1,713 | 394 | none |
| `ui/proddiag03` | 2721bbf20 | 1800 / 2407 | 323,377 | `ui/proddiag02` | 23 | 5,619 | 394 | none |
| `ui/tidy01c` | fd6f8896e | 1804 / 2411 | 323,331 | `ui/sysmlpage04` | 32 | 7,084 | 395 | none |
| `ui/oefedit01` | 14cec912e | 1663 / 2250 | 301,998 | `ui/acc8sim11` | 18 | 1,782 | 396 | none |
| `ui/oefedit03` | 0e0ca14d6 | 1670 / 2257 | 303,025 | `ui/oefedit01` | 7 | 1,095 | 396 | none |
| `ui/oefedit05` | 742e3cf3d | 1771 / 2368 | 316,532 | `ui/acc9gap16` | 71 | 9,659 | 396 | none |
| `ui/prodscan02` | 95591ab9f | 1778 / 2378 | 318,825 | `ui/docdelete03` | 7 | 2,572 | 397 | none |
| `ui/napp06` | 70731ed9f | 1676 / 2263 | 308,430 | `ui/acc8sim11` | 31 | 8,238 | 398 | none |
| `ui/napp08` | 525127166 | 1817 / 2424 | 329,850 | `ui/docdelete03` | 46 | 13,785 | 398 | none |
| `ui/comptrack02` | 2a5ba51a4 | 1810 / 2423 | 323,932 | `ui/tidy01c` | 6 | 637 | 399 | none |
| `ui/reusetest01` | fa6619496 | 1801 / 2409 | 323,320 | `ui/sysmlpage04` | 29 | 7,067 | 401 | none |
| `ui/chatnv01` | b5366ff8c | 1796 / 2399 | 322,985 | `ui/docdelete03` | 25 | 6,882 | 402 | none |
| `ui/deadend01` | fcf52a718 | 1636 / 2220 | 299,324 | `ui/acc9src5` | 7 | 811 | 403 | none |
| `ui/deadend08` | c4bb9013f | 1819 / 2433 | 325,001 | `ui/tidy01c` | 15 | 1,690 | 403 | none |
| `ui/acc8sim13` | 6f8674dca | 1779 / 2379 | 317,060 | `ui/acc9gap16` | 79 | 10,279 | 404 | none |
| `ui/modellinks01` | 6e1aebd7a | 1855 / 2480 | 334,972 | `ui/napp08` | 38 | 5,344 | 405 | none |
| `ui/firstanswer01` | 5d7652ae1 | 1637 / 2221 | 299,523 | `ui/acc9src5` | 8 | 1,042 | 406 | none |
| `ui/firstanswer06` | fcaaabe8d | 1675 / 2263 | 304,033 | `ui/acc8sim11` | 30 | 4,053 | 406 | none |
| `ui/firstanswer07` | 963795a71 | 1808 / 2413 | 324,858 | `ui/docdelete03` | 37 | 8,841 | 406 | none |
| `ui/wpa11y01` | b19c5eb83 | 1853 / 2477 | 334,128 | `ui/napp08` | 36 | 4,504 | 408 | none |
| `ui/samplerm01` | d350476fa | 1802 / 2411 | 323,610 | `ui/sysmlpage04` | 30 | 7,367 | 409 | none |
| `ui/samplerm02` | 922861f4e | 1857 / 2483 | 334,522 | `ui/napp08` | 40 | 4,916 | 409 | none |
| `ui/walkfix03` | 476de3520 | 1693 / 2282 | 304,310 | `ui/acc8sim11` | 48 | 4,266 | 410 | none |
| `ui/walkfix04` | b08e043e0 | 1863 / 2487 | 334,455 | `ui/napp08` | 46 | 4,835 | 410 | none |
| `ui/applows01` | 53ce6a75b | 1896 / 2534 | 340,372 | `ui/modellinks01` | 41 | 5,788 | 412 | none |
| `ui/figures07` | 128d77397 | 1904 / 2545 | 341,259 | `ui/samplerm02` | 47 | 7,141 | 413 | none |
| `ui/invest01` | ea1c77805 | 1796 / 2399 | 322,973 | `ui/docdelete03` | 25 | 6,886 | 414 | none |
| `ui/invest02` | b2b372842 | 1878 / 2510 | 337,307 | `ui/deadend08` | 59 | 12,690 | 414 | none |
| `ui/invest03` | 4604d1ffa | 1920 / 2567 | 342,123 | `ui/invest02` | 42 | 5,134 | 414 | none |
| `ui/costgate01` | d86a84314 | 1897 / 2535 | 340,315 | `ui/modellinks01` | 42 | 5,735 | 415 | none |
| `ui/chatroute01` | a2eb1f8c0 | 1877 / 2509 | 337,019 | `ui/deadend08` | 58 | 12,472 | 416 | none |
| `ui/chatroute02` | cc62f7bb6 | 1922 / 2573 | 342,351 | `ui/applows01` | 26 | 2,181 | 416 | none |
| `ui/ctrl01` | db18fde68 | 1918 / 2565 | 342,088 | `ui/applows01` | 22 | 1,860 | 417 | none |
| `ui/comptrack03` | 6f5189351 | 1918 / 2564 | 341,777 | `ui/applows01` | 22 | 1,463 | 418 | none |
| `ui/mcpsrcdesign01` | a73848ca7 | 1940 / 2606 | 344,500 | `ui/chatroute02` | 18 | 2,315 | 420 | none |
| `ui/phoneanswer01` | e65c11484 | 1941 / 2608 | 344,659 | `ui/mcpsrcdesign01` | 1 | 159 | 420 | none |
| `ui/seedfix01` | 306ca3940 | 1895 / 2532 | 340,109 | `ui/modellinks01` | 40 | 5,523 | 420 | none |
| `ui/chatanswer01` | d009d0f0b | 1979 / 2671 | 350,977 | `ui/mcpsrcdesign02` | 5 | 718 | 424 | none |
| `ui/consolopp01` | 51741df4d | 1772 / 2371 | 316,469 | `ui/docdelete03` | 1 | 220 | 424 | none |
| `ui/consolopp02` | 6c3da3c88 | 1877 / 2509 | 336,802 | `ui/deadend08` | 58 | 12,193 | 424 | none |
| `ui/editsave01` | 438512f5b | 1918 / 2564 | 341,869 | `ui/applows01` | 22 | 1,549 | 424 | none |
| `ui/focus01` | e83e84253 | 1940 / 2606 | 344,581 | `ui/chatroute02` | 18 | 2,396 | 424 | none |
| `ui/gaps02` | fadaf17e1 | 1917 / 2562 | 341,848 | `ui/walkfix04` | 54 | 7,959 | 424 | none |
| `ui/gaps03` | 7a8edf1bf | 1946 / 2614 | 345,364 | `ui/chatroute02` | 24 | 3,321 | 424 | none |
| `ui/linered22` | 17aff6a0b | 1939 / 2603 | 344,387 | `ui/chatroute02` | 17 | 2,216 | 424 | none |
| `ui/mcpsrcdesign02` | 8901c026b | 1974 / 2663 | 350,293 | `ui/sysmodel05m` | 23 | 2,753 | 424 | none |
| `ui/modellinks02` | d01a8acf3 | 1919 / 2565 | 342,245 | `ui/applows01` | 23 | 1,991 | 424 | none |
| `ui/simcompare01` | 3632c8d4d | 1796 / 2399 | 322,848 | `ui/docdelete03` | 25 | 6,769 | 424 | none |
| `ui/simcompare02` | 9b1c95d1b | 1919 / 2564 | 341,640 | `ui/walkfix04` | 56 | 7,649 | 424 | none |
| `ui/sysmodel04` | 025520ae8 | 1812 / 2423 | 326,761 | `ui/sysmlpage04` | 40 | 10,510 | 424 | none |
| `ui/sysmodel05` | 742cc5cac | 1886 / 2520 | 340,019 | `ui/deadend08` | 67 | 15,350 | 424 | none |
| `ui/sysmodel05m` | 12c738408 | 1951 / 2621 | 347,852 | `ui/chatroute02` | 29 | 5,669 | 424 | none |
| `ui/comptrack04` | df4cf086f | 1947 / 2617 | 344,980 | `ui/mcpsrcdesign01` | 7 | 536 | 425 | none |
| `ui/costrule01` | fad388445 | 1947 / 2617 | 345,042 | `ui/mcpsrcdesign01` | 7 | 880 | 425 | none |
| `ui/linered20` | b2598f767 | 1940 / 2607 | 344,396 | `ui/chatroute02` | 18 | 2,261 | 425 | none |
| `ui/backlogscore01` | 342801831 | 1802 / 2410 | 323,576 | `ui/sysmlpage04` | 30 | 7,325 | 427 | none |
| `ui/backlogscore01b` | a75c39741 | 1978 / 2671 | 350,577 | `ui/mcpsrcdesign02` | 4 | 302 | 427 | none |
| `ui/chatanswer02` | 02d4d6dcf | 1988 / 2694 | 351,875 | `ui/backlogscore01b` | 10 | 1,684 | 427 | none |
| `ui/dashcount01` | 2dfc432ea | 1941 / 2608 | 344,856 | `ui/mcpsrcdesign01` | 1 | 358 | 427 | none |
| `ui/aichatapp04` | da66e7147 | 1789 / 2390 | 321,043 | `ui/docdelete03` | 18 | 4,826 | 428 | none |
| `ui/aichatapp05` | cbd337786 | 1815 / 2427 | 326,437 | `ui/aichatapp04` | 26 | 5,680 | 428 | none |
| `ui/aichatapp06` | 453741e93 | 1869 / 2499 | 337,172 | `ui/aichatapp05` | 54 | 10,971 | 428 | none |
| `ui/aichatapp06m` | f3f28ad0f | 1949 / 2613 | 346,534 | `ui/invest03` | 29 | 4,623 | 428 | none |
| `ui/aichatapp06n` | 0362fe0d9 | 2004 / 2717 | 354,370 | `ui/backlogscore01b` | 26 | 4,359 | 428 | none |
| `ui/applows03` | 411dc5306 | 1919 / 2566 | 341,946 | `ui/applows01` | 23 | 1,650 | 428 | none |
| `ui/applows04` | ba024464c | 2056 / 2810 | 361,011 | `ui/invest05` | 39 | 5,149 | 428 | none |
| `ui/composer03` | 0ab8cc2b4 | 1919 / 2566 | 342,551 | `ui/applows01` | 23 | 2,267 | 428 | none |
| `ui/composer04` | 12a0bca52 | 1944 / 2613 | 345,352 | `ui/mcpsrcdesign01` | 4 | 890 | 428 | none |
| `ui/costview01` | 8a2b12032 | 1976 / 2666 | 350,623 | `ui/mcpsrcdesign02` | 2 | 638 | 428 | none |
| `ui/costview02` | e5312bbee | 1985 / 2689 | 351,554 | `ui/backlogscore01b` | 7 | 1,353 | 428 | none |
| `ui/ctrl02` | f3cf3d463 | 1947 / 2617 | 345,215 | `ui/mcpsrcdesign01` | 7 | 757 | 428 | none |
| `ui/ctrl03` | c69d8d689 | 1974 / 2661 | 350,493 | `ui/sysmodel05m` | 23 | 2,955 | 428 | none |
| `ui/invest05` | 60f82ef47 | 2017 / 2736 | 356,176 | `ui/costview02` | 32 | 5,004 | 428 | none |
| `ui/linered21` | 9dae7bb94 | 1950 / 2623 | 344,936 | `ui/mcpsrcdesign01` | 10 | 484 | 428 | none |
| `ui/linered23` | cb8b393ee | 1958 / 2637 | 346,145 | `ui/gaps03` | 12 | 897 | 428 | none |
| `ui/linered25` | bd5365ee9 | 1983 / 2686 | 350,806 | `ui/backlogscore01b` | 5 | 601 | 428 | none |
| `ui/nonetext01` | 2df39d7c0 | 1940 / 2604 | 344,532 | `ui/chatroute02` | 18 | 2,381 | 428 | none |
| `ui/nonetext02` | 0d405c471 | 1978 / 2669 | 350,516 | `ui/mcpsrcdesign02` | 4 | 259 | 428 | none |
| `ui/orgadmin01` | 7ea4f8694 | 1980 / 2676 | 350,919 | `ui/mcpsrcdesign02` | 6 | 728 | 428 | none |
| `ui/ovcounts01` | 90c53182e | 1924 / 2573 | 342,655 | `ui/figures07` | 20 | 1,422 | 428 | none |
| `ui/ovcounts02` | 9102a161f | 1949 / 2621 | 345,214 | `ui/mcpsrcdesign01` | 9 | 772 | 428 | none |
| `ui/ovcounts03` | fec7c76f8 | 2012 / 2726 | 354,521 | `ui/backlogscore01b` | 34 | 4,616 | 428 | none |
| `ui/owneraccess01` | 8908677c8 | 1947 / 2617 | 345,193 | `ui/mcpsrcdesign01` | 7 | 737 | 428 | none |
| `ui/owneraccess02` | 1fa5c977a | 1952 / 2627 | 345,555 | `ui/owneraccess01` | 5 | 604 | 428 | none |
| `ui/ownercite01` | 9e41feb01 | 1947 / 2617 | 345,105 | `ui/mcpsrcdesign01` | 7 | 647 | 428 | none |
| `ui/reqcount01` | 00f341349 | 1947 / 2618 | 345,147 | `ui/mcpsrcdesign01` | 7 | 725 | 428 | none |
| `ui/reviewcap01` | 5a93464a8 | 1847 / 2467 | 333,684 | `ui/napp08` | 30 | 4,034 | 428 | none |
| `ui/reviewcap01m` | d65b23e0b | 1940 / 2605 | 344,777 | `ui/chatroute02` | 18 | 2,606 | 428 | none |
| `ui/riskfig01` | 0a7eae7e3 | 1941 / 2608 | 344,638 | `ui/mcpsrcdesign01` | 1 | 154 | 428 | none |
| `ui/riskfig02` | 7b4de9d44 | 1951 / 2626 | 345,409 | `ui/riskfig01` | 10 | 883 | 428 | none |
| `ui/robots03` | 46fb5d94d | 1636 / 2220 | 299,539 | `ui/acc9src5` | 7 | 1,044 | 428 | none |
| `ui/robots04` | e37592475 | 1637 / 2221 | 299,799 | `ui/robots03` | 1 | 410 | 428 | none |
| `ui/robots05` | b8f071fd3 | 1638 / 2222 | 300,121 | `ui/robots04` | 1 | 418 | 428 | none |
| `ui/robots06` | ce61207e3 | 1640 / 2224 | 300,323 | `ui/robots05` | 2 | 222 | 428 | none |
| `ui/robots10` | 510aca903 | 1702 / 2291 | 306,094 | `ui/acc8sim11` | 57 | 6,156 | 428 | none |
| `ui/robots11` | e55e7f8f8 | 1823 / 2431 | 326,187 | `ui/sysmlpage04` | 51 | 10,210 | 428 | none |
| `ui/robots12` | 34abdbc5a | 1972 / 2646 | 347,981 | `ui/mcpsrcdesign01` | 32 | 3,809 | 428 | none |
| `ui/wpfacts01` | b9f3fcfc4 | 1918 / 2564 | 341,787 | `ui/applows01` | 22 | 1,511 | 428 | none |
| `ui/chatanswer02m` | a06305a98 | 2091 / 2884 | 366,284 | `ui/applows04` | 35 | 5,589 | 429 | none |
| `ui/connown01` | e1e009b38 | 1801 / 2409 | 323,742 | `ui/sysmlpage04` | 29 | 7,489 | 429 | none |
| `ui/connown02` | 1034b1f87 | 1939 / 2602 | 344,924 | `ui/chatroute02` | 17 | 2,649 | 429 | none |
| `ui/connown03` | 0ff0a8c5c | 1953 / 2629 | 346,336 | `ui/mcpsrcdesign01` | 13 | 1,950 | 429 | none |
| `ui/connown04` | 8f021be0d | 1981 / 2675 | 351,985 | `ui/mcpsrcdesign02` | 7 | 1,738 | 429 | none |
| `ui/connown05` | b953314f7 | 1987 / 2690 | 352,221 | `ui/connown04` | 6 | 640 | 429 | none |
| `ui/connown06` | 6a40bcf5a | 2029 / 2759 | 358,487 | `ui/connown05` | 42 | 6,748 | 429 | none |
| `ui/costview03` | 9f39285c1 | 2018 / 2733 | 355,814 | `ui/backlogscore01b` | 40 | 5,967 | 429 | none |
| `ui/costview06` | 62a302e7c | 2024 / 2746 | 356,578 | `ui/costview03` | 6 | 802 | 429 | none |
| `ui/portfig01` | 460c4cdf4 | 2088 / 2876 | 365,919 | `ui/applows04` | 32 | 5,204 | 430 | none |
| `ui/isoprod01` | 798da3227 | 2096 / 2895 | 366,998 | `ui/chatanswer02m` | 5 | 720 | 432 | none |
| `ui/mcpsrc00b` | 1f385e9fd | 1979 / 2675 | 350,810 | `ui/mcpsrcdesign02` | 5 | 601 | 432 | none |
| `ui/mcpsrc00bm` | 5aff6e273 | 2083 / 2870 | 365,407 | `ui/applows04` | 27 | 4,668 | 432 | none |
| `ui/img01` | 1a2ac11aa | 1510 / 2055 | 281,861 | `ui/modrec02` | 1 | 260 | 436 | none |
| `ui/img01b` | 09a62cf20 | 1522 / 2067 | 283,058 | `ui/img01` | 12 | 1,231 | 436 | none |
| `ui/img01c` | b72df525f | 1537 / 2082 | 283,713 | `ui/img01b` | 15 | 843 | 436 | none |
| `ui/img01d` | 2e21d7548 | 1544 / 2089 | 284,965 | `ui/img01c` | 7 | 1,406 | 436 | none |
| `ui/img01e` | b37efd41a | 1546 / 2091 | 285,017 | `ui/img01d` | 2 | 80 | 436 | none |
| `ui/img01f` | d444fd115 | 1549 / 2094 | 285,497 | `ui/img01e` | 3 | 548 | 436 | none |
| `ui/img01g` | aaabd61e5 | 1555 / 2100 | 285,810 | `ui/img01f` | 6 | 385 | 436 | none |
| `ui/img01h` | 9df4d83ed | 1686 / 2271 | 303,788 | `ui/acc9src5` | 57 | 5,453 | 436 | none |
| `ui/img01i` | f15c27da0 | 1688 / 2273 | 303,824 | `ui/img01h` | 2 | 38 | 436 | none |
| `ui/img01j` | 335797410 | 1690 / 2275 | 304,022 | `ui/img01i` | 2 | 214 | 436 | none |
| `ui/img01k` | 6f1401a60 | 1693 / 2278 | 304,247 | `ui/img01j` | 3 | 267 | 436 | none |
| `ui/img01m` | 9643885de | 1919 / 2547 | 338,924 | `ui/napp08` | 102 | 9,502 | 436 | none |
| `ui/img01n` | 30a0defb6 | 2009 / 2679 | 349,613 | `ui/chatroute02` | 87 | 7,646 | 436 | none |
| `ui/img01o` | b81daa43e | 2159 / 2960 | 370,938 | `ui/applows04` | 103 | 10,439 | 436 | none |
| `ui/img01p` | 281c9a0db | 2168 / 2980 | 372,115 | `ui/img01o` | 9 | 1,205 | 436 | none |
| `ui/img01q` | 737839c36 | 2169 / 2981 | 372,116 | `ui/img01p` | 1 | 3 | 436 | none |
| `ui/redos01` | a12f2120c | 2097 / 2895 | 366,933 | `ui/chatanswer02m` | 6 | 665 | 436 | none |
| `ui/redos02` | b639d62fb | 2100 / 2898 | 366,995 | `ui/redos01` | 3 | 66 | 436 | none |
| `ui/deadws01` | 607b80d69 | 2219 / 3045 | 375,678 | `ui/figures06no` | 5 | 125 | 439 | none |
| `ui/figures01` | aa1275ce3 | 1640 / 2224 | 299,628 | `ui/acc9src5` | 11 | 1,121 | 439 | none |
| `ui/figures05` | d69f8adf8 | 1707 / 2296 | 308,962 | `ui/acc8sim11` | 62 | 8,908 | 439 | none |
| `ui/figures06` | 5734597c5 | 1773 / 2370 | 314,559 | `ui/figures05` | 66 | 6,213 | 439 | none |
| `ui/figures06m` | 304b5b282 | 1964 / 2633 | 347,679 | `ui/chatroute02` | 42 | 5,698 | 439 | none |
| `ui/figures06n` | bb73f44d0 | 1999 / 2691 | 353,403 | `ui/figures06m` | 35 | 6,048 | 439 | none |
| `ui/figures06nm` | 41ed37234 | 2124 / 2931 | 370,152 | `ui/chatanswer02m` | 33 | 4,206 | 439 | none |
| `ui/figures06no` | df0ed019f | 2214 / 3037 | 375,563 | `ui/img01q` | 45 | 3,809 | 439 | none |
| `ui/seedgaps01` | 48c2fb37e | 2179 / 2994 | 372,342 | `ui/img01q` | 10 | 240 | 439 | none |
| `ui/capcat01` | 5ed9f0fe3 | 2263 / 3104 | 380,634 | `ui/chatwait06m` | 24 | 2,440 | 440 | none |
| `ui/chatwait05` | eb93a7527 | 1790 / 2390 | 319,390 | `ui/acc9gap16` | 90 | 12,697 | 440 | none |
| `ui/chatwait06` | b3c094792 | 1920 / 2563 | 343,281 | `ui/samplerm02` | 63 | 9,269 | 440 | none |
| `ui/chatwait06m` | c6865ed58 | 2239 / 3069 | 378,372 | `ui/figures06no` | 25 | 2,953 | 440 | none |
| `ui/gapwords01` | 41aada24b | 2222 / 3048 | 375,816 | `ui/figures06no` | 8 | 329 | 440 | none |
| `ui/impactwave01` | 73b0bf822 | 2021 / 2744 | 356,288 | `ui/costview02` | 36 | 5,128 | 440 | none |
| `ui/impactwave02` | 29d84a9cf | 2055 / 2808 | 360,746 | `ui/impactwave01` | 34 | 4,798 | 440 | none |
| `ui/impactwave03` | 7b539cb02 | 2225 / 3055 | 375,835 | `ui/figures06no` | 11 | 334 | 440 | none |
| `ui/invest06` | 9b7a40b07 | 2181 / 2997 | 372,560 | `ui/seedgaps01` | 2 | 236 | 440 | none |
| `ui/invest07` | 38867ed8f | 2223 / 3051 | 376,186 | `ui/figures06no` | 9 | 643 | 440 | none |
| `ui/motivfix01` | 5ed9f0fe3 | 2263 / 3104 | 380,634 | `ui/chatwait06m` | 24 | 2,440 | 440 | none |
| `ui/startcred01` | cf612942e | 2229 / 3056 | 377,290 | `ui/startcred01f` | 5 | 826 | 440 | none |
| `ui/startcred01f` | 4768d2db1 | 2224 / 3051 | 376,472 | `ui/gapwords01` | 2 | 666 | 440 | none |
| `ui/accrun09` | eb2c4be90 | 2295 / 3159 | 382,738 | `ui/sitecopy01` | 11 | 1,495 | 446 | none |
| `ui/aichatapp07` | 7cc6962cc | 1999 / 2704 | 353,753 | `ui/mcpsrcdesign02` | 25 | 3,728 | 446 | none |
| `ui/aichatapp08` | 813a96bee | 2040 / 2770 | 359,079 | `ui/aichatapp06n` | 36 | 5,053 | 446 | none |
| `ui/aichatapp09` | 2692bdf7c | 2274 / 3123 | 381,039 | `ui/capcat01` | 11 | 489 | 446 | none |
| `ui/ansfollow01` | eb2c4be90 | 2295 / 3159 | 382,738 | `ui/sitecopy01` | 11 | 1,495 | 446 | none |
| `ui/bcrumb01` | efa47273c | 2072 / 2847 | 363,522 | `ui/applows04` | 16 | 2,799 | 446 | none |
| `ui/bcrumb02` | a991492cd | 2230 / 3061 | 376,732 | `ui/gapwords01` | 8 | 1,082 | 446 | none |
| `ui/bcrumb03` | ddf163b43 | 2272 / 3118 | 381,585 | `ui/capcat01` | 9 | 1,137 | 446 | none |
| `ui/crumbcap01` | eb2c4be90 | 2295 / 3159 | 382,738 | `ui/sitecopy01` | 11 | 1,495 | 446 | none |
| `ui/isoprod01b` | 753e159ba | 2308 / 3178 | 383,800 | `ui/midesign01` | 11 | 803 | 446 | none |
| `ui/midesign01` | 47a815d03 | 2297 / 3162 | 382,999 | `ui/accrun09` | 2 | 261 | 446 | none |
| `ui/ownersay01` | 379fdd0c6 | 2264 / 3107 | 380,855 | `ui/capcat01` | 1 | 255 | 446 | none |
| `ui/pricewords01` | b93677340 | 2225 / 3053 | 376,151 | `ui/gapwords01` | 3 | 363 | 446 | none |
| `ui/relrules01` | 2692bdf7c | 2274 / 3123 | 381,039 | `ui/capcat01` | 11 | 489 | 446 | none |
| `ui/reqcount02` | 6fa7b815a | 2090 / 2879 | 365,865 | `ui/applows04` | 34 | 5,156 | 446 | none |
| `ui/reqcount03` | b8e4c13ca | 2230 / 3059 | 375,988 | `ui/gapwords01` | 8 | 188 | 446 | none |
| `ui/reqcount04` | 61b88b543 | 2271 / 3115 | 380,821 | `ui/capcat01` | 8 | 193 | 446 | none |
| `ui/sitecopy01` | f9177e589 | 2284 / 3140 | 381,447 | `ui/aichatapp09` | 10 | 448 | 446 | none |
| `ui/toolmap01` | 7ceb74a76 | 2265 / 3106 | 380,895 | `ui/capcat01` | 2 | 261 | 446 | none |
| `ui/chatref01` | 0b736bca2 | 2298 / 3163 | 383,147 | `ui/midesign01` | 1 | 172 | 447 | none |
| `ui/caproad01` | 5a36f166d | 2016 / 2732 | 355,598 | `ui/costview02` | 31 | 4,376 | 448 | none |
| `ui/caproad02` | 988b36f63 | 2018 / 2737 | 355,891 | `ui/caproad01` | 2 | 323 | 448 | none |
| `ui/caproad03` | 93e72125a | 2094 / 2885 | 366,386 | `ui/applows04` | 38 | 5,715 | 448 | none |
| `ui/caproad04` | e2ef63ee8 | 2236 / 3067 | 376,766 | `ui/figures06no` | 22 | 1,267 | 448 | none |
| `ui/caproad05` | fe03e6d8f | 2244 / 3077 | 377,348 | `ui/caproad04` | 8 | 832 | 448 | none |
| `ui/caproad06` | a73193e55 | 2245 / 3078 | 377,541 | `ui/caproad05` | 1 | 193 | 448 | none |
| `ui/linestatic01` | a81c6d5d3 | 2333 / 3211 | 385,875 | `ui/isoprod01b` | 25 | 2,183 | 450 | none |
| `ui/billenv01` | 8e92203af | 2311 / 3182 | 383,935 | `ui/isoprod01b` | 3 | 135 | 451 | none |
| `ui/riskstore01` | 829d134ca | 2342 / 3224 | 386,945 | `ui/isoprod01b` | 34 | 3,281 | 452 | none |
| `ui/a11ylink02` | 4224c306a | 2332 / 3211 | 385,709 | `ui/isoprod01b` | 24 | 2,017 | 453 | none |
| `ui/applink01` | be967649f | 2335 / 3215 | 386,454 | `ui/isoprod01b` | 27 | 2,766 | 454 | none |
| `ui/chaterr01` | 0e562745d | 2335 / 3215 | 386,071 | `ui/isoprod01b` | 27 | 2,417 | 455 | none |
| `ui/acadsign01` | e1c547a2e | 2337 / 3217 | 416,756 | `ui/linestatic01` | 4 | 30,891 | 456 | none |
| `ui/viewerapi03` | c79b3be8a | 1667 / 2255 | 303,564 | `ui/acc8sim11` | 22 | 3,330 | 457 | none |
| `ui/viewerapi04m` | 73329c536 | 1954 / 2626 | 346,951 | `ui/mcpsrcdesign01` | 14 | 2,495 | 457 | none |
| `ui/viewerapi04n` | 506c15e45 | 2064 / 2827 | 363,424 | `ui/invest05` | 47 | 7,622 | 457 | none |
| `ui/viewerapi05` | 60762e72e | 2349 / 3239 | 388,293 | `ui/linestatic01` | 16 | 2,436 | 457 | none |
| `ui/sampleans01` | 125249972 | 2336 / 3215 | 385,911 | `ui/isoprod01b` | 28 | 2,225 | 458 | none |
| `ui/offerjob01` | 5bb73b3e7 | 2349 / 3234 | 387,429 | `ui/riskstore01` | 7 | 484 | 459 | none |
| `ui/canvasone01` | 12f94793f | 2356 / 3243 | 388,346 | `ui/riskstore01` | 14 | 1,557 | 460 | none |
| `ui/ownsuggest01` | aeb9ecd9f | 2350 / 3237 | 388,029 | `ui/riskstore01` | 8 | 1,096 | 461 | none |
| `ui/costview04` | 4ff302b91 | 1990 / 2694 | 352,776 | `ui/costview02` | 5 | 1,280 | 462 | none |
| `ui/costview05` | 89b97f1ee | 2191 / 3007 | 373,658 | `ui/seedgaps01` | 12 | 1,322 | 462 | none |
| `ui/costview07` | 23c300cb3 | 2233 / 3062 | 377,911 | `ui/figures06no` | 19 | 2,426 | 462 | none |
| `ui/costview09` | aec3d8a92 | 2370 / 3256 | 389,992 | `ui/isoprod01b` | 62 | 6,506 | 462 | none |
| `ui/derive01` | 76a5aa3c1 | 2364 / 3260 | 388,947 | `ui/riskstore01` | 22 | 2,052 | 463 | none |
| `ui/chatroute03` | 259907397 | 2399 / 3320 | 424,728 | `ui/canvasone01` | 43 | 36,474 | 464 | none |
| `ui/socialsign01` | f7cb8a87c | 2394 / 3310 | 426,278 | `ui/viewerapi05` | 45 | 38,195 | 465 | none |
| `ui/typeowner01` | 0f3665794 | 2397 / 3317 | 424,243 | `ui/canvasone01` | 41 | 35,985 | 466 | none |
| `ui/gapstore01c` | 66a69dc7f | 2384 / 3294 | 422,715 | `ui/viewerapi05` | 35 | 34,508 | 467 | none |
| `ui/planusage01` | 4e18f33ec | 2453 / 3390 | 429,850 | `ui/chatroute03` | 54 | 5,358 | 468 | none |
| `ui/wavemap02` | 4a99c909b | 2379 / 3290 | 421,879 | `ui/viewerapi05` | 30 | 33,670 | 469 | none |
| `ui/sitetech01` | e5506c78f | 2228 / 3055 | 376,462 | `ui/gapwords01` | 6 | 746 | 470 | none |
| `ui/sitetech02` | 98e219d48 | 2402 / 3320 | 423,952 | `ui/canvasone01` | 46 | 35,828 | 470 | none |
| `ui/canvasfu01` | d3119ee94 | 2438 / 3366 | 428,350 | `ui/costview09` | 68 | 38,638 | 471 | none |
| `ui/gapindex01` | 258221100 | 2447 / 3383 | 429,595 | `ui/chatroute03` | 48 | 5,101 | 472 | none |
| `ui/chatref02` | 308475528 | 2459 / 3401 | 433,735 | `ui/chatroute03` | 60 | 9,371 | 473 | none |
| `ui/wpedit01` | 2f185673b | 2233 / 3063 | 376,388 | `ui/gapwords01` | 11 | 598 | 474 | none |
| `ui/wpedit02` | 4741a07da | 2497 / 3456 | 436,452 | `ui/planusage01` | 44 | 6,856 | 474 | none |
| `ui/designmap01` | b42824f37 | 2478 / 3430 | 435,167 | `ui/planusage01` | 25 | 5,487 | 475 | none |
| `ui/chatfacts01` | 32528f712 | 2334 / 3212 | 386,432 | `ui/isoprod01b` | 26 | 2,742 | 476 | none |
| `ui/authpages01` | 376511ea5 | 2459 / 3400 | 433,717 | `ui/chatroute03` | 60 | 9,339 | 477 | none |
| `ui/langbase01` | aa36aef8f | 2492 / 3452 | 436,615 | `ui/planusage01` | 39 | 7,093 | 479 | none |
| `ui/chatwords01` | 6bd69c38d | 2502 / 3467 | 436,880 | `ui/chatref02` | 43 | 3,353 | 480 | none |
| `ui/mcpinit01` | 3c3b644ee | 2476 / 3425 | 435,467 | `ui/planusage01` | 23 | 5,749 | 481 | none |
| `ui/riskmap01` | 4dbecf668 | 2477 / 3427 | 435,890 | `ui/planusage01` | 24 | 6,196 | 482 | none |
| `ui/linered29` | 55aea0866 | 2475 / 3423 | 435,208 | `ui/planusage01` | 22 | 5,488 | 483 | none |
| `ui/prodjoin01` | 02680f740 | 2469 / 3415 | 435,236 | `ui/chatroute03` | 70 | 10,884 | 484 | none |
| `ui/isoprod02` | 00dd054a8 | 2229 / 3058 | 376,291 | `ui/deadws01` | 10 | 617 | 485 | none |
| `ui/isoprod03` | f8c2f3bc8 | 2488 / 3441 | 436,156 | `ui/planusage01` | 35 | 6,444 | 485 | none |
| `ui/darktab01` | 0709e126d | 2492 / 3449 | 436,175 | `ui/planusage01` | 39 | 6,625 | 486 | none |
| `ui/socialsign02` | 65001ba71 | 2476 / 3424 | 435,380 | `ui/planusage01` | 23 | 5,660 | 487 | none |
| `ui/vsedit01` | 602233a8a | 2471 / 3420 | 435,341 | `ui/chatroute03` | 72 | 10,971 | 488 | none |
| `ui/relmatrix01` | e40437fb5 | 2479 / 3430 | 435,336 | `ui/planusage01` | 26 | 5,616 | 489 | none |
| `ui/bmcdraft01` | 06252c2c8 | 2550 / 3551 | 441,267 | `ui/chatwords01` | 48 | 4,657 | 490 | none |
| `ui/linered33` | 065730b9c | 2525 / 3505 | 438,284 | `ui/wpedit02` | 28 | 2,088 | 491 | none |
| `ui/linered28` | 9e9cde53a | 2534 / 3524 | 439,120 | `ui/wpedit02` | 37 | 2,978 | 492 | none |
| `ui/linered31` | 65eeae8e5 | 2477 / 3426 | 435,239 | `ui/planusage01` | 24 | 5,529 | 493 | none |
| `ui/loadrender01` | fa2f5e9a3 | 2337 / 3217 | 386,114 | `ui/isoprod01b` | 29 | 2,478 | 494 | none |
| `ui/linegreen01` | b9ed54851 | 2551 / 3547 | 439,980 | `ui/chatwords01` | 49 | 3,476 | 495 | none |
| `ui/typeowner02` | 7476af2fa | 2493 / 3452 | 436,147 | `ui/planusage01` | 40 | 6,609 | 496 | none |
| `release/main-catchup-f85a3e12e` | f85a3e12e | 2619 / 3665 | 447,949 | `ui/capsupport01` | 38 | 2,513 | 497 | #964 OPEN (base main) |
| `ui/capsupport01` | 1e0e1c7f7 | 2581 / 3598 | 445,720 | `ui/chatwords01` | 79 | 9,492 | 497 | none |
| `ui/moneypage01` | 5e561e2ec | 2555 / 3557 | 442,090 | `ui/chatwords01` | 53 | 5,494 | 498 | none |
| `ui/settingsowner01` | 3e02d525c | 2547 / 3545 | 440,773 | `ui/chatwords01` | 45 | 4,179 | 501 | none |
| `ui/impactonce01` | ea76c4f41 | 2438 / 3368 | 428,651 | `ui/costview09` | 68 | 38,965 | 502 | none |
| `ui/chatcredit01` | db2653121 | 2496 / 3456 | 436,630 | `ui/planusage01` | 43 | 7,128 | 503 | none |
| `ui/linered34` | dfd4a839c | 2634 / 3690 | 449,581 | `release/main-catchup-f85a3e12e` | 15 | 1,706 | 504 | none |
| `ui/ownsuggest02` | dc5b8a32d | 2494 / 3453 | 436,206 | `ui/planusage01` | 41 | 6,666 | 505 | none |
| `ui/ownsuggest03` | 86c1496a1 | 2572 / 3584 | 443,223 | `ui/chatwords01` | 70 | 6,695 | 505 | none |
| `ui/wpviewer01` | c53e0bb5f | 2602 / 3637 | 444,885 | `ui/bmcdraft01` | 52 | 3,896 | 506 | none |
| `ui/capfactsheet01r` | 3c0c53391 | 2644 / 3705 | 450,378 | `release/main-catchup-f85a3e12e` | 25 | 2,623 | 507 | none |
| `ui/capgapsig01` | a6b671e16 | 2593 / 3622 | 446,843 | `ui/chatwords01` | 91 | 10,677 | 507 | none |
| `ui/layercount01` | c77a64c7c | 1937 / 2599 | 344,492 | `ui/chatroute02` | 15 | 2,249 | 508 | none |
| `ui/layercount02` | 78ff0a6cc | 1949 / 2621 | 345,628 | `ui/mcpsrcdesign01` | 9 | 1,318 | 508 | none |
| `ui/layercount03` | 5630569e8 | 1981 / 2679 | 351,118 | `ui/mcpsrcdesign02` | 7 | 1,045 | 508 | none |
| `ui/layercount04` | 5a67200eb | 1988 / 2695 | 352,101 | `ui/layercount03` | 7 | 1,327 | 508 | none |
| `ui/layercount05` | e39854709 | 2666 / 3747 | 452,904 | `ui/linered34` | 32 | 3,665 | 508 | none |
| `ui/mcpfix01` | a8d7ab4cb | 2633 / 3687 | 449,613 | `release/main-catchup-f85a3e12e` | 14 | 1,744 | 509 | none |
| `ui/custzero01` | 1833bc9e3 | 2644 / 3705 | 451,893 | `release/main-catchup-f85a3e12e` | 25 | 4,084 | 510 | none |
| `ui/caproad07` | 7d755b927 | 2657 / 3731 | 451,856 | `ui/linered34` | 23 | 2,461 | 511 | none |
| `ui/impactfence01` | e0fd96a46 | 2633 / 3686 | 449,585 | `release/main-catchup-f85a3e12e` | 14 | 1,706 | 512 | none |
| `ui/l10walk01` | c9918039b | 2678 / 3770 | 454,070 | `ui/layercount05` | 12 | 1,266 | 513 | none |
| `ui/banditnew02` | a23152769 | 2620 / 3666 | 447,998 | `release/main-catchup-f85a3e12e` | 1 | 81 | 515 | none |
| `ui/capwritefence01` | 5335321ab | 2687 / 3787 | 456,027 | `ui/layercount05` | 21 | 3,279 | 515 | none |
| `ui/chatfailover01` | 1f1abb2bb | 2709 / 3826 | 457,753 | `ui/deadctl01` | 19 | 1,859 | 515 | none |
| `ui/deadctl01` | b74bf26ac | 2690 / 3794 | 456,052 | `ui/l10walk01` | 12 | 2,058 | 515 | none |
| `ui/matrixmot01` | 1d65fab71 | 2684 / 3777 | 454,645 | `ui/layercount05` | 18 | 1,845 | 515 | none |
| `ui/relpage01` | 4c4f0fa9f | 2690 / 3788 | 456,412 | `ui/layercount05` | 24 | 3,730 | 515 | none |
| `ui/statussub01` | 2f0ccf70f | 2713 / 3831 | 457,949 | `ui/deadctl01` | 23 | 2,075 | 516 | none |
| `ui/ghowner01` | 8c485d982 | 2717 / 3837 | 458,327 | `ui/chatfailover01` | 8 | 650 | 517 | none |
| `ui/signupmsg01` | da983d3a8 | 2710 / 3827 | 457,808 | `ui/deadctl01` | 20 | 1,914 | 518 | none |
| `ui/capfence02` | c20f6f4a5 | 2710 / 3828 | 457,888 | `ui/deadctl01` | 20 | 2,002 | 519 | none |
| `ui/mcpfix02` | dc22e4026 | 2712 / 3829 | 457,749 | `ui/deadctl01` | 22 | 1,859 | 520 | none |
| `ui/linefix01` | aeacea4e2 | 2731 / 3858 | 458,741 | `ui/ghowner01` | 14 | 440 | 521 | none |
| `ui/designmap02` | b965872a4 | 2725 / 3851 | 458,686 | `ui/ghowner01` | 8 | 385 | 522 | none |
| `ui/axetags01` | f89aac686 | 2728 / 3858 | 458,889 | `ui/ghowner01` | 11 | 614 | 523 | none |
| `ui/leakfp01` | 9883e9a3d | 2715 / 3835 | 458,026 | `ui/statussub01` | 2 | 77 | 524 | none |
| `ui/capgapunified01` | 5728ec2c8 | 2730 / 3861 | 459,215 | `ui/ghowner01` | 13 | 942 | 525 | none |
| `ui/dashpipe01` | b5b780968 | 2738 / 3871 | 459,184 | `ui/linefix01` | 7 | 471 | 526 | none |
| `ui/welcomesample01` | c6d0e64ff | 2731 / 3864 | 459,070 | `ui/ghowner01` | 14 | 821 | 527 | none |
| `ui/authfix01` | 9f1c45e63 | 2723 / 3847 | 458,578 | `ui/ghowner01` | 6 | 271 | 529 | none |
| `ui/seedsev01` | 318c5e04e | 2732 / 3864 | 458,911 | `ui/ghowner01` | 15 | 638 | 530 | none |
| `ui/headred02` | 056e13f9f | 2743 / 3880 | 459,093 | `ui/axetags01` | 15 | 228 | 531 | none |
| `ui/aistub01` | d87f1f278 | 2732 / 3864 | 459,015 | `ui/ghowner01` | 15 | 746 | 532 | none |
| `ui/adminset01` | 84c3637bc | 2768 / 3931 | 460,436 | `ui/brokensurf01` | 23 | 1,345 | 534 | none |
| `ui/brokensurf01` | 5a2dc3e9f | 2745 / 3883 | 459,229 | `ui/axetags01` | 17 | 382 | 534 | none |
| `ui/crumbgen01` | a8ca37416 | 2742 / 3879 | 459,195 | `ui/axetags01` | 14 | 330 | 534 | none |
| `ui/headred03` | 15d9332ce | 2742 / 3879 | 459,086 | `ui/axetags01` | 14 | 221 | 534 | none |
| `ui/linered01` | 11bddb82a | 2742 / 3880 | 459,037 | `ui/axetags01` | 14 | 176 | 534 | none |
| `ui/linered27` | 3c353d83f | 2471 / 3420 | 434,847 | `ui/chatroute03` | 72 | 10,485 | 534 | none |
| `ui/linered35` | 1e2efcbfa | 2541 / 3533 | 439,688 | `ui/chatwords01` | 39 | 3,060 | 534 | none |
| `ui/linered40` | 04bf9d38d | 2763 / 3921 | 460,242 | `ui/headred02` | 20 | 1,249 | 535 | none |
| `release/line-to-main` | a63aebe83 | 2770 / 3936 | 460,453 | `ui/adminset01` | 2 | 19 | 536 | #965 OPEN (base main) |
| `ui/ciaxe01` | 26e81e328 | 2768 / 3931 | 460,431 | `ui/brokensurf01` | 23 | 1,308 | 536 | none |
| `ui/crumb02` | 972bd0a1b | 2773 / 3939 | 460,495 | `ui/adminset01` | 5 | 67 | 537 | none |
| `ui/linered42` | 10ea29b6e | 2774 / 3939 | 460,481 | `ui/adminset01` | 6 | 49 | 538 | none |
| `ui/gapfence01` | 5a489672f | 2740 / 3876 | 459,324 | `ui/linefix01` | 9 | 629 | 539 | none |
| `ui/linered41` | be5ed07f6 | 2768 / 3931 | 460,463 | `ui/brokensurf01` | 23 | 1,340 | 540 | none |
| `ui/linered44` | 66b44fe79 | 2770 / 3933 | 460,568 | `ui/brokensurf01` | 25 | 1,473 | 541 | none |
| `ui/modellinks03` | 9d21034a8 | 2773 / 3941 | 460,501 | `release/line-to-main` | 3 | 56 | 542 | none |
| `ui/linered45` | 13068b65b | 2772 / 3936 | 460,658 | `ui/adminset01` | 4 | 234 | 543 | none |
| `ui/newcomercite01` | c18e308f6 | 2778 / 3944 | 460,900 | `ui/brokensurf01` | 33 | 1,849 | 544 | none |
| `ui/linered46` | fb3487eaa | 2769 / 3933 | 460,455 | `ui/adminset01` | 1 | 29 | 545 | none |
| `ui/settle01a` | 181012019 | 2769 / 3932 | 461,015 | `ui/adminset01` | 1 | 641 | 546 | none |
| `ui/orgadmin02` | 091da96e9 | 2743 / 3880 | 459,263 | `ui/axetags01` | 15 | 398 | 547 | none |
| `ui/linered47` | ff355b9c5 | 2789 / 3968 | 461,001 | `ui/crumb02` | 16 | 526 | 548 | none |
| `ui/verifylink03` | 3ffe5b8f8 | 2807 / 3999 | 462,201 | `ui/newcomercite01` | 29 | 1,415 | 549 | none |
| `ui/linered48` | 28b08e513 | 2808 / 4001 | 462,429 | `ui/newcomercite01` | 30 | 1,707 | 550 | none |
| `ui/linered50` | 689b4cb4e | 2815 / 4011 | 462,738 | `ui/linered47` | 26 | 1,937 | 551 | none |
| `feat/keyed-write-1-schema` | fd7b83110 | 2822 / 4021 | 463,711 | `ui/linered50` | 7 | 1,073 | 556 | #984 merged (base ui/shadcn-rebuild) |
| `feat/keyed-write-2-auth-routes` | 60dd66af7 | 2823 / 4022 | 464,490 | `feat/keyed-write-1-schema` | 1 | 779 | 557 | #985 merged (base ui/shadcn-rebuild) |
| `feat/keyed-write-3-tests` | 02cf83b62 | 2824 / 4023 | 464,846 | `feat/keyed-write-2-auth-routes` | 1 | 356 | 558 | #986 merged (base ui/shadcn-rebuild) |
| `feat/keyed-write-4-review-tests` | f2340b173 | 2825 / 4024 | 465,370 | `feat/keyed-write-3-tests` | 1 | 524 | 559 | #987 merged (base ui/shadcn-rebuild) |
| `feat/keyed-write-5-gaps-links` | e4e9eae15 | 2826 / 4025 | 465,901 | `feat/keyed-write-4-review-tests` | 1 | 539 | 560 | #988 merged (base ui/shadcn-rebuild) |
| `feat/keyed-write-6-org-setting` | fd2c8fe47 | 2828 / 4027 | 466,279 | `feat/keyed-write-5-gaps-links` | 2 | 396 | 561 | #989 merged (base ui/shadcn-rebuild) |
| `fix/element-list-search-title` | 5bc9a7557 | 2831 / 4036 | 466,712 | `feat/keyed-write-6-org-setting` | 3 | 433 | 562 | #990 merged (base ui/shadcn-rebuild) |
| `ci/browser-jobs-on-own-runners` | 432f7d346 | 2836 / 4046 | 466,786 | `8c95ef14 (build)` | 5 | 76 | 563 | #991 OPEN (base ui/shadcn-rebuild) |
| `fix/element-list-search-test-lint` | b7109e941 | 2832 / 4038 | 466,712 | `8c95ef14 (build)` | 1 | 2 | 563 | #992 merged (base ui/shadcn-rebuild) |
| `fix/keyed-gap-layer` | c34c481df | 2840 / 4050 | 467,097 | `8c95ef14 (build)` | 9 | 391 | 563 | #993 OPEN (base ui/shadcn-rebuild) |
| `fix/register-verifier-org-marker` | a7d2ed267 | 2833 / 4040 | 466,713 | `8c95ef14 (build)` | 2 | 3 | 563 | #994 merged (base ui/shadcn-rebuild) |
| `ui/shadcn-rebuild` | 74322ef8e | 2833 / 4041 | 466,713 | `8c95ef14 (build)` | 2 | 3 | 563 | none |

### Table 3: ordered landing sequence (each pull request 800 changed lines or fewer, excluding generated files)

Order follows the first-parent history of `ui/shadcn-rebuild` from `origin/main`, so every pull request is based on the one before. Consecutive steps of 800 lines or fewer are packed together up to 800. Steps are numbered as in Table 1. Lines are `git diff <step>^1 <step>` excluding generated files. Generated files are not part of any pull request: after the last code pull request, rebuild them on main with the commands in Table 2. A step over 800 is marked SPLIT (every commit inside is 800 or fewer, so it can be cut into groups of consecutive commits) or **CANNOT SPLIT** (one commit alone is over 800).

| PR # | Steps | Lines | What lands | Status |
|---|---|---|---|---|
| 1 | 1 | 418 | Add company kind selector to onboarding | ok |
| 2 | 2 | 769 | Merge commit 'refs/bm/council05r' into ui/shadcn-rebuild | ok |
| 3 | 3 | 376 | Merge commit 'refs/bm/council10r' into ui/shadcn-rebuild | ok |
| 4 | 4 | 2,181 | css/css895-100415, feat/element-detail-02-owner-action, feat/element-page-answers | **CANNOT SPLIT under 800**: commit `1d6dd6fea` alone is 2,064 lines in 1 files (app/templates 2064); "Component substrate: four shadcn macros, Tier 1 token replacements, element deta". Splitting it by file would break the commit's code-and-test pairing. |
| 5 | 5 | 1,846 | feat/safe-3a-portfolio-kanban, feat/safe-3b-shared-kanban | **CANNOT SPLIT under 800**: commit `4934f8940` alone is 920 lines in 7 files (tests/test_safe_portfolio_api.py 277, app/modules 230); "Add SAFe Portfolio Kanban board (SAFE-3A)". Splitting it by file would break the commit's code-and-test pairing. |
| 6 | 6-7 | 525 | Merge commit 'refs/bm/council09p' into ui/shadcn-rebuild; Merge commit 'refs/bm/shell01' into ui/shadcn-rebuild | ok |
| 7 | 8 | 714 | Merge commit 'refs/bm/uic04' into ui/shadcn-rebuild | ok |
| 8 | 9 | 1,765 | docs/design-map | **CANNOT SPLIT under 800**: commit `ec18e035b` alone is 931 lines in 37 files (docs/design 931); "The twelve startup-path pages have a redesign spec with today's screen beside it". Splitting it by file would break the commit's code-and-test pairing. |
| 9 | 10 | 1,746 | Merge commit 'refs/bm/twinmap02r' into ui/shadcn-rebuild | **CANNOT SPLIT under 800**: commit `271053327` alone is 1,746 lines in 28 files (tests/smoke 699, app/static 636); "The twin map address opens the ArchiMate Composer on the same element". Splitting it by file would break the commit's code-and-test pairing. |
| 10 | 11 | 827 | fix/no-shadows-no-raw-palette-2-p | SPLIT: 9 commits, largest 420; cut into at least 2 groups of consecutive commits (commit churn 835, net 827) |
| 11 | 12 | 280 | Merge commit 'refs/bm/uic04bp2' into ui/shadcn-rebuild | ok |
| 12 | 13 | 558 | Merge commit 'refs/bm/onb03bp2' into ui/shadcn-rebuild | ok |
| 13 | 14 | 1,807 | Merge the rebuilt applications list into ui/shadcn-rebuild; the first- | **CANNOT SPLIT under 800**: commit `9862988bf` alone is 1,832 lines in 10 files (app/templates 1211, tests/smoke 506); "Rebuild the applications list from component macros". Splitting it by file would break the commit's code-and-test pairing. |
| 14 | 15-21 | 564 | The stylesheet the manifest names is present; Sample company arrives with applications, owners, costs, capabilities ; macro: dialog gains trigger_label; macro: dialog gains start_hidden; Removing the sample is one confirmation back to setup; "Not now" retur... | ok |
| 15 | 22 | 11,116 | feat/public-pages-role-pages, feat/role-pages-homepage-design, feat/role-pages-live +3 more | **CANNOT SPLIT under 800**: commit `f9716efb7` alone is 2,462 lines in 27 files (app/templates 419, tests/test_public_nav_journey.py 320); "T-site-05: build the navbar and footer from one registry, as decided". Splitting it by file would break the commit's code-and-test pairing. |
| 16 | 23 | 258 | Merge commit 'refs/bm/composer01' into ui/shadcn-rebuild | ok |
| 17 | 24 | 567 | Merge commit 'refs/bm/fix928e' into ui/shadcn-rebuild | ok |
| 18 | 25-27 | 688 | Merge commit 'refs/bm/council09br' into ui/shadcn-rebuild; Merge commit 'refs/bm/uic05e' into ui/shadcn-rebuild; Merge commit 'refs/bm/fix931cr' into ui/shadcn-rebuild | ok |
| 19 | 28-30 | 643 | Merge commit 'refs/bm/uic06e' into ui/shadcn-rebuild; First answer names its owner and source, and the welcome line sits bel; Sample company: capability owners go in the one ownership record | ok |
| 20 | 31 | 1,355 | Merge ui/shadcn-rebuild into ui/first-screen-one-message | SPLIT: 16 commits, largest 346; cut into at least 2 groups of consecutive commits (commit churn 1,361, net 1,355) |
| 21 | 32-34 | 320 | First-answer journey reads the source label the sample company now rec; Merge branch 'ui/shadcn-rebuild' into ui/first-screen-one-message; Rebuild the stylesheet from every template on the branch | ok |
| 22 | 35 | 501 | Merge uigate01 into ui/shadcn-rebuild | ok |
| 23 | 36 | 2,305 | Merge askchat01 into ui/shadcn-rebuild | **CANNOT SPLIT under 800**: commit `fdf23bd2f` alone is 1,720 lines in 8 files (app/templates 1368, tests/smoke 296); "The AI chat screen is rebuilt from the component macros in the form of the galle". Splitting it by file would break the commit's code-and-test pairing. |
| 24 | 37 | 0 | Rebuild the stylesheet from every template on the branch | ok |
| 25 | 38 | 1,154 | Merge map02 into ui/shadcn-rebuild | **CANNOT SPLIT under 800**: commit `a90e5a3a2` alone is 979 lines in 4 files (docs/design 838, scripts/check_design_map.py 118); "Every page's row names the persona it serves and the components it may compose". Splitting it by file would break the commit's code-and-test pairing. |
| 26 | 39-47 | 441 | Merge uic04dr into ui/shadcn-rebuild; macro: dropdown_menu gains trigger_attrs_dict; macro: kanban_board gains lane; Header search announces an error only after a search has failed; macro: kanban_board lane tightens its padding; Demonstration carries one re... | ok |
| 27 | 48 | 1,547 | Merge branch 'ui/shadcn-rebuild' into ui/kanban-follow-up | SPLIT: 13 commits, largest 480; cut into at least 2 groups of consecutive commits (commit churn 1,593, net 1,547) |
| 28 | 49 | 1,253 | Merge map03 into ui/shadcn-rebuild | **CANNOT SPLIT under 800**: commit `ca7cb36ba` alone is 940 lines in 3 files (docs/design 841, tests/smoke 53); "The design tracker filters pages by tier and confidence, shows each page's type ". Splitting it by file would break the commit's code-and-test pairing. |
| 29 | 50-52 | 673 | Merge twinmap02bp2 into ui/shadcn-rebuild; Merge tokens01 into ui/shadcn-rebuild; Rebuild the stylesheet from every template on the branch | ok |
| 30 | 53 | 395 | Merge menu01 into ui/shadcn-rebuild | ok |
| 31 | 54 | 1,852 | Merge conv-admr into ui/shadcn-rebuild | **CANNOT SPLIT under 800**: commit `0de91bf53` alone is 1,763 lines in 5 files (app/templates 1154, tests/smoke 342); "ADM board rebuilt as the TOGAF cycle: phase lanes, status groups, deliverable ch". Splitting it by file would break the commit's code-and-test pairing. |
| 32 | 55-56 | 178 | Rebuild the stylesheet from every template on the branch; Merge nav01 into ui/shadcn-rebuild | ok |
| 33 | 57 | 3,259 | Merge askchat02 into ui/shadcn-rebuild | **CANNOT SPLIT under 800**: commit `569f38808` alone is 1,550 lines in 11 files (tests/smoke 1523, tests/test_no_test_drives_the_retired_ask_page.py 27); "Every remaining journey drives the chat, and a test fails if any test drives the". Splitting it by file would break the commit's code-and-test pairing. |
| 34 | 58 | 1,587 | Merge demo02 into ui/shadcn-rebuild | **CANNOT SPLIT under 800**: commit `2eed5a404` alone is 905 lines in 6 files (app/templates 368, tests/smoke 329); "The solution's risk heat map is the right way up and plots every risk". Splitting it by file would break the commit's code-and-test pairing. |
| 35 | 59-64 | 789 | Rebuild the stylesheet from every template on the branch; Merge onb05b into ui/shadcn-rebuild; Rebuild the stylesheet from every template on the branch; Merge tokens01b into ui/shadcn-rebuild; Chat requests are scrubbed of emails, phones and credentials bef... | ok |
| 36 | 65-66 | 415 | Merge menu01b into ui/shadcn-rebuild; Privacy page and data agreement say which AI providers receive content | ok |
| 37 | 67 | 1,125 | Merge conv-admb into ui/shadcn-rebuild | SPLIT: 3 commits, largest 577; cut into at least 2 groups of consecutive commits (commit churn 1,125, net 1,125) |
| 38 | 68-71 | 203 | Chat tries NVIDIA when the OpenRouter free quota is used up; NVIDIA fallback uses a model NVIDIA actually serves; Container query classes take effect: the plugin is declared and the st; The deliverable link to the TOGAF checklist has its migration, so the  | ok |
| 39 | 72 | 909 | Merge nav01b into ui/shadcn-rebuild | SPLIT: 9 commits, largest 679; cut into at least 2 groups of consecutive commits (commit churn 931, net 909) |
| 40 | 73-79 | 795 | Rebuild the stylesheet from every template on the branch; Billing page opens even when no payment settings were passed to it; The demo seed adds the owner accounts on a database where the demo use; Merge onb05c into ui/shadcn-rebuild; Rebuild the stylesheet... | ok |
| 41 | 80-85 | 694 | A refused chat request is retried on the next provider and model; The free-route fallback tests give both free providers a key and expec; An organisation's own paid key is asked first; free models come only a; macro: dropdown_menu gains transition; The diag... | ok |
| 42 | 86 | 2,318 | The ArchiMate Composer shows the editor shell on the existing engine | **CANNOT SPLIT under 800**: commit `d3c1b118a` alone is 2,318 lines in 19 files (app/templates 1456, tests/smoke 389); "The ArchiMate Composer shows the editor shell on the existing engine". Splitting it by file would break the commit's code-and-test pairing. |
| 43 | 87 | 14 | The reuse register and design map name the diagram editor shell | ok |
| 44 | 88 | 26,346 | ui/mg3-archimate-views-b-025, ui/mg3-data-governance-b-050, ui/nav-v3 +1 more | **CANNOT SPLIT under 800**: commit `cad36b946` alone is 3,935 lines in 33 files (app/templates 1073, tests/test_sidebar_budgets.py 803); "Navigation v3: one sidebar for every role, read from one registry". Splitting it by file would break the commit's code-and-test pairing. |
| 45 | 89-90 | 77 | On a phone the Composer toolbar keeps its tools and moves Import and E; The status line counts the drawn diagram, the legend follows a relatio | ok |
| 46 | 91 | 6,812 | Merge ui/shadcn-rebuild into the composer shell branch again | **CANNOT SPLIT under 800**: commit `8041a1783` alone is 1,438 lines in 5 files (app/modules 1280, tests/test_history_service.py 158); "The Changes and Model as of pages are built from the recorded changes". Splitting it by file would break the commit's code-and-test pairing. |
| 47 | 92-93 | 577 | Rebuild the stylesheet from every template on the branch; A person confirms or corrects the facts read from their website before | ok |
| 48 | 94-95 | 470 | The company step shows what was read from the website, with its page, ; Reading a website no longer holds up the GitHub import, and the confir | ok |
| 49 | 96 | 19,547 | Merge branch 'ui/shadcn-rebuild' into ui/onb06-sign-up-brings-the-comp | **CANNOT SPLIT under 800**: commit `cef5fc07a` alone is 9,665 lines in 25 files (app/basecoat_kit 4517, app/static 3644); "Vendor the flask-basecoat card, badge, button, item, table, select and chart com". Splitting it by file would break the commit's code-and-test pairing. |
| 50 | 97 | 1,549 | The company's public footprint is read from twelve public sources and  | **CANNOT SPLIT under 800**: commit `66c0bcb39` alone is 1,549 lines in 22 files (app/modules 893, tests/test_public_signals.py 322); "The company's public footprint is read from twelve public sources and stored onc". Splitting it by file would break the commit's code-and-test pairing. |
| 51 | 98-99 | 290 | Public signals are refreshed once a day, and read straight away once a; The account page lists the public signals about the company, each with | ok |
| 52 | 100 | 7,917 | Merge ui/shadcn-rebuild into the sign-up branch | **CANNOT SPLIT under 800**: commit `64744d746` alone is 1,730 lines in 5 files (app/templates 1730); "Migrate 5 enterprise templates to shadcn components". Splitting it by file would break the commit's code-and-test pairing. |
| 53 | 101 | 249 | The public signals table is created by a migration, fenced to its own  | ok |
| 54 | 102 | 5,545 | Merge ui/shadcn-rebuild into the sign-up branch | **CANNOT SPLIT under 800**: commit `237d2aee4` alone is 1,467 lines in 9 files (app/static 612, app/templates 487); "A data domain opens as an entity relationship diagram that the data architect ca". Splitting it by file would break the commit's code-and-test pairing. |
| 55 | 103-106 | 525 | The first-screen sign-up journeys follow the four-step welcome: own or; The sign-up journeys follow the four-step welcome: website read and co; ui/onb06-sign-up-brings-the-company-in; A preview can run the background job worker when its serve script asks | ok |
| 56 | 107 | 518 | The website reading reports pages read of the limit and the page being | ok |
| 57 | 108-116 | 797 | The chat answers what we sell, who our customers are, where we are bas; Sign-up shows the website being read on every step, with a bar of page; Work in progress from crawl02o, stopped when the OpenRouter budget was; Restore compiled test caches to their com... | ok |
| 58 | 117 | 150 | Tests: home-page name wins over sub-page name; job queue executes and  | ok |
| 59 | 118 | 707 | Merge commit 'e7e726f2bb92aee8706c31597821405cc1d92854' into ui/onb06- | ok |
| 60 | 119 | 21,817 | ui/apqc02, ui/dash05, ui/exhibit01 +22 more | **CANNOT SPLIT under 800**: commit `8be0421a4` alone is 1,164 lines in 13 files (app/templates 547, app/main 189); "Open Vendors on the vendors the organisation already names". Splitting it by file would break the commit's code-and-test pairing. |
| 61 | 120 | 1 | The background register records the job queue as the one worker it now | ok |
| 62 | 121 | 1,806 | Merge the preview: sign-up keeps the stand-in name until the company i | **CANNOT SPLIT under 800**: commit `3fa734728` alone is 801 lines in 5 files (app/templates 801); "Batch import and application edit: controls keep their sizes and icon insets; th". Splitting it by file would break the commit's code-and-test pairing. |
| 63 | 122-124 | 785 | Rebuild the stylesheet from every template on the branch; Merge gatefix03y into ui/shadcn-rebuild; Merge sidebar02x into ui/shadcn-rebuild | ok |
| 64 | 125 | 625 | Merge batch02x into ui/shadcn-rebuild | ok |
| 65 | 126-127 | 745 | Merge crawl03x into ui/shadcn-rebuild; Merge a11y02x into ui/shadcn-rebuild | ok |
| 66 | 128 | 431 | Merge static01x into ui/shadcn-rebuild | ok |
| 67 | 129 | 557 | Merge crawl04x into ui/shadcn-rebuild | ok |
| 68 | 130-131 | 779 | Merge billing03x into ui/shadcn-rebuild; Merge crawl05x into ui/shadcn-rebuild | ok |
| 69 | 132 | 583 | Merge seed04x into ui/shadcn-rebuild | ok |
| 70 | 133 | 407 | Merge crawl06x into ui/shadcn-rebuild | ok |
| 71 | 134 | 823 | Merge fix05z into ui/shadcn-rebuild | SPLIT: 18 commits, largest 382; cut into at least 2 groups of consecutive commits (commit churn 873, net 823) |
| 72 | 135-139 | 769 | Merge a11y03x into ui/shadcn-rebuild; Rebuild the stylesheet from every template on the branch; MCP answers carry absolute addresses (QA-040); read-only tools carry t; get_element reports owners from the one owner store; an owner typed in; Sign-in during co... | ok |
| 73 | 140-141 | 191 | Applications save honours a permission-matrix grant over the blueprint; Relationships written under a declared source record their origin (no  | ok |
| 74 | 142 | 2,695 | Merge commit '59045c9b1' into ui/mcp01 | **CANNOT SPLIT under 800**: commit `3727014cd` alone is 1,031 lines in 8 files (tests/test_alert_rules.py 503, app/services 492); "Alerts: five rules reach the owners concerned in the bell". Splitting it by file would break the commit's code-and-test pairing. |
| 75 | 143 | 3,332 | Merge ui/shadcn-rebuild into ui/mcp01 | **CANNOT SPLIT under 800**: commit `35bd0c0e1` alone is 1,555 lines in 19 files (app/modules 983, tests/test_genome_cited_slices.py 289); "Work in progress on cited genome slices in the chat and MCP, kept as left on 25 ". Splitting it by file would break the commit's code-and-test pairing. |
| 76 | 144-147 | 631 | Connector tests expect the full read-only annotation set; test helper ; Published connector names include get_genome_slice, shared with chat; Connector sign-in-through-SSO tests join the MCP selection; Merge sec02l2 into ui/shadcn-rebuild | ok |
| 77 | 148-150 | 321 | Merge a11y04l into ui/shadcn-rebuild; Rebuild the stylesheet from every template on the branch; Merge roadcount01bl into ui/shadcn-rebuild | ok |
| 78 | 151 | 7,357 | ui/vcat01, ui/vcat01m | **CANNOT SPLIT under 800**: commit `5cd62d3ac` alone is 3,906 lines in 5 files (app/data 3560, tests/test_vendor_catalogue.py 246); "Vendor catalogue: reviewed content for 28 products, tests for the review rule, i". Splitting it by file would break the commit's code-and-test pairing. |
| 79 | 152-153 | 568 | Rebuild the stylesheet from every template on the branch; Every organisation that has members gets an Administrator, and a gate  | ok |
| 80 | 154-158 | 379 | Removing or demoting the last Administrator is refused with a plain me; The new Administrator gate is listed in the gate table, and the member; Removing the only members of an organisation is allowed; the last Admi; Demoting an Administrator with another Ad... | ok |
| 81 | 159 | 4,854 | ui/acctmenu01k, ui/askcard01, ui/charter01c +3 more | **CANNOT SPLIT under 800**: commit `c773e4f8d` alone is 959 lines in 7 files (app/services 517, tests/test_vendor_detection.py 351); "Vendors found on the website, in the domain records and in what a person says, p". Splitting it by file would break the commit's code-and-test pairing. |
| 82 | 160-164 | 683 | ui/rbac01x, ui/sec02; Use shadcn macros for GitHub connector form inputs and button; Detect GitHub account type and read repositories for personal accounts; Add unit tests for personal account, organisation, and unknown account; ui/conn-user01 | ok |
| 83 | 165-167 | 165 | ui/smoke-imports01; qa: rebuilt stylesheet; ui/design-map-strategic01 | ok |
| 84 | 168 | 23,689 | ui/data-types01, ui/qa111-vendors, ui/shadcn-standard-2 +4 more | **CANNOT SPLIT under 800**: commit `649185a99` alone is 7,495 lines in 99 files (app/templates 6249, DESIGN.md 815); "Work in progress from the shadcn-standard session: the vendored library componen". Splitting it by file would break the commit's code-and-test pairing. |
| 85 | 169 | 1,145 | ui/prod-ai01 | SPLIT: 8 commits, largest 454; cut into at least 2 groups of consecutive commits (commit churn 1,171, net 1,145) |
| 86 | 170-173 | 632 | ui/design-map-dedupe01; ui/qa108-tints; ui/vendor-cost01; ui/spend-iso01 | ok |
| 87 | 174-177 | 531 | Merge dc1l into ui/shadcn-rebuild; ui/static-gates01; ui/data-type-grid01; ui/alert-contrast01 | ok |
| 88 | 178 | 1,004 | Merge vm1l into ui/shadcn-rebuild | **CANNOT SPLIT under 800**: commit `1662d1aba` alone is 967 lines in 7 files (tests/smoke 355, app/application_mgmt 308); "Vendor discovery resolves value streams and says why a search is empty". Splitting it by file would break the commit's code-and-test pairing. |
| 89 | 179-180 | 484 | ui/persona-default01; ui/diagexp01 | ok |
| 90 | 181 | 645 | ui/list-table-b11 | ok |
| 91 | 182-184 | 706 | ui/welcome01; ui/ui-contract01; ui/connform01, ui/signup02 | ok |
| 92 | 185 | 267 | ui/gap-record01 | ok |
| 93 | 186 | 1,473 | ui/github-app01 | **CANNOT SPLIT under 800**: commit `4a1c21ad0` alone is 1,059 lines in 11 files (tests/test_github_app.py 341, tests/smoke 337); "Connect GitHub in one click, through the Entelim GitHub App". Splitting it by file would break the commit's code-and-test pairing. |
| 94 | 187 | 335 | ui/chat-fix01 | ok |
| 95 | 188-190 | 644 | ui/submit02; Rebuild the stylesheet from every template on the branch; ui/kanbanfence01 | ok |
| 96 | 191-192 | 611 | ui/status01; ui/deliv-wp-null01 | ok |
| 97 | 193-194 | 438 | ui/agenticfence01; ui/rlsseed01 | ok |
| 98 | 195 | 1,137 | ui/arbfence03c | **CANNOT SPLIT under 800**: commit `69600a74a` alone is 1,137 lines in 10 files (tests/test_arb_write_fences.py 345, tests/smoke 342); "Fence the architecture review board to its organisation and require approvers fo". Splitting it by file would break the commit's code-and-test pairing. |
| 99 | 196 | 2 | ui/arbfence03e | ok |
| 100 | 197 | 1,590 | ui/onbchoices01e, ui/onbchoices01f | **CANNOT SPLIT under 800**: commit `a79dc6479` alone is 852 lines in 7 files (tests/test_onboarding_starter_data.py 446, app/modules 372); "Sign-up choices load starter capabilities and remove them again from Settings, o". Splitting it by file would break the commit's code-and-test pairing. |
| 101 | 198-200 | 325 | ui/matrix-spend01; ui/tables-retire01; ui/arbfence04, ui/arbfence04d | ok |
| 102 | 201 | 1,112 | ui/chat-whatif01, ui/chat-whatif01d, ui/chat-whatif01e +1 more | SPLIT: 10 commits, largest 340; cut into at least 2 groups of consecutive commits (commit churn 1,290, net 1,112) |
| 103 | 202 | 706 | ui/deploy-zerodown01, ui/deploy-zerodown02, ui/deploy-zerodown03 +1 more | ok |
| 104 | 203-205 | 524 | ui/linetests01; ui/sampleremove01c, ui/sampleremove01d; Merge dl1l into ui/shadcn-rebuild | ok |
| 105 | 206-208 | 765 | Merge rl1l into ui/shadcn-rebuild; Merge sf1l into ui/shadcn-rebuild; ui/deliv-downgrade01 | ok |
| 106 | 209-211 | 465 | ui/linetests02; ui/vsgrid01; Rebuild the stylesheet from every template on the branch | ok |
| 107 | 212 | 864 | Merge rc1l into ui/shadcn-rebuild | **CANNOT SPLIT under 800**: commit `561589817` alone is 864 lines in 11 files (tests/smoke 455, app/templates 153); "A RACI cell refuses another organisation capability". Splitting it by file would break the commit's code-and-test pairing. |
| 108 | 213 | 6,036 | ui/rc-w1-01s | **CANNOT SPLIT under 800**: commit `6151be7c6` alone is 6,033 lines in 107 files (tests/smoke 1986, app/templates 1142); "Wave 1 release candidate: trusted first answers, one impact page, plain error an". Splitting it by file would break the commit's code-and-test pairing. |
| 109 | 214-215 | 741 | ui/arbcomplete01, ui/arbcomplete02, ui/arbcomplete03 +2 more; ui/startup-journeys01, ui/startup-journeys02 | ok |
| 110 | 216 | 524 | ui/providx01, ui/providx01b | ok |
| 111 | 217-219 | 479 | ui/shadcss01, ui/shadcss01b; Rebuild the stylesheet from every template on the branch; ui/linetests03 | ok |
| 112 | 220 | 829 | ui/tierfix01 | **CANNOT SPLIT under 800**: commit `50ed51a35` alone is 829 lines in 6 files (app/templates 827, verification_baseline.json 2); "Retire five solution templates nothing renders, so the Replace-component page co". Splitting it by file would break the commit's code-and-test pairing. |
| 113 | 221-223 | 745 | Rebuild the stylesheet from every template on the branch; ui/adm-audit01, ui/adm-audit02, ui/adm-audit03 +1 more; ui/shadcss01c | ok |
| 114 | 224-225 | 729 | ui/arbexc01, ui/arbexc02, ui/arbexc03 +1 more; ui/seedroles01 | ok |
| 115 | 226 | 265 | ui/syncfence01 | ok |
| 116 | 227 | 871 | ui/onbcanvas01c-land | **CANNOT SPLIT under 800**: commit `732f6fc94` alone is 871 lines in 15 files (tests/test_signup_canvases_and_frameworks.py 249, app/modules 201); "People choose canvases and frameworks at sign-up and each choice is loaded into ". Splitting it by file would break the commit's code-and-test pairing. |
| 117 | 228-229 | 236 | ui/tierfix02; ui/chartrls01-land | ok |
| 118 | 230 | 702 | ui/roleactions01 | ok |
| 119 | 231-237 | 797 | ui/sjlow03-land; ui/orgadmin-fixtures02-land; ui/signupred01-land; ui/statuspub03-land; ui/linered04-land; ui/linered02d-land; Rebuild the stylesheet from every template on the branch | ok |
| 120 | 238 | 1,338 | ui/openfair01c-land | **CANNOT SPLIT under 800**: commit `2a1cc14eb` alone is 1,338 lines in 16 files (tests/test_open_fair_loss.py 248, app/services 245); "A risk shows its likely yearly loss and range, worked out by the Open FAIR metho". Splitting it by file would break the commit's code-and-test pairing. |
| 121 | 239-240 | 403 | ui/genomeans01-land; ui/firstans04-land | ok |
| 122 | 241 | 1,356 | ui/vpc05-land | **CANNOT SPLIT under 800**: commit `0d5bc1605` alone is 1,356 lines in 17 files (tests/smoke 630, tests/test_value_proposition_canvas.py 230); "The value proposition canvas holds five entries per box with every Add button in". Splitting it by file would break the commit's code-and-test pairing. |
| 123 | 242-243 | 431 | Rebuild the stylesheet from every template on the branch; ui/linered03d-land | ok |
| 124 | 244 | 932 | ui/riskreg05-land | **CANNOT SPLIT under 800**: commit `36404c1b2` alone is 932 lines in 32 files (tests/smoke 342, tests/test_raid_log.py 185); "The risk register ranks risks by exposure and resolves them in place, with error". Splitting it by file would break the commit's code-and-test pairing. |
| 125 | 245 | 329 | ui/firstans06-land | ok |
| 126 | 246 | 12,384 | ui/wave01w-land | **CANNOT SPLIT under 800**: commit `e773415f1` alone is 12,384 lines in 162 files (app/release_waves 9664, tests/smoke 890); "Wave 1 is a release a person can switch on: every route has its wave, closed fea". Splitting it by file would break the commit's code-and-test pairing. |
| 127 | 247-249 | 61 | Rebuild the stylesheet from every template on the branch; ui/lows02-land; ui/linered05-land | ok |
| 128 | 250 | 3,672 | ui/bpmn13-land | **CANNOT SPLIT under 800**: commit `2b5510e46` alone is 3,672 lines in 26 files (tests/smoke 897, app/modules 808); "Business processes open in wave 1: the process list, record, diagram and flow pa". Splitting it by file would break the commit's code-and-test pairing. |
| 129 | 251 | 2 | Rebuild the stylesheet from every template on the branch | ok |
| 130 | 252 | 2,758 | ui/mfagrace01k-land2 | **CANNOT SPLIT under 800**: commit `559a9021c` alone is 2,758 lines in 49 files (tests/test_mfa_first_week.py 861, tests/smoke 595); "An administrator signing in through single sign-on always gets the two-factor st". Splitting it by file would break the commit's code-and-test pairing. |
| 131 | 253-254 | 657 | ui/acc6h2-land; Rebuild the stylesheet from every template on the branch | ok |
| 132 | 255 | 2,454 | ui/acc6a2-land | **CANNOT SPLIT under 800**: commit `7d1ce2c5a` alone is 2,454 lines in 15 files (app/services 795, app/modules 694); "One compliance answer: every compliance screen reads the same controls through o". Splitting it by file would break the commit's code-and-test pairing. |
| 133 | 256 | 3,889 | ui/dmn01g-land | **CANNOT SPLIT under 800**: commit `21bb1463c` alone is 3,889 lines in 32 files (app/modules 1183, tests/fixtures 975); "Decision tables: an organisation records its decision rules and sees which eleme". Splitting it by file would break the commit's code-and-test pairing. |
| 134 | 257 | 2,153 | ui/rec05d-land | **CANNOT SPLIT under 800**: commit `24feacc91` alone is 2,153 lines in 38 files (tests/smoke 844, scripts/capture 715); "A new organisation starts with a working example, and each first step shows how ". Splitting it by file would break the commit's code-and-test pairing. |
| 135 | 258 | 2 | Rebuild the stylesheet from every template on the branch | ok |
| 136 | 259 | 4,048 | ui/limits01q-land | **CANNOT SPLIT under 800**: commit `6e663c61f` alone is 4,048 lines in 46 files (tests/smoke 827, tests/test_rate_limits.py 613); "Requests and sign-ups are rate limited per address, and an administrator can den". Splitting it by file would break the commit's code-and-test pairing. |
| 137 | 260-263 | 466 | Rebuild the stylesheet from every template on the branch; ui/dmapfix01-land; ui/shellgate04-land; Rebuild the stylesheet from every template on the branch | ok |
| 138 | 264 | 1,865 | ui/acc6e2-land | **CANNOT SPLIT under 800**: commit `953eae68b` alone is 1,865 lines in 20 files (app/templates 821, app/modules 301); "Every risk names the elements, applications and programmes it touches, with its ". Splitting it by file would break the commit's code-and-test pairing. |
| 139 | 265-268 | 692 | Rebuild the stylesheet from every template on the branch; ui/isoconsol01-land; ui/linered06-land; Rebuild the stylesheet from every template on the branch | ok |
| 140 | 269-270 | 360 | ui/acc6j-land; Rebuild the stylesheet from every template on the branch | ok |
| 141 | 271 | 2,594 | ui/catfull07-land | **CANNOT SPLIT under 800**: commit `ac991abd8` alone is 2,594 lines in 39 files (app/services 841, tests/smoke 610); "The full compliance catalogue links requirements to applications through the one". Splitting it by file would break the commit's code-and-test pairing. |
| 142 | 272 | 2 | Rebuild the stylesheet from every template on the branch | ok |
| 143 | 273 | 1,170 | ui/acc6f4-land | **CANNOT SPLIT under 800**: commit `3040435af` alone is 1,170 lines in 21 files (tests/smoke 403, app/modules 352); "An import becomes an application on every screen once its owner is named, and a ". Splitting it by file would break the commit's code-and-test pairing. |
| 144 | 274-280 | 44 | Rebuild the stylesheet from every template on the branch; ui/dmn01h-land; Rebuild the stylesheet from every template on the branch; ui/linered07-land; Rebuild the stylesheet from every template on the branch; ui/disabledaction01-land; Rebuild the stylesheet... | ok |
| 145 | 281-282 | 761 | ui/acc6g6-land; Rebuild the stylesheet from every template on the branch | ok |
| 146 | 283-286 | 579 | ui/riskband02-land; Rebuild the stylesheet from every template on the branch; ui/robots02-land; Rebuild the stylesheet from every template on the branch | ok |
| 147 | 287-288 | 523 | ui/lowsvis01-land; Rebuild the stylesheet from every template on the branch | ok |
| 148 | 289-292 | 616 | ui/lowstest01-land; Rebuild the stylesheet from every template on the branch; ui/scenariobtn02-land; Rebuild the stylesheet from every template on the branch | ok |
| 149 | 293 | 210 | ui/blockmark02-land | ok |
| 150 | 294 | 1,499 | ui/acc6i4-land | **CANNOT SPLIT under 800**: commit `c71ac96a9` alone is 1,501 lines in 28 files (tests/smoke 518, app/services 388); "Every result says where it came from, and a filtered list says what it is filter". Splitting it by file would break the commit's code-and-test pairing. |
| 151 | 295 | 2 | Rebuild the stylesheet from every template on the branch | ok |
| 152 | 296 | 2,345 | ui/signupbot04-land | **CANNOT SPLIT under 800**: commit `daa4deb46` alone is 2,347 lines in 28 files (tests/test_signup_holding_organisation.py 473, tests/smoke 344); "Sign-up refuses scripts, and an account waits for its confirmation before it has". Splitting it by file would break the commit's code-and-test pairing. |
| 153 | 297-299 | 122 | Rebuild the stylesheet from every template on the branch; ui/linered08-land; Rebuild the stylesheet from every template on the branch | ok |
| 154 | 300 | 2,786 | ui/acc6d6-land | **CANNOT SPLIT under 800**: commit `f13bba221` alone is 2,786 lines in 41 files (app/modules 888, tests/smoke 705); "The capability roadmap's gaps are one register, a backlog requirement made from ". Splitting it by file would break the commit's code-and-test pairing. |
| 155 | 301-303 | 753 | Rebuild the stylesheet from every template on the branch; ui/ganttone05-land; Rebuild the stylesheet from every template on the branch | ok |
| 156 | 304 | 2,393 | ui/acc6b7-land | **CANNOT SPLIT under 800**: commit `e0eb5330c` alone is 2,393 lines in 30 files (tests/smoke 789, app/templates 571); "Investment figures are never invented: missing estimates read in words, and a sc". Splitting it by file would break the commit's code-and-test pairing. |
| 157 | 305-307 | 133 | Rebuild the stylesheet from every template on the branch; ui/hotfixport01-land; Rebuild the stylesheet from every template on the branch | ok |
| 158 | 308 | 2,047 | ui/zerofallback03-land | **CANNOT SPLIT under 800**: commit `3703fc8b2` alone is 2,047 lines in 121 files (app/static 537, app/templates 465); "No score, percentage or money figure falls back to an invented zero, and a ratch". Splitting it by file would break the commit's code-and-test pairing. |
| 159 | 309-313 | 529 | Rebuild the stylesheet from every template on the branch; ui/linered09b-land; Rebuild the stylesheet from every template on the branch; ui/contractsadmin02-land; Rebuild the stylesheet from every template on the branch | ok |
| 160 | 314 | 1,013 | ui/connfmt05-land | **CANNOT SPLIT under 800**: commit `6e7005f18` alone is 1,013 lines in 12 files (tests/smoke 535, app/templates 158); "A connector that has never synced says so and links to where its sync runs". Splitting it by file would break the commit's code-and-test pairing. |
| 161 | 315-324 | 783 | Rebuild the stylesheet from every template on the branch; ui/zerofallback05-land; Rebuild the stylesheet from every template on the branch; ui/linered10-land; Rebuild the stylesheet from every template on the branch; The Archi export format is named by the ... | ok |
| 162 | 325 | 4,211 | ui/acc6c, ui/acc6c10, ui/acc6c11 +12 more | SPLIT: 41 commits, largest 463; cut into at least 6 groups of consecutive commits (commit churn 4,708, net 4,211) |
| 163 | 326-331 | 790 | Close the drawer through the modal manager on every path; Parse the Archi export in both journeys and repair the composer export; ui/linered11c, ui/linered12, ui/linered12b +1 more; ui/iso04, ui/iso04b; ui/iso05; ui/linered13, ui/linered13b | ok |
| 164 | 332-333 | 319 | ui/linered18; ui/capmap01, ui/capmap01-land | ok |
| 165 | 334-335 | 683 | ui/vendorline01, ui/vendorline02, ui/vendorline03; ui/mobile01 | ok |
| 166 | 336-337 | 176 | ui/navreq01, ui/navreq01b, ui/navreq01c +1 more; Rebuild the stylesheet from every template on the branch | ok |
| 167 | 338 | 638 | ui/pricingupload01, ui/pricingupload02, ui/pricingupload03 +1 more | ok |
| 168 | 339 | 268 | ui/capmap02, ui/capmap02b | ok |
| 169 | 340 | 954 | ui/iso06, ui/iso06b, ui/iso06c +2 more | SPLIT: 6 commits, largest 481; cut into at least 2 groups of consecutive commits (commit churn 992, net 954) |
| 170 | 341-344 | 653 | ui/mobile03, ui/mobile03b; Rebuild the stylesheet from every template on the branch; ui/iso07; ui/phonegrid01k | ok |
| 171 | 345-347 | 229 | Change requests, ARB dashboard and diagram import use the allowed desi; A raised change request is listed, counted as open and opens from the ; ui/phonegrid01k2 | ok |
| 172 | 348 | 1,909 | ui/jrn01c, ui/jrn01dk, ui/jrn01dk2 +3 more | SPLIT: 18 commits, largest 506; cut into at least 3 groups of consecutive commits (commit churn 2,071, net 1,909) |
| 173 | 349 | 133 | Change requests can be narrowed by status again, and the table lines u | ok |
| 174 | 350 | 811 | ui/adminshell01k, ui/adminshell01k2, ui/adminshell01k3 +3 more | SPLIT: 9 commits, largest 229; cut into at least 2 groups of consecutive commits (commit churn 825, net 811) |
| 175 | 351 | 2,402 | ui/aifix01, ui/llmds01, ui/llmds03 +5 more | **CANNOT SPLIT under 800**: commit `28015b870` alone is 897 lines in 15 files (tests/test_llm_platform_gate.py 462, app/modules 396); "Every call on the platform's key passes the ceiling and is written to the ledger". Splitting it by file would break the commit's code-and-test pairing. |
| 176 | 352 | 1,142 | ui/techcost01, ui/techcost02 | **CANNOT SPLIT under 800**: commit `9d4bc871c` alone is 846 lines in 11 files (tests/smoke 292, app/services 229); "A cost recorded on a technology is shared across the applications it serves". Splitting it by file would break the commit's code-and-test pairing. |
| 177 | 353-354 | 271 | ui/adminlow01, ui/adminlow02q; Rebuild the stylesheet from every template on the branch | ok |
| 178 | 355 | 3,747 | ui/stagetime01, ui/stagetime01b, ui/stagetime01c +3 more | **CANNOT SPLIT under 800**: commit `66b5898d2` alone is 2,894 lines in 8 files (tests/fixtures 2053, app/modules 410); "Value stream stages show how long they really take, measured from Jira". Splitting it by file would break the commit's code-and-test pairing. |
| 179 | 356-357 | 721 | ui/brand01p, ui/brand02; ui/acc7compp | ok |
| 180 | 358 | 553 | ui/acc7miscp | ok |
| 181 | 359 | 1,407 | ui/acc7opp2, ui/acc7oppp | SPLIT: 5 commits, largest 415; cut into at least 2 groups of consecutive commits (commit churn 1,451, net 1,407) |
| 182 | 360-361 | 720 | ui/acc7rec2, ui/acc7recp; Rebuild the stylesheet from every template on the branch | ok |
| 183 | 362-364 | 748 | ui/acc7ans2, ui/acc7ansp; ui/acc7inv2, ui/acc7invp; Rebuild the stylesheet from every template on the branch | ok |
| 184 | 365 | 167 | ui/brand03, ui/brand04 | ok |
| 185 | 366 | 1,325 | ui/modland01p, ui/modland02, ui/modland03 | SPLIT: 9 commits, largest 650; cut into at least 2 groups of consecutive commits (commit churn 1,367, net 1,325) |
| 186 | 367 | 420 | ui/acc7blog2, ui/acc7blogp | ok |
| 187 | 368 | 1,289 | ui/modrec01p, ui/modrec02 | SPLIT: 5 commits, largest 685; cut into at least 3 groups of consecutive commits (commit churn 2,131, net 1,289) |
| 188 | 369-370 | 442 | Backlog scores are worked out from recorded inputs, and say so when in; ui/acc8misc | ok |
| 189 | 371-372 | 441 | ui/acc8misc2; ui/acc8misc3 | ok |
| 190 | 373 | 5,018 | ui/acc7inv3, ui/acc7sim2, ui/acc7sim3 +21 more | **CANNOT SPLIT under 800**: commit `f52260ae4` alone is 900 lines in 11 files (app/modules 346, tests/smoke 304); "A signed-in person can try a change on a copy of the model at /simulations". Splitting it by file would break the commit's code-and-test pairing. |
| 191 | 374-377 | 388 | Backlog scores can be cleared, the under-review card states the full c; ui/acc8misc4; Rebuild the stylesheet from every template on the branch; ui/site14 | ok |
| 192 | 378 | 590 | ui/acc9cmp, ui/acc9cmp2, ui/acc9cmp3 +2 more | ok |
| 193 | 379 | 566 | ui/acc9src, ui/acc9src2, ui/acc9src3 +2 more | ok |
| 194 | 380 | 2,563 | ui/acc8sim, ui/acc8sim10, ui/acc8sim11 +8 more | SPLIT: 25 commits, largest 401; cut into at least 4 groups of consecutive commits (commit churn 3,007, net 2,563) |
| 195 | 381 | 2,229 | ui/share01, ui/share03, ui/share04 +2 more | SPLIT: 21 commits, largest 749; cut into at least 4 groups of consecutive commits (commit churn 2,695, net 2,229) |
| 196 | 382 | 297 | ui/linered19 | ok |
| 197 | 383 | 6,025 | ui/acc9gap, ui/acc9gap10, ui/acc9gap11 +10 more | SPLIT: 40 commits, largest 585; cut into at least 9 groups of consecutive commits (commit churn 6,545, net 6,025) |
| 198 | 384-385 | 372 | ui/docdelete01; ui/docdelete02 | ok |
| 199 | 386 | 6,488 | ui/ckeditorrm01, ui/compview02, ui/llmds02 +7 more | **CANNOT SPLIT under 800**: commit `ea4d247ef` alone is 1,673 lines in 28 files (app/static 1579, app/templates 80); "Remove vendored CKEditor 4.5.4 and unused render_inline_editor macro; fix packag". Splitting it by file would break the commit's code-and-test pairing. |
| 200 | 387 | 68 | ui/docdelete03 | ok |
| 201 | 388 | 1,615 | ui/modelgraph03 | **CANNOT SPLIT under 800**: commit `463b93802` alone is 1,056 lines in 8 files (app/static 617, tests/test_model_map.py 168); "The impact graph page gains a whole-model mode: every element of the organisatio". Splitting it by file would break the commit's code-and-test pairing. |
| 202 | 389 | 2 | Rebuild the stylesheet from every template on the branch | ok |
| 203 | 390 | 4,469 | ui/appedit01, ui/appedit06 | **CANNOT SPLIT under 800**: commit `f2cc0cd92` alone is 1,528 lines in 25 files (app/modules 771, tests/test_application_status_model.py 551); "The application model refuses any status that is not on the one list, every writ". Splitting it by file would break the commit's code-and-test pairing. |
| 204 | 391 | 457 | ui/share07 | ok |
| 205 | 392-393 | 682 | ui/sysmlpage03, ui/sysmlpage04; ui/onboard06 | ok |
| 206 | 394-395 | 312 | ui/proddiag02, ui/proddiag03; ui/tidy01c | ok |
| 207 | 396 | 1,725 | ui/oefedit01, ui/oefedit03, ui/oefedit05 | SPLIT: 13 commits, largest 374; cut into at least 3 groups of consecutive commits (commit churn 1,897, net 1,725) |
| 208 | 397 | 955 | ui/prodscan02 | SPLIT: 2 commits, largest 642; cut into at least 2 groups of consecutive commits (commit churn 955, net 955) |
| 209 | 398 | 7,242 | ui/napp06, ui/napp08 | **CANNOT SPLIT under 800**: commit `a4cf5a389` alone is 2,155 lines in 19 files (app/modules 1463, tests/test_change_review.py 498); "A change the assistant is asked for is checked, reviewed by another model and ap". Splitting it by file would break the commit's code-and-test pairing. |
| 210 | 399-402 | 725 | ui/comptrack02; Rebuild the stylesheet from every template on the branch; ui/reusetest01; ui/chatnv01 | ok |
| 211 | 403 | 1,417 | ui/deadend01, ui/deadend08 | SPLIT: 11 commits, largest 297; cut into at least 3 groups of consecutive commits (commit churn 1,629, net 1,417) |
| 212 | 404 | 1,238 | ui/acc8sim13 | SPLIT: 11 commits, largest 347; cut into at least 2 groups of consecutive commits (commit churn 1,332, net 1,238) |
| 213 | 405 | 945 | ui/modellinks01 | SPLIT: 3 commits, largest 737; cut into at least 2 groups of consecutive commits (commit churn 951, net 945) |
| 214 | 406 | 2,755 | ui/firstanswer01, ui/firstanswer06, ui/firstanswer07 | SPLIT: 15 commits, largest 426; cut into at least 4 groups of consecutive commits (commit churn 2,981, net 2,755) |
| 215 | 407-409 | 624 | Rebuild the stylesheet from every template on the branch; ui/wpa11y01; ui/samplerm01, ui/samplerm02 | ok |
| 216 | 410-411 | 793 | ui/walkfix03, ui/walkfix04; Rebuild the stylesheet from every template on the branch | ok |
| 217 | 412 | 376 | ui/applows01 | ok |
| 218 | 413 | 679 | ui/figures07 | ok |
| 219 | 414 | 814 | ui/invest01, ui/invest02, ui/invest03 | SPLIT: 6 commits, largest 281; cut into at least 2 groups of consecutive commits (commit churn 830, net 814) |
| 220 | 415 | 218 | ui/costgate01 | ok |
| 221 | 416 | 766 | ui/chatroute01, ui/chatroute02 | ok |
| 222 | 417-420 | 763 | ui/ctrl01; ui/comptrack03; A typed question about what the estate runs on is answered in words, a; ui/mcpsrcdesign01, ui/phoneanswer01, ui/seedfix01 | ok |
| 223 | 421-423 | 547 | The chat's list of applications counts only those in use and shows wha; Asked who owns an application, the chat answers in one sentence linkin; A person's walk through the chat's application answers is checked as a | ok |
| 224 | 424 | 6,119 | ui/chatanswer01, ui/consolopp01, ui/consolopp02 +12 more | **CANNOT SPLIT under 800**: commit `f695a59cc` alone is 2,032 lines in 17 files (scripts/sysml 1068, model/as-built 285); "The application Overview edit is modelled in SysML v2, with checks that report a". Splitting it by file would break the commit's code-and-test pairing. |
| 225 | 425-426 | 628 | ui/comptrack04, ui/costrule01, ui/linered20; The chat's applications answer no longer calls an unpromoted repositor | ok |
| 226 | 427 | 648 | ui/backlogscore01, ui/backlogscore01b, ui/chatanswer02 +1 more | ok |
| 227 | 428 | 12,346 | ui/aichatapp04, ui/aichatapp05, ui/aichatapp06 +36 more | SPLIT: 86 commits, largest 669; cut into at least 17 groups of consecutive commits (commit churn 13,308, net 12,346) |
| 228 | 429 | 3,065 | ui/chatanswer02m, ui/connown01, ui/connown02 +6 more | SPLIT: 17 commits, largest 593; cut into at least 4 groups of consecutive commits (commit churn 3,153, net 3,065) |
| 229 | 430-432 | 720 | ui/portfig01; Fence element relationship and impact graph walks to the element's org; ui/isoprod01, ui/mcpsrc00b, ui/mcpsrc00bm | ok |
| 230 | 433-435 | 301 | Add tests for D1, D2, D3: cross-org relationship far-end fence; Fence D1, D2, D3 far-end reads to the element's organisation; Strengthen D5 test: add same-org related element positive control | ok |
| 231 | 436 | 5,567 | ui/img01, ui/img01b, ui/img01c +15 more | SPLIT: 80 commits, largest 679; cut into at least 8 groups of consecutive commits (commit churn 6,349, net 5,567) |
| 232 | 437-438 | 497 | Merge anioko/ui/shadcn-rebuild into ui/isoprod01b; Fix DUP-1: Use shared fence function for relationship far-end filterin | ok |
| 233 | 439 | 3,814 | ui/deadws01, ui/figures01, ui/figures05 +6 more | **CANNOT SPLIT under 800**: commit `02ca692a2` alone is 1,087 lines in 6 files (app/services 1052, tests/test_count_cards_count_what_they_say.py 22); "The served roadmap summary and dependency graph count a completed gap as closed ". Splitting it by file would break the commit's code-and-test pairing. |
| 234 | 440 | 5,268 | ui/capcat01, ui/chatwait05, ui/chatwait06 +10 more | **CANNOT SPLIT under 800**: commit `99920c2c5` alone is 905 lines in 17 files (tests/smoke 251, app/modules 242); "Every chat request ends by its budget on every provider path, and Retry reads ea". Splitting it by file would break the commit's code-and-test pairing. |
| 235 | 441-445 | 252 | Element detail answers success: true again and its tests assert it; Element page relationship list test fails when the reader returns noth; Relationships listing reads the same table the line already did, so no; Another organisation's element id answers not... | ok |
| 236 | 446 | 2,693 | ui/accrun09, ui/aichatapp07, ui/aichatapp08 +16 more | **CANNOT SPLIT under 800**: commit `4551fa16e` alone is 871 lines in 50 files (app/templates 627, tests/test_no_duplicate_breadcrumb.py 74); "Remove duplicate block breadcrumbs from pages that get a shell-rendered trail". Splitting it by file would break the commit's code-and-test pairing. |
| 237 | 447 | 172 | ui/chatref01 | ok |
| 238 | 448 | 1,814 | ui/caproad01, ui/caproad02, ui/caproad03 +3 more | SPLIT: 22 commits, largest 355; cut into at least 3 groups of consecutive commits (commit churn 2,138, net 1,814) |
| 239 | 449-451 | 334 | Static gates judge a branch against the line it merges into and count ; ui/linestatic01; ui/billenv01 | ok |
| 240 | 452 | 1,295 | ui/riskstore01 | SPLIT: 11 commits, largest 483; cut into at least 2 groups of consecutive commits (commit churn 1,309, net 1,295) |
| 241 | 453 | 31 | ui/a11ylink02 | ok |
| 242 | 454 | 780 | ui/applink01 | ok |
| 243 | 455 | 431 | ui/chaterr01 | ok |
| 244 | 456 | 30,891 | ui/acadsign01 | **CANNOT SPLIT under 800**: commit `9e4ed67ad` alone is 30,089 lines in 4 files (app/data 29985, app/services 64); "Match an email address to a university or college from a shipped list". Splitting it by file would break the commit's code-and-test pairing. |
| 245 | 457 | 2,436 | ui/viewerapi03, ui/viewerapi04m, ui/viewerapi04n +1 more | **CANNOT SPLIT under 800**: commit `406c49f51` alone is 1,047 lines in 17 files (tests/test_viewer_cannot_write_anywhere.py 553, app/_bootstrap 268); "A person who may not change the model is refused every write route, inside or ou". Splitting it by file would break the commit's code-and-test pairing. |
| 246 | 458-459 | 391 | ui/sampleans01; ui/offerjob01 | ok |
| 247 | 460 | 1,225 | ui/canvasone01 | SPLIT: 9 commits, largest 616; cut into at least 2 groups of consecutive commits (commit churn 1,261, net 1,225) |
| 248 | 461 | 764 | ui/ownsuggest01 | ok |
| 249 | 462 | 4,524 | ui/costview04, ui/costview05, ui/costview07 +1 more | SPLIT: 39 commits, largest 682; cut into at least 7 groups of consecutive commits (commit churn 5,041, net 4,524) |
| 250 | 463 | 478 | ui/derive01 | ok |
| 251 | 464 | 750 | ui/chatroute03 | ok |
| 252 | 465 | 4,241 | ui/socialsign01 | **CANNOT SPLIT under 800**: commit `2c097168d` alone is 1,442 lines in 12 files (tests/test_sso_noauth_email_claim_fix.py 465, app/modules 426); "Remove the old Azure and Okta platform sign-in routes so one platform sign-in cl". Splitting it by file would break the commit's code-and-test pairing. |
| 253 | 466 | 261 | ui/typeowner01 | ok |
| 254 | 467 | 945 | ui/gapstore01c | SPLIT: 8 commits, largest 331; cut into at least 2 groups of consecutive commits (commit churn 1,085, net 945) |
| 255 | 468-469 | 463 | ui/planusage01; ui/wavemap02 | ok |
| 256 | 470 | 868 | ui/sitetech01, ui/sitetech02 | SPLIT: 10 commits, largest 270; cut into at least 2 groups of consecutive commits (commit churn 1,234, net 868) |
| 257 | 471-473 | 297 | ui/canvasfu01; ui/gapindex01; ui/chatref02 | ok |
| 258 | 474 | 1,409 | ui/wpedit01, ui/wpedit02 | SPLIT: 23 commits, largest 579; cut into at least 4 groups of consecutive commits (commit churn 2,661, net 1,409) |
| 259 | 475-476 | 796 | ui/designmap01; ui/chatfacts01 | ok |
| 260 | 477-479 | 773 | ui/authpages01; Rebuild the stylesheet from every template on the branch; ui/langbase01 | ok |
| 261 | 480 | 647 | ui/chatwords01 | ok |
| 262 | 481 | 302 | ui/mcpinit01 | ok |
| 263 | 482-483 | 790 | ui/riskmap01; ui/linered29 | ok |
| 264 | 484 | 435 | ui/prodjoin01 | ok |
| 265 | 485 | 997 | ui/isoprod02, ui/isoprod03 | SPLIT: 14 commits, largest 451; cut into at least 2 groups of consecutive commits (commit churn 1,381, net 997) |
| 266 | 486-487 | 346 | ui/darktab01; ui/socialsign02 | ok |
| 267 | 488-489 | 691 | ui/vsedit01; ui/relmatrix01 | ok |
| 268 | 490-492 | 789 | ui/bmcdraft01; ui/linered33; ui/linered28 | ok |
| 269 | 493-495 | 770 | ui/linered31; ui/loadrender01; ui/linegreen01 | ok |
| 270 | 496 | 50 | ui/typeowner02 | ok |
| 271 | 497 | 3,857 | release/main-catchup-f85a3e12e, ui/capsupport01 | **CANNOT SPLIT under 800**: commit `bddfdc9cb` alone is 1,082 lines in 30 files (app/application_mgmt 224, app/modules 224); "Support recorded on an element page, an application page or in the chat shows ev". Splitting it by file would break the commit's code-and-test pairing. |
| 272 | 498 | 1,436 | ui/moneypage01 | SPLIT: 9 commits, largest 706; cut into at least 2 groups of consecutive commits (commit churn 1,477, net 1,436) |
| 273 | 499-502 | 557 | Rebuild the stylesheet from every template on the branch; The two migration lines meet again after lmoneypage01b; ui/settingsowner01; ui/impactonce01 | ok |
| 274 | 503-504 | 639 | ui/chatcredit01; ui/linered34 | ok |
| 275 | 505 | 1,193 | ui/ownsuggest02, ui/ownsuggest03 | SPLIT: 10 commits, largest 424; cut into at least 2 groups of consecutive commits (commit churn 1,251, net 1,193) |
| 276 | 506 | 455 | ui/wpviewer01 | ok |
| 277 | 507 | 630 | ui/capfactsheet01r, ui/capgapsig01 | ok |
| 278 | 508 | 1,546 | ui/layercount01, ui/layercount02, ui/layercount03 +2 more | SPLIT: 14 commits, largest 580; cut into at least 3 groups of consecutive commits (commit churn 1,811, net 1,546) |
| 279 | 509 | 140 | ui/mcpfix01 | ok |
| 280 | 510 | 1,554 | ui/custzero01 | SPLIT: 4 commits, largest 793; cut into at least 3 groups of consecutive commits (commit churn 1,864, net 1,554) |
| 281 | 511-514 | 534 | ui/caproad07; ui/impactfence01; ui/l10walk01; Prove a first-provider timeout is answered by the next provider in the | ok |
| 282 | 515 | 1,870 | ui/banditnew02, ui/capwritefence01, ui/chatfailover01 +3 more | SPLIT: 20 commits, largest 337; cut into at least 3 groups of consecutive commits (commit churn 1,968, net 1,870) |
| 283 | 516 | 265 | ui/statussub01 | ok |
| 284 | 517-518 | 754 | ui/ghowner01; ui/signupmsg01 | ok |
| 285 | 519-525 | 782 | ui/capfence02; ui/mcpfix02; ui/linefix01; ui/designmap02; ui/axetags01; ui/leakfp01; ui/capgapunified01 | ok |
| 286 | 526-533 | 651 | ui/dashpipe01; ui/welcomesample01; Rebuild the stylesheet from every template on the branch; ui/authfix01; ui/seedsev01; ui/headred02; ui/aistub01; Settings carries its platform administrator guard as a decorator again | ok |
| 287 | 534-538 | 674 | ui/adminset01, ui/brokensurf01, ui/crumbgen01 +4 more; ui/linered40; release/line-to-main, ui/ciaxe01; ui/crumb02; ui/linered42 | ok |
| 288 | 539-542 | 619 | ui/gapfence01; ui/linered41; ui/linered44; ui/modellinks03 | ok |
| 289 | 543-544 | 784 | ui/linered45; ui/newcomercite01 | ok |
| 290 | 545-546 | 670 | ui/linered46; ui/settle01a | ok |
| 291 | 547-553 | 713 | ui/orgadmin02; ui/linered47; ui/verifylink03; ui/linered48; ui/linered50; Privacy page and data agreement no longer claim data goes to DeepSeek/; Suppress 5 pre-existing bandit false positives (B608 constants+binds,  | ok |
| 292 | 554-556 | 682 | Match a GitHub code owner by any verified email, not primary email alo; Add evidence footer to transformation roadmap; reconcile gap-signal wo; feat/keyed-write-1-schema | ok |
| 293 | 557 | 779 | feat/keyed-write-2-auth-routes | ok |
| 294 | 558 | 356 | feat/keyed-write-3-tests | ok |
| 295 | 559 | 524 | feat/keyed-write-4-review-tests | ok |
| 296 | 560 | 539 | feat/keyed-write-5-gaps-links | ok |
| 297 | 561 | 396 | feat/keyed-write-6-org-setting | ok |
| 298 | 562 | 433 | fix/element-list-search-title | ok |

Caveats: 91 build-line merges come from branches whose ref no longer exists, so they are labelled by merge subject. Line counts are git's added plus deleted lines; a step's net diff can be smaller than the sum of its commits. A cherry-picked split of a step is not guaranteed to build or pass CI at each intermediate commit; each pull request needs its own test run.

### Table 4: the 69 steps that cannot be split under 800 lines

A step is one first-parent commit of the history `355a5c6c5..8c95ef14` (the numbering of Table 1 and Table 3). It cannot be split under 800 lines when one single non-merge commit in it changes more than 800 lines, excluding generated files. The table lists that commit. **Lines** is git added plus deleted lines (`git diff <commit>^1 <commit> --numstat`, generated files excluded). **Concern** is the commit subject, read from `git log`. Hashes are the first 9 characters; full hashes are in the evidence section.

| Step | PR # (Table 3) | Commit | Lines | Files | Concern |
|---|---|---|---|---|---|
| 4 | 4 | `1d6dd6fea` | 2,064 | 1 | Component substrate: four shadcn macros, Tier 1 token replacements, element detail plain labels, owner and provenance |
| 5 | 5 | `4934f8940` | 920 | 7 | Add SAFe Portfolio Kanban board (SAFE-3A) |
| 9 | 8 | `ec18e035b` | 931 | 13 | The twelve startup-path pages have a redesign spec with today's screen beside its reference |
| 10 | 9 | `271053327` | 1,746 | 28 | The twin map address opens the ArchiMate Composer on the same element |
| 14 | 13 | `9862988bf` | 1,832 | 10 | Rebuild the applications list from component macros |
| 22 | 15 | `f9716efb7` | 2,462 | 27 | T-site-05: build the navbar and footer from one registry, as decided |
| 36 | 23 | `fdf23bd2f` | 1,720 | 8 | The AI chat screen is rebuilt from the component macros in the form of the gallery chat block, and asking in it is proven by journeys |
| 38 | 25 | `a90e5a3a2` | 979 | 4 | Every page's row names the persona it serves and the components it may compose |
| 49 | 28 | `ca7cb36ba` | 940 | 3 | The design tracker filters pages by tier and confidence, shows each page's type and why, and lists the tier checks |
| 54 | 31 | `0de91bf53` | 1,763 | 5 | ADM board rebuilt as the TOGAF cycle: phase lanes, status groups, deliverable chips |
| 57 | 33 | `569f38808` | 1,550 | 11 | Every remaining journey drives the chat, and a test fails if any test drives the retired Ask address |
| 58 | 34 | `2eed5a404` | 905 | 6 | The solution's risk heat map is the right way up and plots every risk |
| 86 | 42 | `d3c1b118a` | 2,318 | 19 | The ArchiMate Composer shows the editor shell on the existing engine |
| 88 | 44 | `cad36b946` | 3,935 | 33 | Navigation v3: one sidebar for every role, read from one registry |
| 91 | 46 | `8041a1783` | 1,438 | 5 | The Changes and Model as of pages are built from the recorded changes |
| 96 | 49 | `cef5fc07a` | 9,665 | 25 | Vendor the flask-basecoat card, badge, button, item, table, select and chart components |
| 97 | 50 | `66c0bcb39` | 1,549 | 22 | The company's public footprint is read from twelve public sources and stored once with its source, link and date |
| 100 | 52 | `64744d746` | 1,730 | 5 | Migrate 5 enterprise templates to shadcn components |
| 102 | 54 | `237d2aee4` | 1,467 | 9 | A data domain opens as an entity relationship diagram that the data architect can edit |
| 119 | 60 | `8be0421a4` | 1,164 | 13 | Open Vendors on the vendors the organisation already names |
| 121 | 62 | `3fa734728` | 801 | 5 | Batch import and application edit: controls keep their sizes and icon insets; the review page reads the element fields the API sends, so names, layers and confidence show |
| 142 | 74 | `3727014cd` | 1,031 | 8 | Alerts: five rules reach the owners concerned in the bell |
| 143 | 75 | `35bd0c0e1` | 1,555 | 19 | Work in progress on cited genome slices in the chat and MCP, kept as left on 25 Oct |
| 151 | 78 | `5cd62d3ac` | 3,906 | 5 | Vendor catalogue: reviewed content for 28 products, tests for the review rule, isolation and the CTO journey |
| 159 | 81 | `c773e4f8d` | 959 | 7 | Vendors found on the website, in the domain records and in what a person says, proposed in the approvals inbox |
| 168 | 84 | `649185a99` | 7,495 | 99 | Work in progress from the shadcn-standard session: the vendored library components, the data table with pagination, the sidebar pages, the model fallback chains |
| 178 | 88 | `1662d1aba` | 967 | 7 | Vendor discovery resolves value streams and says why a search is empty |
| 186 | 93 | `4a1c21ad0` | 1,059 | 11 | Connect GitHub in one click, through the Entelim GitHub App |
| 195 | 98 | `69600a74a` | 1,137 | 10 | Fence the architecture review board to its organisation and require approvers for decisions |
| 197 | 100 | `a79dc6479` | 852 | 7 | Sign-up choices load starter capabilities and remove them again from Settings, one audited step per element |
| 212 | 107 | `561589817` | 864 | 11 | A RACI cell refuses another organisation capability |
| 213 | 108 | `6151be7c6` | 6,033 | 107 | Wave 1 release candidate: trusted first answers, one impact page, plain error and empty states, sample company fixes |
| 220 | 112 | `50ed51a35` | 829 | 6 | Retire five solution templates nothing renders, so the Replace-component page count falls to 383 |
| 227 | 116 | `732f6fc94` | 871 | 15 | People choose canvases and frameworks at sign-up and each choice is loaded into their model |
| 238 | 120 | `2a1cc14eb` | 1,338 | 16 | A risk shows its likely yearly loss and range, worked out by the Open FAIR method |
| 241 | 122 | `0d5bc1605` | 1,356 | 17 | The value proposition canvas holds five entries per box with every Add button in view, long names are kept whole up to 500 characters, and renaming works on both canvases |
| 244 | 124 | `36404c1b2` | 932 | 32 | The risk register ranks risks by exposure and resolves them in place, with error pages rendering the same in any test order |
| 246 | 126 | `e773415f1` | 12,384 | 162 | Wave 1 is a release a person can switch on: every route has its wave, closed features answer with their early-access page, and the early-access hub uses the library badge |
| 250 | 128 | `2b5510e46` | 3,672 | 26 | Business processes open in wave 1: the process list, record, diagram and flow pages are on the wave map, with a breadcrumb and List and Diagram links |
| 252 | 130 | `559a9021c` | 2,758 | 49 | An administrator signing in through single sign-on always gets the two-factor step, and connector saves reach their own checks instead of the set-up page |
| 255 | 132 | `7d1ce2c5a` | 2,454 | 15 | One compliance answer: every compliance screen reads the same controls through one writer |
| 256 | 133 | `21bb1463c` | 3,889 | 32 | Decision tables: an organisation records its decision rules and sees which elements each rule decides |
| 257 | 134 | `24feacc91` | 2,153 | 26 | A new organisation starts with a working example, and each first step shows how it is done |
| 259 | 136 | `6e663c61f` | 4,048 | 46 | Requests and sign-ups are rate limited per address, and an administrator can deny an address |
| 264 | 138 | `953eae68b` | 1,865 | 20 | Every risk names the elements, applications and programmes it touches, with its evidence beneath |
| 271 | 141 | `ac991abd8` | 2,594 | 39 | The full compliance catalogue links requirements to applications through the one compliance writer |
| 273 | 143 | `3040435af` | 1,170 | 21 | An import becomes an application on every screen once its owner is named, and a work package action opens the package |
| 294 | 150 | `c71ac96a9` | 1,501 | 28 | Every result says where it came from, and a filtered list says what it is filtered by |
| 296 | 152 | `daa4deb46` | 2,347 | 28 | Sign-up refuses scripts, and an account waits for its confirmation before it has a workspace |
| 300 | 154 | `f13bba221` | 2,786 | 41 | The capability roadmap's gaps are one register, a backlog requirement made from another record names it, and a viewer is told what their role may not change |
| 304 | 156 | `e0eb5330c` | 2,393 | 30 | Investment figures are never invented: missing estimates read in words, and a scenario with no linked risk is not ranked as risk-free |
| 308 | 158 | `3703fc8b2` | 2,047 | 121 | No score, percentage or money figure falls back to an invented zero, and a ratchet keeps it so |
| 314 | 160 | `6e7005f18` | 1,013 | 12 | A connector that has never synced says so and links to where its sync runs |
| 351 | 175 | `28015b870` | 897 | 15 | Every call on the platform's key passes the ceiling and is written to the ledger once |
| 352 | 176 | `9d4bc871c` | 846 | 11 | A cost recorded on a technology is shared across the applications it serves |
| 355 | 178 | `66b5898d2` | 2,894 | 8 | Value stream stages show how long they really take, measured from Jira |
| 373 | 190 | `f52260ae4` | 900 | 11 | A signed-in person can try a change on a copy of the model at /simulations |
| 386 | 199 | `ea4d247ef` | 1,673 | 28 | Remove vendored CKEditor 4.5.4 and unused render_inline_editor macro; fix package.json license to AGPL-3.0-only |
| 388 | 201 | `463b93802` | 1,056 | 8 | The impact graph page gains a whole-model mode: every element of the organisation drawn as one force graph |
| 390 | 203 | `f2cc0cd92` | 1,528 | 25 | The application model refuses any status that is not on the one list, every writer says so with the same sentence, and a file import refuses one row instead of the whole file |
| 398 | 209 | `a4cf5a389` | 2,155 | 19 | A change the assistant is asked for is checked, reviewed by another model and applied or declined in the same turn |
| 424 | 224 | `f695a59cc` | 2,032 | 17 | The application Overview edit is modelled in SysML v2, with checks that report a second save route, three lists of statuses, an unproven requirement and a Save wired to the wrong route, and a check that refuses two briefs changing the same element |
| 439 | 233 | `02ca692a2` | 1,087 | 6 | The served roadmap summary and dependency graph count a completed gap as closed and a gap with no status as open, from the register's own query, and the unserved copy of the roadmap builder is removed (the workflow engine now uses the served one) |
| 440 | 234 | `99920c2c5` | 905 | 17 | Every chat request ends by its budget on every provider path, and Retry reads each change's real state from the approval record |
| 446 | 236 | `4551fa16e` | 871 | 50 | Remove duplicate block breadcrumbs from pages that get a shell-rendered trail |
| 456 | 244 | `9e4ed67ad` | 30,089 | 4 | Match an email address to a university or college from a shipped list |
| 457 | 245 | `406c49f51` | 1,047 | 17 | A person who may not change the model is refused every write route, inside or outside the API, and the assistant asks the same rule |
| 465 | 252 | `2c097168d` | 1,442 | 12 | Remove the old Azure and Okta platform sign-in routes so one platform sign-in client remains |
| 497 | 271 | `bddfdc9cb` | 1,082 | 30 | Support recorded on an element page, an application page or in the chat shows everywhere it is read |

Total: 69 steps. Each lands as one pull request over 800 lines, because splitting the commit by file would separate code from its tests.

## Evidence

Commands were run from the repository root in a full clone of `Archiet-Ltd/archie-ea`. Output lines are copied as printed.

Merge base of main and the build (355a5c6c5 expected):

```
$ git merge-base origin/main 8c95ef1411903b18f1ba73dadc96505ae311a762
355a5c6c5b0ecca296caf4b75038a8a1dca9a6fe
```

Commits on the build and not on main (4037 expected):

```
$ git rev-list --count 355a5c6c5..8c95ef1411903b18f1ba73dadc96505ae311a762
4037
```

Of those, non-merge commits:

```
$ git rev-list --no-merges --count 355a5c6c5..8c95ef1411903b18f1ba73dadc96505ae311a762
2831
```

Of those, first-parent steps (562 expected):

```
$ git rev-list --first-parent --count 355a5c6c5..8c95ef1411903b18f1ba73dadc96505ae311a762
562
```

Landing pull requests in Table 3, and how many are marked CANNOT SPLIT (298 and 69 expected):

```
$ awk '/^### Table 3/{t=1} /^### Table 4/{t=0} t&&/^\| [0-9]+ \| /{n++} t&&/CANNOT SPLIT under 800\*\*:/{c++} END{print n, c}' docs/production-build-8c95ef14-gap.md
298 69
```

Example: numstat of one unsplittable commit (Table 4 step 5):

```
$ git log -1 --numstat --format="%h %s" 4934f8940 -- . ":(exclude)app/static/manifest.json" ":(exclude)docs/design-map.json" ":(exclude)docs/component-inventory.json"
4934f8940 Add SAFe Portfolio Kanban board (SAFE-3A)

25	1	app/_bootstrap/blueprints.py
11	0	app/modules/safe_portfolio/__init__.py
219	0	app/modules/safe_portfolio/routes.py
6	0	app/services/profiles/safe.py
216	0	app/templates/safe_portfolio/kanban.html
165	0	tests/smoke/test_portfolio_kanban_journey.py
277	0	tests/test_safe_portfolio_api.py
```

The 69 steps were recomputed from git, independently of Table 3. For each of the 562 first-parent steps the script lists the non-merge commits of the step (`<first parent>..<step>`, or the step itself when it is not a merge), takes `git diff --numstat <commit>^1 <commit>` with the generated files removed, and keeps steps where the largest commit is over 800 lines. All 69 hashes, line counts and step numbers equal the rows marked CANNOT SPLIT in Table 3.

```python
import subprocess,sys,re
G=['app/static/css/tailwind-output.css','app/static/manifest.json','docs/component-inventory.json','docs/design-map.json']
def gen(p): return p in G or re.fullmatch(r'app/static/css/tailwind-output\.[^/]+\.css',p) is not None
def run(*a): return subprocess.run(a,capture_output=True,text=True,check=True,cwd='.').stdout
def ns(args):
    t=0;n=0
    for l in run('git','diff','--numstat',*args).splitlines():
        a,d,p=l.split('\t',2)
        if gen(p) or a=='-': continue
        t+=int(a)+int(d);n+=1
    return t,n
base='355a5c6c5b0ecca296caf4b75038a8a1dca9a6fe';tip='8c95ef1411903b18f1ba73dadc96505ae311a762'
steps=run('git','rev-list','--first-parent','--reverse',f'{base}..{tip}').split()
res=[]
for i,s in enumerate(steps,1):
    ps=run('git','rev-list','--parents','-n1',s).split()[1:]
    cands=[s] if len(ps)==1 else run('git','rev-list','--no-merges',f'{ps[0]}..{s}').split()
    best=(0,None,0)
    for c in cands:
        if not run('git','rev-list','--parents','-n1',c).split()[1:]: continue
        l,n=ns([f'{c}^1',c])
        if l>best[0]: best=(l,c,n)
    if best[0]>800:
        res.append((i,best[1],best[0],best[2],run('git','log','-1','--format=%s',best[1]).strip()))
for r in res: print('\t'.join(map(str,r)))
print('steps',len(steps),'unsplittable',len(res))
```

Output, last line:

```
steps 562 unsplittable 69
```

Output, the 69 lines before it (step, full hash, lines, files, subject):

```
4	1d6dd6fea93e3b93b2835abce9beccaac2b6601c	2064	1	Component substrate: four shadcn macros, Tier 1 token replacements, element detail plain labels, owner and provenance
5	4934f8940ae305c095ca3acafac220108c87f609	920	7	Add SAFe Portfolio Kanban board (SAFE-3A)
9	ec18e035be853417d34eb5d7248339325f356414	931	13	The twelve startup-path pages have a redesign spec with today's screen beside its reference
10	271053327ad0b8079272255ccc359b71c3e0c05c	1746	28	The twin map address opens the ArchiMate Composer on the same element
14	9862988bf8a450b1c7be3c22c17e165026196301	1832	10	Rebuild the applications list from component macros
22	f9716efb75f5ebd541265d1c258947272bfba194	2462	27	T-site-05: build the navbar and footer from one registry, as decided
36	fdf23bd2f8e40199aeb7645952da91d28ed2e99c	1720	8	The AI chat screen is rebuilt from the component macros in the form of the gallery chat block, and asking in it is proven by journeys
38	a90e5a3a21436c8c905853f6d6da4286b3379690	979	4	Every page's row names the persona it serves and the components it may compose
49	ca7cb36ba1a34f8c62a6673151005bb1d8dcace7	940	3	The design tracker filters pages by tier and confidence, shows each page's type and why, and lists the tier checks
54	0de91bf53a87298b913cbae8c6fd1b7621208d69	1763	5	ADM board rebuilt as the TOGAF cycle: phase lanes, status groups, deliverable chips
57	569f38808b86539c789a8245bcdd6c0e351d6ec6	1550	11	Every remaining journey drives the chat, and a test fails if any test drives the retired Ask address
58	2eed5a40406c061ab2f1c6efc053de054108ed67	905	6	The solution's risk heat map is the right way up and plots every risk
86	d3c1b118a29904855ac084cf35b4a46a43954d7b	2318	19	The ArchiMate Composer shows the editor shell on the existing engine
88	cad36b946e5bb9344bb2da535a5609f4f4fdb5d2	3935	33	Navigation v3: one sidebar for every role, read from one registry
91	8041a17834e5d01230e5e19f5ff6ee45d8650971	1438	5	The Changes and Model as of pages are built from the recorded changes
96	cef5fc07a9987564096fe86092019a560a3ba287	9665	25	Vendor the flask-basecoat card, badge, button, item, table, select and chart components
97	66c0bcb39150eb5680985f2bb33fda494932bd05	1549	22	The company's public footprint is read from twelve public sources and stored once with its source, link and date
100	64744d7466ce024406a5d38ada123017e9cd7a22	1730	5	Migrate 5 enterprise templates to shadcn components
102	237d2aee4fe7500867a71708b222daec2f5abfd0	1467	9	A data domain opens as an entity relationship diagram that the data architect can edit
119	8be0421a4fca19b1c69938ac2376215cc1ec6756	1164	13	Open Vendors on the vendors the organisation already names
121	3fa734728d9c65f73843f6e0795e26c8967096ff	801	5	Batch import and application edit: controls keep their sizes and icon insets; the review page reads the element fields the API sends, so names, layers and confidence show
142	3727014cd8d38086d53f150f2b00f54e18462ec2	1031	8	Alerts: five rules reach the owners concerned in the bell
143	35bd0c0e11c9130b1f8858bd8fb78d5694f2bcbd	1555	19	Work in progress on cited genome slices in the chat and MCP, kept as left on 25 Oct
151	5cd62d3acfd7e4a109c1abb5e8029168860f23a7	3906	5	Vendor catalogue: reviewed content for 28 products, tests for the review rule, isolation and the CTO journey
159	c773e4f8dbda2d60a5b2298010f6f0f88081125d	959	7	Vendors found on the website, in the domain records and in what a person says, proposed in the approvals inbox
168	649185a99ed0450839b07d69eeeeb972ed8869b0	7495	99	Work in progress from the shadcn-standard session: the vendored library components, the data table with pagination, the sidebar pages, the model fallback chains
178	1662d1aba36d6dfa57f12cae216813a1a4f1d080	967	7	Vendor discovery resolves value streams and says why a search is empty
186	4a1c21ad07c11f06a1246fabffc1cb5bd7ecb46f	1059	11	Connect GitHub in one click, through the Entelim GitHub App
195	69600a74a1889e5ccfc1badd7208cc5a9e331b45	1137	10	Fence the architecture review board to its organisation and require approvers for decisions
197	a79dc64791d9b7757dd3db6e6f2fbde40534ac6e	852	7	Sign-up choices load starter capabilities and remove them again from Settings, one audited step per element
212	56158981701daba449169baa342e37e68c6f72d3	864	11	A RACI cell refuses another organisation capability
213	6151be7c6bd832f22249d32d30dd6d6a8234587b	6033	107	Wave 1 release candidate: trusted first answers, one impact page, plain error and empty states, sample company fixes
220	50ed51a35d76d0e3ecce5da1727959d59f038e64	829	6	Retire five solution templates nothing renders, so the Replace-component page count falls to 383
227	732f6fc94f43dfd2ab6ac87133a8880d9279b7c1	871	15	People choose canvases and frameworks at sign-up and each choice is loaded into their model
238	2a1cc14eb511699548b17bff1fb44312f15c0dfd	1338	16	A risk shows its likely yearly loss and range, worked out by the Open FAIR method
241	0d5bc1605b42c7e69f0ccc19430433938d7f5236	1356	17	The value proposition canvas holds five entries per box with every Add button in view, long names are kept whole up to 500 characters, and renaming works on both canvases
244	36404c1b24ba9ea79d041311ba8f5085e66f54be	932	32	The risk register ranks risks by exposure and resolves them in place, with error pages rendering the same in any test order
246	e773415f174ebda62a56da86b342c9754cbd239f	12384	162	Wave 1 is a release a person can switch on: every route has its wave, closed features answer with their early-access page, and the early-access hub uses the library badge
250	2b5510e4678c0d9ce195648f6ce0ba9b1385d198	3672	26	Business processes open in wave 1: the process list, record, diagram and flow pages are on the wave map, with a breadcrumb and List and Diagram links
252	559a9021c44b564d6816b880004af33917b2e820	2758	49	An administrator signing in through single sign-on always gets the two-factor step, and connector saves reach their own checks instead of the set-up page
255	7d1ce2c5a5dcf0e4c8f73e275a450dc40f5a0bc5	2454	15	One compliance answer: every compliance screen reads the same controls through one writer
256	21bb1463c8f5447a1bb095f7f00e76667a082ae0	3889	32	Decision tables: an organisation records its decision rules and sees which elements each rule decides
257	24feacc91bf053259018b138b8ef53fd47bec5fa	2153	26	A new organisation starts with a working example, and each first step shows how it is done
259	6e663c61f719de3186ab01f881c1653469834b49	4048	46	Requests and sign-ups are rate limited per address, and an administrator can deny an address
264	953eae68b170a2572ba3c5f1d501e8572e8fab34	1865	20	Every risk names the elements, applications and programmes it touches, with its evidence beneath
271	ac991abd8e196baa27fdda4ac2e01dbdb46350ea	2594	39	The full compliance catalogue links requirements to applications through the one compliance writer
273	3040435af7ad4ce7af0a70f89e4720c7e845ef10	1170	21	An import becomes an application on every screen once its owner is named, and a work package action opens the package
294	c71ac96a978b11d20e5a6227a70315ad11c22a1c	1501	28	Every result says where it came from, and a filtered list says what it is filtered by
296	daa4deb464d0a3c30fe1b58d9c6d95be446bf3a3	2347	28	Sign-up refuses scripts, and an account waits for its confirmation before it has a workspace
300	f13bba2214e3f742e1f1fa3a1e93437a324c301e	2786	41	The capability roadmap's gaps are one register, a backlog requirement made from another record names it, and a viewer is told what their role may not change
304	e0eb5330c9ec21b13698d9b2b99aa5fb83b2918f	2393	30	Investment figures are never invented: missing estimates read in words, and a scenario with no linked risk is not ranked as risk-free
308	3703fc8b2c01a887e9a952b3592c8379c9b48714	2047	121	No score, percentage or money figure falls back to an invented zero, and a ratchet keeps it so
314	6e7005f18379b162d69b7d41cb316c1c7f7ec773	1013	12	A connector that has never synced says so and links to where its sync runs
351	28015b8707f6fdded28ced95b8e196f42047a61f	897	15	Every call on the platform's key passes the ceiling and is written to the ledger once
352	9d4bc871c8b1f6b734416e99188a549b2831d858	846	11	A cost recorded on a technology is shared across the applications it serves
355	66b5898d2aa6e11cba152b4862a6cd9b218658c7	2894	8	Value stream stages show how long they really take, measured from Jira
373	f52260ae4cf5f13dc7e25cf77a2b7738efca0d0c	900	11	A signed-in person can try a change on a copy of the model at /simulations
386	ea4d247ef6e8b86f40e78cbcc760994178777bff	1673	28	Remove vendored CKEditor 4.5.4 and unused render_inline_editor macro; fix package.json license to AGPL-3.0-only
388	463b9380212361919fce327cc4271e2e65059f81	1056	8	The impact graph page gains a whole-model mode: every element of the organisation drawn as one force graph
390	f2cc0cd92b0248591d39997bade8c234fcadd464	1528	25	The application model refuses any status that is not on the one list, every writer says so with the same sentence, and a file import refuses one row instead of the whole file
398	a4cf5a3896df713d8d7441cb262e9a2897a6a09a	2155	19	A change the assistant is asked for is checked, reviewed by another model and applied or declined in the same turn
424	f695a59cc29abd01ded12dd6ec2b41f288258dba	2032	17	The application Overview edit is modelled in SysML v2, with checks that report a second save route, three lists of statuses, an unproven requirement and a Save wired to the wrong route, and a check that refuses two briefs changing the same element
439	02ca692a2a4068f15e457782f00fb31a0a29361d	1087	6	The served roadmap summary and dependency graph count a completed gap as closed and a gap with no status as open, from the register's own query, and the unserved copy of the roadmap builder is removed (the workflow engine now uses the served one)
440	99920c2c519019643e330759d0494e2e9bb29ca3	905	17	Every chat request ends by its budget on every provider path, and Retry reads each change's real state from the approval record
446	4551fa16e11a4ddfaa5c3d4309f8318fb9e14989	871	50	Remove duplicate block breadcrumbs from pages that get a shell-rendered trail
456	9e4ed67ade2aa0267df9e42b5d5e1c210403d337	30089	4	Match an email address to a university or college from a shipped list
457	406c49f51240f9f7cd8f9e77210f96969227c608	1047	17	A person who may not change the model is refused every write route, inside or outside the API, and the assistant asks the same rule
465	2c097168dba823340305df87254a9e1aabb43fb6	1442	12	Remove the old Azure and Okta platform sign-in routes so one platform sign-in client remains
497	bddfdc9cbf09328daf05b2c5de1b62f73bfcd55a	1082	30	Support recorded on an element page, an application page or in the chat shows everywhere it is read
```

### Reconciling 113 commits with 69 steps

The two figures count different things. 113 is the number of non-merge commits in `355a5c6c5..8c95ef14` (2831 of the 4037 commits) that change more than 800 lines, where a commit's lines are added plus deleted from `git log --numstat`, excluding the five generated files and ignoring binary files (numstat prints `-`, counted as 0). 69 is the number of first-parent steps (of 562) that contain at least one such commit. Table 4 shows only the largest commit of each step, so 16 steps hold more than one large commit: 60 commits in those 16 steps plus 53 steps with exactly one commit gives 113 commits in 69 steps.

Each non-merge commit is assigned to the first-parent step that first reaches it: for a merge step the commits of `<first parent>..<step>` (so commits inside a merged branch belong to the step that merged it), otherwise the step itself. Every one of the 2831 commits is assigned exactly once.

The script reads the step numbers of Table 4 from this document and prints the result:

```
$ python3 perstep.py
non-merge commits 2831 attributed to a step 2831
commits over 800 113 in steps 69
large commits in a step not in Table 4 0
Table 4 steps with no large commit 0
step:large commits
4:1 5:1 9:1 10:1 14:1 22:4 36:1 38:1 49:2 54:1 57:2 58:1 86:1 88:10 91:3 96:6 97:1 100:2 102:2 119:5 121:1 142:1 143:1 151:2 159:1 168:11 178:1 186:1 195:1 197:1 212:1 213:1 220:1 227:1 238:1 241:1 244:1 246:1 250:1 252:1 255:1 256:1 257:1 259:1 264:1 271:1 273:1 294:1 296:1 300:1 304:1 308:1 314:1 351:1 352:1 355:1 373:1 386:2 388:1 390:1 398:3 424:2 439:1 440:1 446:1 456:1 457:1 465:2 497:2
```

Script (`perstep.py`, run from the repository root):

```python
import subprocess,re,collections
B='355a5c6c5b0ecca296caf4b75038a8a1dca9a6fe';T='8c95ef1411903b18f1ba73dadc96505ae311a762'
def run(*a): return subprocess.run(a,capture_output=True,text=True,check=True).stdout
def gen(p): return p in ('app/static/css/tailwind-output.css','app/static/manifest.json','docs/component-inventory.json','docs/design-map.json') or re.fullmatch(r'app/static/css/tailwind-output\.[^/]+\.css',p) is not None
tot={};cur=None
for l in run('git','log','--no-merges','--numstat','--format=@%H',f'{B}..{T}').splitlines():
    if l.startswith('@'): cur=l[1:];tot[cur]=0
    elif l.strip():
        a,d,p=l.split('\t',2)
        if a!='-' and not gen(p): tot[cur]+=int(a)+int(d)
per=collections.Counter();seen=set()
for i,s in enumerate(run('git','rev-list','--first-parent','--reverse',f'{B}..{T}').split(),1):
    ps=run('git','rev-list','--parents','-n1',s).split()[1:]
    for c in ([s] if len(ps)==1 else run('git','rev-list','--no-merges',f'{ps[0]}..{s}').split()):
        seen.add(c)
        if tot[c]>800: per[i]+=1
t4=[int(m.group(1)) for m in re.finditer(r'^\| (\d+) \| \d+ \| `',open('docs/production-build-8c95ef14-gap.md').read().split('### Table 4')[1].split('## Evidence')[0],re.M)]
print('non-merge commits',len(tot),'attributed to a step',len(seen))
print('commits over 800',sum(per.values()),'in steps',len(per))
print('large commits in a step not in Table 4',sum(v for k,v in per.items() if k not in t4))
print('Table 4 steps with no large commit',len([k for k in t4 if k not in per]))
print('step:large commits')
print(' '.join(f'{k}:{per[k]}' for k in sorted(per)))
```

Result: no large commit sits in a step missing from Table 4, and every Table 4 step holds at least one. The table needs no correction.

Rename handling matters for the figure. The count above uses git's default rename detection, which gives 113. With `--no-renames` the count is 115 in 71 steps, because two commits rename a test file and are then counted as a full delete plus add: `634533272` in step 374 (231 lines with rename detection, 831 without) and `5b86ff33f` in step 380 (401 with, 1079 without). If a count is taken without rename detection, those two steps must be added to Table 4. A plain numstat with nothing excluded (generated files included) gives 142 commits.
