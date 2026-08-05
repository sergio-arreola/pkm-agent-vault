#!/usr/bin/env python3
"""
find_vault_gaps.py — Structural gap detection for the Obsidian knowledge_vault.

Successor to the old Logseq-era find_logseq_gaps.py. Key differences:
  - Reads frontmatter (type/domain/status/project), not just [[wikilinks]].
  - Real Louvain community detection + betweenness centrality (python-louvain +
    networkx), not naive degree-counting.
  - Distinguishes REAL links (target file exists) from STUB links (aspirational,
    target doesn't exist yet) — stubs never count toward connectivity metrics.
  - Excludes `type: moc` and `type: log` notes from the analysis graph — they're
    scaffolding/navigation, not ideas, and would artificially inflate centrality.
  - Emits both a human-readable Markdown report and a machine-readable JSON report
    (GAP_REPORT.json), keyed by the same `path` field build_index.py uses in
    INDEX.json, so the two can be cross-referenced by a Claude Code job.
  - Surfaces (but never applies) status-bump suggestions for concept notes, per
    the mechanical signals described in VAULT-INDEX.md.

This script never writes to your notes. It only reads the vault and writes its
own report files.

Usage:
    python3 find_vault_gaps.py                      # scan cwd, write reports there
    python3 find_vault_gaps.py --vault /path/to/vault
    python3 find_vault_gaps.py --min-cluster-size 3  # tune gap-pair sensitivity

Requires: networkx, python-louvain, pyyaml
    pip install networkx python-louvain pyyaml --break-system-packages
"""

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

try:
    import yaml
except ImportError:
    print("PyYAML is required: pip install pyyaml --break-system-packages", file=sys.stderr)
    sys.exit(1)

try:
    import networkx as nx
except ImportError:
    print("networkx is required: pip install networkx --break-system-packages", file=sys.stderr)
    sys.exit(1)

try:
    import community as community_louvain  # the `python-louvain` package
except ImportError:
    print(
        "python-louvain is required: pip install python-louvain --break-system-packages",
        file=sys.stderr,
    )
    sys.exit(1)

# ----------------------------------------------------------------------------
# CONFIGURATION
# ----------------------------------------------------------------------------

VAULT_PATH = "."
OUTPUT_MD = "GAP_REPORT.md"
OUTPUT_JSON = "GAP_REPORT.json"
EXCLUDED_DIRS = {".obsidian", "node_modules", ".git", "_processed", "Templates", "99-Inbox"}

# Root-level meta files — not knowledge notes, exclude by filename regardless of dir.
EXCLUDED_FILES = {"README.md", "VAULT-INDEX.md", OUTPUT_MD}

# Note types excluded from the analysis graph entirely — scaffolding, not ideas.
# They're still scanned (so their real links count for OTHER notes' connectivity,
# see note in build_graph), just not treated as graph nodes themselves.
EXCLUDED_TYPES = {"moc", "log"}

WEAK_LINK_MAX = 2          # degree 1-2 => "weakly connected"
MIN_CLUSTER_SIZE = 3       # clusters smaller than this are too small to call a "gap"
MIN_GAP_CLUSTER_SIZE_ARG = None  # set via CLI, falls back to MIN_CLUSTER_SIZE

# Mechanical status-bump suggestion thresholds — concept notes only. Question/
# reference/project maturity depends on content judgment, not link counts, so
# those are left to the semantic review job rather than guessed here.
CONCEPT_GROWING_AT = 2     # seed -> growing suggested at this many real backlinks
CONCEPT_MATURE_AT = 5      # growing -> mature suggested at this many real backlinks
# ...or immediately suggested if a project field is filled in, regardless of count.

FRONTMATTER_CAPTURE_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]+)?\]\]")


# ----------------------------------------------------------------------------
# PARSING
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


def parse_frontmatter(raw_text: str) -> dict:
    match = FRONTMATTER_CAPTURE_RE.match(raw_text)
    if not match:
        return {}
    try:
        data = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def extract_wikilink_targets(raw_text: str) -> set:
    """Wikilink targets, stripped of #heading anchors and |alias text."""
    body = FRONTMATTER_CAPTURE_RE.sub("", raw_text, count=1)
    return {m.group(1).strip() for m in WIKILINK_RE.finditer(body) if m.group(1).strip()}


def load_vault(vault_path: Path) -> dict:
    """
    Returns {page_name: {"path", "type", "domain", "status", "project", "links"}}
    page_name is the file stem — how Obsidian resolves [[wikilinks]].
    """
    pages = {}
    for md_path in scan_markdown_files(vault_path):
        try:
            raw_text = md_path.read_text(encoding="utf-8")
        except Exception as e:
            print(f"Warning: could not read {md_path}: {e}", file=sys.stderr)
            continue

        fm = parse_frontmatter(raw_text)
        page_name = md_path.stem
        pages[page_name] = {
            "path": str(md_path.relative_to(vault_path)),
            "type": fm.get("type"),
            "domain": fm.get("domain"),
            "status": fm.get("status"),
            "project": fm.get("project"),
            "links": extract_wikilink_targets(raw_text),
        }
    return pages


