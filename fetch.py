import csv, io, json, os, re, datetime, urllib.request, urllib.parse

START = "2022-05-01"
KEY = os.environ["FRED_API_KEY"]

def get(url, params):
    with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=60) as r:
        return json.load(r)

def fred(series, divide):
    d = get("https://api.stlouisfed.org/fred/series/observations",
            {"series_id": series, "api_key": KEY, "file_type": "json", "observation_start": START})
    return {o["date"]: round(float(o["value"]) / divide, 1) for o in d["observations"] if o["value"] != "."}

def tga():
    d = get("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance",
            {"filter": f"record_date:gte:{START},account_type:eq:Treasury General Account (TGA) Closing Balance",
             "fields": "record_date,open_today_bal", "page[size]": 10000})
    # 마감 잔액은 open_today_bal 칸에 들어 있음 (백만 달러)
    return {o["record_date"]: round(float(o["open_today_bal"]) / 1000, 1) for o in d["data"]}

data = {  # 단위: 십억 달러
    "rrp": fred("RRPONTSYD", 1),
    "tga": tga(),
    "res": fred("WRBWFRBL", 1000),
    "walcl": fred("WALCL", 1000),
}
if not all(data.values()):
    raise SystemExit("빈 데이터가 있어 저장하지 않음")
# ----- 글로벌 M2 (월간). 각 나라 통화 기준, 단위: 십억 -----
M2_START = "2015-01"

def text(url, params=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (liquidity-dashboard)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8-sig")

def monthly(series):  # FRED 월간 (M2SL, 환율)
    d = get("https://api.stlouisfed.org/fred/series/observations",
            {"series_id": series, "api_key": KEY, "file_type": "json", "observation_start": M2_START + "-01"})
    return {o["date"][:7]: float(o["value"]) for o in d["observations"] if o["value"] != "."}

def cn():  # 원자료: 억 위안
    out = {}
    for line in text("https://chinadata.live/api/v2/data/china-m2-money-supply", {"format": "csv"}).splitlines():
        m = re.search(r"(20\d\d-\d\d)", line)
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", line) if float(x) > 100000]
        if m and nums and m.group(1) >= M2_START:
            out[m.group(1)] = nums[0] / 10
    return out

def eu():  # 원자료: 백만 유로
    body = text("https://data-api.ecb.europa.eu/service/data/BSI/M.U2.Y.V.M20.X.1.U2.2300.Z01.E",
                {"format": "csvdata", "startPeriod": M2_START})
    return {r["TIME_PERIOD"]: float(r["OBS_VALUE"]) / 1000 for r in csv.DictReader(io.StringIO(body)) if r["OBS_VALUE"]}

def jp():  # 원자료: 억 엔
    d = json.loads(text("https://www.stat-search.boj.or.jp/api/v1/getDataCode",
                        {"format": "json", "lang": "en", "db": "MD02", "code": "MAM1NAM2M2MO",
                         "startDate": M2_START.replace("-", "")}))
    def find(x):
        if isinstance(x, dict):
            if "SURVEY_DATES" in x and "VALUES" in x:
                return x
            x = list(x.values())
        if isinstance(x, list):
            for y in x:
                f = find(y)
                if f:
                    return f
    v = find(d)
    return {f"{str(t)[:4]}-{str(t)[4:6]}": float(n) / 10 for t, n in zip(v["SURVEY_DATES"], v["VALUES"]) if n is not None}

try:
    with open("data.json") as f:
        old = json.load(f).get("m2", {})
except (OSError, ValueError):
    old = {}

data["m2"] = {}
for name, fn in {"us": lambda: monthly("M2SL"), "cn": cn, "eu": eu, "jp": jp,
                 "cny": lambda: monthly("EXCHUS"), "eur": lambda: monthly("EXUSEU"),
                 "jpy": lambda: monthly("EXJPUS")}.items():
    try:
        result = fn()
        if not result:
            raise ValueError("빈 데이터")
        data["m2"][name] = result
    except Exception as e:  # 실패하면 지난번 값 유지
        print(f"::warning::M2 {name} 실패: {e}")
        data["m2"][name] = old.get(name, {})

data["updated"] = datetime.date.today().isoformat()
with open("data.json", "w") as f:
    json.dump(data, f, separators=(",", ":"))
