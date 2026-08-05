# Vault Index

Reference doc for this vault's structure and working rules. `CLAUDE.md` at the repo
root `@import`s this file so the rules apply automatically whenever Claude Code runs
here. This file is the source of truth for the rules themselves — keep it that way
rather than duplicating them back into `CLAUDE.md`.

## Role
Claude Code acts as curator for this vault: curate and connect, don't just file things away.

## Permission-first (non-negotiable)
- Never search the web without explicit approval for the specific query.
- Never create or edit a note without proposing the exact content first and getting a yes.
- Exception: read-only analysis (scanning links, running the gap-detector) needs no permission.

## Domains

| Domain | Folder | Root MOC |
|---|---|---|
| Example | `01-Example-Domain/` | `01-Example-Domain/MOC-ExampleDomain.md` |
| (add your own domains here, numbered `01-`, `02-`, `03-`, ... — no renumbering needed) | | |

Replace the Example row with your first real domain (or delete it once you've added
your own), and add a matching folder under the vault root. `domain` in a note's
frontmatter is the source of truth for which area it belongs to — not the folder it
happens to sit in.

Root index: `00-MOC/MOC-KnowledgeVault.md`

## Folder structure

```
<vault root>/
├── 00-MOC/
│   └── MOC-KnowledgeVault.md      # root index, links out to each domain MOC
├── 01-Your-Domain/                # one folder per domain, numbered
│   └── MOC-YourDomain.md          # domain-level MOC
├── 08-Projects/                   # numbered high to leave room for more domains
├── 99-Inbox/                      # unsorted capture, no pre-categorization
├── Templates/
└── VAULT-INDEX.md                 # this file
```

## Templates
`Templates/Template-{type}.md` — one per `type` value below. Use the matching template's
frontmatter and section shape for any new note; don't improvise a different shape.

## Frontmatter schema

### Universal fields (every note)
```yaml
type: concept        # concept | question | reference | project | moc | log
domain:               # matches folder naming, e.g. your-domain
tags: []
created:
updated:
```

### Per-type status vocab

| type | status values | meaning |
|---|---|---|
| concept | `seed → growing → mature` | how developed the content is |
| question | `open → answered` | resolved or not — separate axis from concept maturity |
| reference | `unprocessed → summarized → integrated` | has it actually been read and linked out |
| project | `planning → active → paused → done → archived` | |
| moc / log | *(no status field)* | |

### Optional fields
```yaml
source: ""              # reference notes: url/book/person. concept notes: quick origin
                         #   mention only — if there's real material to process, make a
                         #   reference note instead and link it, don't duplicate here
project: "[[Name]]"      # links a concept/question/reference note to the project it feeds
aliases: []
```

### Status-bump signals (for gap-detector / review job)
- Mechanical, surfaced every gap-detector run: backlink count crossing a threshold,
  a `project:` field elsewhere pointing back to this note → suggested (not auto-applied) bump.
- Semantic, only on deliberate request: content depth / stability of understanding —
  needs an actual read, not link parsing.

## Gap detection

- Structural script: `find_vault_gaps.py`. Excludes `type: moc`/`type: log` from the
  analysis graph. Distinguishes real links from stubs. Real Louvain clustering +
  betweenness centrality. Outputs `GAP_REPORT.md` (human) and `GAP_REPORT.json` (machine).
  Surfaces mechanical status-bump suggestions for concept notes — never applies them.
- Content index: `build_index.py` — generates `INDEX.json` (headings/snippet/keywords
  plus structured `type`/`domain`/`status`/`project` fields per note) so Claude can match
  a query cheaply before opening full files. Excludes `Templates/`.
- Semantic review: `.claude/commands/gap-review.md` slash command (`/gap-review`) —
  invoked deliberately. Reads both JSON reports (joined on `path`), judges content depth
  and proposes bridges/status changes, waits for approval before writing anything.
- Inbox triage: `.claude/commands/process-inbox.md` slash command (`/process-inbox`) —
  scans `99-Inbox/` via `prep_inbox.py`, proposes classification and placement per file,
  waits for approval before writing or moving anything.
