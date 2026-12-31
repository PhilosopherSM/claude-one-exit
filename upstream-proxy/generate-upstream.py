#!/usr/bin/env python3
"""Generate local, no-DNS upstream gateway configs from a Clash/Mihomo YAML profile or URL.

The subscription stays on the host. This script resolves node hostnames on the host
and writes up to 3 distinct IPv4 TCP endpoints into local files (`upstream.local.yaml`,
`generated-provider.local.yaml`, `.env`) configured with `dns.enable: false`,
`MATCH,REJECT`, and automatic failover (`fallback`, `max-failed-times: 2`).

All proxy protocol handling is delegated directly to Mihomo; this script only
resolves hostnames to IPv4, filters TCP-compatible nodes for the fail-closed
firewall, and strips container-unsafe routing overrides.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import ipaddress
import json
import os
import pathlib
import socket
import time
import urllib.request
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parent
MIHOMO_BIND_IP = "172.29.62.2"
MIHOMO_PORT = 7890
DEFAULT_FALLBACK_COUNT = 3

# All TCP-capable protocols natively supported by Mihomo.
# UDP-only protocols (hysteria, hysteria2, tuic, wireguard, masque) are skipped
# because the fail-closed Mihomo firewall allowlists TCP endpoints only.
TCP_PROTOCOLS = frozenset({
    "trojan",
    "mieru",
    "ss",
    "ssr",
    "vmess",
    "vless",
    "anytls",
    "http",
    "socks5",
    "snell",
})
TLS_SNI_PROTOCOLS = frozenset({"trojan", "vless", "vmess", "anytls"})
UNSAFE_KEYS = frozenset({"dialer-proxy", "interface-name", "routing-mark"})
INFO_NODE_KEYWORDS = ("更新订阅", "剩余流量", "套餐到期", "过期时间", "官网", "熊云.boo")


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


def fetch_subscription(url: str, dest_path: pathlib.Path, timeout: float = 20.0) -> pathlib.Path:
    """Download a Clash/Mihomo YAML subscription on the host and save it locally."""
    url = url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError("Subscription URL must start with http:// or https://")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "clash.meta/v1.19.34",
            "Accept": "application/yaml, text/yaml, text/plain, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    parsed = yaml.safe_load(raw)
    if not isinstance(parsed, dict) or not isinstance(parsed.get("proxies"), list) or not parsed["proxies"]:
        raise ValueError(
            "Downloaded content is not a valid Clash/Mihomo YAML with a 'proxies' list. "
            "Make sure you are using the Clash / Mihomo subscription link."
        )
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_path.write_text(raw, encoding="utf-8")
    return dest_path


def _is_tcp_compatible(node: dict[str, Any]) -> bool:
    name = str(node.get("name", ""))
    if any(kw in name for kw in INFO_NODE_KEYWORDS):
        return False
    node_type = str(node.get("type", "")).lower()
    if node_type not in TCP_PROTOCOLS:
        return False
    if node_type == "mieru" and str(node.get("transport", "")).upper() != "TCP":
        return False
    network = str(node.get("network", "tcp")).lower()
    if network in ("quic", "kcp", "udp"):
        return False
    return True


def collect_candidates(
    nodes: list[dict[str, Any]],
    resolver=resolve_ipv4,
    max_workers: int = 16,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Filter TCP-compatible Mihomo nodes and resolve hostnames to public IPv4."""
    raw_valid: list[dict[str, Any]] = []
    hosts_to_resolve: set[str] = set()
    for node in nodes:
        if not isinstance(node, dict) or not _is_tcp_compatible(node):
            continue
        server = str(node.get("server", "")).strip()
        if not server:
            continue
        try:
            port = int(node["port"])
            if not (1 <= port <= 65535):
                continue
        except (KeyError, TypeError, ValueError):
            continue
        raw_valid.append(node)
        hosts_to_resolve.add(server)

    # Resolve unique hostnames concurrently on the host.
    resolved_cache: dict[str, str] = {}
    resolve_errors: dict[str, str] = {}
    if resolver is resolve_ipv4 and len(hosts_to_resolve) > 1:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(max_workers, len(hosts_to_resolve))) as pool:
            futs = {pool.submit(resolver, h): h for h in hosts_to_resolve}
            for fut in concurrent.futures.as_completed(futs):
                h = futs[fut]
                try:
                    resolved_cache[h] = fut.result()
                except Exception as exc:
                    resolve_errors[h] = str(exc)
    else:
        for h in hosts_to_resolve:
            try:
                resolved_cache[h] = resolver(h)
            except Exception as exc:
                resolve_errors[h] = str(exc)

    candidates: list[dict[str, Any]] = []
    failures: list[str] = []
    for node in raw_valid:
        original = str(node["server"]).strip()
        orig_name = str(node.get("name") or node.get("type") or "node").strip()
        if original in resolve_errors:
            failures.append(f"{orig_name}: {resolve_errors[original]}")
            continue
        resolved_ip = resolved_cache.get(original, "")
        try:
            if not ipaddress.IPv4Address(resolved_ip).is_global:
                continue
        except ValueError:
            failures.append(f"{orig_name}: non-IPv4 address {resolved_ip}")
            continue

        item = dict(node)
        item["type"] = str(item["type"]).lower()
        item["port"] = int(item["port"])
        item["server"] = resolved_ip
        item["_orig_name"] = orig_name
        item["_orig_server"] = original
        item["name"] = f"{orig_name} [resolved]"

        if item["type"] in TLS_SNI_PROTOCOLS:
            needs_sni = item["type"] in ("trojan", "anytls") or bool(item.get("tls")) or bool(item.get("reality-opts"))
            if needs_sni and not _is_ip(original):
                if item["type"] in ("trojan", "anytls"):
                    item.setdefault("sni", original)
                else:
                    item.setdefault("servername", original)

        candidates.append(item)

    return candidates, failures


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def probe_tcp_latency(ip: str, port: int, timeout: float = 2.0) -> int | None:
    """Measure TCP handshake RTT in milliseconds from the host, or None on timeout/error."""
    t0 = time.monotonic()
    try:
        with socket.create_connection((ip, int(port)), timeout=timeout):
            return max(1, int(round((time.monotonic() - t0) * 1000)))
    except OSError:
        return None


