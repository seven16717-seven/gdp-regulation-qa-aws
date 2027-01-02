# 遇到的問題與處理

[回到首頁](../README.md)

| 問題 | 處理 |
|---|---|
| Bedrock 呼叫持續 ThrottlingException（含跨區域推論設定檔，訊息為 Too many tokens per day），但控制台顯示 0 次請求、0 個令牌 | 訊息字面是每日額度，實際不是：第一次呼叫就被拒。AWS 支援回覆，這是帳戶對該模型按需推理（on-demand inference）的存取權限受限，與設定或用量無關；限制作用於整個帳戶，換 IAM 使用者或角色結果相同（已實測），AWS 無法手動調整，會依區域、付款記錄與使用情況自動重新評估，也不需另外提交申請。因此改用本機向量模型評測，正式版只列出條文、不依賴 LLM，並以環境變數保留切換到 Bedrock 的路徑 |
| Service Quotas 顯示的數字前後不一致；Titan 成功呼叫一次後持續被限流 | 當時改以實際呼叫結果為準。AWS 後來說明，帳戶評估後配額被調整為 0，與呼叫方式或用量無關；配額由 0 變為非 0 即代表恢復，之後改為定期查看配額，恢復後再呼叫一次確認 |
| CloudShell 家目錄只有 1 GB，`terraform init` 空間不足 | 外掛快取改放 `/tmp` |
| 換用 IAM 使用者登入後，CloudShell 找不到 `rag-infra` 與狀態檔 | CloudShell 家目錄依登入身分各自獨立，狀態檔綁在原身分的家目錄。改回原身分完成遷移；之後狀態存在 S3，不再綁定任何人的家目錄 |
| CI 的 OIDC 登入被拒（`Not authorized to perform sts:AssumeRoleWithWebIdentity`），訊息沒有說明原因 | 加入暫時的偵錯步驟，印出 secret 長度與 GitHub 實際送出的 `sub`，找到兩個原因：secret 結尾多了換行（55 字元，應為 54）；GitHub 的 `sub` 現在含擁有者與儲存庫的不可變 ID，與原本的信任條件不符。重存 secret，把信任條件改成精確比對含 ID 的 `sub`，再移除偵錯步驟 |
| 在終端機貼多行 heredoc 時，最後一行沒有換行，下一段指令被併進檔案內容 | 用 `wc -l` 與 `md5sum` 比對校驗碼，找出多出的一行；之後每段貼完補一個換行，小幅修改改用 `sed` |
| 問題只有標點符號時，函式因除以零而當掉 | 切不出字詞時改走找不到的流程；補上測試，經 pull request 檢查 plan 後部署，詳見[事件檢討](incident-2026-12-24.md) |
| 推送 workflow 檔被拒 | fine-grained token 加上 Workflows 權限，限單一儲存庫、30 天到期 |
