#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${NAMESPACE:-rbac-lab}"
APP_URL="${APP_URL:-http://10.10.10.10:30080}"

echo "=== Kubernetes objects ==="
kubectl -n "$NAMESPACE" get all -o wide || true

echo
echo "=== App health ==="
curl -fsS "$APP_URL/healthz" || true

echo
echo "=== App readiness ==="
curl -fsS "$APP_URL/readyz" || true

echo
echo "=== App metrics sample ==="
curl -fsS "$APP_URL/metrics" | head || true

echo
echo "=== Honeypot POST test ==="
curl -i -sS -X POST "$APP_URL/login" \
  -H 'User-Agent: ops01-curl-honeypot-test/1.0' \
  -d 'username=admin&password=wrong-password&answer=0' | head -n 20 || true

echo
echo "=== Recent app logs ==="
kubectl -n "$NAMESPACE" logs deploy/rbac-web --tail=80 || true
