module "network" {
  source = "./modules/network"

  name                     = local.full_name
  cidr                     = var.vpc_cidr
  zone_count               = var.zone_count
  one_nat_gateway_per_zone = var.one_nat_gateway_per_zone
  flow_log_retention_days  = var.log_retention_days
}

module "cluster" {
  source = "./modules/cluster"

  name                = local.full_name
  kubernetes_version  = var.kubernetes_version
  subnet_ids          = module.network.private_subnet_ids
  public_access_cidrs = var.public_access_cidrs
  admin_role_arns     = var.admin_role_arns
  viewer_role_arns    = var.viewer_role_arns
  node_groups         = var.node_groups
  log_retention_days  = var.log_retention_days
  deletion_protection = var.deletion_protection
}

locals {
  full_name = "${var.name}-${var.environment}"
}
