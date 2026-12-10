import json, requests
d = json.load(open("data/products.json"))
tb = [p for p in d["products"] if p["brand"] == "Tory Burch"][:3]
out = []
for p in tb:
    u = p["colors"][0]["image"]
    asset = u.split("/")[-1].split(".")[1] if "." in u.split("/")[-1] else ""
    cands = {
        "orig": u,
        "asset_wid": f"https://s7.toryburch.com/is/image/ToryBurch/{asset}?wid=800&fmt=jpg",
        "asset_style": f"https://s7.toryburch.com/is/image/ToryBurch/style/{asset}.pdp-1200x1200.jpg",
        "ascii_seo": f"https://s7.toryburch.com/is/image/ToryBurch/style/item-front.{asset}.pdp-1200x1200.jpg",
    }
    for name, url in cands.items():
        for ua in ["okhttp/4.12.0", "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36"]:
            try:
                r = requests.get(url, headers={"User-Agent": ua}, timeout=20)
                out.append([name, ua[:10], r.status_code, r.headers.get("content-type"), len(r.content), url[:120]])
            except Exception as e:
                out.append([name, ua[:10], str(e)[:60]])
json.dump(out, open("data/debug_img.json", "w"), ensure_ascii=False, indent=1)
