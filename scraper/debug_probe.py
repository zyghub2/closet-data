"""一次性：Tory Burch / Fred Perry 的数据来源探测。"""
import json, re, time, requests
H = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
     "Accept-Language": "ja-JP,ja;q=0.9"}
out = {}
def get(u, **kw):
    time.sleep(1)
    try:
        r = requests.get(u, headers=H, timeout=30, **kw); return r
    except Exception as e:
        return None
# italist
for slug in ["tory-burch-women", "fred-perry-women", "burberry-women", "sandro-women", "sandro-paris-women", "miu-miu-women", "loewe-women", "tory-burch", "fred-perry", "sandro", "sandro-paris"]:
    r = get(f"https://www.italist.com/collections/{slug}/products.json?limit=250", headers={**H, "Accept": "application/json"}) if False else get(f"https://www.italist.com/collections/{slug}/products.json?limit=250")
    try:
        ps = r.json().get("products", [])
        out["italist:" + slug] = [len(ps), max([(p.get("published_at") or "")[:10] for p in ps] or [""])]
    except Exception:
        out["italist:" + slug] = [r.status_code if r else "ERR", 0]
# official pages
pages = {
    "tb_home": "https://www.toryburch.jp/ja-jp/",
    "tb_new": "https://www.toryburch.jp/ja-jp/clothing/new-arrivals/",
    "tb_new2": "https://www.toryburch.jp/ja-jp/new-arrivals/",
    "tb_sitemap": "https://www.toryburch.jp/sitemap.xml",
    "fp_home": "https://www.fredperry.jp/shop/",
    "fp_women": "https://www.fredperry.jp/shop/women/",
    "fp_new": "https://www.fredperry.jp/shop/women/new-arrivals/",
    "fp_robots": "https://www.fredperry.jp/robots.txt",
    "tb_robots": "https://www.toryburch.jp/robots.txt",
}
for k, u in pages.items():
    r = get(u)
    if r is None:
        out[k] = "ERR"; continue
    t = r.text
    info = {"status": r.status_code, "final": r.url, "len": len(t),
            "jsonld_product": t.count('"@type":"Product"') + t.count('"@type": "Product"'),
            "next_data": "__NEXT_DATA__" in t, "nuxt": "__NUXT__" in t,
            "sfcc": "demandware" in t.lower(), "salesforce": "salesforce" in t.lower(),
            "links": sorted(set(re.findall(r'href="(/[^"#?]{3,80})"', t)))[:80],
            "apis": sorted(set(re.findall(r'["\'](/[^"\']*(?:api|Search-Show|Product-Show|graphql|json)[^"\']{0,80})["\']', t)))[:30],
            "imgs": re.findall(r'https://[^"\' ]+\.(?:jpg|jpeg|png|webp)[^"\' ]*', t)[:5],
            "head": t[:1500] if "robots" in k else ""}
    if k.endswith("sitemap"):
        info["locs"] = re.findall(r"<loc>([^<]+)</loc>", t)[:30]
    out[k] = info
json.dump(out, open("data/debug_probe.json", "w"), ensure_ascii=False, indent=1)