def probe_candidates(candidates: list[dict[str, Any]], timeout: float = 2.0, max_workers: int = 24) -> dict[tuple[str, int], int | None]:
    """Concurrently probe TCP latency for unique (server, port) endpoints."""
    unique_eps = list({(str(c["server"]), int(c["port"])) for c in candidates})
    results: dict[tuple[str, int], int | None] = {}
    if not unique_eps:
        return results
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(max_workers, len(unique_eps))) as pool:
        futs = {pool.submit(probe_tcp_latency, ip, port, timeout): (ip, port) for ip, port in unique_eps}
        for fut in concurrent.futures.as_completed(futs):
            ep = futs[fut]
            try:
                results[ep] = fut.result()
            except Exception:
                results[ep] = None
    return results


def sanitize_node(selected: dict[str, Any], name: str = "UPLINK") -> dict[str, Any]:
    """Pass full Mihomo node fields through while enforcing container safety & no-UDP."""
    entry = {
        k: v
        for k, v in selected.items()
        if not str(k).startswith("_") and k not in UNSAFE_KEYS
    }
    entry["name"] = name
    entry["udp"] = False
    return entry


def select_failover_pool(
    candidates: list[dict[str, Any]],
    start_index: int = 0,
    count: int = DEFAULT_FALLBACK_COUNT,
    selected_names: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Select up to `count` distinct (server, port) endpoints.

    If `selected_names` is provided, those nodes are selected in the exact user order first.
    """
    if not candidates:
        return []
    if selected_names:
        by_name: dict[str, dict[str, Any]] = {}
        for c in candidates:
            by_name.setdefault(c.get("_orig_name", c["name"]), c)
            by_name.setdefault(c["name"], c)
        chosen: list[dict[str, Any]] = []
        seen_eps: set[tuple[str, int]] = set()
        for nm in selected_names:
            c = by_name.get(nm)
            if not c:
                continue
            key = (str(c["server"]), int(c["port"]))
            if key in seen_eps:
                continue
            seen_eps.add(key)
            chosen.append(c)
            if len(chosen) >= max(1, count):
                break
        if chosen:
            return chosen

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


def load_candidates_from_profile(profile_path: pathlib.Path, resolver=resolve_ipv4) -> tuple[list[dict[str, Any]], list[str]]:
    if not profile_path.is_file():
        raise SystemExit(
            f"Upstream subscription file not found: {profile_path}\n"
            "Set CLAUDE_ONE_EXIT_PROFILE or pass --profile <path/to/profile.yaml>."
        )
    source = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
    nodes = source.get("proxies") or []
    return collect_candidates(nodes, resolver=resolver)


def generate_configs(
    profile_path: pathlib.Path,
    out_dir: pathlib.Path = ROOT,
    index: int = 0,
    count: int = DEFAULT_FALLBACK_COUNT,
    remember_active: bool = False,
    resolver=resolve_ipv4,
    selected_names: list[str] | None = None,
    auto_fastest: bool = False,
    candidates_override: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Generate `.env`, `upstream.local.yaml`, and `generated-provider.local.yaml` with fallback."""
    if candidates_override is not None:
        candidates = list(candidates_override)
        failures: list[str] = []
    else:
        candidates, failures = load_candidates_from_profile(profile_path, resolver=resolver)

    if not candidates:
        detail = "\n".join(failures)
        raise SystemExit(f"No usable public IPv4 TCP proxy endpoints found.\n{detail}".strip())

    if auto_fastest and not selected_names:
        latencies = probe_candidates(candidates)
        candidates.sort(
            key=lambda item: (
                latencies.get((str(item["server"]), int(item["port"]))) is None,
                latencies.get((str(item["server"]), int(item["port"]))) or 999999,
            )
        )
    elif not selected_names:
        pref_file = out_dir / "preferred.local"
        if pref_file.exists():
            preferred_name = pref_file.read_text(encoding="utf-8").strip()
            candidates.sort(key=lambda item: item["name"] != preferred_name and item.get("_orig_name") != preferred_name)

    pool = select_failover_pool(
        candidates,
        start_index=index % len(candidates),
        count=count,
        selected_names=selected_names,
    )
    uplinks = [sanitize_node(item, name=f"UPLINK_{i + 1}") for i, item in enumerate(pool)]

    if remember_active:
        (out_dir / "preferred.local").write_text(pool[0]["name"], encoding="utf-8")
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
    (out_dir / "active-nodes.local.json").write_text(
        json.dumps(
            {
                "updated_at": int(time.time()),
                "nodes": [
                    {
                        "name": item.get("_orig_name", item["name"]),
                        "type": item.get("type", ""),
                        "endpoint": f"{item['server']}:{item['port']}",
                    }
                    for item in pool
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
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
        "--url",
        default="",
        help="Download Clash/Mihomo YAML subscription from URL to upstream-proxy/subscription.local.yaml first.",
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
    parser.add_argument(
        "--auto-fastest",
        action="store_true",
        help="Probe TCP latency from host and pick the fastest distinct endpoints.",
    )
    args = parser.parse_args(argv)

    if args.url:
        profile_path = fetch_subscription(args.url, ROOT / "subscription.local.yaml")
    elif args.profile:
        profile_path = pathlib.Path(args.profile)
    else:
        raise SystemExit(
            "Missing subscription source. Pass --profile <path/to/profile.yaml>, --url <https://...>, "
            "or set CLAUDE_ONE_EXIT_PROFILE."
        )

    pool = generate_configs(
        profile_path=profile_path,
        out_dir=ROOT,
        index=args.index,
        count=args.count,
        remember_active=os.environ.get("ONE_EXIT_REMEMBER_ACTIVE") == "1",
        auto_fastest=args.auto_fastest,
    )
    print(f"Configured {len(pool)} failover TCP endpoint(s) (max-failed-times=2).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
