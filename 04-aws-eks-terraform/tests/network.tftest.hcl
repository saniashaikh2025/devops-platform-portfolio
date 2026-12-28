# Runs against a mocked provider: no AWS account, nothing created.
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["me-central-1a", "me-central-1b", "me-central-1c"] }
  }
  mock_data "aws_region" {
    defaults = { region = "me-central-1" }
  }
  mock_resource "aws_cloudwatch_log_group" {
    defaults = { arn = "arn:aws:logs:me-central-1:123456789012:log-group:test" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/test" }
  }
}

variables {
  name = "test"
  cidr = "10.0.0.0/16"
}

run "splits_the_range_without_overlap" {
  module { source = "./modules/network" }

  assert {
    condition     = toset([for subnet in aws_subnet.private : subnet.cidr_block]) == toset(["10.0.0.0/19", "10.0.32.0/19", "10.0.64.0/19"])
    error_message = "Private subnets have unexpected ranges."
  }
  assert {
    condition     = toset([for subnet in aws_subnet.public : subnet.cidr_block]) == toset(["10.0.192.0/24", "10.0.193.0/24", "10.0.194.0/24"])
    error_message = "Public subnets have unexpected ranges."
  }
  assert {
    condition     = alltrue([for subnet in merge(aws_subnet.public, { for zone, subnet in aws_subnet.private : "private-${zone}" => subnet }) : subnet.map_public_ip_on_launch != true])
    error_message = "A subnet hands out public addresses."
  }
}

run "each_zone_uses_its_own_nat_gateway" {
  module { source = "./modules/network" }

  assert {
    condition     = alltrue([for zone, route in aws_route.private_nat : route.nat_gateway_id == aws_nat_gateway.this[zone].id])
    error_message = "A private subnet sends traffic through another zone."
  }
  assert {
    condition     = length(aws_nat_gateway.this) == 3
    error_message = "Expected three NAT gateways."
  }
}

run "one_shared_nat_gateway_when_asked" {
  module { source = "./modules/network" }

  variables { one_nat_gateway_per_zone = false }

  assert {
    condition     = length(aws_nat_gateway.this) == 1 && length(aws_route.private_nat) == 3
    error_message = "Expected one NAT gateway serving all three private subnets."
  }
}

run "only_public_subnets_reach_the_internet_gateway" {
  module { source = "./modules/network" }

  assert {
    condition     = alltrue([for link in aws_route_table_association.private : link.route_table_id != aws_route_table.public.id])
    error_message = "A private subnet uses the public route table."
  }
  assert {
    condition     = alltrue([for route in aws_route.private_nat : route.gateway_id == null || route.gateway_id == ""])
    error_message = "A private route points at an internet gateway."
  }
}

run "traffic_is_logged" {
  module { source = "./modules/network" }

  assert {
    condition     = aws_flow_log.this.traffic_type == "ALL" && aws_cloudwatch_log_group.flow.retention_in_days == 30
    error_message = "Flow logs must cover all traffic and expire."
  }
}

run "refuses_a_range_that_is_too_small" {
  command = plan
  module { source = "./modules/network" }

  variables { cidr = "10.0.0.0/24" }

  expect_failures = [var.cidr]
}

run "refuses_a_single_zone" {
  command = plan
  module { source = "./modules/network" }

  variables { zone_count = 1 }

  expect_failures = [var.zone_count]
}
