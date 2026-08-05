# Setup

Three scenarios, roughly in order of how likely you are to want them: single machine,
two machines with sync, and a headless server you reach remotely. Pick the one that
matches what you have.

## 1. Single machine (macOS, Windows, or Linux)

This is the default layout in this repo — vault content and Claude Code tooling in the
same folder.

1. Clone or download this repo to wherever you keep projects.
2. Open the folder in Obsidian: `Open folder as vault`, point it at the repo root.
3. Install Claude Code if you haven't already, and run it from a terminal inside the
   repo root — it picks up `CLAUDE.md` automatically.
4. Install the Python dependencies for the two analysis scripts:
   `pip install pyyaml networkx python-louvain --break-system-packages`
5. Replace the `Example` row in `VAULT-INDEX.md`'s domain table with your first real
   domain, and create a matching numbered folder (`01-Your-Domain/`).
6. Try it: drop a note into `99-Inbox/`, then run `/process-inbox` in Claude Code.

That's the whole setup. Everything below is for running this across more than one
device.

## 2. Two machines with Syncthing (e.g. laptop + always-on desktop)

Useful if you want to write notes from a laptop but run Claude Code somewhere that's
always on. The pattern: the vault content syncs everywhere; Claude Code and its tooling
live only on the machine you've designated for agent work, in a separate directory that
doesn't sync.

1. Install [Syncthing](https://syncthing.net) on both machines.
2. On the machine that will hold the "real" copy, share the vault folder (everything in
   this repo except `CLAUDE.md` and the `.claude/` folder — see step 4). On the other
   machine, accept the share into a matching folder path.
3. In Syncthing's web UI (`localhost:8384` on either machine), confirm both sides show
   "Up to Date" before making changes on more than one device — Syncthing resolves
   conflicts by keeping both versions with a conflict suffix, which is annoying to
   untangle by hand.
4. On the machine that will run Claude Code, keep a second, separate, *unsynced*
   directory (outside the Syncthing share) containing just `CLAUDE.md`. Edit its
   `@import` line to point at the synced vault's path, e.g.:
   ```
   @~/Sync/knowledge-vault/VAULT-INDEX.md
   ```
   Run Claude Code from that unsynced directory. This keeps `CLAUDE.md` (and anything
   machine-specific you add to its "Notes for this machine" section) off the machine
   that's only meant for editing in Obsidian.
5. On the Obsidian-only machine, just open the synced vault folder directly — no need
   for `CLAUDE.md` or the `.claude/` folder there at all.

## 3. Headless server + Tailscale (reaching it from outside your home network)

Builds on scenario 2: the "always-on desktop" becomes a headless server (no monitor,
accessed by SSH), and Tailscale gives you a way to reach it from anywhere without
opening ports on your router. Written assuming limited networking experience — the
commands are the whole procedure, not a summary of one.

**On the server:**
1. Install Syncthing and set it up as in scenario 2, step 2.
2. Install [Tailscale](https://tailscale.com/download): follow the install command for
   your server's OS from that page, then run:
   ```
   sudo tailscale up
   ```
   This prints a URL — open it in a browser (on any device) and log in with whatever
   account you want to use for your private network (a free personal Tailscale account
   is enough for this).
3. Note the machine's Tailscale name, shown by:
   ```
   tailscale status
   ```
   It'll look like `myserver` or `myserver.tailnet-name.ts.net`.

**On any device you want to connect from (phone, laptop, elsewhere):**
1. Install the Tailscale app and log into the same account.
2. Once connected, the server is reachable at its Tailscale name from anywhere — no
   VPN configuration, no router changes, no exposed ports. From a laptop:
   ```
   ssh youruser@myserver
   ```
3. From there you can run Claude Code on the server over SSH, check on Syncthing sync
   status, or do anything else you'd normally do sitting at that machine.

If you only need to sync notes (not run Claude Code remotely), you don't need step 2's
SSH access at all — just install Syncthing on the remote device too and let it sync over
Tailscale's connection instead of your home network, which also solves syncing while
away from home without exposing Syncthing's ports to the internet.

**Why this combination:** Syncthing keeps the vault content on every device up to date
without a third-party cloud sync service; Tailscale makes the headless server reachable
without networking configuration most people won't want to do (port forwarding, dynamic
DNS, firewall rules). Neither piece is required by the vault structure itself — swap in
whatever sync/remote-access tools you already use if you have a preference.