# ----------------------------------------------------------------------------
# GRAPH CONSTRUCTION
# ----------------------------------------------------------------------------

def build_graph(pages: dict):
    """
    Build the undirected analysis graph.

    - Nodes: pages whose type is not in EXCLUDED_TYPES.
    - Real edge: A links to B (or vice versa), both A and B exist as files, and
      neither is an excluded type.
    - Stub link: target doesn't exist as a file at all — tracked per-page, never
      becomes an edge.
    - Link to an excluded-type page (e.g. linking a MOC): also tracked separately
      as neither real (no edge added) nor stub (the target does exist) — this
      keeps MOC/log out of the graph without silently reclassifying real links
      to them as broken.
    """
    graph = nx.Graph()
    stub_links = defaultdict(set)
    excluded_type_links = defaultdict(set)

    analyzable = {name for name, p in pages.items() if p["type"] not in EXCLUDED_TYPES}
    for name in analyzable:
        graph.add_node(name, **{k: v for k, v in pages[name].items() if k != "links"})

    for name in analyzable:
        for target in pages[name]["links"]:
            if target not in pages:
                stub_links[name].add(target)
            elif target in analyzable:
                graph.add_edge(name, target)
            else:
                excluded_type_links[name].add(target)

    return graph, stub_links, excluded_type_links


# ----------------------------------------------------------------------------
# ANALYSIS
# ----------------------------------------------------------------------------

def compute_clusters(graph: nx.Graph) -> dict:
    """Louvain community detection. Returns {node: cluster_id}."""
    if graph.number_of_nodes() == 0:
        return {}
    return community_louvain.best_partition(graph)


def compute_betweenness(graph: nx.Graph) -> dict:
    if graph.number_of_nodes() < 3:
        return {n: 0.0 for n in graph.nodes()}
    return nx.betweenness_centrality(graph)


def find_structural_gaps(graph: nx.Graph, partition: dict, min_cluster_size: int):
    """
    Pairs of clusters that are each >= min_cluster_size but have zero or very
    few edges directly between them. Ranked by combined size (bigger disconnected
    clusters = more interesting gap).
    """
    clusters = defaultdict(list)
    for node, cluster_id in partition.items():
        clusters[cluster_id].append(node)
    big_clusters = {cid: nodes for cid, nodes in clusters.items() if len(nodes) >= min_cluster_size}

    cross_edges = defaultdict(int)
    for a, b in graph.edges():
        ca, cb = partition.get(a), partition.get(b)
        if ca != cb and ca in big_clusters and cb in big_clusters:
            key = tuple(sorted((ca, cb)))
            cross_edges[key] += 1

    gaps = []
    cluster_ids = sorted(big_clusters.keys())
    for i, cid_a in enumerate(cluster_ids):
        for cid_b in cluster_ids[i + 1:]:
            key = tuple(sorted((cid_a, cid_b)))
            edge_count = cross_edges.get(key, 0)
            if edge_count <= 1:  # 0 or 1 cross-links = still effectively a gap
                gaps.append({
                    "cluster_a": cid_a,
                    "cluster_a_nodes": sorted(big_clusters[cid_a]),
                    "cluster_b": cid_b,
                    "cluster_b_nodes": sorted(big_clusters[cid_b]),
                    "cross_edges": edge_count,
                    "combined_size": len(big_clusters[cid_a]) + len(big_clusters[cid_b]),
                })
    gaps.sort(key=lambda g: g["combined_size"], reverse=True)
    return gaps


def status_bump_suggestion(node: str, graph: nx.Graph, pages: dict) -> str | None:
    """Mechanical suggestion only — concept notes, based on real-link backlink
    count and presence of a filled `project` field. Never applied automatically."""
    page = pages[node]
    if page["type"] != "concept":
        return None
    status = page.get("status")
    degree = graph.degree(node)
    has_project = bool(page.get("project"))

    if status == "seed" and (degree >= CONCEPT_GROWING_AT or has_project):
        return "growing"
    if status == "growing" and (degree >= CONCEPT_MATURE_AT or has_project):
        return "mature"
    return None


# ----------------------------------------------------------------------------
# REPORT BUILDING
# ----------------------------------------------------------------------------

