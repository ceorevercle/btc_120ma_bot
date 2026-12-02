# 백테스트용 공개 일봉 데이터 수집 (Binance 현물, Coinbase)
import time, csv, os, requests
OUT = "research_data/csv"
os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0"}
BIN = ["https://data-api.binance.vision", "https://api.binance.com"]
SYMS = ["BTC","ETH","XRP","BNB","ADA","DOGE","SOL","TRX","LTC","BCH","LINK","XLM","ETC","EOS","DOT","AVAX",
        "ATOM","NEO","XMR","IOTA","VET","ZEC","DASH","XTZ","QTUM","ONT","ICX","WAVES","OMG","ALGO","MATIC","POL",
        "FIL","UNI","NEAR","HBAR","SHIB","SUI","AAVE","APT","ARB","OP","XEM","LUNA","FTT","BAT","ZRX","ENJ"]
def binance(sym):
    rows, start = [], 1483228800000  # 2017-01-01
    while True:
        d = None
        for b in BIN:
            try:
                r = requests.get(f"{b}/api/v3/klines", params={"symbol": sym+"USDT","interval":"1d","startTime":start,"limit":1000}, headers=H, timeout=20)
                if r.status_code == 400: return rows
                r.raise_for_status(); d = r.json(); break
            except Exception as e:
                print(sym, b, e)
        if not d: return rows
        rows += [[k[0], k[1], k[2], k[3], k[4], k[7]] for k in d]
        if len(d) < 1000: return rows
        start = d[-1][0] + 86400000; time.sleep(0.3)
def coinbase(prod):
    rows, end = {}, int(time.time())
    while True:
        st = end - 300*86400
        r = requests.get(f"https://api.exchange.coinbase.com/products/{prod}/candles",
            params={"granularity":86400,"start":time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(st)),"end":time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(end))}, headers=H, timeout=20)
        r.raise_for_status(); d = r.json()
        for k in d: rows[k[0]] = [k[0]*1000, k[3], k[2], k[1], k[4], k[5]*k[4]]  # t, open, high, low, close, ~quote vol
        end = st
        if st < 1483228800: break
        time.sleep(0.4)
    return [rows[t] for t in sorted(rows)]
def save(name, rows):
    with open(f"{OUT}/{name}.csv","w",newline="") as f:
        w = csv.writer(f); w.writerow(["t","open","high","low","close","quote_vol"]); w.writerows(rows)
    print(name, len(rows))
for p in ["BTC-USD","ETH-USD"]:
    try: save("CB_"+p, coinbase(p))
    except Exception as e: print("coinbase fail", p, e)
for s in SYMS:
    rows = binance(s)
    if rows: save("BN_"+s, rows)
