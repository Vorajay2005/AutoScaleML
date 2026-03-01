# ============================================================
# AutoScaleML — Terraform Variables
# ============================================================

variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment (production, staging)"
  type        = string
  default     = "production"

  validation {
    condition     = contains(["production", "staging", "development"], var.environment)
    error_message = "Environment must be production, staging, or development."
  }
}

variable "app_name" {
  description = "Application name — used as resource name prefix"
  type        = string
  default     = "autoscaleml"
}

# ── Network ───────────────────────────────────────────────

variable "vpc_cidr" {
  description = "CIDR block for the VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "availability_zones" {
  description = "List of AZs for multi-AZ deployment"
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b", "us-east-1c"]
}

variable "public_subnet_cidrs" {
  description = "CIDR blocks for public subnets (ALB, NAT GW)"
  type        = list(string)
  default     = ["10.0.1.0/24", "10.0.2.0/24", "10.0.3.0/24"]
}

variable "private_subnet_cidrs" {
  description = "CIDR blocks for private subnets (ECS tasks)"
  type        = list(string)
  default     = ["10.0.11.0/24", "10.0.12.0/24", "10.0.13.0/24"]
}

# ── Container / ECS ───────────────────────────────────────

variable "ecr_image_uri" {
  description = "Full ECR image URI (e.g. 123456789.dkr.ecr.us-east-1.amazonaws.com/autoscaleml:latest)"
  type        = string
}

variable "task_cpu" {
  description = "ECS task vCPU units (1024 = 1 vCPU)"
  type        = number
  default     = 1024
}

variable "task_memory" {
  description = "ECS task memory in MiB"
  type        = number
  default     = 2048
}

variable "container_port" {
  description = "Port the container listens on"
  type        = number
  default     = 8000
}

variable "gunicorn_workers" {
  description = "Gunicorn/Uvicorn worker count per container"
  type        = number
  default     = 4
}

# ── Auto Scaling ──────────────────────────────────────────

variable "min_capacity" {
  description = "Minimum number of ECS tasks"
  type        = number
  default     = 2
}

variable "max_capacity" {
  description = "Maximum number of ECS tasks"
  type        = number
  default     = 20
}

variable "scale_out_cpu_threshold" {
  description = "CPU% threshold to trigger scale-out"
  type        = number
  default     = 60
}

variable "scale_in_cpu_threshold" {
  description = "CPU% threshold to trigger scale-in"
  type        = number
  default     = 30
}

variable "scale_out_request_threshold" {
  description = "ALB RequestCountPerTarget threshold for scale-out"
  type        = number
  default     = 1000
}

# ── Redis / ElastiCache ───────────────────────────────────

variable "redis_node_type" {
  description = "ElastiCache Redis node instance type"
  type        = string
  default     = "cache.t3.micro"
}

variable "redis_num_cache_nodes" {
  description = "Number of Redis cluster nodes"
  type        = number
  default     = 1
}

# ── Monitoring ────────────────────────────────────────────

variable "log_retention_days" {
  description = "CloudWatch log group retention in days"
  type        = number
  default     = 30
}

variable "alarm_email" {
  description = "Email address for CloudWatch alarm notifications"
  type        = string
  default     = "ops@autoscaleml.io"
}

# ── TLS ───────────────────────────────────────────────────

variable "certificate_arn" {
  description = "ACM certificate ARN for HTTPS on the ALB (leave empty for HTTP-only demo)"
  type        = string
  default     = ""
}

# ── Tags ──────────────────────────────────────────────────

variable "tags" {
  description = "Common tags applied to all resources"
  type        = map(string)
  default = {
    Project     = "AutoScaleML"
    ManagedBy   = "Terraform"
    Owner       = "ml-platform-team"
  }
}
