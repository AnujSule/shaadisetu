output "app_url" {
  description = "Public HTTPS URL for ShaadiSetu (frontend + /api/* + WSS)"
  value       = "https://${aws_cloudfront_distribution.app.domain_name}"
}

output "cloudfront_distribution_id" {
  description = "CloudFront distribution ID for cache invalidation"
  value       = aws_cloudfront_distribution.app.id
}

output "frontend_s3_bucket" {
  description = "S3 bucket name hosting the compiled React frontend"
  value       = aws_s3_bucket.frontend.bucket
}

output "backups_s3_bucket" {
  description = "S3 bucket name for backups and artifacts"
  value       = aws_s3_bucket.backups.bucket
}

output "ecr_repository_url" {
  description = "ECR repository URL for the FastAPI backend image"
  value       = aws_ecr_repository.api.repository_url
}

output "ecs_cluster_name" {
  description = "ECS cluster name"
  value       = aws_ecs_cluster.main.name
}

output "ecs_service_name" {
  description = "ECS service name"
  value       = aws_ecs_service.api.name
}

output "rds_identifier" {
  description = "RDS PostgreSQL instance identifier"
  value       = aws_db_instance.postgres.identifier
}

output "rds_endpoint" {
  description = "Private RDS PostgreSQL endpoint"
  value       = aws_db_instance.postgres.address
}

output "db_secret_arn" {
  description = "AWS Secrets Manager ARN holding RDS credentials"
  value       = aws_secretsmanager_secret.db_credentials.arn
}

output "sns_alerts_topic_arn" {
  description = "SNS topic ARN receiving CloudWatch alarms"
  value       = aws_sns_topic.alerts.arn
}

output "cloudwatch_dashboard_url" {
  description = "Direct AWS Console link to CloudWatch dashboard"
  value       = "https://${var.aws_region}.console.aws.amazon.com/cloudwatch/home?region=${var.aws_region}#dashboards:name=${aws_cloudwatch_dashboard.main.dashboard_name}"
}

output "github_actions_role_arn" {
  description = "IAM Role ARN for GitHub Actions OIDC CI/CD deployment"
  value       = var.enable_github_oidc ? aws_iam_role.github_actions_deploy[0].arn : null
}
