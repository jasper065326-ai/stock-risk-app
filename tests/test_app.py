import ast, pathlib
src = pathlib.Path("app.py").read_text(encoding="utf-8")
def test_syntax():
    ast.parse(src)
def test_no_duplicate_quote():
    assert src.count('aria-label="最新報價"') == 1
def test_key_sections():
    for s in ["五檔報價","盤中走勢","累計漲跌","現金流量表","資產負債表","費波那契回撤","型態健檢"]:
        assert s in src, s
def test_no_secrets():
    for s in ["SUPABASE_SERVICE_KEY =", "client_secret = \""]:
        assert s not in src
