variable "name" {
  description = "Short name used in every resource name."
  type        = string
  default     = "platform"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,18}[a-z0-9]$", var.name))
    error_message = "Use 3 to 20 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "environment" {
  description = "Environment name, such as dev or prod."
  type        = string

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Use dev, staging or prod."
  }
}

variable "region" {
  description = "AWS region."
  type        = string
  default     = "eu-west-1"
}

variable "vpc_cidr" {
  description = "Address range of the network."
  type        = string
}

variable "zone_count" {
  description = "Number of availability zones to use."
  type        = number
  default     = 3
}

variable "one_nat_gateway_per_zone" {
  description = "True keeps outbound traffic working when a zone fails. False is cheaper."
  type        = bool

  validation {
    condition     = var.environment != "prod" || var.one_nat_gateway_per_zone
    error_message = "Production needs one NAT gateway per zone, or one zone failure cuts every node off."
  }
}

variable "kubernetes_version" {
  description = "Kubernetes minor version."
  type        = string
  default     = "1.36"
}

variable "public_access_cidrs" {
  description = "Address ranges that may reach the Kubernetes API over the internet. Empty keeps the API private."
  type        = list(string)
  default     = []
}

variable "admin_role_arns" {
  description = "IAM roles with full access to the cluster."
  type        = set(string)
}

variable "viewer_role_arns" {
  description = "IAM roles with read-only access to the cluster."
  type        = set(string)
  default     = []
}

variable "node_groups" {
  description = "Groups of worker nodes, by name."
  type = map(object({
    instance_types = list(string)
    min_size       = number
    max_size       = number
    spot           = optional(bool, false)
    disk_gib       = optional(number, 50)
  }))
}

variable "log_retention_days" {
  description = "How long CloudWatch keeps cluster and network logs."
  type        = number
  default     = 30
}

variable "deletion_protection" {
  description = "Refuse to delete the cluster until this is switched off."
  type        = bool
  default     = true
}
