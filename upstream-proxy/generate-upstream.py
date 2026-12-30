#!/usr/bin/env python3
"""Generate local, no-DNS upstream gateway configs from a Clash/Mihomo YAML profile.

The subscription stays on the host. This script resolves node hostnames on the host
and writes up to 3 distinct IPv4 TCP endpoints into local files (`upstream.local.yaml`,
`generated-provider.local.yaml`, `.env`) configured with `dns.enable: false`,
`MATCH,REJECT`, and automatic failover (`fallback`, `max-failed-times: 2`).
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import pathlib
import socket
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parent
MIHOMO_BIND_IP = "172.29.62.2"
MIHOMO_PORT = 7890
SUPPORTED_TYPES = frozenset({"mieru", "trojan"})
DEFAULT_FALLBACK_COUNT = 3


def resolve_ipv4(host: str) -> str:
    """Resolve a hostname or IPv4 literal to a deterministic IPv4 address."""
    try:
        return str(ipaddress.IPv4Address(host))
    except ValueError:
        pass
    addresses = [
        sockaddr[0]
        for family, _, _, _, sockaddr in socket.getaddrinfo(host, None, socket.AF_INET)
        if family == socket.AF_INET
    ]
    if not addresses:
        raise RuntimeError(f"No IPv4 address found for upstream node: {host}")
    return sorted(set(addresses))[0]


def collect_candidates(nodes: list[dict[str, Any]], resolver=resolve_ipv4) -> tuple[list[dict[str, Any]], list[str]]:
    """Filter supported TCP IPv4 upstream nodes and resolve hostnames."""
    candidates: list[dict[str, Any]] = []
    failures: list[str] = []

    for node in nodes:
        if not isinstance(node, dict) or node.get("type") not in SUPPORTED_TYPES:
            continue
        if not node.get("server"):
            continue
        try:
            item = dict(node)
            original = str(item["server"])
            resolved_ip = resolver(original)
            if not ipaddress.IPv4Address(resolved_ip).is_global:
                continue
            port = int(item["port"])
            if not (1 <= port <= 65535):
                continue

            node_type = item["type"]
            if node_type == "mieru" and item.get("transport") != "TCP":
                continue
            if node_type == "trojan" and item.get("network", "tcp") != "tcp":
                continue

            item["server"] = resolved_ip
            item["name"] = f"{item.get('name', node_type)} [resolved]"
            if node_type == "trojan":
                item.setdefault("sni", original)
                item.setdefault("servername", original)
            candidates.append(item)
        except Exception as exc:
            failures.append(f"{node.get('name', node.get('server'))}: {exc}")

    return candidates, failures


def sanitize_node(selected: dict[str, Any], name: str = "UPLINK") -> dict[str, Any]:
    """Strip unneeded fields and return a minimal Mihomo proxy entry."""
    if selected["type"] == "trojan":
        allowed = ("type", "port", "server", "password", "sni", "network")
    else:
        allowed = ("type", "port", "server", "username", "password", "transport", "traffic-pattern", "multiplexing")
    entry = {k: selected[k] for k in allowed if k in selected}
    entry["name"] = name
    entry["udp"] = False
    return entry


def select_failover_pool(candidates: list[dict[str, Any]], start_index: int = 0, count: int = DEFAULT_FALLBACK_COUNT) -> list[dict[str, Any]]:
    """Select up to `count` distinct (server, port) endpoints starting at `start_index`."""
    if not candidates:
        return []
    ordered = candidates[start_index:] + candidates[:start_index]
    pool: list[dict[str, Any]] = []
    seen_endpoints: set[tuple[str, int]] = set()
    for item in ordered:
        key = (str(item["server"]), int(item["port"]))
        if key in seen_endpoints:
            continue
        seen_endpoints.add(key)
        pool.append(item)
        if len(pool) >= max(1, count):
            break
    return pool


def generate_configs(
    profile_path: pathlib.Path,
    out_dir: pathlib.Path = ROOT,
    index: int = 0,
    count: int = DEFAULT_FALLBACK_COUNT,
    remember_active: bool = False,
    resolver=resolve_ipv4,
) -> list[dict[str, Any]]:
    """Generate `.env`, `upstream.local.yaml`, and `generated-provider.local.yaml` with fallback."""
    if not profile_path.is_file():
        raise SystemExit(
            f"Upstream subscription file not found: {profile_path}\n"
            "Set CLAUDE_ONE_EXIT_PROFILE or pass --profile <path/to/profile.yaml>."
        )

    source = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
    nodes = source.get("proxies") or []
    candidates, failures = collect_candidates(nodes, resolver=resolver)
    if not candidates:
        detail = "\n".join(failures)
        raise SystemExit(f"No usable public IPv4 TCP mieru/trojan endpoints found.\n{detail}".strip())

    pref_file = out_dir / "preferred.local"
    if pref_file.exists():
        preferred_name = pref_file.read_text(encoding="utf-8").strip()
        candidates.sort(key=lambda item: item["name"] != preferred_name)

    pool = select_failover_pool(candidates, start_index=index % len(candidates), count=count)
    uplinks = [sanitize_node(item, name=f"UPLINK_{i + 1}") for i, item in enumerate(pool)]

    if remember_active:
        pref_file.write_text(pool[0]["name"], encoding="utf-8")
        return pool

    (out_dir / "generated-provider.local.yaml").write_text(
        yaml.safe_dump({"proxies": uplinks}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    config = {
        "port": MIHOMO_PORT,
        "allow-lan": True,
        "bind-address": MIHOMO_BIND_IP,
        "mode": "rule",
        "log-level": "warning",
        "ipv6": False,
        "dns": {"enable": False},
        "proxy-providers": {
            "upstream": {"type": "file", "path": "/root/.config/mihomo/provider.yaml"}
        },
        "proxy-groups": [
            {
                "name": "ONLY_PROXY",
                "type": "fallback",
                "use": ["upstream"],
                "url": "https://controlplane.tailscale.com/key?v=148",
                "interval": 30,
                "timeout": 5000,
                "max-failed-times": 2,
            }
        ],
        "rules": [
            "DOMAIN-SUFFIX,tailscale.com,ONLY_PROXY",
            "MATCH,REJECT",
        ],
    }
    (out_dir / "upstream.local.yaml").write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    endpoints_csv = ",".join(f"{item['server']}:{item['port']}" for item in pool)
    (out_dir / ".env").write_text(
        f"UPSTREAM_IP={pool[0]['server']}\n"
        f"UPSTREAM_PORT={pool[0]['port']}\n"
        f"UPSTREAM_ENDPOINTS={endpoints_csv}\n"
        "MIHOMO_CONFIG=./upstream.local.yaml\n",
        encoding="utf-8",
    )
    return pool


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate local no-DNS Mihomo upstream configs with fallback.")
    parser.add_argument(
        "--profile",
        default=os.environ.get("CLAUDE_ONE_EXIT_PROFILE", ""),
        help="Path to local Clash/Mihomo YAML subscription file (or set CLAUDE_ONE_EXIT_PROFILE).",
    )
    parser.add_argument(
        "--index",
        type=int,
        default=int(os.environ.get("ONE_EXIT_INDEX", "0")),
        help="Primary candidate index (default: 0).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=int(os.environ.get("ONE_EXIT_FALLBACK_COUNT", str(DEFAULT_FALLBACK_COUNT))),
        help="Number of distinct failover endpoints to allowlist (default: 3).",
    )
    args = parser.parse_args(argv)
    if not args.profile:
        raise SystemExit(
            "Missing subscription path. Pass --profile <path/to/profile.yaml> "
            "or set CLAUDE_ONE_EXIT_PROFILE."
        )

    pool = generate_configs(
        profile_path=pathlib.Path(args.profile),
        out_dir=ROOT,
        index=args.index,
        count=args.count,
        remember_active=os.environ.get("ONE_EXIT_REMEMBER_ACTIVE") == "1",
    )
    print(f"Configured {len(pool)} failover TCP endpoint(s) (max-failed-times=2).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
