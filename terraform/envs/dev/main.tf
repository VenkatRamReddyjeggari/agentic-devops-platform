locals {
  name = "platform-dev"
}

data "aws_availability_zones" "available" {
  state = "available"
}

module "vpc" {
  source = "../../modules/vpc"

  name               = local.name
  cidr               = var.vpc_cidr
  azs                = slice(data.aws_availability_zones.available.names, 0, 3)
  single_nat_gateway = true
}

# Dev keeps a public API endpoint for convenience, limited to api_allowed_cidrs.
#trivy:ignore:AWS-0040
module "eks" {
  source = "../../modules/eks"

  cluster_name           = local.name
  cluster_version        = var.cluster_version
  vpc_id                 = module.vpc.vpc_id
  subnet_ids             = module.vpc.private_subnet_ids
  endpoint_public_access = true

  endpoint_public_access_cidrs = var.api_allowed_cidrs

  node_capacity_type = "SPOT"
  node_min_size      = 1
  node_max_size      = 3
  node_desired_size  = 2

  enable_metrics_server = true
}

module "orders_table" {
  source = "../../modules/orders-table"

  table_name        = "${local.name}-orders"
  oidc_provider_arn = module.eks.oidc_provider_arn
  namespace         = var.orders_api_namespace
  service_account   = var.orders_api_release
}
