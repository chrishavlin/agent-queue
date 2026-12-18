#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "networkx>=3.2",
#   "pyvis>=0.3.2",
# ]
# ///
"""Draw the plan of `agent-queue --dry-run --graph` as an interactive HTML page.

    agent-queue --dry-run --graph | scripts/dag_viz.py [-o plan.html] [--open]

The base branch is at the top and every issue sits below what it depends on. Solid arrows
point to the branch an issue starts from, dashed ones to its other dependencies, red ones from
a blocked issue to what holds it back. Hover a node for details; click it to open the issue.
"""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path
from typing import Any, TextIO

import networkx as nx
from pyvis.network import Network

GRAPH_VERSION = 1

NODE_COLORS = {
    "run": "#cfe3ff",
    "blocked": "#fde2e1",
    "branch": "#d9f2d9",
    "open PR": "#e8dcff",
    "open": "#fff3c4",
    "closed": "#e6e6e6",
}
EDGE_STYLES: dict[str, dict[str, Any]] = {
    "base": {"color": "#444444", "dashes": False, "width": 2},
    "depends": {"color": "#888888", "dashes": True, "width": 1},
    "waits": {"color": "#b60205", "dashes": True, "width": 2},
}
OPTIONS = {
    "layout": {
        "hierarchical": {
            "enabled": True,
            "direction": "DU",
            "sortMethod": "directed",
            "levelSeparation": 110,
            "nodeSpacing": 260,
        }
    },
    "physics": {"enabled": False},
    "interaction": {"hover": True},
    "nodes": {"margin": 10, "font": {"face": "sans-serif"}},
    "edges": {"arrows": {"to": {"enabled": True, "scaleFactor": 0.6}}, "smooth": False},
}
OPEN_ON_CLICK = """
<script>
network.on("click", (params) => {
  const node = params.nodes.length ? nodes.get(params.nodes[0]) : null;
  if (node && node.url) window.open(node.url, "_blank", "noopener");
});
</script>
"""


def load(stream: TextIO) -> nx.DiGraph:
    data = json.load(stream)
    if data.get("version") != GRAPH_VERSION:
        sys.exit(f"dag_viz: expected graph version {GRAPH_VERSION}, got {data.get('version')}")
    return nx.node_link_graph(data, directed=True, edges="edges")


def label(node: dict[str, Any]) -> str:
    title = node.get("title", "")
    match node["kind"]:
        case "run":
            return f"{node['step']}. {title}"
        case "blocked":
            return f"✗ {title}"
        case "dependency":
            return f"#{node['number']} {title}\n({node['state']})"
        case _:
            return title


def tooltip(node_id: str, node: dict[str, Any]) -> str:
    fields = [
        ("issue", node_id if node["kind"] != "branch" else ""),
        ("priority", node.get("prio", "")),
        ("branch", node.get("branch", "")),
        ("based on", node.get("base", "")),
        ("state", node.get("state", "")),
        ("PR", node.get("pr_url", "")),
        ("why", node.get("reason", "")),
    ]
    return "\n".join([node.get("title", "")] + [f"{k}: {v}" for k, v in fields if v])


def color(node: dict[str, Any]) -> str:
    return NODE_COLORS.get(node.get("state", node["kind"]), NODE_COLORS["run"])


def build(graph: nx.DiGraph) -> Network:
    net = Network(height="100vh", width="100%", directed=True, cdn_resources="in_line")
    for node_id, node in graph.nodes(data=True):
        net.add_node(
            node_id,
            label=label(node),
            title=tooltip(node_id, node),
            color=color(node),
            shape="box",
            url=node.get("pr_url") or node.get("url", ""),
        )
    for source, target, edge in graph.edges(data=True):
        net.add_edge(source, target, title=edge["kind"], **EDGE_STYLES[edge["kind"]])
    net.set_options(json.dumps(OPTIONS))
    return net


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-o", "--output", type=Path, default=Path("agent-queue-plan.html"))
    parser.add_argument("--open", action="store_true", help="open the page in a browser")
    args = parser.parse_args()

    html = build(load(sys.stdin)).generate_html()
    args.output.write_text(html.replace("</body>", OPEN_ON_CLICK + "</body>", 1))
    print(args.output.resolve())
    if args.open:
        webbrowser.open(args.output.resolve().as_uri())


if __name__ == "__main__":
    main()
