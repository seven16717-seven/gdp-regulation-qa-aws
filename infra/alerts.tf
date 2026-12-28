variable "alert_email" {
  type        = string
  description = "Email that receives alarm notifications"
}

resource "aws_sns_topic" "alerts" {
  #checkov:skip=CKV_AWS_26:通知只含告警名稱與狀態，沒有機密，不負擔自管金鑰費用
  name = "${var.project}-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  alarm_name          = "${var.project}-lambda-errors"
  alarm_description   = "Lambda crashed or timed out (unhandled errors)"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.qa.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_log_metric_filter" "generate_errors" {
  name           = "${var.project}-generate-errors"
  log_group_name = aws_cloudwatch_log_group.lambda.name
  pattern        = "\"generate_error\""

  metric_transformation {
    name      = "GenerateErrors"
    namespace = "RagProject"
    value     = "1"
  }
}

resource "aws_cloudwatch_metric_alarm" "generate_errors" {
  alarm_name          = "${var.project}-generate-errors"
  alarm_description   = "Handled generation errors logged by the handler (returned 500/503)"
  namespace           = "RagProject"
  metric_name         = "GenerateErrors"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}
