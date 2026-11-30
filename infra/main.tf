# Every GCP resource the project uses (CLAUDE.md §5.4). Region europe-north2 throughout.
#
# Bootstrap, once: the state bucket must exist before `terraform init` (see infra/README.md).
# Cloud Run starts on a placeholder image; release.yml deploys the real one and refresh.yml pins each data version
# (both outside Terraform, hence `ignore_changes` on the image and env).

terraform {
  required_version = ">= 1.9"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.12"
    }
  }
  backend "gcs" {
    bucket = "se-jobmarket-mcp-tfstate"
    prefix = "infra"
  }
}

provider "google" {
  project               = var.project_id
  region                = var.region
  user_project_override = true # the budget API needs a quota project when called with user credentials
  billing_project       = var.project_id
}

data "google_project" "this" {}

resource "google_project_service" "apis" {
  for_each = toset([
    "artifactregistry.googleapis.com",
    "billingbudgets.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "run.googleapis.com",
    "storage.googleapis.com",
    "sts.googleapis.com",
  ])
  service            = each.value
  disable_on_destroy = false
}

# --- images ---------------------------------------------------------------------------------------------------------

resource "google_artifact_registry_repository" "images" {
  repository_id = "images"
  location      = var.region
  format        = "DOCKER"
  cleanup_policies { # storage over 0.5 GB is billed: keep the 5 newest images, drop the rest after 30 days
    id     = "keep-recent"
    action = "KEEP"
    most_recent_versions {
      keep_count = 5
    }
  }
  cleanup_policies {
    id     = "delete-old"
    action = "DELETE"
    condition {
      older_than = "2592000s"
    }
  }
  depends_on = [google_project_service.apis]
}

# --- data -----------------------------------------------------------------------------------------------------------

# The served files, public: uvx users download them over plain HTTPS. No ad text or personal data (publish.py checks).
resource "google_storage_bucket" "data" {
  name                        = "${var.project_id}-data"
  location                    = var.region
  uniform_bucket_level_access = true
  versioning {
    enabled = true
  }
  lifecycle_rule { # only latest.json is ever overwritten; keep a few of its past values
    condition {
      num_newer_versions = 3
    }
    action {
      type = "Delete"
    }
  }
  depends_on = [google_project_service.apis]
}

resource "google_storage_bucket_iam_member" "data_public" {
  bucket = google_storage_bucket.data.name
  role   = "roles/storage.objectViewer"
  member = "allUsers"
}

# The weekly refresh's state (filtered ads with their text, JobTech tags), private.
resource "google_storage_bucket" "build" {
  name                        = "${var.project_id}-build"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  versioning {
    enabled = true # a bad refresh can be rolled back to the previous state
  }
  lifecycle_rule {
    condition {
      num_newer_versions = 2
    }
    action {
      type = "Delete"
    }
  }
  depends_on = [google_project_service.apis]
}

# --- the service ----------------------------------------------------------------------------------------------------

resource "google_service_account" "server" {
  account_id   = "mcp-server"
  display_name = "Cloud Run runtime: reads the data bucket"
  depends_on   = [google_project_service.apis]
}

resource "google_storage_bucket_iam_member" "server_reads_data" {
  bucket = google_storage_bucket.data.name
  role   = "roles/storage.objectViewer"
  member = google_service_account.server.member
}

resource "google_cloud_run_v2_service" "mcp" {
  name                = "se-jobmarket-mcp"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false
  template {
    service_account                  = google_service_account.server.email
    max_instance_request_concurrency = 40
    timeout                          = "60s"
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }
    containers {
      image = "us-docker.pkg.dev/cloudrun/container/hello" # placeholder until the first release
      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi" # the ~100 MB data file sits in the in-memory filesystem
        }
        cpu_idle          = true # billed only while handling requests
        startup_cpu_boost = true
      }
    }
  }
  lifecycle {
    ignore_changes = [
      template[0].containers[0].image,
      template[0].containers[0].env,
      template[0].revision,
      client,
      client_version,
    ]
  }
  depends_on = [google_project_service.apis]
}

resource "google_cloud_run_v2_service_iam_member" "public" {
  name     = google_cloud_run_v2_service.mcp.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers" # decided in CLAUDE.md §5.2: open endpoint, per-IP rate limit, budget alert
}

# --- GitHub Actions, keyless (Workload Identity Federation) ---------------------------------------------------------

resource "google_service_account" "github" {
  account_id   = "github-actions"
  display_name = "GitHub Actions: push images, publish data, deploy"
  depends_on   = [google_project_service.apis]
}

resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "github"
  depends_on                = [google_project_service.apis]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
  }
  attribute_condition = "assertion.repository == '${var.github_repo}'"
  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account_iam_member" "github_impersonation" {
  service_account_id = google_service_account.github.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository/${var.github_repo}"
}

resource "google_artifact_registry_repository_iam_member" "github_pushes" {
  repository = google_artifact_registry_repository.images.name
  location   = var.region
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.github.member
}

resource "google_storage_bucket_iam_member" "github_writes" {
  for_each = toset([google_storage_bucket.data.name, google_storage_bucket.build.name])
  bucket   = each.value
  role     = "roles/storage.objectAdmin"
  member   = google_service_account.github.member
}

resource "google_project_iam_member" "github_deploys" {
  project = var.project_id
  role    = "roles/run.developer"
  member  = google_service_account.github.member
}

resource "google_service_account_iam_member" "github_acts_as_server" { # to deploy revisions that run as mcp-server
  service_account_id = google_service_account.server.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.github.member
}

# --- cost -----------------------------------------------------------------------------------------------------------

resource "google_billing_budget" "monthly" {
  billing_account = var.billing_account
  display_name    = "se-jobmarket-mcp monthly"
  budget_filter {
    projects = ["projects/${data.google_project.this.number}"]
  }
  amount {
    specified_amount {
      currency_code = var.budget_currency
      units         = tostring(var.budget_amount)
    }
  }
  dynamic "threshold_rules" { # e-mails the billing account's admins
    for_each = [0.5, 0.9, 1.0]
    content {
      threshold_percent = threshold_rules.value
    }
  }
  depends_on = [google_project_service.apis]
}
