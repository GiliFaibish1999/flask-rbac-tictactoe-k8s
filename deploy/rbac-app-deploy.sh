#!/usr/bin/env bash
set -Eeuo pipefail

# Deploy the Flask RBAC Tic-Tac-Toe Honeypot app on k3s.
#
# Expected environment:
#   - Run on k8s-cp1.
#   - k3s is already installed and running.
#   - k8s/01-secret.yaml was generated locally by the VM script.
#   - Docker is not required.
#
# Image flow:
#   buildah bud -> clean Docker archive -> k3s containerd import
#
# Important:
#   docker-archive works well for preserving the exact local image tag,
#   but the archive file must be removed before every export.
#
# This matches the lab manifests:
#   image: localhost/rbac-lab-web:1.0.0
#   imagePullPolicy: Never

export KUBECONFIG="${KUBECONFIG:-/etc/rancher/k3s/k3s.yaml}"
export BUILDAH_ISOLATION="${BUILDAH_ISOLATION:-chroot}"
export STORAGE_DRIVER="${STORAGE_DRIVER:-vfs}"

APP_DIR="${APP_DIR:-$(pwd)}"
IMAGE="${IMAGE:-localhost/rbac-lab-web:1.0.0}"
TAR_PATH="${TAR_PATH:-/tmp/rbac-lab-web.tar}"
NAMESPACE="${NAMESPACE:-rbac-lab}"

log() {
  echo "[rbac-app-deploy] $(date -Is) $*"
}

if [[ ! -f "${APP_DIR}/Dockerfile" ]]; then
  echo "ERROR: Dockerfile not found. Run from app root or set APP_DIR."
  exit 1
fi

cd "${APP_DIR}"

if [[ ! -f "k8s/01-secret.yaml" ]]; then
  echo "ERROR: k8s/01-secret.yaml is missing."
  echo "This file is generated locally by the k8s-cp1 VM customization script."
  exit 1
fi

if ! command -v kubectl >/dev/null 2>&1; then
  echo "ERROR: kubectl not found."
  exit 1
fi

if ! command -v k3s >/dev/null 2>&1; then
  echo "ERROR: k3s not found."
  exit 1
fi

if ! command -v buildah >/dev/null 2>&1; then
  echo "ERROR: buildah not found."
  echo "The k8s-cp1 VM customization script should install buildah."
  exit 1
fi

log "Building image with buildah: ${IMAGE}"

# Remove old local archive. This is required because docker-archive cannot
# safely overwrite/modify an existing archive.
rm -f "${TAR_PATH}"

# Optional cleanup of the old containerd image tag.
# This avoids stale local image references when rebuilding the same tag.
k3s ctr -n k8s.io images rm "${IMAGE}" >/dev/null 2>&1 || true

buildah bud --format=docker -t "${IMAGE}" .

log "Exporting image as Docker archive: ${TAR_PATH}"
buildah push "${IMAGE}" "docker-archive:${TAR_PATH}:${IMAGE}"

log "Importing image into k3s containerd namespace k8s.io"
k3s ctr -n k8s.io images import --all-platforms "${TAR_PATH}"

log "Verifying imported image"
if ! k3s ctr -n k8s.io images ls -q | grep -Fxq "${IMAGE}"; then
  echo "ERROR: imported image was not found in k3s containerd."
  echo "Expected image: ${IMAGE}"
  echo
  echo "Images containing rbac/localhost:"
  k3s ctr -n k8s.io images ls | grep -E 'rbac|localhost' || true
  exit 1
fi

log "Imported image found:"
k3s ctr -n k8s.io images ls | grep -E 'rbac-lab-web|localhost/rbac' || true

log "Applying base manifests"
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-secret.yaml
kubectl apply -f k8s/02-configmap.yaml

log "Running database init job"
kubectl -n "${NAMESPACE}" delete job rbac-db-init --ignore-not-found=true
kubectl apply -f k8s/03-db-init-job.yaml
if ! kubectl -n "${NAMESPACE}" wait --for=condition=complete job/rbac-db-init --timeout=240s; then
  echo
  echo "ERROR: rbac-db-init did not complete."
  echo

  kubectl -n "${NAMESPACE}" get job rbac-db-init -o wide || true
  echo

  kubectl -n "${NAMESPACE}" get pods -l job-name=rbac-db-init -o wide || true
  echo

  kubectl -n "${NAMESPACE}" describe job rbac-db-init || true
  echo

  kubectl -n "${NAMESPACE}" logs job/rbac-db-init --all-containers=true --tail=-1 || true
  echo

  kubectl -n "${NAMESPACE}" get events --sort-by='.lastTimestamp' | tail -n 100 || true

  exit 1
fi

log "Deploying web app, service, and cleanup cronjob"
kubectl apply -f k8s/04-deployment.yaml
kubectl apply -f k8s/05-service-nodeport.yaml
kubectl apply -f k8s/06-cleanup-cronjob.yaml

log "Waiting for deployment rollout"
kubectl -n "${NAMESPACE}" rollout status deployment/rbac-web --timeout=240s

log "Deployment status"
kubectl -n "${NAMESPACE}" get pods -o wide
kubectl -n "${NAMESPACE}" get svc
kubectl -n "${NAMESPACE}" get cronjob || true

log "App URLs:"
log "  Honeypot login: http://10.10.10.10:30080/login"
log "  Real login:     http://10.10.10.10:30080/loguser"
log "  Admin:          http://10.10.10.10:30080/admin"
log "  Honeypot admin: http://10.10.10.10:30080/admin/honeypot"
log "  Metrics:        http://10.10.10.10:30080/metrics"
log "Admin credentials are loaded from generated local k8s/01-secret.yaml"
