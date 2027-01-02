# 實作紀錄

[回到首頁](../README.md)

以下是實際操作的截圖。第 8、9 項為目前版本，其餘拍攝於第一版知識庫期間。截圖中的灰色方塊，是遮蔽掉的 AWS 帳戶 ID 與 GitHub 數字 ID。

## 1. 銷毀與重建

![terraform destroy 與 apply 的終端機輸出](images/01-destroy-rebuild.png)

上半是 `terraform destroy`（4 項資源、31.2 秒），並以 AWS CLI 獨立確認函式與角色已不存在；下半是重新 `apply`（4 項資源、32.8 秒）。截圖當時 Terraform 管理 4 項資源，之後擴充到 13 項。

## 2. 狀態遷移到 S3

![terraform init -migrate-state 的輸出](images/02-remote-state-migration.png)

`terraform init -migrate-state` 把本機狀態遷移到 S3，輸出 `Successfully configured the backend "s3"`。遷移前已先備份狀態檔，遷移後 `terraform plan` 顯示 No changes。

## 3. 排查 OIDC 登入被拒絕

![偵錯步驟的輸出與失敗的 configure-aws-credentials 步驟](images/03-oidc-debug.png)

下方紅色叉號是被拒絕的 `configure-aws-credentials` 步驟，錯誤訊息沒有說明原因。暫時加入的偵錯步驟印出 secret 長度為 55（應為 54，結尾多了換行），以及 GitHub 實際送出的 `sub`（含擁有者與儲存庫 ID），據此重存 secret 並修正信任條件。修正後已移除這個偵錯步驟。

## 4. CI 的 plan：無變動

![GitHub Actions 的 terraform plan 輸出：No changes](images/04-ci-no-changes.png)

在 main 分支上，GitHub Actions 以 OIDC 短期憑證執行 `terraform plan`，輸出 `No changes. Your infrastructure matches the configuration.`。

## 5. 漂移偵測

![CI 的 plan 列出信任政策 sub 條件的差異](images/05-drift-detection.png)

程式碼與實際的信任政策不一致時，CI 的 plan 把 `sub` 條件的差異逐項列出（`Plan: 0 to add, 1 to change, 0 to destroy`）。推送修正後，下一次 plan 恢復為 No changes。

## 6. 一次完整的修正：從發現錯誤到部署

時間線、原因與改善整理在[事件檢討](incident-2026-12-24.md)。

自我審查時發現，問題只有標點符號（例如 `?`）時切不出任何字詞，計算涵蓋率會除以零，函式直接當掉。處理過程：先寫會失敗的測試，修正後 11 項全部通過，評測數字不變；再開 pull request，由 CI 執行 plan。

![pull request 觸發的 terraform plan，只更新 Lambda 的程式碼雜湊](images/06-pr-plan.png)

plan 只更新 Lambda 的程式碼（`source_code_hash`），沒有動到其他資源。合併後在 CloudShell 人工 `apply`，部署的雜湊值與 pull request 中的 plan 相同，確認上線的就是檢查過的程式碼。

![同一個問題在部署前後的呼叫結果](images/07-fix-before-after.png)

上：舊版回 `FunctionError: Unhandled`（`ZeroDivisionError`）。中：部署，1 項變更。下：新版正確拒答。

## 7. 告警由真實錯誤觸發

![CloudWatch 告警通知信，狀態由 OK 變為 ALARM](images/08-alarm-email.png)

部署修正前在線上重現上述錯誤，`rag-project-lambda-errors` 告警由 OK 轉為 ALARM，並寄出通知信。

## 8. API 的身分驗證與回覆

![未簽章回 403，簽章後列出三條條文與出處](images/09-api-auth.png)

依序為：未簽章呼叫回 HTTP 403；簽章後列出最相關的三條，第一條為正確的附表五 5.5.4；與條文沒有共同字詞時，回覆「找不到相關條文」。

## 9. 執行時間與結構化日誌

![Lambda 的日誌，含冷啟動與暖啟動的執行時間](images/10-lambda-log.png)

冷啟動執行 2.72 ms（初始化 100.86 ms），暖啟動 1.93 ms。日誌只記錄問題長度與命中的條號，不記錄問題全文。

## 10. 預算

![AWS Budgets 的兩筆月預算](images/11-budget.png)

月預算 US$5。圖中的已使用金額是整個 AWS 帳戶當月的花費，不只這個專案。

## 11. Terraform 檢查與安全掃描

![pull request 的三個檢查全部通過](images/12-ci-checks.png)

每個改動 Terraform 的 pull request 都會經過三個檢查：處理函式測試、唯讀 plan，以及格式、語法與 Checkov 安全掃描。首次掃描有 10 項警告；處理後為 66 項通過、0 項失敗、9 項接受並註明理由。CI 角色的權限縮小並部署後，重新執行 plan 仍可正常完成，結果為 No changes。

## 12. X-Ray 追蹤

![追蹤模式為 Active，X-Ray 查得到呼叫紀錄](images/13-xray.png)

開啟追蹤後，X-Ray 查得到每次呼叫的耗時（7 至 21 ms），沒有錯誤。
