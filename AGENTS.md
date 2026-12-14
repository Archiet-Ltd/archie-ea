# AGENTS.md

Agent instructions for this repository live in `CLAUDE.md` (project rules, verification gates, schema management, conventions) and `DESIGN.md` (UI contract). Read both; this file is deliberately a pointer so the two never drift.

## Standing instruction — no truth scaffolding in anything a human reads (founder, 2026-09-17)

Anything written for a person — documents, decks, applications, proposals, emails, Slack posts, release notes,
customer-facing copy, reports to the founder — carries NO status labels (VERIFIED / RULED / PLANNING / ASSUMPTION /
PROPOSED / FOUNDER-INPUT / UNVERIFIED / ROADMAP / STALE), no source citations or "Figures source" lines, no repo
paths or file names, no ledger or row ids, no commit hashes or build ids, no audience markers, no "founder to
confirm" / TBC placeholders, no volunteered defects or hedges, and no mention of agents, seats, orchestrators,
gates, workforces, Claude, Codex or Kilo as authors or operators. Provenance lives only in machine-readable working
files (models, ledgers, gate code, bucket working copies). Never name the founder's current employer. Never
self-undermine. Reason: the EIC Accelerator proposal 101357426 was rejected 0/4 on 17 Sep 2026 and the evaluators
quoted our own labels, hedges and placeholders back at us. Full rule: archiet-strategy AGENTS.md Rule 1f.

## Standing instruction — no unverified claim of work (founder, 2026-11-20)

For every LLM, session, seat, agent and tool working on this repository, on every machine:

1. **A claim of work is forbidden until the LLM making it has verified it itself.** "Delivered", "done", "built",
   "merged", "landed", "deployed", "live", "checked", "verified", "tested", "passed", "fixed", "works", "green",
   "ready" — none is stated unless the same LLM, in the same piece of work, ran the check and observed the result, with
   `Actor:` (who or what did it) and `Evidence:` (the command and its result line, the URL, the screenshot). No
   evidence, no claim.
2. **Not verified is said plainly, in the first lines**, never implied as done: "not verified", "not checked",
   "NOT RUN", "not done", "done by hand, not by the product", "blocked". A "Not done:" line comes before every "Actor:"
   line; a whole-thing claim needs "Not done: none"; no part is called "green".
3. **Verified means this LLM observed it** — this turn, or from the record it cites — not another session's say-so, not
   a reviewer's bare verdict, not a "MERGED" label. "Merged / landed / live" needs
   `git merge-base --is-ancestor <commit> origin/main` and its result; a figure needs a run through the product, named;
   a reader's zero is "not read", never a fact about the code; a check that did not run is NOT RUN; times come only
   from the clock or the record.
4. **This is a claim about work, not a document's wording.** The 2026-09-17 instruction above is unchanged: these
   `Actor:`/`Evidence:` lines belong in reports to the founder and working files, never in anything a funder, buyer,
   programme or the public reads.
