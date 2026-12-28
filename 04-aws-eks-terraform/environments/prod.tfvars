# 123456789012 is a documentation value. Replace it.
environment              = "prod"
vpc_cidr                 = "10.20.0.0/16"
one_nat_gateway_per_zone = true
log_retention_days       = 90

admin_role_arns  = ["arn:aws:iam::123456789012:role/platform-admin"]
viewer_role_arns = ["arn:aws:iam::123456789012:role/developer"]

node_groups = {
  general = {
    instance_types = ["m7i.large"]
    min_size       = 3
    max_size       = 9
  }
}
