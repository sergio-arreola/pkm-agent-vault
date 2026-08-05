#!/usr/bin/env python3
"""
prep_inbox.py — generate a compact triage manifest for 99-Inbox/

Purpose: let Claude classify inbox items (type/domain/tags/candidate links)
without reading every file's full content into context. Full reads are then
reserved for genuinely ambiguous cases or for preserving a concept/question's
exact original phrasing.

Usage:
    python3 prep_inbox.py [path-to-vault]

Defaults to the current directory if no path is given. Expects the standard
layout:
    <vault>/99-Inbox/*.md          (or 99-Inbox/reference/, 99-Inbox/own-notes/)
    <vault>/VAULT-INDEX.md         (optional — domain list)
    <vault>/INDEX.json             (optional — existing page titles/tags for link matching)

Output:
    <vault>/99-Inbox/000_Inbox_Manifest.md
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "is", "are", "was", "were", "be",
    "been", "being", "to", "of", "in", "on", "at", "for", "with", "as",
    "by", "this", "that", "it", "from", "i", "my", "we", "you", "your",
    "have", "has", "had", "not", "so", "if", "into", "about", "than",
    "then", "there", "their", "its", "will", "would", "can", "could",
    "should", "do", "does", "did", "just", "also", "up", "out", "over",
}

SNIPPET_CHARS = 300
KEYWORD_TOP_N = 8
LINK_SUGGESTIONS = 5


def word_tokens(text):
    return [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z\-]{2,}", text)]


def top_keywords(text, n=KEYWORD_TOP_N):
    words = [w for w in word_tokens(text) if w not in STOPWORDS]
    return [w for w, _ in Counter(words).most_common(n)]


def guess_type(path, text):
    """Cheap heuristic only — Claude makes the real call from this hint."""
    parts = {p.lower() for p in path.parts}
    if "reference" in parts:
        return "reference (folder hint)"
    if "own-notes" in parts:
        return "concept/question (folder hint)"
    url_count = len(re.findall(r"https?://", text))
    first_person = len(re.findall(r"\b(I|my|me)\b", text))
    if url_count >= 1 and first_person == 0:
        return "reference (heuristic)"
    if first_person >= 2:
        return "concept/question (heuristic)"
    return "unclear — needs full read"


def load_existing_titles(vault):
    """Pull existing page paths/keywords from INDEX.json if present, for link matching."""
    index_path = vault / "INDEX.json"
    titles = {}
    if index_path.exists():
        try:
            data = json.loads(index_path.read_text(encoding="utf-8"))
            entries = data.get("files", []) if isinstance(data, dict) else data
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                if entry.get("type") in ("moc", "log"):
                    continue
                path = entry.get("path")
                if not path:
                    continue
                title = Path(path).stem
                kw = {w.lower() for w in entry.get("keywords", [])}
                titles[title] = kw | set(word_tokens(title))
        except (json.JSONDecodeError, AttributeError):
            pass
    return titles


def candidate_links(keywords, existing_titles, n=LINK_SUGGESTIONS):
    kw_set = set(keywords)
    scored = []
    for title, title_words in existing_titles.items():
        overlap = kw_set & title_words
        if overlap:
            scored.append((len(overlap), title, sorted(overlap)))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return scored[:n]


def main():
    vault = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
    inbox = vault / "99-Inbox"

    if not inbox.exists():
        print(f"Error: {inbox} not found.")
        sys.exit(1)

    existing_titles = load_existing_titles(vault)

    files = sorted(
        f for f in inbox.rglob("*.md")
        if f.is_file()
        and f.name.lower() != "readme.md"
        and f.name != "000_Inbox_Manifest.md"
        and "_processed" not in f.relative_to(inbox).parts
    )

    if not files:
        print("Inbox is empty (besides README). Nothing to manifest.")
        return

    lines = ["# Inbox Manifest", f"Files found: {len(files)}\n"]

    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        rel = f.relative_to(inbox)
        snippet = text[:SNIPPET_CHARS].replace("\n", " ").strip()
        word_count = len(text.split())
        keywords = top_keywords(text)
        links = candidate_links(keywords, existing_titles)

        lines.append(f"## {rel}")
        lines.append(f"- Words: {word_count}")
        lines.append(f"- Type hint: {guess_type(f, text)}")
        lines.append(f"- Keywords: {', '.join(keywords) if keywords else '(none)'}")
        if links:
            link_str = "; ".join(
                f"{title} (shared: {', '.join(shared)})" for _, title, shared in links
            )
            lines.append(f"- Candidate links: {link_str}")
        else:
            lines.append("- Candidate links: none found")
        lines.append(f"- Snippet: {snippet}{'…' if len(text) > SNIPPET_CHARS else ''}")
        lines.append("")

    out_path = inbox / "000_Inbox_Manifest.md"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Manifest written: {out_path}")
    print(f"Files scanned: {len(files)}")
    print("Type hints and candidate links are heuristics for triage only —")
    print("Claude should still verify against actual content before proposing.")


if __name__ == "__main__":
    main()
