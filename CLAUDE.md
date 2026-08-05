# Vault boot file

This file loads automatically whenever Claude Code runs in this directory. It pulls in
the actual working rules from `VAULT-INDEX.md` below — edit the rules there, not here.
This file exists to hold the machine-specific notes that shouldn't travel with the vault
content itself (see "Split setup" below).

## Vault location
This repo root, unless you've moved the vault elsewhere — update the path below if so.

@./VAULT-INDEX.md

## Split setup (optional)

The default layout keeps the vault content and the Claude Code tooling in the same
directory, which is the simplest way to run this. If instead you sync the vault (e.g.
via Syncthing) to a headless machine and only run Claude Code there — editing notes from
a laptop or phone via Obsidian, and reserving agent writes for the synced machine — put
this `CLAUDE.md` in a separate, unsynced directory on that machine and change the
`@import` line above to the synced vault's absolute path, e.g.:

```
@~/Sync/knowledge-vault/VAULT-INDEX.md
```

Keeping `CLAUDE.md` out of the synced folder means it won't get pulled onto devices that
only need Obsidian, and any machine-specific notes here (service names, sync folder
paths) won't leak into the vault content. See `SETUP.md` for the full walkthrough of
this pattern, including the Syncthing and Tailscale pieces.

## Notes for this machine
<!-- Fill in anything specific to this install once you have it — e.g. which systemd
     unit runs Syncthing here if it's not the default user-level one, or a reminder to
     confirm sync is caught up before running batch imports if you edit the vault from
     more than one device. Delete this section if none of that applies to you. -->
