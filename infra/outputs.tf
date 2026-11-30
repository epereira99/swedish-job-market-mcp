# The workflows need these as GitHub repository variables (not secrets: none of them grants access on its own).

output "service_url" {
  value = google_cloud_run_v2_service.mcp.uri
}

output "workload_identity_provider" {
  value = google_iam_workload_identity_pool_provider.github.name
}

output "github_service_account" {
  value = google_service_account.github.email
}

output "image_repository" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}

output "data_bucket" {
  value = google_storage_bucket.data.name
}

output "build_bucket" {
  value = google_storage_bucket.build.name
}
