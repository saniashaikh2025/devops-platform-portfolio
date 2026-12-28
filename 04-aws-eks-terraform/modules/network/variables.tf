variable "name" {
  description = "Name given to the network and its parts."
  type        = string
}

variable "cidr" {
  description = "Address range of the network, from /16 to /20."
  type        = string

  validation {
    condition     = can(cidrhost(var.cidr, 0)) && try(tonumber(split("/", var.cidr)[1]) >= 16 && tonumber(split("/", var.cidr)[1]) <= 20, false)
    error_message = "Use an IPv4 range from /16 to /20, such as 10.0.0.0/16."
  }
}

variable "zone_count" {
  description = "Number of availability zones. EKS needs at least two."
  type        = number
  default     = 3

  validation {
    condition     = contains([2, 3], var.zone_count)
    error_message = "Use 2 or 3 zones."
  }
}

variable "one_nat_gateway_per_zone" {
  description = "One NAT gateway in every zone, or a single shared one."
  type        = bool
  default     = true
}

variable "flow_log_retention_days" {
  description = "How long CloudWatch keeps the network flow logs."
  type        = number
  default     = 30
}
