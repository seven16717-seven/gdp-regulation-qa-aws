# 部署與操作步驟

[回到首頁](../README.md)

## 一次性：建立遠端狀態儲存桶（在 AWS CloudShell 執行）

```bash
BUCKET=rag-project-tfstate-$(openssl rand -hex 4)   # 桶名全球唯一，加隨機字尾
aws s3api create-bucket --bucket $BUCKET --region us-east-1
aws s3api put-bucket-versioning --bucket $BUCKET --versioning-configuration Status=Enabled
aws s3api put-public-access-block --bucket $BUCKET --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-encryption --bucket $BUCKET --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
echo $BUCKET                                         # 填入 infra/backend.tf 的 bucket
```

已有本機狀態時，先備份 `terraform.tfstate`，再執行 `terraform init -migrate-state`。

## 部署（在 AWS CloudShell 執行）

```bash
mkdir -p infra/src
cp handler.py generators.py generate.py rag.py retrieve.py embedders.py vector_retrieve.py chunks.json infra/src/
cd infra
echo 'alert_email = "you@example.com"' > terraform.tfvars   # 不提交
terraform init
terraform plan -out=tfplan
terraform apply tfplan
```

## 呼叫 API

```bash
python3 scripts/sign_call.py "$(terraform output -raw function_url)" "庫存應依照什麼原則出貨？"
```

## 設定 CI 的 plan（一次性）

`infra/oidc.tf` 建立 OIDC 提供者與只能讀取的角色 `rag-project-github-plan`；`.github/workflows/plan.yml` 在 pull request 與手動觸發時執行 `terraform plan`。

1. 套用 Terraform 後取得角色 ARN：`terraform output -raw github_plan_role_arn`。
2. 在 GitHub 儲存庫的 Settings → Secrets and variables → Actions 新增 `AWS_PLAN_ROLE_ARN`（角色 ARN，結尾不可有換行）與 `ALERT_EMAIL`（與 `terraform.tfvars` 相同）。
3. `oidc.tf` 的 `github_repo_subject` 要填 GitHub 實際送出的 subject（含擁有者與儲存庫 ID）。可在流程中暫時加一步印出 OIDC token 的 `sub` 取得。
