# Rules that hold for the whole configuration.
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["eu-west-1a", "eu-west-1b", "eu-west-1c"] }
  }
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
}

variables {
  environment              = "prod"
  vpc_cidr                 = "10.20.0.0/16"
  one_nat_gateway_per_zone = true
  admin_role_arns          = ["arn:aws:iam::123456789012:role/admin"]
  node_groups = {
    general = { instance_types = ["m7i.large"], min_size = 3, max_size = 9 }
  }
}

run "production_plans" {
  command = plan
}

run "production_refuses_a_shared_nat_gateway" {
  command = plan

  variables { one_nat_gateway_per_zone = false }

  expect_failures = [var.one_nat_gateway_per_zone]
}
