# Infrastructure

All GCP resources, in Terraform (`main.tf`). Run from your own machine with your own login; CI never runs Terraform.

Once, to bootstrap:

```sh
gcloud services enable cloudresourcemanager.googleapis.com --project se-jobmarket-mcp   # terraform plan needs it
gcloud auth application-default set-quota-project se-jobmarket-mcp
gcloud storage buckets create gs://se-jobmarket-mcp-tfstate --location=europe-north2 \
  --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update gs://se-jobmarket-mcp-tfstate --versioning --soft-delete-duration=7d
cp infra/terraform.tfvars.example infra/terraform.tfvars   # fill in the billing account
```

Then, for every change:

```sh
terraform -chdir=infra init
terraform -chdir=infra plan
terraform -chdir=infra apply
```

The outputs go into GitHub repository variables (Settings → Secrets and variables → Actions → Variables):
`WORKLOAD_IDENTITY_PROVIDER`, `GCP_SERVICE_ACCOUNT`, `IMAGE_REPOSITORY`, `DATA_BUCKET`, `BUILD_BUCKET`, `SERVICE_URL`.

Rollback of the hosted server to an older data version or image: list the revisions, then move the traffic.

```sh
gcloud run revisions list --service se-jobmarket-mcp --region europe-north2
gcloud run services update-traffic se-jobmarket-mcp --region europe-north2 --to-revisions <revision>=100
```
