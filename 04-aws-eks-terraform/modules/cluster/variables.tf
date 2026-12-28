variable "name" {
  description = "Cluster name."
  type        = string
}

variable "kubernetes_version" {
  description = "Kubernetes minor version, such as 1.36."
  type        = string

  validation {
    condition     = can(regex("^1\\.[0-9]{2}$", var.kubernetes_version))
    error_message = "Use a minor version such as 1.36, without a patch number."
  }
}

variable "subnet_ids" {
  description = "Private subnets for the nodes and the control plane's network interfaces."
  type        = list(string)
}

variable "public_access_cidrs" {
  description = "Address ranges that may reach the Kubernetes API over the internet. Empty keeps the API private."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for cidr in var.public_access_cidrs : can(cidrhost(cidr, 0)) && try(tonumber(split("/", cidr)[1]) >= 16, false)])
    error_message = "Each range must be /16 or smaller. The API is never opened to the whole internet."
  }
}

variable "admin_role_arns" {
  description = "IAM roles with full access to the cluster."
  type        = set(string)

  validation {
    condition     = length(var.admin_role_arns) > 0
    error_message = "Name at least one admin role. The role that runs Terraform gets no access by itself, so an empty list would lock everyone out."
  }

  validation {
    condition     = alltrue([for arn in var.admin_role_arns : can(regex("^arn:aws[a-z-]*:iam::[0-9]{12}:role/", arn))])
    error_message = "Use IAM role ARNs. IAM users have long-lived keys and are not accepted."
  }
}

variable "viewer_role_arns" {
  description = "IAM roles with read-only access. EKS leaves secrets out of this access."
  type        = set(string)
  default     = []

  validation {
    condition     = alltrue([for arn in var.viewer_role_arns : can(regex("^arn:aws[a-z-]*:iam::[0-9]{12}:role/", arn))])
    error_message = "Use IAM role ARNs. IAM users have long-lived keys and are not accepted."
  }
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

  validation {
    condition     = length(var.node_groups) > 0 && alltrue([for group in var.node_groups : group.min_size >= 1 && group.max_size >= group.min_size])
    error_message = "Define at least one group, each with min_size of 1 or more and max_size not below it."
  }
}

variable "log_retention_days" {
  description = "How long CloudWatch keeps the control plane logs."
  type        = number
  default     = 30
}

variable "deletion_protection" {
  description = "Refuse to delete the cluster until this is switched off."
  type        = bool
  default     = true
}
