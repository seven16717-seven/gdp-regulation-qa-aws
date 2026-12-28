terraform {
  backend "s3" {
    bucket       = "YOUR-STATE-BUCKET"
    key          = "rag-project/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
