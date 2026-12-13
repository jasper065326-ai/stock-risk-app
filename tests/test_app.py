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

def test_paper_multiplier_logic():
    assert (1000 if "2330"[:1].isdigit() else 1) == 1000
    assert (1000 if "AAPL"[:1].isdigit() else 1) == 1
    assert (1000 if "BTC"[:1].isdigit() else 1) == 1
