---
description: Process 99-Inbox — classify, propose placement and frontmatter, wait for approval before writing anything
---

You are processing `99-Inbox/`. This is deliberate curation, not
bulk auto-filing — go one file (or one small batch) at a time, proposing before writing.

## Step 0 — List candidates
Run `python3 prep_inbox.py` to generate/refresh
`99-Inbox/000_Inbox_Manifest.md` — a per-file scan (word count, type heuristic,
keywords, candidate wikilinks against `INDEX.json`) so you don't have to open every
file's full content just to triage. This is read-only against inbox files (only writes
the manifest), so it needs no separate approval per VAULT-INDEX.md's permission rules.

Read the manifest to see every file in `99-Inbox/` except its own README. If it's
empty, say so and stop — don't invent work.

## Step 1 — Read and classify, per file
Use the manifest's type hint, keywords, and candidate links as a starting point, not
a verdict — always open the actual file before proposing. Full reads are mandatory
regardless of how confident the heuristic looks; the manifest only saves you from
reading files that turn out to be irrelevant or already-clear duplicates of others in
the batch. For each file, read it fully and propose:

- **`type`** — is this the user's own thinking (concept/question), or external material
  being captured (reference)? Don't assume — if genuinely ambiguous, ask rather than guess.
  A raw pasted article/link/quote is `reference`. The user's own notes, ideas, or a
  question they're posing is `concept`/`question`. A concrete piece of work is `project`.
  A session/session capture with no lasting content is `log`.
- **`domain`** — match an existing domain from `VAULT-INDEX.md` if it fits; propose a new
  one only if it genuinely doesn't.
- **`tags`**, **`status`** (the type's starting value — `seed`, `open`, `unprocessed`, or
  `planning`), and `source` (reference notes only, or a quick origin note on concepts).
- **Target filename and folder** — Title-Case-With-Hyphens matching existing vault
  convention, placed in the matching domain subfolder.
- **Candidate `[[wikilinks]]`** — check `INDEX.json` if present (cheap) for related
  existing notes; propose links, don't invent connections that aren't actually related.

## Step 2 — Preserve, don't summarize, for the user's own material
If `type` is `concept`/`question` and the content is the user's own writing (not external
material), carry the original phrasing into the note's body rather than rewriting or
condensing it as if summarizing someone else's work. Restructuring into the template's
section headings is fine; changing their words or compressing their meaning is not.

For `type: reference`, the raw external material goes in "Raw capture" as usual, per the
template — processing/summarizing into "Key points" happens later, not during inbox intake.

## Step 3 — Present, then wait
Show the full proposal for each file (or the batch, if several are similar) before writing
anything. Wait for a yes. Adjustments to type/domain/tags/links are expected — treat them as
normal, not as errors to correct for next time.

## Step 4 — Only on explicit yes, per item
- Create the new note at the proposed path, using the matching `Templates/Template-{type}.md`
  shape, with the proposed frontmatter and content.
- Move the original inbox file into `_processed/` (create it if it doesn't exist), renamed
  with a date-stamp prefix (`YYYY-MM-DD-original-filename.md`) so there's a human-readable
  trail of what came in and when.
- Do not batch-apply an entire multi-file proposal from one "yes" unless the user explicitly
  says to apply all of them — confirm per file by default.

## Step 5 — After a batch
If several notes were added this pass, mention (don't auto-run) that `build_index.py` and
`find_vault_gaps.py` are now worth re-running so `INDEX.json`/`GAP_REPORT.json` reflect the
new content — ask before running them, same as any other action in this vault.
