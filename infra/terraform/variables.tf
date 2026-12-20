variable "aws_region" {
  description = "AWS deployment region"
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Project slug used in resource naming"
  type        = string
  default     = "shaadisetu"
}

variable "environment" {
  description = "Deployment environment label (dev or prod)"
  type        = string
  default     = "prod"
}

variable "alert_email" {
  description = "Email address for AWS Budgets and CloudWatch SNS alerts"
  type        = string
  default     = "suleanuj2005@gmail.com"
}

variable "monthly_budget_usd" {
  description = "Monthly AWS credit/cost budget threshold in USD"
  type        = number
  default     = 25
}

variable "container_image_tag" {
  description = "Docker image tag in Amazon ECR for the FastAPI backend"
  type        = string
  default     = "latest"
}

variable "ecs_desired_count" {
  description = "Desired number of ECS Fargate tasks (set to 0 to pause compute costs)"
  type        = number
  default     = 1
}

variable "ecs_cpu" {
  description = "Fargate task CPU units (512 = 0.5 vCPU)"
  type        = number
  default     = 512
}

variable "ecs_memory" {
  description = "Fargate task memory in MiB"
  type        = number
  default     = 1024
}

variable "use_fargate_spot" {
  description = "Use FARGATE_SPOT capacity provider (~70% cheaper compute, slightly higher interruption risk)"
  type        = bool
  default     = false
}

variable "rds_instance_class" {
  description = "RDS PostgreSQL instance class"
  type        = string
  default     = "db.t4g.micro"
}

variable "rds_allocated_storage" {
  description = "RDS allocated storage in GiB"
  type        = number
  default     = 20
}

variable "rds_backup_retention_days" {
  description = "Automated RDS backup retention period in days"
  type        = number
  default     = 7
}

variable "github_repo" {
  description = "GitHub repository in owner/name format for OIDC deploy role"
  type        = string
  default     = "AnujSule/shaadisetu"
}

variable "enable_github_oidc" {
  description = "Provision GitHub Actions OIDC identity provider and least-privilege deploy role"
  type        = bool
  default     = true
}

variable "enable_vpc_flow_logs" {
  description = "Enable VPC Flow Logs to CloudWatch Logs for network auditing"
  type        = bool
  default     = true
}

locals {
  name_prefix = "${var.project_name}-${var.environment}"
}
