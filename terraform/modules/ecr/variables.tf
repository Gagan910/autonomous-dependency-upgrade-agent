variable "name" {
  description = "ECR repository name."
  type        = string
}

variable "tags" {
  description = "Common resource tags."
  type        = map(string)
  default     = {}
}

variable "image_retention_count" {
  description = "Number of recent images to retain."
  type        = number
  default     = 10

  validation {
    condition     = var.image_retention_count >= 1
    error_message = "At least one image must be retained."
  }
}