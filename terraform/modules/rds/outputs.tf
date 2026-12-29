output "database_endpoint" {
  description = "PostgreSQL database endpoint."
  value       = aws_db_instance.main.endpoint
}

output "database_port" {
  description = "PostgreSQL database port."
  value       = aws_db_instance.main.port
}

output "database_name" {
  description = "Database name."
  value       = aws_db_instance.main.db_name
}

output "database_security_group_id" {
  description = "Database security group ID."
  value       = aws_security_group.database.id
}