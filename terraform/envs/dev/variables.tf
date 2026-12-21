variable "region" {
  description = "AWS region for this environment"
  type        = string
  default     = "us-east-1"
}

variable "vpc_cidr" {
  description = "VPC CIDR for this environment"
  type        = string
  default     = "10.10.0.0/16"
}

variable "api_allowed_cidrs" {
  description = "CIDRs allowed to reach the dev Kubernetes API (e.g. your VPN or office egress, as x.x.x.x/32)"
  type        = list(string)

  validation {
    condition     = length(var.api_allowed_cidrs) > 0 && !contains(var.api_allowed_cidrs, "0.0.0.0/0")
    error_message = "api_allowed_cidrs must list specific CIDRs, not 0.0.0.0/0."
  }
}

variable "cluster_version" {
  description = "Kubernetes version for the EKS control plane"
  type        = string
  default     = "1.35"
}

variable "orders_api_namespace" {
  description = "Kubernetes namespace orders-api is deployed to (helm -n)"
  type        = string
  default     = "orders-api"
}

variable "orders_api_release" {
  description = "Helm release name for orders-api; the chart names its ServiceAccount after it"
  type        = string
  default     = "orders-api"
}

variable "ecr_repository" {
  description = "ECR repository holding the orders-api image (created by terraform/bootstrap)"
  type        = string
  default     = "orders-api"
}

variable "gitops_repo_url" {
  description = "Git repository Argo CD pulls the orders-api chart from"
  type        = string
  default     = "https://github.com/VenkatRamReddyjeggari/agentic-devops-platform.git"
}

variable "gitops_revision" {
  description = "Branch, tag or commit Argo CD takes the orders-api chart from; must equal gitops_values_revision when both are in the same repo (Argo CD rejects two revisions of one repo)"
  type        = string
  default     = "env/dev"
}

variable "gitops_values_revision" {
  description = "Branch holding orders-api/values-dev.yaml (the image tag); written by the release workflow"
  type        = string
  default     = "env/dev"
}

variable "enable_monitoring" {
  description = "Install kube-prometheus-stack (Prometheus, Alertmanager, Grafana) and turn on the orders-api ServiceMonitor, SLO alerts and dashboard"
  type        = bool
  default     = true
}
