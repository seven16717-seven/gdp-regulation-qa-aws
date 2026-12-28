resource "aws_lambda_function_url" "qa" {
  function_name      = aws_lambda_function.qa.function_name
  authorization_type = "AWS_IAM"
}

output "function_url" {
  value = aws_lambda_function_url.qa.function_url
}
