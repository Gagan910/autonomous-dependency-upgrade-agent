variable "name_prefix" {
  description = "Prefix for IAM role names."
  type        = string
}

variable "tags" {
  description = "Common resource tags."
  type        = map(string)
  default     = {}
}