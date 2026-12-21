.PHONY: check test smoke tf-check helm-check hooks-test plugin

check: test smoke tf-check helm-check hooks-test

test:
	cd app && pytest -q

smoke:
	bash scripts/smoke-test.sh

tf-check:
	terraform fmt -check -recursive terraform/
	terraform -chdir=terraform/envs/dev init -backend=false -input=false >/dev/null
	terraform -chdir=terraform/envs/dev validate

# Schemas for CRDs (ServiceMonitor, PrometheusRule), pinned to one catalog commit.
CRD_SCHEMAS := https://raw.githubusercontent.com/datreeio/CRDs-catalog/6e41066928e40c53fca051e347546547ec96bb43/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json
METRICS_ON := --set metrics.serviceMonitor.enabled=true,metrics.prometheusRule.enabled=true,metrics.dashboard.enabled=true

helm-check:
	helm lint charts/orders-api
	helm lint charts/orders-api $(METRICS_ON)
	helm template orders-api charts/orders-api > /tmp/orders-dev.yaml
	helm template orders-api charts/orders-api $(METRICS_ON) > /tmp/orders-metrics.yaml
	kubeconform -strict -summary /tmp/orders-dev.yaml
	kubeconform -strict -summary -schema-location default -schema-location '$(CRD_SCHEMAS)' /tmp/orders-metrics.yaml
	bash .claude/skills/k8s-manifest-review/scripts/check-manifests.sh /tmp/orders-dev.yaml
	bash .claude/skills/k8s-manifest-review/scripts/check-manifests.sh /tmp/orders-metrics.yaml

hooks-test:
	bash tests/test_hooks.sh

plugin:
	bash scripts/build-plugin.sh
