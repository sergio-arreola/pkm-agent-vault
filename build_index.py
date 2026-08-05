#!/usr/bin/env python3
"""
build_index.py — Generate a compact INDEX.json for an Obsidian/Markdown vault.

Purpose: Claude Code reads INDEX.json (small, machine-oriented) instead of
grepping/reading every .md file in the vault. It matches your question
against type/domain/status/tags/headings/keywords/snippets in the index,
then read_file's only the 1-2 relevant files. This is NOT meant to be
human-pretty — it's optimized for cheap, fast machine matching.

Each entry also carries the schema fields from VAULT-INDEX.md (type, domain,
status, project) as structured top-level keys — not buried in the free-text
keyword list — so a query like "open questions in game-dev" can filter
directly on those fields instead of guessing from prose.

Requires PyYAML for frontmatter parsing: pip install pyyaml --break-system-packages

Usage:
    python3 build_index.py              # one-time build
    python3 build_index.py --watch      # rebuild on file changes (needs `watchdog`)
    python3 build_index.py --vault /path/to/vault --output /path/to/INDEX.json

No required third-party dependencies. `watchdog` is optional (only for --watch).
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

try:
    import yaml
except ImportError:
    print(
        "PyYAML is required to parse frontmatter — install it with:\n"
        "  pip install pyyaml --break-system-packages",
        file=sys.stderr,
    )
    sys.exit(1)

# ----------------------------------------------------------------------------
# CONFIGURATION — tweak these as your vault grows / changes shape
# ----------------------------------------------------------------------------

VAULT_PATH = "."                 # root of the vault to scan
OUTPUT_FILE = "INDEX.json"       # where the index gets written
EXCLUDED_DIRS = {".obsidian", "node_modules", ".git", "_processed", "Templates"}

# Frontmatter fields worth pulling out as structured, filterable data — matches the
# schema in VAULT-INDEX.md. Anything not listed here still exists in the raw file,
# it's just not surfaced as a separate index field.
FRONTMATTER_FIELDS = ["type", "domain", "status", "tags", "project"]
# Root-level meta files — not knowledge notes, exclude by filename regardless of dir.
EXCLUDED_FILES = {"README.md", "VAULT-INDEX.md"}
SNIPPET_LENGTH = 200             # max chars for the plain-text snippet
MAX_KEYWORDS_PER_FILE = 15       # cap keyword list length so index stays compact
MIN_KEYWORD_LEN = 3              # ignore keyword candidates shorter than this

# Small stopword list used for the noun-phrase fallback extractor.
STOPWORDS = {
    "the", "a", "an", "to", "for", "of", "in", "on", "at", "by", "with",
    "and", "or", "but", "is", "are", "was", "were", "be", "been", "being",
    "this", "that", "these", "those", "it", "its", "as", "from", "into",
    "about", "than", "then", "so", "not", "no", "if", "when", "while",
    "which", "who", "what", "how", "i", "you", "we", "they", "he", "she",
}

# ----------------------------------------------------------------------------
# PARSING HELPERS
# ----------------------------------------------------------------------------

FRONTMATTER_RE = re.compile(r"^---\s*\n.*?\n---\s*\n", re.DOTALL)
FRONTMATTER_CAPTURE_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`]*`")
IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")  # keep link text, drop the URL
WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]")
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
ITALIC_MD_RE = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)|_([^_]+)_")
HEADING_RE = re.compile(r"^(#{1,2})\s+(.*)$", re.MULTILINE)
H1_RE = re.compile(r"^#\s+(.*)$", re.MULTILINE)
H2_RE = re.compile(r"^##\s+(.*)$", re.MULTILINE)

# Capitalized multi-word phrase (proper-noun-ish), e.g. "Raspberry Pi", "TCP/IP Stack"
CAP_PHRASE_RE = re.compile(r"\b(?:[A-Z][a-zA-Z0-9]*\b(?:[\s-](?=[A-Z]))?){1,4}")


def parse_frontmatter(raw_text: str) -> dict:
    """
    Extract the schema fields from frontmatter (see VAULT-INDEX.md) as structured
    data. Malformed or missing frontmatter yields an empty dict rather than raising —
    a bad note shouldn't break the whole index build.
    """
    match = FRONTMATTER_CAPTURE_RE.match(raw_text)
    if not match:
        return {}
    try:
        data = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        return {}
    if not isinstance(data, dict):
        return {}

    result = {}
    for field in FRONTMATTER_FIELDS:
        value = data.get(field)
        if value is None:
            continue
        # Normalize tags to a list of strings regardless of how it was written
        if field == "tags" and not isinstance(value, list):
            value = [value]
        result[field] = value
    return result


def strip_noise(text: str) -> str:
    """Remove frontmatter, code fences/inline code, and collapse whitespace."""
    text = FRONTMATTER_RE.sub("", text)
    text = CODE_FENCE_RE.sub(" ", text)
    text = INLINE_CODE_RE.sub(" ", text)
    return text


def markdown_to_plain(text: str) -> str:
    """Strip markdown syntax down to prose, keeping the actual words."""
    text = IMAGE_RE.sub(" ", text)          # drop images entirely (no useful prose)
    text = LINK_RE.sub(r"\1", text)         # [text](url) -> text
    text = WIKILINK_RE.sub(r"\1", text)     # [[Page|Alias]] -> Page
    text = BOLD_RE.sub(r"\1", text)
    text = ITALIC_MD_RE.sub(lambda m: m.group(1) or m.group(2), text)
    text = HEADING_RE.sub("", text)         # drop heading lines from prose body
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.MULTILINE)  # list bullets
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_headings(raw_text: str):
    """Return ordered list of H1/H2 heading strings (in document order)."""
    headings = []
    for match in HEADING_RE.finditer(raw_text):
        headings.append(match.group(2).strip())
    return headings


def extract_snippet(raw_text: str, length: int) -> str:
    """First N chars of plain prose, skipping frontmatter/code/headings/links."""
    cleaned = strip_noise(raw_text)
    plain = markdown_to_plain(cleaned)
    if len(plain) <= length:
        return plain
    # Cut at the last whole word within the limit, not mid-word.
    cut = plain[:length].rsplit(" ", 1)[0]
    return cut + "…"


def extract_keywords(raw_text: str, headings: list) -> list:
    """
    Keyword sources, in priority order:
      1. **Bolded** terms
      2. [[wikilink]] targets
      3. Capitalized multi-word phrases (proper-noun-ish)
      4. Fallback: stopword-filtered 2-3 word sequences from headings + body
    Deduplicated, capped at MAX_KEYWORDS_PER_FILE.
    """
    cleaned = strip_noise(raw_text)
    keywords = []
    seen = set()

    def add(term: str):
        term = term.strip().strip(".,;:!?").strip()
        key = term.lower()
        if len(term) >= MIN_KEYWORD_LEN and key not in seen:
            seen.add(key)
            keywords.append(term)

    for m in BOLD_RE.finditer(cleaned):
        add(m.group(1))

    for m in WIKILINK_RE.finditer(cleaned):
        add(m.group(1))

    # Capitalized phrases, scanned on the prose (post markdown-strip) so
    # markdown syntax doesn't create false positives.
    plain = markdown_to_plain(cleaned)
    for m in CAP_PHRASE_RE.finditer(plain):
        phrase = m.group(0).strip()
        # Skip single common words that just happen to start a sentence
        if " " in phrase or (phrase.lower() not in STOPWORDS and len(phrase) > 4):
            add(phrase)
        if len(keywords) >= MAX_KEYWORDS_PER_FILE:
            break

    # Fallback noun-phrase extraction if we're still light on keywords:
    # split on stopwords, keep runs of 2-3 remaining words.
    if len(keywords) < 5:
        words = re.findall(r"[A-Za-z0-9']+", (" ".join(headings) + " " + plain).lower())
        run = []
        for w in words:
            if w in STOPWORDS or len(w) < MIN_KEYWORD_LEN:
                if 2 <= len(run) <= 3:
                    add(" ".join(run))
                run = []
            else:
                run.append(w)
                if len(run) == 3:
                    add(" ".join(run))
                    run = []
            if len(keywords) >= MAX_KEYWORDS_PER_FILE:
                break
        if 2 <= len(run) <= 3:
            add(" ".join(run))

    return keywords[:MAX_KEYWORDS_PER_FILE]


# ----------------------------------------------------------------------------
# SCANNING / BUILD
# ----------------------------------------------------------------------------

def should_skip_dir(dirname: str) -> bool:
    return dirname in EXCLUDED_DIRS or dirname.startswith(".")


def scan_markdown_files(vault_path: Path):
    for path in vault_path.rglob("*.md"):
        if any(should_skip_dir(part) for part in path.relative_to(vault_path).parts[:-1]):
            continue
        if path.name in EXCLUDED_FILES:
            continue
        yield path


def parse_file(path: Path, vault_path: Path, snippet_length: int) -> dict:
    try:
        raw_text = path.read_text(encoding="utf-8")
    except Exception as e:
        return {
            "path": str(path.relative_to(vault_path)),
            "error": f"could not read file: {e}",
            "headings": [],
            "snippet": "",
            "keywords": [],
        }

    frontmatter = parse_frontmatter(raw_text)
    headings = extract_headings(raw_text)
    snippet = extract_snippet(raw_text, snippet_length)
    keywords = extract_keywords(raw_text, headings)

    # Tags are an explicit, human-set signal — cheap and reliable, so they go in
    # front of the regex-guessed keywords rather than competing with them for the cap.
    tags = frontmatter.get("tags", [])
    if tags:
        keywords = list(dict.fromkeys([str(t) for t in tags] + keywords))[:MAX_KEYWORDS_PER_FILE]

    return {
        "path": str(path.relative_to(vault_path)),
        "type": frontmatter.get("type"),
        "domain": frontmatter.get("domain"),
        "status": frontmatter.get("status"),
        "project": frontmatter.get("project"),
        "headings": headings,
        "snippet": snippet,
        "keywords": keywords,
        "mtime": int(path.stat().st_mtime),
    }


def build_index(vault_path: Path, output_path: Path, snippet_length: int):
    files = []
    for md_path in scan_markdown_files(vault_path):
        files.append(parse_file(md_path, vault_path, snippet_length))

    index = {
        "vault_path": str(vault_path.resolve()),
        "indexed_at": int(time.time()),
        "file_count": len(files),
        "files": sorted(files, key=lambda f: f["path"]),
    }

    output_path.write_text(json.dumps(index, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Indexed {len(files)} files -> {output_path}")


# ----------------------------------------------------------------------------
# WATCH MODE (optional, requires `watchdog`)
# ----------------------------------------------------------------------------

def run_watch(vault_path: Path, output_path: Path, snippet_length: int):
    try:
        from watchdog.observers import Observer
        from watchdog.events import FileSystemEventHandler
    except ImportError:
        print(
            "watchdog is not installed — falling back to a one-time build.\n"
            "Install it with: pip install watchdog --break-system-packages\n"
            "(then re-run with --watch for live rebuilding)"
        )
        build_index(vault_path, output_path, snippet_length)
        return

    class RebuildHandler(FileSystemEventHandler):
        def __init__(self):
            self._last_run = 0.0
            self._debounce_seconds = 1.5  # avoid rebuild storms on rapid saves

        def _maybe_rebuild(self, event):
            if event.is_directory or not event.src_path.endswith(".md"):
                return
            now = time.time()
            if now - self._last_run < self._debounce_seconds:
                return
            self._last_run = now
            print(f"Change detected: {event.src_path}")
            build_index(vault_path, output_path, snippet_length)

        def on_modified(self, event):
            self._maybe_rebuild(event)

        def on_created(self, event):
            self._maybe_rebuild(event)

        def on_deleted(self, event):
            self._maybe_rebuild(event)

        def on_moved(self, event):
            self._maybe_rebuild(event)

    print("Building initial index...")
    build_index(vault_path, output_path, snippet_length)

    observer = Observer()
    observer.schedule(RebuildHandler(), str(vault_path), recursive=True)
    observer.start()
    print(f"Watching {vault_path} for changes (Ctrl+C to stop)...")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        print("\nStopped watching.")
    observer.join()


# ----------------------------------------------------------------------------
# CLI ENTRYPOINT
# ----------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Build a compact INDEX.json for a Markdown vault.")
    parser.add_argument("--vault", default=VAULT_PATH, help=f"Vault root path (default: {VAULT_PATH})")
    parser.add_argument("--output", default=None,
                         help=f"Output JSON path (default: {OUTPUT_FILE} inside --vault)")
    parser.add_argument("--snippet-length", type=int, default=SNIPPET_LENGTH,
                         help=f"Max snippet chars (default: {SNIPPET_LENGTH})")
    parser.add_argument("--watch", action="store_true",
                         help="Watch the vault and rebuild on changes (requires `watchdog`)")
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    output_path = Path(args.output).resolve() if args.output else vault_path / OUTPUT_FILE

    if not vault_path.exists():
        print(f"Error: vault path does not exist: {vault_path}")
        sys.exit(1)

    if args.watch:
        run_watch(vault_path, output_path, args.snippet_length)
    else:
        build_index(vault_path, output_path, args.snippet_length)


if __name__ == "__main__":
    main()
