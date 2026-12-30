#!/usr/bin/env bash
# End-to-end 4-container verification for upstream-proxy (fixture + mihomo + tailscale + probe).
# Uses an isolated Compose project name (-p one-exit-ci-e2e) and non-overlapping subnets so it
# never collides with any running production stack.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR/upstream-proxy"

E2E_DIR="$(mktemp -d)"
cleanup() {
  docker compose -p one-exit-ci-e2e \
    --env-file "$E2E_DIR/e2e.env" \
    -f compose.yaml -f compose.verify.yaml -f "$E2E_DIR/override.yaml" \
    --profile verify down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$E2E_DIR"
}
trap cleanup EXIT

sed 's/172\.29\.62\.2/172.29.64.2/g' upstream.verify.yaml > "$E2E_DIR/upstream.e2e.yaml"
cat > "$E2E_DIR/e2e.env" << EOF
UPSTREAM_IP=172.29.63.2
UPSTREAM_PORT=7890
MIHOMO_CONFIG=$E2E_DIR/upstream.e2e.yaml
MIHOMO_PROVIDER=$PWD/fixture.yaml
EOF

cat > "$E2E_DIR/override.yaml" << 'EOF'
services:
  mihomo:
    networks:
      tunnel-link:
        ipv4_address: 172.29.64.2
    command:
      - |
        iptables -w -P OUTPUT DROP
        iptables -w -P INPUT DROP
        iptables -w -P FORWARD DROP
        iptables -w -A INPUT -m conntrack --ctstate ESTABLISHED -j ACCEPT
        iptables -w -A INPUT -s 172.29.64.3/32 -d 172.29.64.2/32 -p tcp --dport 7890 -j ACCEPT
        iptables -w -A OUTPUT -s 172.29.64.2/32 -d 172.29.64.3/32 -p tcp --sport 7890 -m conntrack --ctstate ESTABLISHED -j ACCEPT
        iptables -w -A OUTPUT -d "$$PEER_IP/32" -p tcp --dport "$$PEER_PORT" -j ACCEPT
        exec /mihomo -f /etc/mihomo-in.yaml
  tailscale:
    hostname: one-exit-ci-e2e
    networks:
      tunnel-link:
        ipv4_address: 172.29.64.3
    environment:
      HTTP_PROXY: http://172.29.64.2:7890
      HTTPS_PROXY: http://172.29.64.2:7890
    command:
      - |
        iptables -w -P OUTPUT DROP
        iptables -w -P FORWARD DROP
        ip -4 rule add pref 5100 to 172.29.64.2/32 lookup main
        iptables -w -A OUTPUT -o eth0 -d 172.29.64.2/32 -p tcp --dport 7890 -m cgroup --path / -m owner --uid-owner 0 -j ACCEPT
        iptables -w -A OUTPUT -o lo -d 127.0.0.1/32 -j ACCEPT
        for dst in 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.168.0.0/16; do
          iptables -w -A OUTPUT -o tailscale0 -d "$$dst" -j DROP
        done
        iptables -w -A OUTPUT -o tailscale0 -j ACCEPT
        exec tailscaled --tun=tailscale0 --statedir=/var/lib/tailscale
    healthcheck:
      test:
        - CMD-SHELL
        - >-
          test -S /var/run/tailscale/tailscaled.sock &&
          iptables -S OUTPUT | grep -Fxq -- '-P OUTPUT DROP' &&
          iptables -C OUTPUT -o eth0 -d 172.29.64.2/32 -p tcp --dport 7890 -m cgroup --path / -m owner --uid-owner 0 -j ACCEPT &&
          test "$$(cat /proc/sys/net/ipv6/conf/all/disable_ipv6)" = 1
networks:
  tunnel-link:
    ipam:
      config: [{subnet: 172.29.64.0/29}]
EOF

docker compose -p one-exit-ci-e2e \
  --env-file "$E2E_DIR/e2e.env" \
  -f compose.yaml -f compose.verify.yaml -f "$E2E_DIR/override.yaml" \
  --profile verify up -d --wait --wait-timeout 45

docker compose -p one-exit-ci-e2e \
  --env-file "$E2E_DIR/e2e.env" \
  -f compose.yaml -f compose.verify.yaml -f "$E2E_DIR/override.yaml" \
  --profile verify ps

ts_ns="$(docker exec one-exit-ci-e2e-tailscale-1 readlink /proc/self/ns/net)"
pr_ns="$(docker exec one-exit-ci-e2e-probe-1 readlink /proc/self/ns/net)"
test "$ts_ns" = "$pr_ns"
echo "PASS: probe shares tailscale netns"

if docker exec one-exit-ci-e2e-probe-1 curl -4 --noproxy '*' -fsS --max-time 3 http://1.1.1.1 >/dev/null 2>&1; then
  echo "FAIL: probe leaked direct egress to 1.1.1.1" >&2
  exit 1
fi
echo "PASS: kill-switch blocks direct internet egress from probe"

if docker exec one-exit-ci-e2e-probe-1 curl -4 --noproxy '*' -fsS --max-time 3 http://172.29.64.2:7890 >/dev/null 2>&1; then
  echo "FAIL: probe bypassed cgroup isolation to reach mihomo" >&2
  exit 1
fi
echo "PASS: cgroup isolation blocks probe from reaching mihomo directly"

docker exec one-exit-ci-e2e-tailscale-1 sh -ec 'nc -z -w 2 172.29.64.2 7890'
echo "PASS: tailscale root cgroup reaches mihomo proxy port"

# Mid-session upstream disconnect kill-switch test:
docker stop one-exit-ci-e2e-fixture-1 >/dev/null
echo "INFO: stopped upstream proxy fixture mid-session"

if docker exec one-exit-ci-e2e-tailscale-1 sh -ec 'nc -z -w 2 1.1.1.1 443' 2>/dev/null; then
  echo "FAIL: tailscale leaked to direct internet after upstream drop!" >&2
  exit 1
fi
echo "PASS: after upstream drop, tailscale is blocked from direct internet"

if docker exec one-exit-ci-e2e-probe-1 curl -4 --noproxy '*' -fsS --max-time 3 https://api.ipify.org >/dev/null 2>&1; then
  echo "FAIL: probe leaked to internet after upstream drop!" >&2
  exit 1
fi
echo "PASS: after upstream drop, probe is completely cut off (zero leak)"

cleanup
trap - EXIT
echo "PASS: isolated E2E stack cleaned up"
docker ps --format '{{.Names}}\t{{.Status}}'
