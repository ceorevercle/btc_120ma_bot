# 생존편향 없는 알트 유니버스 데이터: CMC 주간 시총 스냅샷 + 바이낸스 전체 심볼(상폐 포함) 일봉
import io, os, re, json, time, zipfile, gzip, csv, datetime as dt, requests
from concurrent.futures import ThreadPoolExecutor
OUT = "research_data/u2"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36", "Accept": "application/json"}
S = requests.Session(); S.headers.update(H)
log = open(f"{OUT}/log.txt", "w")
def L(*a):
    s = " ".join(map(str, a)); print(s); log.write(s + "\n"); log.flush()

# 1) CMC 주간 스냅샷 (일요일), 상위 300
def cmc_api(d):
    r = S.get("https://api.coinmarketcap.com/data-api/v3/cryptocurrency/listings/historical",
              params={"date": d, "start": 1, "limit": 300, "convertId": 2781}, timeout=30)
    r.raise_for_status(); j = r.json()
    out = []
    for c in j["data"]:
        q = c.get("quotes", [{}]); q = q[0] if isinstance(q, list) else q
        out.append([d, c.get("cmcRank"), c["symbol"], c["name"], c.get("slug"), q.get("marketCap"), q.get("price"), q.get("volume24h"), ";".join(c.get("tags", []) or [])])
    return out
def cmc_page(d):
    r = S.get(f"https://coinmarketcap.com/historical/{d.replace('-','')}/", timeout=30, headers={"Accept": "text/html"})
    r.raise_for_status()
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', r.text, re.S)
    j = json.loads(m.group(1)); s = json.dumps(j)
    L("page keys sample", s[:300]); return []
rows = []; d = dt.date(2017, 6, 4); mode = "api"
while d <= dt.date(2026, 11, 29):
    ds = d.isoformat()
    for k in range(3):
        try:
            rr = cmc_api(ds); rows += rr; break
        except Exception as e:
            L("cmc fail", ds, k, repr(e)[:200]); time.sleep(3)
            if k == 2 and d.year == 2017 and d.month == 6:
                try: cmc_page(ds)
                except Exception as e2: L("page fail", repr(e2)[:300])
    time.sleep(0.6); d += dt.timedelta(days=7)
with gzip.open(f"{OUT}/cmc_weekly.csv.gz", "wt", newline="") as f:
    w = csv.writer(f); w.writerow(["date","rank","symbol","name","slug","mcap","price","vol24h","tags"]); w.writerows(rows)
L("cmc rows", len(rows))

# 2) 바이낸스 전체 현물 심볼 목록 (data.binance.vision S3, 상폐 포함)
B = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
def list_prefixes(prefix):
    out, marker = [], ""
    while True:
        r = S.get(B, params={"delimiter": "/", "prefix": prefix, "marker": marker}, timeout=30, headers={"Accept": "*/*"}); r.raise_for_status()
        ps = re.findall(r"<Prefix>([^<]+)</Prefix>", r.text)
        ps = [p for p in ps if p != prefix]; out += ps
        if "<IsTruncated>true</IsTruncated>" not in r.text: break
        nm = re.findall(r"<NextMarker>([^<]+)</NextMarker>", r.text); marker = nm[0] if nm else ps[-1]
    return out
syms = [p.rstrip("/").split("/")[-1] for p in list_prefixes("data/spot/monthly/klines/")]
L("binance symbols", len(syms))
bases_cmc = set(r[2] for r in rows if r[1] and r[1] <= 300)
BAD = ("UP", "DOWN", "BULL", "BEAR")
want = []
for s in syms:
    for q in ("USDT", "BTC"):
        if s.endswith(q):
            b = s[:-len(q)]
            if b and not b.endswith(BAD) and (b in bases_cmc or not rows) : want.append((s, b, q))
L("wanted pairs", len(want))
def months(s):
    r = S.get(B, params={"prefix": f"data/spot/monthly/klines/{s}/1d/"}, timeout=30, headers={"Accept": "*/*"}); r.raise_for_status()
    keys = re.findall(r"<Key>([^<]+\.zip)</Key>", r.text)
    return keys
def grab(item):
    s, b, q = item; res = []
    try:
        for k in months(s):
            for t in range(3):
                try:
                    z = S.get("https://data.binance.vision/" + k, timeout=60); z.raise_for_status()
                    with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
                        for line in zf.read(zf.namelist()[0]).decode().splitlines():
                            p = line.split(",")
                            if not p[0].isdigit(): continue
                            ts = int(p[0]); ts = ts // 1000 if ts > 1e14 else ts
                            res.append([s, b, q, ts // 1000, p[4], p[7]])
                    break
                except Exception as e:
                    if t == 2: L("zip fail", k, repr(e)[:100])
                    time.sleep(1)
    except Exception as e: L("list fail", s, repr(e)[:150])
    return res
allrows = []
with ThreadPoolExecutor(16) as ex:
    for i, res in enumerate(ex.map(grab, want)):
        allrows += res
        if i % 50 == 0: L("done", i, len(allrows))
with gzip.open(f"{OUT}/binance_1d.csv.gz", "wt", newline="") as f:
    w = csv.writer(f); w.writerow(["sym","base","quote","t","close","quote_vol"]); w.writerows(allrows)
L("binance rows", len(allrows))
# 3) 업비트 현재 KRW 마켓 / 바이낸스 현재 거래중 심볼
for nm, url in [("upbit_markets.json", "https://api.upbit.com/v1/market/all"),
                ("binance_exinfo.json", "https://data-api.binance.vision/api/v3/exchangeInfo?permissions=SPOT")]:
    try:
        r = S.get(url, timeout=30); r.raise_for_status()
        j = r.json()
        if nm.startswith("binance"): j = [[x["symbol"], x["status"], x["baseAsset"], x["quoteAsset"]] for x in j["symbols"]]
        json.dump(j, open(f"{OUT}/{nm}", "w"))
        L(nm, "ok")
    except Exception as e: L(nm, "fail", repr(e)[:200])
