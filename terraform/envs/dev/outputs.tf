output "cluster_name" {
  description = "EKS cluster name"
  value       = module.eks.cluster_name
}

output "kubeconfig_command" {
  description = "Command to configure kubectl for this cluster"
  value       = "aws eks update-kubeconfig --region ${var.region} --name ${module.eks.cluster_name}"
}

output "orders_table_name" {
  description = "DynamoDB table for orders-api (chart env.ORDERS_TABLE)"
  value       = module.orders_table.table_name
}

output "orders_api_role_arn" {
  description = "IRSA role for orders-api (chart serviceAccount annotation eks.amazonaws.com/role-arn)"
  value       = module.orders_table.role_arn
}

output "argocd_ui_command" {
  description = "Open the Argo CD UI on https://localhost:8443 (user admin; password from argocd_password_command)"
  value       = "kubectl port-forward -n argocd svc/argocd-server 8443:443"
}

output "argocd_password_command" {
  description = "Print the initial Argo CD admin password"
  value       = "kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d"
}

output "grafana_admin_password" {
  description = "Grafana admin password (user: admin); read it with terraform output -raw grafana_admin_password"
  value       = var.enable_monitoring ? random_password.grafana_admin[0].result : null
  sensitive   = true
}

output "grafana_ui_command" {
  description = "Open Grafana on http://localhost:3000 (user admin)"
  value       = var.enable_monitoring ? "kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80" : null
}
