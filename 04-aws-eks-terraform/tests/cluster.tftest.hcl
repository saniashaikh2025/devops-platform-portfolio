# Runs against a mocked provider: no AWS account, nothing created.
mock_provider "aws" {
  mock_data "aws_partition" {
    defaults = { partition = "aws" }
  }
  mock_resource "aws_iam_role" {
    defaults = { arn = "arn:aws:iam::123456789012:role/test" }
  }
  mock_resource "aws_kms_key" {
    defaults = { arn = "arn:aws:kms:me-central-1:123456789012:key/test" }
  }
  mock_resource "aws_launch_template" {
    defaults = { id = "lt-0123456789abcdef0", latest_version = 1 }
  }
}

variables {
  name               = "test"
  kubernetes_version = "1.36"
  subnet_ids         = ["subnet-a", "subnet-b"]
  admin_role_arns    = ["arn:aws:iam::123456789012:role/admin"]
  viewer_role_arns   = ["arn:aws:iam::123456789012:role/viewer"]
  node_groups = {
    general = { instance_types = ["m7i.large"], min_size = 2, max_size = 4 }
  }
}

run "api_is_private_by_default" {
  module { source = "./modules/cluster" }

  assert {
    condition     = aws_eks_cluster.this.vpc_config[0].endpoint_private_access && !aws_eks_cluster.this.vpc_config[0].endpoint_public_access
    error_message = "The API must not be public unless ranges are given."
  }
}

run "api_opens_only_to_the_given_ranges" {
  module { source = "./modules/cluster" }

  variables { public_access_cidrs = ["203.0.113.0/24"] }

  assert {
    condition     = aws_eks_cluster.this.vpc_config[0].endpoint_public_access && toset(aws_eks_cluster.this.vpc_config[0].public_access_cidrs) == toset(["203.0.113.0/24"])
    error_message = "The API must be limited to the given ranges."
  }
}

run "refuses_to_open_the_api_to_everyone" {
  command = plan
  module { source = "./modules/cluster" }

  variables { public_access_cidrs = ["0.0.0.0/0"] }

  expect_failures = [var.public_access_cidrs]
}

run "refuses_everyone_split_in_two" {
  command = plan
  module { source = "./modules/cluster" }

  variables { public_access_cidrs = ["0.0.0.0/1", "128.0.0.0/1"] }

  expect_failures = [var.public_access_cidrs]
}

run "access_comes_only_from_the_lists" {
  module { source = "./modules/cluster" }

  assert {
    condition     = aws_eks_cluster.this.access_config[0].authentication_mode == "API" && !aws_eks_cluster.this.access_config[0].bootstrap_cluster_creator_admin_permissions
    error_message = "The role that runs Terraform must not become a hidden admin."
  }
  assert {
    condition = { for arn, link in aws_eks_access_policy_association.this : arn => link.policy_arn } == {
      "arn:aws:iam::123456789012:role/admin"  = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy"
      "arn:aws:iam::123456789012:role/viewer" = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSViewPolicy"
    }
    error_message = "Roles are linked to the wrong access policies."
  }
}

run "refuses_a_cluster_nobody_can_manage" {
  command = plan
  module { source = "./modules/cluster" }

  variables { admin_role_arns = [] }

  expect_failures = [var.admin_role_arns]
}

run "refuses_an_iam_user_as_admin" {
  command = plan
  module { source = "./modules/cluster" }

  variables { admin_role_arns = ["arn:aws:iam::123456789012:user/someone"] }

  expect_failures = [var.admin_role_arns]
}

run "secrets_are_encrypted_with_a_rotating_key" {
  module { source = "./modules/cluster" }

  assert {
    condition     = aws_eks_cluster.this.encryption_config[0].provider[0].key_arn == aws_kms_key.secrets.arn && aws_kms_key.secrets.enable_key_rotation
    error_message = "Secrets need their own rotating key."
  }
}

run "pods_cannot_borrow_the_node_role" {
  module { source = "./modules/cluster" }

  assert {
    condition     = alltrue([for template in aws_launch_template.node : template.metadata_options[0].http_tokens == "required" && template.metadata_options[0].http_put_response_hop_limit == 1])
    error_message = "Node metadata must need a token and stay within one hop."
  }
  assert {
    condition     = !anytrue([for link in aws_iam_role_policy_attachment.node : endswith(link.policy_arn, "AmazonEKS_CNI_Policy")])
    error_message = "The network plugin's rights belong to its own role."
  }
}

run "node_disks_are_encrypted" {
  module { source = "./modules/cluster" }

  assert {
    condition     = alltrue([for template in aws_launch_template.node : tobool(template.block_device_mappings[0].ebs[0].encrypted)])
    error_message = "Node disks must be encrypted."
  }
}

run "refuses_a_patch_version" {
  command = plan
  module { source = "./modules/cluster" }

  variables { kubernetes_version = "1.36.2" }

  expect_failures = [var.kubernetes_version]
}
