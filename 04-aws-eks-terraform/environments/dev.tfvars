# 123456789012 and 203.0.113.0/24 are documentation values. Replace both.
environment              = "dev"
vpc_cidr                 = "10.10.0.0/16"
one_nat_gateway_per_zone = false
deletion_protection      = false
log_retention_days       = 7

public_access_cidrs = ["203.0.113.0/24"]
admin_role_arns     = ["arn:aws:iam::123456789012:role/platform-admin"]

node_groups = {
  general = {
    instance_types = ["m7i.large", "m6i.large", "m6a.large"]
    min_size       = 1
    max_size       = 3
    spot           = true
  }
}
