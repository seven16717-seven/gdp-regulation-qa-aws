import json, sys, urllib.request, urllib.error
import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

url, question = sys.argv[1], sys.argv[2]
body = json.dumps({"question": question}, ensure_ascii=False).encode("utf-8")
creds = boto3.Session().get_credentials().get_frozen_credentials()
signed = AWSRequest(method="POST", url=url, data=body, headers={"Content-Type": "application/json"})
SigV4Auth(creds, "lambda", "us-east-1").add_auth(signed)
req = urllib.request.Request(url, data=body, headers=dict(signed.headers), method="POST")
try:
    with urllib.request.urlopen(req) as r:
        print("HTTP", r.status, r.read().decode("utf-8"))
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read().decode("utf-8"))
