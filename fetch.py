import json, os, datetime, urllib.request, urllib.parse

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
data["updated"] = datetime.date.today().isoformat()
with open("data.json", "w") as f:
    json.dump(data, f, separators=(",", ":"))
