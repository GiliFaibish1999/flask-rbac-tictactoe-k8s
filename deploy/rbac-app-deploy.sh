#!/usr/bin/env bash
set -Eeuo pipefail

# Run on k8s-cp1 from the application root directory.
# It builds the image locally, imports it into k3s containerd, and applies manifests.

APP_DIR="${APP_DIR:-$(pwd)}"
IMAGE="${IMAGE:-localhost/rbac-lab-web:1.0.0}"
TAR_PATH="${TAR_PATH:-/tmp/rbac-lab-web.tar}"
NAMESPACE="${NAMESPACE:-rbac-lab}"

log() { echo "[rbac-app-deploy] $(date -Is) $*"; }

if [[ ! -f "${APP_DIR}/Dockerfile" ]]; then
  echo "Run this script from the converted app root or set APP_DIR."
  exit 1
fi

cd "$APP_DIR"

if ! command -v kubectl >/dev/null 2>&1; then
  echo "kubectl not found. Run this on k8s-cp1 after k3s is installed."
  exit 1
fi

build_with_docker() {
  log "Building image with docker: ${IMAGE}"
  docker build -t "${IMAGE}" .
  docker save "${IMAGE}" -o "${TAR_PATH}"
}

build_with_buildah() {
  log "Building image with buildah: ${IMAGE}"
  buildah bud -t "${IMAGE}" .
  buildah push "${IMAGE}" "docker-archive:${TAR_PATH}:${IMAGE}"
}

if [[ -f "${TAR_PATH}" && "${REBUILD_IMAGE:-true}" == "false" ]]; then
  log "Using existing image archive: ${TAR_PATH}"
elif command -v docker >/dev/null 2>&1; then
  build_with_docker
else
  if ! command -v buildah >/dev/null 2>&1; then
    log "Installing buildah for local image build"
    sudo apt-get update -y
    sudo apt-get install -y buildah uidmap slirp4netns
  fi
  build_with_buildah
fi

log "Importing image into k3s containerd"
sudo k3s ctr images import "${TAR_PATH}"

log "Applying Kubernetes manifests"
kubectl apply -f k8s/00-namespace.yaml
kubectl apply -f k8s/01-secret.yaml
kubectl apply -f k8s/02-configmap.yaml

log "Running database init job"
kubectl -n "${NAMESPACE}" delete job rbac-db-init --ignore-not-found=true
kubectl apply -f k8s/03-db-init-job.yaml
kubectl -n "${NAMESPACE}" wait --for=condition=complete job/rbac-db-init --timeout=180s

log "Deploying web app and cleanup CronJob"
kubectl apply -f k8s/04-deployment.yaml
kubectl apply -f k8s/05-service-nodeport.yaml
kubectl apply -f k8s/06-cleanup-cronjob.yaml

log "Waiting for deployment rollout"
kubectl -n "${NAMESPACE}" rollout status deployment/rbac-web --timeout=180s

log "Deployment status"
kubectl -n "${NAMESPACE}" get pods -o wide
kubectl -n "${NAMESPACE}" get svc

log "App URL from ops01: http://10.10.10.10:30080/login"
log "Real login: http://10.10.10.10:30080/loguser"
log "Admin credentials are loaded from k8s/01-secret.yaml"
