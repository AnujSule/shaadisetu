resource "random_password" "db_password" {
  length  = 28
  special = false
}

resource "aws_db_subnet_group" "main" {
  name       = "${local.name_prefix}-db-subnets"
  subnet_ids = aws_subnet.private_db[*].id

  tags = {
    Name = "${local.name_prefix}-db-subnets"
  }
}

resource "aws_db_parameter_group" "postgres" {
  name   = "${local.name_prefix}-pg16-params"
  family = "postgres16"

  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }

  parameter {
    name  = "log_min_duration_statement"
    value = "500"
  }
}

resource "aws_db_instance" "postgres" {
  identifier              = "${local.name_prefix}-postgres"
  engine                  = "postgres"
  engine_version          = "16"
  instance_class          = var.rds_instance_class
  allocated_storage       = var.rds_allocated_storage
  max_allocated_storage   = 50
  storage_type            = "gp3"
  storage_encrypted       = true
  db_name                 = "shaadisetu"
  username                = "shaadisetu"
  password                = random_password.db_password.result
  db_subnet_group_name    = aws_db_subnet_group.main.name
  vpc_security_group_ids  = [aws_security_group.rds.id]
  parameter_group_name    = aws_db_parameter_group.postgres.name
  publicly_accessible     = false
  multi_az                = false
  backup_retention_period = var.rds_backup_retention_days
  backup_window           = "20:00-21:00"
  maintenance_window      = "sun:21:30-sun:22:30"
  skip_final_snapshot     = true
  deletion_protection     = false
  apply_immediately       = true

  enabled_cloudwatch_logs_exports = ["postgresql"]

  tags = {
    Name = "${local.name_prefix}-postgres"
  }
}

resource "aws_secretsmanager_secret" "db_credentials" {
  name                    = "${var.project_name}/${var.environment}/db-credentials"
  description             = "PostgreSQL connection credentials for ShaadiSetu"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "db_credentials" {
  secret_id = aws_secretsmanager_secret.db_credentials.id
  secret_string = jsonencode({
    username     = aws_db_instance.postgres.username
    password     = random_password.db_password.result
    host         = aws_db_instance.postgres.address
    port         = aws_db_instance.postgres.port
    dbname       = aws_db_instance.postgres.db_name
    database_url = "postgresql+psycopg://${aws_db_instance.postgres.username}:${random_password.db_password.result}@${aws_db_instance.postgres.address}:${aws_db_instance.postgres.port}/${aws_db_instance.postgres.db_name}?sslmode=require"
  })
}

resource "aws_ssm_parameter" "runtime_config" {
  for_each = {
    environment     = var.environment
    storage_backend = "postgres"
    auto_migrate    = "true"
    auth_enabled    = "true"
    rds_endpoint    = aws_db_instance.postgres.address
    s3_frontend     = aws_s3_bucket.frontend.bucket
    s3_backups      = aws_s3_bucket.backups.bucket
    cloudfront_url  = "https://${aws_cloudfront_distribution.app.domain_name}"
  }

  name  = "/${var.project_name}/${var.environment}/${each.key}"
  type  = "String"
  value = each.value
}
