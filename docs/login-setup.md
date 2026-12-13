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

## 資料範圍（與隱私政策一致）
只存 email、最愛、筆記、到價鬧鈴。均線週期和規則提醒放在鬧鈴那一欄裡面，不另外建欄位。
不存密碼、不存金鑰、不存模擬交易。模擬交易只留在使用者當次瀏覽。
使用者可在站內「我的資料」查看、下載 JSON（模擬持股另有 CSV）、從檔案匯回，或刪除全部資料並登出。

## 資料隔離（多半不用再執行 SQL）
上面第 1 步的 SQL 已經打開 Row Level Security，而且沒有建立公開的讀取規則。
這樣一來，拿著公開的 anon key 也讀不到任何一列。

本站只用 service_role key，而且只放在 Streamlit Secrets，由伺服器送出，不會出現在瀏覽器或紀錄。
service_role 會跳過 Row Level Security，所以程式每次讀、寫、刪都只允許「現在登入的那個 email」，不能指定別人的帳號。

若你當初就是照第 1 步建表，不必再執行任何 SQL。
若資料表是更早建立、不確定有沒有打開隔離，才到 SQL Editor 執行這一行：

```sql
alter table public.user_data enable row level security;
```

不要新增允許所有人讀取的 policy。不要把 service_role key 貼進網頁、聊天或 GitHub。
