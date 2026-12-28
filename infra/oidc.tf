# GitHub Actions 以 OIDC 換取短期憑證，不使用長期存取金鑰。
# 這個角色只能讀取資源與狀態，用來在 CI 中執行 terraform plan。

# GitHub 的 OIDC subject 內含擁有者與儲存庫的不可變 ID，儲存庫即使被刪除後由他人用同名重建，也無法取得這個角色。
variable "github_repo_subject" {
  type        = string
  description = "GitHub OIDC subject prefix (owner@ownerId/repo@repoId) allowed to assume the plan role"
  default     = "OWNER@OWNER_ID/REPO@REPO_ID"
}

variable "state_bucket" {
  type        = string
  description = "S3 bucket that holds the Terraform state (must match backend.tf)"
  default     = "YOUR-STATE-BUCKET"
}

locals {
  # Must match the key in backend.tf (backend blocks cannot use variables)
  state_key = "rag-project/terraform.tfstate"
}

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "github_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values = [
        "repo:${var.github_repo_subject}:pull_request",
        "repo:${var.github_repo_subject}:ref:refs/heads/main",
      ]
    }
  }
}

resource "aws_iam_role" "github_plan" {
  name                 = "${var.project}-github-plan"
  assume_role_policy   = data.aws_iam_policy_document.github_trust.json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "github_plan" {
  #checkov:skip=CKV_AWS_356:僅日誌、SNS 與告警的唯讀查詢使用萬用資源，不能修改任何資源
  statement {
    sid = "ReadProjectLambda"
    actions = [
      "lambda:Get*",
      "lambda:List*",
    ]
    resources = [
      "arn:aws:lambda:${var.region}:${data.aws_caller_identity.current.account_id}:function:${var.project}-*",
    ]
  }
  statement {
    sid = "ReadProjectServices"
    actions = [
      "logs:Describe*",
      "logs:List*",
      "sns:Get*",
      "sns:List*",
      "cloudwatch:Describe*",
      "cloudwatch:List*",
    ]
    resources = ["*"]
  }
  statement {
    sid = "ReadProjectIam"
    actions = [
      "iam:GetRole",
      "iam:GetRolePolicy",
      "iam:ListRolePolicies",
      "iam:ListAttachedRolePolicies",
      "iam:ListRoleTags",
      "iam:GetOpenIDConnectProvider",
      "iam:ListOpenIDConnectProviderTags",
    ]
    resources = [
      "arn:aws:iam::${data.aws_caller_identity.current.account_id}:role/${var.project}-*",
      aws_iam_openid_connect_provider.github.arn,
    ]
  }
  statement {
    sid       = "ListStateBucket"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::${var.state_bucket}"]
  }
  statement {
    sid       = "ReadState"
    actions   = ["s3:GetObject"]
    resources = ["arn:aws:s3:::${var.state_bucket}/${local.state_key}"]
  }
  statement {
    sid       = "UseStateLockFile"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["arn:aws:s3:::${var.state_bucket}/${local.state_key}.tflock"]
  }
}

resource "aws_iam_role_policy" "github_plan" {
  name   = "${var.project}-github-plan-policy"
  role   = aws_iam_role.github_plan.id
  policy = data.aws_iam_policy_document.github_plan.json
}

output "github_plan_role_arn" {
  value = aws_iam_role.github_plan.arn
}
