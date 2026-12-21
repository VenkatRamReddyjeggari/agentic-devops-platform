# Observability for dev: kube-prometheus-stack (Prometheus Operator, Prometheus,
# Alertmanager, Grafana, kube-state-metrics, node-exporter). Everything stays
# in-cluster (ClusterIP); reach the UIs with kubectl port-forward (docs/operations.md).
# Kept small and short-lived on purpose: no persistent volumes, 24h retention.
# The orders-api chart adds its own ServiceMonitor, SLO rules and dashboard.

resource "random_password" "grafana_admin" {
  count   = var.enable_monitoring ? 1 : 0
  length  = 24
  special = false
}

resource "helm_release" "monitoring" {
  count            = var.enable_monitoring ? 1 : 0
  name             = "monitoring"
  namespace        = "monitoring"
  create_namespace = true
  repository       = "oci://ghcr.io/prometheus-community/charts"
  chart            = "kube-prometheus-stack"
  version          = "96.9.1"
  timeout          = 900

  values = [yamlencode({
    # EKS runs these control-plane parts itself; Prometheus can't scrape them, and
    # leaving them on only produces TargetDown alerts.
    kubeControllerManager = { enabled = false }
    kubeScheduler         = { enabled = false }
    kubeEtcd              = { enabled = false }
    kubeProxy             = { enabled = false }

    prometheus = {
      prometheusSpec = {
        # Pick up ServiceMonitors and PrometheusRules from every namespace, not only
        # ones labelled for this Helm release.
        serviceMonitorSelectorNilUsesHelmValues = false
        podMonitorSelectorNilUsesHelmValues     = false
        ruleSelectorNilUsesHelmValues           = false
        retention                               = "24h"
        resources = {
          requests = { cpu = "200m", memory = "1Gi" }
          limits   = { memory = "2Gi" }
        }
      }
    }

    alertmanager = {
      alertmanagerSpec = {
        resources = {
          requests = { cpu = "10m", memory = "64Mi" }
          limits   = { memory = "128Mi" }
        }
      }
    }

    grafana = {
      adminPassword = random_password.grafana_admin[0].result
      sidecar = {
        dashboards = { enabled = true, searchNamespace = "ALL" }
      }
      # 256Mi was OOMKilled on the first login (Grafana 12 + plugins); 512Mi has room.
      resources = {
        requests = { cpu = "50m", memory = "256Mi" }
        limits   = { memory = "512Mi" }
      }
    }
  })]

  depends_on = [module.eks]
}
