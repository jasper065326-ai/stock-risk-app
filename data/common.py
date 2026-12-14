import json
import time
from urllib.request import Request, urlopen


def _num(value):
    """櫃買/證交所無成交日價格為 '--'，另有 ''、'-'、千分位逗號；一律轉 NaN 不崩潰。"""
    if value is None:
        return float("nan")
    text = str(value).strip().replace(",", "")
    if text in ("", "-", "--", "---"):
        return float("nan")
    try:
        return float(text)
    except ValueError:
        return float("nan")


def _fetch_json(url):
    for attempt in range(2):
        try:
            req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(req, timeout=12) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if attempt == 0:
                time.sleep(0.6)
    return None