def build_report(vault_path: Path, min_cluster_size: int) -> dict:
    pages = load_vault(vault_path)
    graph, stub_links, excluded_type_links = build_graph(pages)
    partition = compute_clusters(graph)
    betweenness = compute_betweenness(graph)
    gaps = find_structural_gaps(graph, partition, min_cluster_size)

    analyzable_names = set(graph.nodes())
    excluded_names = set(pages.keys()) - analyzable_names
    excluded_by_type = defaultdict(int)
    for name in excluded_names:
        excluded_by_type[pages[name]["type"] or "unknown"] += 1

    orphans = [n for n in analyzable_names if graph.degree(n) == 0]
    weak = [n for n in analyzable_names if 0 < graph.degree(n) <= WEAK_LINK_MAX]

    status_suggestions = {}
    for n in analyzable_names:
        suggestion = status_bump_suggestion(n, graph, pages)
        if suggestion:
            status_suggestions[n] = suggestion

    files = []
    for name in sorted(analyzable_names):
        page = pages[name]
        files.append({
            "path": page["path"],
            "page_name": name,
            "type": page["type"],
            "domain": page["domain"],
            "status": page["status"],
            "project": page["project"],
            "cluster_id": partition.get(name),
            "betweenness": round(betweenness.get(name, 0.0), 4),
            "real_link_count": graph.degree(name),
            "stub_links": sorted(stub_links.get(name, [])),
            "status_suggestion": status_suggestions.get(name),
        })

    return {
        "vault_path": str(vault_path.resolve()),
        "generated_at": int(time.time()),
        "nodes_analyzed": len(analyzable_names),
        "nodes_excluded": {
            "total": len(excluded_names),
            "by_type": dict(excluded_by_type),
            "reason": "type in EXCLUDED_TYPES (moc, log) — scaffolding, not analyzed",
        },
        "structural_gaps": gaps,
        "orphans": sorted(orphans),
        "weakly_connected": sorted(weak),
        "status_suggestions": status_suggestions,
        "files": files,
    }


def render_markdown(report: dict) -> str:
    lines = [
        "# Gap Analysis Report",
        f"Generated: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(report['generated_at']))}",
        "",
        f"Nodes analyzed: {report['nodes_analyzed']}  |  "
        f"Excluded (moc/log): {report['nodes_excluded']['total']} "
        f"({report['nodes_excluded']['by_type']})",
        "",
        "## Structural Gaps",
        "Cluster pairs that are each substantial but barely connected to each other.",
        "",
    ]
    if not report["structural_gaps"]:
        lines.append("None found at the current cluster-size threshold.")
    for gap in report["structural_gaps"]:
        lines.append(
            f"- **Cluster {gap['cluster_a']}** "
            f"({', '.join(f'`{n}`' for n in gap['cluster_a_nodes'])}) "
            f"↔ **Cluster {gap['cluster_b']}** "
            f"({', '.join(f'`{n}`' for n in gap['cluster_b_nodes'])}) "
            f"— {gap['cross_edges']} cross-link(s)"
        )

    lines += ["", "## Orphans (0 real links)", ""]
    lines += [f"- `{n}`" for n in report["orphans"]] or ["None."]

    lines += ["", f"## Weakly Connected (1-{WEAK_LINK_MAX} real links)", ""]
    lines += [f"- `{n}`" for n in report["weakly_connected"]] or ["None."]

    lines += ["", "## Status Bump Suggestions (mechanical — review before applying)", ""]
    if report["status_suggestions"]:
        for name, suggestion in report["status_suggestions"].items():
            lines.append(f"- `{name}` → `{suggestion}`")
    else:
        lines.append("None.")

    lines += ["", "## Stub Links (linked but no file exists yet)", ""]
    stub_found = False
    for f in report["files"]:
        if f["stub_links"]:
            stub_found = True
            lines.append(f"- `{f['page_name']}` → " + ", ".join(f"`{s}`" for s in f["stub_links"]))
    if not stub_found:
        lines.append("None.")

    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Detect structural gaps in the Obsidian vault.")
    parser.add_argument("--vault", default=VAULT_PATH)
    parser.add_argument("--output-md", default=None,
                         help=f"Markdown report path (default: {OUTPUT_MD} inside --vault)")
    parser.add_argument("--output-json", default=None,
                         help=f"JSON report path (default: {OUTPUT_JSON} inside --vault)")
    parser.add_argument("--min-cluster-size", type=int, default=MIN_CLUSTER_SIZE)
    args = parser.parse_args()

    vault_path = Path(args.vault).resolve()
    if not vault_path.exists():
        print(f"Error: vault path does not exist: {vault_path}", file=sys.stderr)
        sys.exit(1)

    report = build_report(vault_path, args.min_cluster_size)

    json_path = Path(args.output_json).resolve() if args.output_json else vault_path / OUTPUT_JSON
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    md_path = Path(args.output_md).resolve() if args.output_md else vault_path / OUTPUT_MD
    md_path.write_text(render_markdown(report), encoding="utf-8")

    print(f"Analyzed {report['nodes_analyzed']} notes -> {md_path}, {json_path}")


if __name__ == "__main__":
    main()
