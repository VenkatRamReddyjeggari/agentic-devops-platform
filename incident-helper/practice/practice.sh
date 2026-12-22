#!/usr/bin/env bash
# Builds four small practice apps to try the helper on. Three are broken, one is fine.
# It only works on a local "kind" cluster, never on a real one.
set -euo pipefail

CTX="${PRACTICE_CONTEXT:-kind-why-test}"

die() { echo "practice: $*" >&2; exit 1; }
k() { kubectl --context "$CTX" "$@"; }

[ "${1:-}" = up ] || die "usage: practice.sh up"
case "$CTX" in
  kind-*) ;;
  *) die "refusing to use '$CTX': only a local kind cluster is allowed" ;;
esac
command -v kubectl >/dev/null || die "install kubectl first"

if ! grep -qx "$CTX" <<<"$(kubectl config get-contexts -o name)"; then
  command -v kind >/dev/null || die "install kind first: https://kind.sigs.k8s.io"
  kind create cluster --name "${CTX#kind-}"
fi

for ns in shop payments reports billing; do
  if [ -n "$(k get namespace "$ns" -o name 2>/dev/null)" ]; then
    die "namespace '$ns' is already there. Start clean: kind delete cluster --name ${CTX#kind-}"
  fi
done

ready() { k rollout status "deployment/$2" -n "$1" --timeout=180s >/dev/null; }

echo "Building the practice apps (about two minutes)..."
for ns in shop payments reports billing; do k create namespace "$ns" >/dev/null; done

k create deployment web --image=nginx:1.29 -n shop >/dev/null
k create deployment dashboard --image=nginx:1.29 -n reports >/dev/null
k create deployment invoices --image=nginx:1.29 -n billing >/dev/null
k apply -n payments -f - >/dev/null <<'YAML'
apiVersion: apps/v1
kind: Deployment
metadata: {name: worker}
spec:
  selector: {matchLabels: {app: worker}}
  template:
    metadata: {labels: {app: worker}}
    spec:
      terminationGracePeriodSeconds: 1
      containers:
        - name: worker
          image: busybox:1.37
          command: [sh, -c]
          args:
            - |
              if [ -z "$QUEUE_URL" ]; then echo "error: QUEUE_URL is not set"; exit 1; fi
              echo "reading from $QUEUE_URL"; sleep 86400
          env: [{name: QUEUE_URL, value: "amqp://queue:5672"}]
YAML
ready shop web
ready reports dashboard
ready billing invoices
ready payments worker
k expose deployment web --port=80 -n shop >/dev/null
k expose deployment dashboard --port=80 -n reports >/dev/null
k expose deployment invoices --port=80 -n billing >/dev/null

# The faults.
k set selector service web app=website -n shop >/dev/null
k set env deployment/worker -n payments QUEUE_URL- QUEUE_URI=amqp://queue:5672 >/dev/null
k patch deployment dashboard -n reports --type=json -p \
  '[{"op":"add","path":"/spec/template/spec/containers/0/readinessProbe","value":{"httpGet":{"path":"/","port":8080},"periodSeconds":3}}]' >/dev/null

cat <<'TEXT'

Ready. Ask the helper these four questions, one at a time:

  1. Nobody can reach web in the shop namespace. Why?
  2. The worker in the payments namespace is not doing its job. Why?
  3. The new release of dashboard in the reports namespace is stuck. Why?
  4. An alert says invoices in the billing namespace is down. Why?

Then fill in the test report (link in incident-helper/practice/README.md).
TEXT
