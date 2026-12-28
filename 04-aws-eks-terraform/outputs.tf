output "vpc_id" {
  value = module.network.vpc_id
}

output "private_subnet_ids" {
  value = module.network.private_subnet_ids
}

output "cluster_name" {
  value = module.cluster.name
}

output "cluster_endpoint" {
  value = module.cluster.endpoint
}

output "connect_command" {
  description = "Adds the cluster to your kubectl configuration."
  value       = "aws eks update-kubeconfig --region ${var.region} --name ${module.cluster.name}"
}
