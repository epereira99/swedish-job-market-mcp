variable "project_id" {
  type    = string
  default = "se-jobmarket-mcp"
}

variable "region" {
  type    = string
  default = "europe-north2" # Stockholm (DECISIONS C34)
}

variable "github_repo" {
  type        = string
  default     = "epereira99/swedish-job-market-mcp"
  description = "The only repository whose workflows may act as the github-actions service account"
}

variable "billing_account" {
  type        = string
  description = "Billing account id (XXXXXX-XXXXXX-XXXXXX), set in terraform.tfvars"
}

variable "budget_amount" {
  type    = number
  default = 100 # about the $10 a month decided in CLAUDE.md §5.4, in budget_currency; alerts at 50, 90 and 100%
}

variable "budget_currency" {
  type        = string
  default     = "SEK" # the billing account is in kronor
  description = "Must be the billing account's own currency"
}
