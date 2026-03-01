# ============================================================
# AutoScaleML — Terraform Outputs
# ============================================================

output "alb_dns_name" {
  description = "Public DNS name of the Application Load Balancer"
  value       = aws_lb.main.dns_name
}

output "alb_zone_id" {
  description = "Route 53 hosted zone ID for ALB (for DNS alias records)"
  value       = aws_lb.main.zone_id
}

output "ecr_repository_url" {
  description = "ECR repository URL for pushing Docker images"
  value       = aws_ecr_repository.app.repository_url
}

output "ecs_cluster_name" {
  description = "ECS cluster name"
  value       = aws_ecs_cluster.main.name
}

output "ecs_service_name" {
  description = "ECS service name"
  value       = aws_ecs_service.app.name
}

output "redis_endpoint" {
  description = "ElastiCache Redis primary endpoint"
  value       = aws_elasticache_cluster.redis.cache_nodes[0].address
  sensitive   = true
}

output "cloudwatch_log_group" {
  description = "CloudWatch log group for ECS tasks"
  value       = aws_cloudwatch_log_group.app.name
}

output "vpc_id" {
  description = "VPC ID"
  value       = aws_vpc.main.id
}

output "private_subnet_ids" {
  description = "Private subnet IDs (ECS tasks)"
  value       = aws_subnet.private[*].id
}

output "public_subnet_ids" {
  description = "Public subnet IDs (ALB)"
  value       = aws_subnet.public[*].id
}

output "api_endpoint" {
  description = "Full API endpoint URL"
  value       = "http://${aws_lb.main.dns_name}/v1/predict"
}

output "deployment_instructions" {
  description = "Post-deployment steps"
  value       = <<-EOT
    ====================================================
    AutoScaleML Deployment Complete!
    ====================================================

    API Endpoint:
      http://${aws_lb.main.dns_name}/v1/predict

    ECR Push Commands:
      aws ecr get-login-password --region ${var.aws_region} | \
        docker login --username AWS --password-stdin ${aws_ecr_repository.app.repository_url}
      docker build -f docker/Dockerfile -t ${aws_ecr_repository.app.repository_url}:latest .
      docker push ${aws_ecr_repository.app.repository_url}:latest

    Watch Logs:
      aws logs tail ${aws_cloudwatch_log_group.app.name} --follow

    Watch ECS Service:
      aws ecs describe-services \
        --cluster ${aws_ecs_cluster.main.name} \
        --services ${aws_ecs_service.app.name}
    ====================================================
  EOT
}
