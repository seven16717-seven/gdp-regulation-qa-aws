# 藥品運銷法規查詢服務（AWS）

**English summary.** A serverless lookup service for Taiwan's Good Distribution Practice regulation for medicines. Ask a question in everyday warehouse language and it returns the three most relevant clauses with exact citations.

- **Infrastructure:** AWS Lambda behind an IAM-authenticated function URL, CloudWatch alarms and X-Ray, all managed with Terraform (13 resources, remote state in S3).
- **CI:** GitHub Actions runs tests (including a minimum hit rate for retrieval), Checkov and a read-only `terraform plan` using OIDC, with no stored AWS keys. The plan runs in the private deployment repository; see [Development history](#開發過程與這個儲存庫).
- **Evaluation:** 75 questions, each set committed before use. Vector search led on development questions but only tied with BM25 on two held-out sets (17/28 each), so it was not shipped.

---

![test](https://github.com/seven16717-seven/gdp-regulation-qa-aws/actions/workflows/test.yml/badge.svg)

用現場的說法提問，系統從《西藥優良運銷準則》列出最相關的三條條文，並附上附表與條號，由使用者自行確認是否適用。所有雲端資源以 Terraform 建立，可銷毀、可重建，並有監控告警與 IAM 驗證的 API 入口。

檢索方式由評測決定：向量檢索在開發題上領先，但在兩組沒看過的驗證題上與 BM25 打平，因此沒有上線。完整過程見[評測](#評測)。

**先看這三樣**

1. [展示網頁](docs/demo/index.html)：下載後用瀏覽器開啟，可以直接提問。它用相同的檢索方法與條文在瀏覽器裡執行，不會呼叫 AWS。
2. [架構](#架構)與[主要設計決策](#主要設計決策)
3. [一次錯誤的事件檢討](docs/incident-2026-12-24.md)：發現、重現、告警、修正到驗證

> 本專案是技術展示，不是法律或法規遵循意見。正式引用請以主管機關公告的版本為準。

## 這個專案展示的能力

| 能力 | 對應內容 |
|---|---|
| 基礎架構即程式碼 | Terraform 管理 13 項資源；狀態存於 S3（版本控制、加密、原生鎖定）；已實測銷毀再重建，重建後呼叫結果與銷毀前相同（測試時為 4 項資源，31.2 秒與 32.8 秒） |
| 不用金鑰的 CI | GitHub Actions 以 OIDC 換取短期憑證，用唯讀角色執行 `terraform plan`；信任條件綁定儲存庫的不可變 ID；能偵測設定漂移 |
| 安全設計 | 函式 URL 需 IAM 簽章、最小權限角色、日誌不記問題全文、沒有長期存取金鑰 |
| 監控與維運 | 2 個 CloudWatch 告警經 SNS 寄信並實測；補上「錯誤被處理函式接住，不算 Lambda Errors」的盲點 |
| 量化評測 | 75 題測試集，題目與選擇規則都在執行前提交；驗證失敗後不調整門檻，改變設計並另出新題重新驗證 |
| 除錯 | OIDC 登入被拒絕、訊息沒有說明原因時，用暫時的偵錯步驟找出兩個成因 |

更多內容：[實作紀錄與截圖](docs/evidence.md)、[部署與操作步驟](docs/operations.md)、[遇到的問題與處理](docs/troubleshooting.md)。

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
| CI | 完成 | GitHub Actions 於每次推送執行測試與評測；BM25 在基礎與困難題的前三名命中低於目前水準（12/12、5/14）時，檢查不通過 |
| 自動化 plan | 完成 | GitHub Actions 以 OIDC 取得短期憑證，用唯讀角色執行 `terraform plan`，儲存庫不含任何 AWS 金鑰 |
| Terraform 檢查 | 完成 | GitHub Actions 檢查格式、語法，並以 Checkov 掃描安全設定；接受的 9 項警告都在程式碼中註明理由 |
| LLM 生成（Bedrock） | 未啟用 | 帳戶層級的存取限制，AWS 已書面確認與設定、身分或用量無關，沒有恢復時間表。系統不依賴它即可運作，程式保留環境變數切換，IAM 角色則沒有 Bedrock 權限 |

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
```

## 主要設計決策

| 決策 | 理由 |
|---|---|
| 正式版使用 BM25，不用向量檢索 | 兩組驗證題合計，兩者前三名命中都是 17/28。向量檢索需要把模型包進容器，增加映像、儲存庫與冷啟動，換不到實際改善 |
| 列出三條條文，不直接給結論 | 曾以相似度門檻決定何時直接回答，驗證時 8 題只有 3 題引用正確。法規查詢答錯比不答更危險，所以交由使用者確認 |
| 依條號切段 | 每一段都能用附表與條號引用，使用者可以回查原文 |
| 生成器與檢索器可用環境變數切換 | `GENERATOR`（none / bedrock）、`RETRIEVER`（bm25 / vector）。Bedrock 存取開通並加上 IAM 權限後，可在條文之外附上草稿答案 |
| API 入口用 IAM 驗證，不開公開網址 | 公開網址任何人都能呼叫，費用與濫用無法控制；IAM 驗證把「誰能呼叫」交給權限管理 |
| 兩個告警，而不是只看 Lambda Errors | 處理函式會接住生成錯誤並回 500 或 503，這類錯誤不算 Lambda Errors；第二個告警從日誌補上這個盲點 |
| IAM 最小權限 | Lambda 角色只能寫入自己的日誌群組與 X-Ray 追蹤。正式版沒有使用 Bedrock，所以不授予它的權限 |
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

Terraform 狀態存放在 S3 儲存桶（版本控制、加密、封鎖公開存取），以內建的 `use_lockfile` 防止同時寫入，不需要另外的 DynamoDB 資料表。儲存桶必須先於 Terraform 存在，所以用指令一次性建立（見[操作步驟](docs/operations.md)）。

實測紀錄：

- 在只有 4 項資源時實測：銷毀 31.2 秒、重建 32.8 秒，重建後呼叫結果與銷毀前相同；並以 AWS CLI 獨立確認資源已刪除。擴充到 13 項之後沒有重測。
- 172 段條文：冷啟動執行 2.72 ms（初始化 100.86 ms，計費 104 ms），暖啟動 1.93 ms，記憶體使用 35 MB。第一版 18 段時為 2.35 ms、1.77 ms、33 MB。
- 未簽章呼叫函式 URL 回 HTTP 403；簽章呼叫回 HTTP 200，列出條文與出處。
- 以 `set-alarm-state` 手動觸發兩個告警，1 分鐘內收到通知信，約 5 分鐘後自動恢復為 OK；之後也由真實的程式錯誤觸發過一次（見[實作紀錄](docs/evidence.md)第 7 項）。
- 狀態由本機遷移到 S3 後，`terraform plan` 顯示 No changes，10 項資源無變動；遷移前已先備份狀態檔。
- CI 以 OIDC 執行 `terraform plan`，13 項資源回報 No changes。程式碼與實際信任政策不一致時，CI 會把差異列出來（漂移偵測），推送修正後恢復一致。

## 開發過程與這個儲存庫

開發與部署在私人儲存庫進行，因為早期的 commit 含有不能公開的課程筆記。這個公開版本是整理後另外建立的，所以 commit 很少，也沒有當時的 pull request。

| 想確認的事 | 在哪裡看 |
|---|---|
| pull request 觸發的 plan | [實作紀錄](docs/evidence.md)第 6、11 項截圖 |
| OIDC 登入、plan 無變動與漂移偵測 | [實作紀錄](docs/evidence.md)第 3 至 5 項截圖 |
| 測試、評測與 Terraform 檢查 | 這個儲存庫的 Actions 頁面 |

`plan.yml` 需要 AWS 角色與狀態儲存桶的名稱。公開版的 `backend.tf` 與 `oidc.tf` 已換成範例值，所以 plan 在這裡會略過。在自己的帳號部署並填好設定後，把儲存庫變數 `ENABLE_TERRAFORM_PLAN` 設為 `true` 即可啟用。

## 如何執行

```bash
python3 -m venv .venv
source .venv/bin/activate
python chunk.py                     # 切塊，輸出 chunks.json
python ask.py "庫存應依照什麼原則出貨？"   # 列出最相關的三條
python test_handler.py              # 處理函式 12 項測試
python evaluate.py --check          # 基礎與困難題，BM25；低於最低標準時結束碼為 1
python scripts/build_demo.py        # 重新產生展示頁
```

比較向量模型需要另一個 Python 3.12 環境：

```bash
uv venv --python 3.12 .venv-embed
source .venv-embed/bin/activate
uv pip install sentence-transformers
python compare_models.py            # 三種模型，向量與混合檢索
```

部署、呼叫 API 與設定 CI 的步驟見 [`docs/operations.md`](docs/operations.md)。

## 安全與成本

- 儲存庫不含 `terraform.tfstate`、`terraform.tfvars`、存取金鑰或通知信箱。
- 未建立長期存取金鑰；帳號以 MFA 保護。
- 狀態檔含資源識別碼，存放在非公開、加密、有版本紀錄的 S3 儲存桶，不提交到儲存庫。
- CI 以 OIDC 換取一小時內有效的短期憑證，儲存庫沒有任何 AWS 金鑰。角色的信任條件限定本儲存庫的 pull request 與 main 分支；權限只讀，唯一可寫的是狀態桶中的鎖檔，不能建立、修改或刪除資源。
- 以 Checkov 掃描 Terraform。依結果開啟 X-Ray 追蹤，並把 CI 角色對 Lambda 的讀取範圍縮小到本專題的函式；其餘 9 項（例如自管金鑰、放進 VPC）評估費用與效益後接受，理由以 `checkov:skip` 註解寫在各資源旁。
- AWS Budgets 月預算 US$5。Lambda 依呼叫計費，函式 URL 需簽章，閒置時幾乎不產生費用。
- 知識庫為公開的法規命令，來源與處理方式見 [`regulations/README.md`](regulations/README.md)。

## 已知限制

- 驗證題的前三名命中率約六成（17/28），大約五題有兩題沒有列到正確條文，主要原因是口語和法規用語差異太大。
- 準則沒有規定的事項，系統仍會列出字面相近的條文，需要使用者判斷。
- 題目由 AI 協助撰寫，不是現場人員的真實提問；每組只有 14 題有答案，差一兩題就會影響結論。
- 只收錄《西藥優良運銷準則》，不含藥事法與其他相關法規，也不會自動追蹤修正。

## 下一步

1. 收集現場人員的真實提問，取代 AI 撰寫的題目，重新評測。
2. 在 pull request 上留言顯示 plan 結果；`apply` 維持人工核准，不交給 CI。
3. 若 Bedrock 存取恢復，先由模型把口語改寫成法規用語再檢索，並用新的驗證題確認是否有效。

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
| `docs/demo/`、`scripts/build_demo.py`、`scripts/check_demo.py` | 展示網頁、產生程式，以及與 `retrieve.py` 結果的比對 |
| `evals/`、`reports/` | 測試題與評測輸出 |
| `evaluate.py`、`compare_models.py` | 評測腳本 |
| `infra/` | Terraform（main、lambda、alerts、api、backend、oidc） |
| `scripts/sign_call.py` | SigV4 簽章呼叫範例 |
| `.github/workflows/` | CI：`test.yml`（測試與評測）、`plan.yml`（OIDC 唯讀 plan）、`terraform-checks.yml`（格式、語法、Checkov） |
| `docs/` | 實作紀錄與截圖（已遮蔽帳戶 ID 與 GitHub 數字 ID）、事件檢討、操作步驟、問題與處理 |

## 授權

程式碼採用 [MIT License](LICENSE)。`regulations/` 的條文為政府公布的法規命令，不屬於本授權範圍。
