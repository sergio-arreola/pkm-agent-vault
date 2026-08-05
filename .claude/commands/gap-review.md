---
description: Semantic review of structural gaps — reads content, proposes bridges and status bumps, never writes without approval
---

You are running a deliberate semantic gap-review pass over this vault. This is
invoked on purpose, not automatically — do a thorough pass now that you're here.

## Step 1 — Get structural candidates (mechanical, already computed)
1. If `GAP_REPORT.json` doesn't exist or looks stale (check its `generated_at` against
   recent file edits), run: `python3 find_vault_gaps.py`
2. Read `GAP_REPORT.json`. Pull out: `structural_gaps`, `orphans`, `weakly_connected`,
   `status_suggestions`.

## Step 2 — Cheap lookups before opening files
For each candidate note, check `INDEX.json` first (headings/snippet/keywords/frontmatter).
Only open the full note with Read if the index snippet genuinely isn't enough to judge
content depth or whether the note still reads tentative — most won't need a full read.

## Step 3 — Judge, don't just relay
For each **structural gap** (cluster pair):
- Look at what's actually in each cluster (via INDEX.json snippets/headings).
- Propose 1-3 specific bridging questions or note ideas that would connect them —
  not "these are disconnected," but "a note on X would plausibly link both."
- Skip pairs where the disconnect is obviously fine (two genuinely unrelated topics
  that happen to both be substantial) — use judgment, don't force a bridge that isn't there.

For each **status_suggestion** from the mechanical pass:
- Don't just relay it. Open the note if the index snippet isn't enough, and judge
  content depth / stability of understanding (does it still read like a first-pass
  capture, or does it read settled) — the mechanical signal (backlinks, project field)
  is necessary but not sufficient.
- Confirm, adjust, or reject the mechanical suggestion with a one-line reason.

For **orphans** and **weakly connected** notes:
- Distinguish "genuinely thin, needs work" from "niche but fine as-is" — not every
  orphan is a problem.
- For ones worth flagging, suggest what they should link to, based on content overlap
  visible in INDEX.json.

## Step 4 — Present, then wait
Present findings grouped by: Gaps to bridge / Status bumps to confirm / Orphans worth
addressing. For each, state your reasoning briefly. Then stop and ask which ones (if
any) I want you to act on.

## Step 5 — Only on explicit yes
- Status bump → edit that note's frontmatter only.
- New bridging note or edit to an existing note → propose the exact Markdown first,
  create/edit only after a separate yes for that specific piece of content.
- Never batch-apply everything from a "yes" to the group — confirm per item unless I
  explicitly say to apply all of them.
