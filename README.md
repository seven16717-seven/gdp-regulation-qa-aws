# 藥品運銷法規查詢服務（AWS）

![test](https://github.com/seven16717-seven/gdp-regulation-qa-aws/actions/workflows/test.yml/badge.svg)

用現場的說法提問，系統從《西藥優良運銷準則》列出最相關的三條條文，並附上附表與條號，由使用者自行確認是否適用。所有雲端資源以 Terraform 建立，可銷毀、可重建，並有監控告警與 IAM 驗證的 API 入口。

檢索方式由評測決定：向量檢索在開發題上領先，但在兩組沒看過的驗證題上與 BM25 打平，因此沒有上線。完整過程見[評測](#評測)。

> 本專案是技術展示，不是法律或法規遵循意見。正式引用請以主管機關公告的版本為準。

## 這個專案展示的能力

| 能力 | 對應內容 |
|---|---|
| 基礎架構即程式碼 | Terraform 管理 13 項資源；狀態存於 S3（版本控制、加密、原生鎖定）；銷毀 31.2 秒、重建 32.8 秒，重建後呼叫結果與銷毀前相同 |
| 不用金鑰的 CI | GitHub Actions 以 OIDC 換取短期憑證，用唯讀角色執行 `terraform plan`；信任條件綁定儲存庫的不可變 ID；能偵測設定漂移 |
| 安全設計 | 函式 URL 需 IAM 簽章、最小權限角色、日誌不記問題全文、沒有長期存取金鑰 |
| 監控與維運 | 2 個 CloudWatch 告警經 SNS 寄信並實測；補上「錯誤被處理函式接住，不算 Lambda Errors」的盲點 |
| 量化評測 | 75 題測試集，題目與選擇規則都在執行前提交；驗證失敗後不調整門檻，改變設計並另出新題重新驗證 |
| 除錯 | OIDC 登入被拒絕、訊息沒有說明原因時，用暫時的偵錯步驟找出兩個成因 |

實際操作的截圖見[實作紀錄](#實作紀錄)。

## 成果一覽

| 項目 | 狀態 | 說明 |
|---|---|---|
| 知識庫 | 完成 | 《西藥優良運銷準則》全文依條號切成 172 段，與官方 PDF 逐字比對相符 |
| 檢索 | 完成 | BM25；三種向量模型與混合檢索已評測，驗證題上沒有勝過 BM25 |
| 回覆 | 完成 | 列出最相關的三條並附出處，提醒使用者自行確認；沒有任何共同字詞時回覆找不到 |
| 部署 | 完成 | Lambda（Python 3.12），以 Terraform 管理 13 項資源 |
| 遠端狀態 | 完成 | Terraform 狀態存於 S3：版本控制、加密、封鎖公開存取、原生檔案鎖定 |
| API 入口 | 完成 | 函式 URL，AWS_IAM 驗證，未簽章請求回 403 |
| 監控告警 | 完成 | 2 個 CloudWatch 告警，經 SNS 寄信，已實測 |
| CI | 完成 | GitHub Actions 於每次推送執行測試與評測 |
| 自動化 plan | 完成 | GitHub Actions 以 OIDC 取得短期憑證，用唯讀角色執行 `terraform plan`，儲存庫不含任何 AWS 金鑰 |
| Terraform 檢查 | 完成 | GitHub Actions 檢查格式、語法，並以 Checkov 掃描安全設定；接受的 9 項警告都在程式碼中註明理由 |
| LLM 生成（Bedrock） | 受阻 | 帳戶層級的存取限制，AWS 支援回覆無法手動調整、由系統自動重新評估；程式已完成，可用環境變數切換 |

## 架構

```mermaid
flowchart LR
    N["法規條文<br/>逐條 Markdown"] --> C["chunk.py 切塊"]
    C --> J["chunks.json 172 段"]
    U["呼叫者 SigV4 簽章"] --> F["Lambda 函式 URL<br/>AWS_IAM 驗證"]
    F --> L["Lambda rag-project-qa"]
    J --> L
    L --> R["BM25 檢索"]
    R --> A["最相關三條<br/>附條號"]
    L --> W["CloudWatch Logs"]
    W --> M["2 個告警"]
    M --> S["SNS Email"]
    B["Bedrock Titan / Nova<br/>帳戶存取受限"] -.-> L
```

## 主要設計決策

| 決策 | 理由 |
|---|---|
| 正式版使用 BM25，不用向量檢索 | 兩組驗證題合計，兩者前三名命中都是 17/28。向量檢索需要把模型包進容器，增加映像、儲存庫與冷啟動，換不到實際改善 |
| 列出三條條文，不直接給結論 | 曾以相似度門檻決定何時直接回答，驗證時 8 題只有 3 題引用正確。法規查詢答錯比不答更危險，所以交由使用者確認 |
| 依條號切段 | 每一段都能用附表與條號引用，使用者可以回查原文 |
| 生成器與檢索器可用環境變數切換 | `GENERATOR`（none / bedrock）、`RETRIEVER`（bm25 / vector）。Bedrock 存取開通後，可在條文之外附上草稿答案 |
| API 入口用 IAM 驗證，不開公開網址 | 公開網址任何人都能呼叫，費用與濫用無法控制；IAM 驗證把「誰能呼叫」交給權限管理 |
| 兩個告警，而不是只看 Lambda Errors | 處理函式會接住生成錯誤並回 500 或 503，這類錯誤不算 Lambda Errors；第二個告警從日誌補上這個盲點 |
| IAM 最小權限 | Lambda 角色只能寫入自己的日誌群組，以及呼叫兩個指定的 Bedrock 模型 |
| 日誌只記問題長度 | 結構化 JSON 日誌，不記錄問題全文 |
| CI 用 OIDC，不用存取金鑰，角色只能讀 | 長期金鑰一旦外洩就能被拿去操作帳號；OIDC 只發一小時內有效的短期憑證。信任條件綁定本儲存庫（以擁有者與儲存庫的不可變 ID 比對，儲存庫被刪除後由他人同名重建也無法使用），權限只讀，`apply` 仍由人工在 CloudShell 執行 |

## 評測

### 測試題（共 75 題）

| 題組 | 題數 | 有答案 | 無答案 | 用途 |
|---|---|---|---|---|
| 基礎 | 15 | 12 | 3 | 用字貼近條文 |
| 困難 | 20 | 14 | 6 | 倉儲現場的口語問法 |
| 驗證一 | 20 | 14 | 6 | 決定設定後才使用 |
| 驗證二 | 20 | 14 | 6 | 驗證一失敗後另出，選定模型後才使用 |

題目與標準答案由 AI 協助撰寫，依條文訂定。每一組都在使用之前提交，沒有依結果修改。含課程筆記的完整 commit 歷史保存在開發用的私人儲存庫，可應要求展示提交順序。詳見 [`evals/README.md`](evals/README.md)。

### 過程

1. **開發題：向量領先。** 口語題上，BM25 只有 5/14 進前三名，因為「便當」對不到「食物」、「快過期」對不到「接近有效期間」；向量檢索（MiniLM）為 10/14。依此選用向量檢索，並訂出相似度 0.60 以上直接回答、0.30 以上列出三條的規則。
2. **驗證一：設定不成立。** 向量檢索的優勢幾乎消失（10/14 對 9/14）。直接回答的 8 題中，引用正確 3 題、引用錯條 3 題、準則沒有答案 2 題。因此取消直接回答，一律列出三條供確認。
3. **重新比較模型。** 先提交選擇規則與新的驗證題，再於開發題比較 MiniLM、bge-small-zh、multilingual-e5-small，各測向量與混合檢索。依規則選出 MiniLM 向量檢索。
4. **驗證二：仍沒有勝過 BM25。** 事先訂下「前三名命中多於 BM25 才上線」，結果為 7/14 對 8/14，因此不上線。

### 結果（前三名命中 / MRR）

| 題組 | BM25（正式版） | 向量（MiniLM） |
|---|---|---|
| 基礎 | 12/12 / 0.96 | 12/12 / **1.00** |
| 困難 | 5/14 / 0.30 | **10/14 / 0.63** |
| 驗證一 | 9/14 / **0.52** | **10/14** / 0.50 |
| 驗證二 | **8/14 / 0.51** | 7/14 / 0.48 |
| **兩組驗證合計** | **17/28** | **17/28** |

混合檢索（RRF）在驗證一為 12/14，高於兩者，但在開發題上較差（18/26，向量為 22/26）。只憑看過答案的驗證題改選它，等於用驗證題調整系統，所以沒有採用，也沒有在驗證二測試。

評測輸出保存在 `reports/`。

### 第一版知識庫

第一版使用 4 份課程筆記（18 段）與 30 題測試題，當時向量與混合檢索同樣沒有勝過 BM25。因為筆記不適合公開，且規模太小，第二版改用公開的法規條文並重做全部評測。

## 部署與維運

以 Terraform（v1.17.3，aws provider 6.75.0）在 us-east-1 建立：

| 資源 | 用途 |
|---|---|
| Lambda 函式 | Python 3.12、256 MB、逾時 15 秒 |
| IAM 角色與政策 | 最小權限 |
| CloudWatch 日誌群組 | 保留 14 天 |
| Lambda 函式 URL | AWS_IAM 驗證 |
| SNS 主題與 Email 訂閱 | 告警通知 |
| 日誌指標篩選器 | 計算 `generate_error` 次數 |
| 2 個 CloudWatch 告警 | Lambda Errors、處理過的生成錯誤 |
| OIDC 提供者、`rag-project-github-plan` 角色與政策 | 讓 GitHub Actions 以短期憑證執行唯讀的 `terraform plan` |

Terraform 狀態存放在 S3 儲存桶（版本控制、加密、封鎖公開存取），以內建的 `use_lockfile` 防止同時寫入，不需要另外的 DynamoDB 資料表。儲存桶必須先於 Terraform 存在，所以用指令一次性建立（見下方）。

實測紀錄：

- 銷毀 31.2 秒、重建 32.8 秒，重建後呼叫結果與銷毀前相同；並以 AWS CLI 獨立確認資源已刪除。
- 172 段條文：冷啟動執行 2.72 ms（初始化 100.86 ms，計費 104 ms），暖啟動 1.93 ms，記憶體使用 35 MB。第一版 18 段時為 2.35 ms、1.77 ms、33 MB。
- 未簽章呼叫函式 URL 回 HTTP 403；簽章呼叫回 HTTP 200，列出條文與出處。
- 以 `set-alarm-state` 手動觸發兩個告警，1 分鐘內收到通知信，約 5 分鐘後自動恢復為 OK；之後也由真實的程式錯誤觸發過一次（見[實作紀錄](#實作紀錄)第 7 項）。
- 狀態由本機遷移到 S3 後，`terraform plan` 顯示 No changes，10 項資源無變動；遷移前已先備份狀態檔。
- CI 以 OIDC 執行 `terraform plan`，13 項資源回報 No changes。程式碼與實際信任政策不一致時，CI 會把差異列出來（漂移偵測），推送修正後恢復一致。

## 實作紀錄

以下是實際操作的截圖。第 8、9 項為目前版本，其餘拍攝於第一版知識庫期間。截圖中的灰色方塊，是遮蔽掉的 AWS 帳戶 ID 與 GitHub 數字 ID。

### 1. 銷毀與重建

![terraform destroy 與 apply 的終端機輸出](docs/images/01-destroy-rebuild.png)

上半是 `terraform destroy`（4 項資源、31.2 秒），並以 AWS CLI 獨立確認函式與角色已不存在；下半是重新 `apply`（4 項資源、32.8 秒）。截圖當時 Terraform 管理 4 項資源，之後擴充到 13 項。

### 2. 狀態遷移到 S3

![terraform init -migrate-state 的輸出](docs/images/02-remote-state-migration.png)

`terraform init -migrate-state` 把本機狀態遷移到 S3，輸出 `Successfully configured the backend "s3"`。遷移前已先備份狀態檔，遷移後 `terraform plan` 顯示 No changes。

### 3. 排查 OIDC 登入被拒絕

![偵錯步驟的輸出與失敗的 configure-aws-credentials 步驟](docs/images/03-oidc-debug.png)

下方紅色叉號是被拒絕的 `configure-aws-credentials` 步驟，錯誤訊息沒有說明原因。暫時加入的偵錯步驟印出 secret 長度為 55（應為 54，結尾多了換行），以及 GitHub 實際送出的 `sub`（含擁有者與儲存庫 ID），據此重存 secret 並修正信任條件。修正後已移除這個偵錯步驟。

### 4. CI 的 plan：無變動

![GitHub Actions 的 terraform plan 輸出：No changes](docs/images/04-ci-no-changes.png)

在 main 分支上，GitHub Actions 以 OIDC 短期憑證執行 `terraform plan`，輸出 `No changes. Your infrastructure matches the configuration.`。

### 5. 漂移偵測

![CI 的 plan 列出信任政策 sub 條件的差異](docs/images/05-drift-detection.png)

程式碼與實際的信任政策不一致時，CI 的 plan 把 `sub` 條件的差異逐項列出（`Plan: 0 to add, 1 to change, 0 to destroy`）。推送修正後，下一次 plan 恢復為 No changes。

### 6. 一次完整的修正：從發現錯誤到部署

自我審查時發現，問題只有標點符號（例如 `?`）時切不出任何字詞，計算涵蓋率會除以零，函式直接當掉。處理過程：先寫會失敗的測試，修正後 11 項全部通過，評測數字不變；再開 pull request，由 CI 執行 plan。

![pull request 觸發的 terraform plan，只更新 Lambda 的程式碼雜湊](docs/images/06-pr-plan.png)

plan 只更新 Lambda 的程式碼（`source_code_hash`），沒有動到其他資源。合併後在 CloudShell 人工 `apply`，部署的雜湊值與 pull request 中的 plan 相同，確認上線的就是檢查過的程式碼。

![同一個問題在部署前後的呼叫結果](docs/images/07-fix-before-after.png)

上：舊版回 `FunctionError: Unhandled`（`ZeroDivisionError`）。中：部署，1 項變更。下：新版正確拒答。

### 7. 告警由真實錯誤觸發

![CloudWatch 告警通知信，狀態由 OK 變為 ALARM](docs/images/08-alarm-email.png)

部署修正前在線上重現上述錯誤，`rag-project-lambda-errors` 告警由 OK 轉為 ALARM，並寄出通知信。

### 8. API 的身分驗證與回覆

![未簽章回 403，簽章後列出三條條文與出處](docs/images/09-api-auth.png)

依序為：未簽章呼叫回 HTTP 403；簽章後列出最相關的三條，第一條為正確的附表五 5.5.4；與條文沒有共同字詞時，回覆「找不到相關條文」。

### 9. 執行時間與結構化日誌

![Lambda 的日誌，含冷啟動與暖啟動的執行時間](docs/images/10-lambda-log.png)

冷啟動執行 2.72 ms（初始化 100.86 ms），暖啟動 1.93 ms。日誌只記錄問題長度與命中的條號，不記錄問題全文。

### 10. 預算

![AWS Budgets 的兩筆月預算](docs/images/11-budget.png)

月預算 US$5。圖中的已使用金額是整個 AWS 帳戶當月的花費，不只這個專案。

### 11. Terraform 檢查與安全掃描

![pull request 的三個檢查全部通過](docs/images/12-ci-checks.png)

每個改動 Terraform 的 pull request 都會經過三個檢查：處理函式測試、唯讀 plan，以及格式、語法與 Checkov 安全掃描。首次掃描有 10 項警告；處理後為 66 項通過、0 項失敗、9 項接受並註明理由。CI 角色的權限縮小並部署後，重新執行 plan 仍可正常完成，結果為 No changes。

### 12. X-Ray 追蹤

![追蹤模式為 Active，X-Ray 查得到呼叫紀錄](docs/images/13-xray.png)

開啟追蹤後，X-Ray 查得到每次呼叫的耗時（7 至 21 ms），沒有錯誤。

## 如何執行

### 本機

```bash
python3 -m venv .venv
source .venv/bin/activate
python chunk.py                     # 切塊，輸出 chunks.json
python ask.py "庫存應依照什麼原則出貨？"   # 列出最相關的三條
python test_handler.py              # 處理函式 12 項測試
python evaluate.py                  # 基礎與困難題，BM25
```

比較向量模型需要另一個 Python 3.12 環境：

```bash
uv venv --python 3.12 .venv-embed
source .venv-embed/bin/activate
uv pip install sentence-transformers
python compare_models.py            # 三種模型，向量與混合檢索
```

### 一次性：建立遠端狀態儲存桶（在 AWS CloudShell 執行）

```bash
BUCKET=rag-project-tfstate-$(openssl rand -hex 4)   # 桶名全球唯一，加隨機字尾
aws s3api create-bucket --bucket $BUCKET --region us-east-1
aws s3api put-bucket-versioning --bucket $BUCKET --versioning-configuration Status=Enabled
aws s3api put-public-access-block --bucket $BUCKET --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-encryption --bucket $BUCKET --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
echo $BUCKET                                         # 填入 infra/backend.tf 的 bucket
```

已有本機狀態時，先備份 `terraform.tfstate`，再執行 `terraform init -migrate-state`。

### 部署（在 AWS CloudShell 執行）

```bash
mkdir -p infra/src
cp handler.py generators.py generate.py rag.py retrieve.py embedders.py vector_retrieve.py chunks.json infra/src/
cd infra
echo 'alert_email = "you@example.com"' > terraform.tfvars   # 不提交
terraform init
terraform plan -out=tfplan
terraform apply tfplan
```

### 呼叫 API

```bash
python3 scripts/sign_call.py "$(terraform output -raw function_url)" "庫存應依照什麼原則出貨？"
```

### 設定 CI 的 plan（一次性）

`infra/oidc.tf` 建立 OIDC 提供者與只能讀取的角色 `rag-project-github-plan`；`.github/workflows/plan.yml` 在 pull request 與手動觸發時執行 `terraform plan`。

1. 套用 Terraform 後取得角色 ARN：`terraform output -raw github_plan_role_arn`。
2. 在 GitHub 儲存庫的 Settings → Secrets and variables → Actions 新增 `AWS_PLAN_ROLE_ARN`（角色 ARN，結尾不可有換行）與 `ALERT_EMAIL`（與 `terraform.tfvars` 相同）。
3. `oidc.tf` 的 `github_repo_subject` 要填 GitHub 實際送出的 subject（含擁有者與儲存庫 ID）。可在流程中暫時加一步印出 OIDC token 的 `sub` 取得。

## 安全與成本

- 儲存庫不含 `terraform.tfstate`、`terraform.tfvars`、存取金鑰或通知信箱。
- 未建立長期存取金鑰；帳號以 MFA 保護。
- 狀態檔含資源識別碼，存放在非公開、加密、有版本紀錄的 S3 儲存桶，不提交到儲存庫。
- CI 以 OIDC 換取一小時內有效的短期憑證，儲存庫沒有任何 AWS 金鑰。角色的信任條件限定本儲存庫的 pull request 與 main 分支；權限只讀，唯一可寫的是狀態桶中的鎖檔，不能建立、修改或刪除資源。
- 以 Checkov 掃描 Terraform。依結果開啟 X-Ray 追蹤，並把 CI 角色對 Lambda 的讀取範圍縮小到本專題的函式；其餘 9 項（例如自管金鑰、放進 VPC）評估費用與效益後接受，理由以 `checkov:skip` 註解寫在各資源旁。
- AWS Budgets 月預算 US$5。Lambda 依呼叫計費，函式 URL 需簽章，閒置時幾乎不產生費用。
- 知識庫為公開的法規命令，來源與處理方式見 [`regulations/README.md`](regulations/README.md)。

## 遇到的問題與處理

| 問題 | 處理 |
|---|---|
| Bedrock 呼叫持續 ThrottlingException（含跨區域推論設定檔，訊息為 Too many tokens per day），但控制台顯示 0 次請求、0 個令牌 | 訊息字面是每日額度，實際不是：第一次呼叫就被拒。AWS 支援回覆，這是帳戶對該模型按需推理（on-demand inference）的存取權限受限，與設定或用量無關；限制作用於整個帳戶，換 IAM 使用者或角色結果相同（已實測），AWS 無法手動調整，會依區域、付款記錄與使用情況自動重新評估，也不需另外提交申請。因此改用本機向量模型評測，正式版只列出條文、不依賴 LLM，並以環境變數保留切換到 Bedrock 的路徑 |
| Service Quotas 顯示的數字前後不一致 | 不以配額表判斷，只以實際呼叫結果為準 |
| CloudShell 家目錄只有 1 GB，`terraform init` 空間不足 | 外掛快取改放 `/tmp` |
| 換用 IAM 使用者登入後，CloudShell 找不到 `rag-infra` 與狀態檔 | CloudShell 家目錄依登入身分各自獨立，狀態檔綁在原身分的家目錄。改回原身分完成遷移；之後狀態存在 S3，不再綁定任何人的家目錄 |
| CI 的 OIDC 登入被拒（`Not authorized to perform sts:AssumeRoleWithWebIdentity`），訊息沒有說明原因 | 加入暫時的偵錯步驟，印出 secret 長度與 GitHub 實際送出的 `sub`，找到兩個原因：secret 結尾多了換行（55 字元，應為 54）；GitHub 的 `sub` 現在含擁有者與儲存庫的不可變 ID，與原本的信任條件不符。重存 secret，把信任條件改成精確比對含 ID 的 `sub`，再移除偵錯步驟 |
| 在終端機貼多行 heredoc 時，最後一行沒有換行，下一段指令被併進檔案內容 | 用 `wc -l` 與 `md5sum` 比對校驗碼，找出多出的一行；之後每段貼完補一個換行，小幅修改改用 `sed` |
| 問題只有標點符號時，函式因除以零而當掉 | 切不出字詞時改走找不到的流程；補上測試，經 pull request 檢查 plan 後部署 |
| 推送 workflow 檔被拒 | fine-grained token 加上 Workflows 權限，限單一儲存庫、30 天到期 |

## 已知限制

- 驗證題的前三名命中率約六成（17/28），大約五題有兩題沒有列到正確條文，主要原因是口語和法規用語差異太大。
- 準則沒有規定的事項，系統仍會列出字面相近的條文，需要使用者判斷。
- 題目由 AI 協助撰寫，不是現場人員的真實提問；每組只有 14 題有答案，差一兩題就會影響結論。
- 只收錄《西藥優良運銷準則》，不含藥事法與其他相關法規，也不會自動追蹤修正。

## 下一步

1. Bedrock 存取開通後，先由模型把口語改寫成法規用語再檢索，並用新的驗證題確認是否有效。
2. 收集現場人員的真實提問，取代 AI 撰寫的題目。
3. 在 pull request 上留言顯示 plan 結果；`apply` 維持人工核准，不交給 CI。

## 專案結構

| 路徑 | 內容 |
|---|---|
| `regulations/` | 法規條文（逐條 Markdown）與來源說明 |
| `scripts/build_regulations.py` | 由官方 PDF 產生條文並逐字核對 |
| `chunk.py` | 依條號切塊 |
| `retrieve.py`、`rag.py` | BM25 檢索、出處格式 |
| `embedders.py`、`vector_retrieve.py`、`hybrid_retrieve.py` | 嵌入模型、向量檢索、RRF 混合檢索（評測用） |
| `generate.py`、`generators.py` | Bedrock 生成（目前未啟用） |
| `handler.py`、`test_handler.py` | Lambda 處理函式與測試 |
| `evals/`、`reports/` | 測試題與評測輸出 |
| `evaluate.py`、`compare_models.py` | 評測腳本 |
| `infra/` | Terraform（main、lambda、alerts、api、backend、oidc） |
| `scripts/sign_call.py` | SigV4 簽章呼叫範例 |
| `.github/workflows/` | CI：`test.yml`（測試與評測）、`plan.yml`（OIDC 唯讀 plan）、`terraform-checks.yml`（格式、語法、Checkov） |
| `docs/images/` | 實作紀錄截圖（已遮蔽帳戶 ID 與 GitHub 數字 ID） |
