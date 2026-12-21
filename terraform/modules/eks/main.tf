# Nodes need unrestricted egress (via NAT) to pull images and reach AWS APIs;
# the upstream module's node security group allows it by design.
#trivy:ignore:AWS-0104
module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 20.0"

  cluster_name    = var.cluster_name
  cluster_version = var.cluster_version

  vpc_id     = var.vpc_id
  subnet_ids = var.subnet_ids

  cluster_endpoint_public_access           = var.endpoint_public_access
  cluster_endpoint_public_access_cidrs     = var.endpoint_public_access_cidrs
  enable_cluster_creator_admin_permissions = true
  enable_irsa                              = true

  # Envelope-encrypt Kubernetes secrets with a module-managed KMS key
  cluster_encryption_config = { resources = ["secrets"] }

  cluster_addons = merge(
    {
      coredns                = {}
      kube-proxy             = {}
      vpc-cni                = {}
      eks-pod-identity-agent = {}
    },
    # EKS community add-on: powers `kubectl top` and the HorizontalPodAutoscaler.
    var.enable_metrics_server ? { metrics-server = {} } : {},
  )

  eks_managed_node_groups = {
    general = {
      ami_type       = var.node_ami_type
      instance_types = var.node_instance_types
      capacity_type  = var.node_capacity_type
      min_size       = var.node_min_size
      max_size       = var.node_max_size
      desired_size   = var.node_desired_size
      labels         = { workload = "general" }
    }
  }

  tags = var.tags
}

check "public_endpoint_has_allowlist" {
  assert {
    condition     = !var.endpoint_public_access || length(var.endpoint_public_access_cidrs) > 0
    error_message = "endpoint_public_access is true but endpoint_public_access_cidrs is empty."
  }
}
