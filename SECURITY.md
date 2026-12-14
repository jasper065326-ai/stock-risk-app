# 安全政策

發現安全問題（例如資料外洩、可以讀到別人的資料、XSS）時，請不要公開開 Issue，
改用 GitHub 的 **Security → Report a vulnerability** 私下回報。收到後會盡快確認與修正。

## 目前的防護
- 金鑰（Supabase、Google OAuth）只放在 Streamlit Secrets，不進程式碼與版控（.gitignore）。
- 資料庫每次讀、寫、刪都只限目前登入的 email。
- 股票代號輸入有格式與長度檢查，外部名稱放進 HTML 前會跳脫。
- 每個瀏覽每分鐘最多查詢 30 次，官方資料有快取，避免大量打官方 API。
- GitHub：Dependabot 弱點警示與自動更新、Secret scanning 與 push protection、CodeQL 程式碼掃描。
