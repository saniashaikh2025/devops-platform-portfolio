locals {
  access = merge(
    { for arn in var.viewer_role_arns : arn => "AmazonEKSViewPolicy" },
    { for arn in var.admin_role_arns : arn => "AmazonEKSClusterAdminPolicy" },
  )
}

resource "aws_eks_access_entry" "this" {
  for_each = local.access

  cluster_name  = aws_eks_cluster.this.name
  principal_arn = each.key
}

resource "aws_eks_access_policy_association" "this" {
  for_each = local.access

  cluster_name  = aws_eks_cluster.this.name
  principal_arn = aws_eks_access_entry.this[each.key].principal_arn
  policy_arn    = "${local.eks_policy}/${each.value}"

  access_scope {
    type = "cluster"
  }
}
