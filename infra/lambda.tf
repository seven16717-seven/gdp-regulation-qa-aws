data "archive_file" "lambda" {
  type        = "zip"
  source_dir  = "${path.module}/src"
  output_path = "${path.module}/build/lambda.zip"
}

resource "aws_lambda_function" "qa" {
  #checkov:skip=CKV_AWS_115:帳戶並行額度只有 10，AWS 不允許保留並行；低額度本身就是上限，額度提高後再設定
  #checkov:skip=CKV_AWS_116:DLQ 只用於非同步呼叫，本函式只接受同步呼叫
  #checkov:skip=CKV_AWS_117:不需要連線到 VPC 內的資源，放進 VPC 反而需要 NAT 費用
  #checkov:skip=CKV_AWS_173:環境變數只有設定值，沒有機密，使用 AWS 預設加密
  #checkov:skip=CKV_AWS_272:個人專題，程式碼經 PR 檢查後人工部署，不另做程式碼簽署
  function_name    = local.function_name
  role             = aws_iam_role.lambda.arn
  handler          = "handler.lambda_handler"
  runtime          = "python3.12"
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  timeout          = 15
  memory_size      = 256

  tracing_config {
    mode = "Active"
  }

  environment {
    variables = {
      GENERATOR      = "none"
      RETRIEVER      = "bm25"
      TOP_K          = "3"
      BEDROCK_REGION = var.region
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda,
    aws_iam_role_policy.lambda,
  ]
}

output "function_name" {
  value = aws_lambda_function.qa.function_name
}
