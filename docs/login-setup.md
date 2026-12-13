# J台股看盤 登入設定步驟（免費方案）

程式已寫好，未設定金鑰前登入自動停用、網站照常運作。
需要站長本人完成兩個免費服務的申請，金鑰只貼進 Streamlit Secrets，不進聊天室、不進 GitHub。

## 1. Supabase（存最愛/筆記/鬧鈴）
1. 到 supabase.com 用 Google 登入，建立新專案（免費方案，區域選 Singapore 或 Tokyo）。
2. 左側 SQL Editor 貼上並執行：

```sql
create table if not exists public.user_data (
  email text primary key,
  favorites jsonb not null default '[]'::jsonb,
  notes jsonb not null default '{}'::jsonb,
  alarms jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
alter table public.user_data enable row level security;
-- 不建立任何公開 policy：只有伺服器端 service key 能存取
```

3. Settings → API：複製 Project URL 與 service_role key（保密）。

## 2. Google 登入（OAuth）
1. 到 console.cloud.google.com 建立專案 → APIs & Services → OAuth consent screen：
   類型 External，填 app 名稱「J台股看盤」與聯絡 email，發布。
2. Credentials → Create credentials → OAuth client ID → Web application：
   - Authorized redirect URI 填：https://jasper-stock-risk.streamlit.app/oauth2callback
3. 複製 Client ID 與 Client secret。

## 3. Streamlit Secrets
share.streamlit.io → jasper-stock-risk → Settings → Secrets，貼上（換成你的值）：

```toml
SUPABASE_URL = "https://xxxx.supabase.co"
SUPABASE_SERVICE_KEY = "service_role key"

[auth]
redirect_uri = "https://jasper-stock-risk.streamlit.app/oauth2callback"
cookie_secret = "自己想一串長隨機字"

[auth.google]
client_id = "xxxx.apps.googleusercontent.com"
client_secret = "xxxx"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```

存檔後 app 會自動重啟，登入區塊即生效。
金鑰沒填、填錯或少一項時，側欄會顯示「登入尚未設定完成」，看盤功能照常，畫面不會印出金鑰。

## 資料範圍（與隱私政策一致）
只存 email、最愛、筆記、鬧鈴；不存密碼；使用者可在站內刪除全部資料。
