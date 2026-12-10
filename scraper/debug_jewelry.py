"""一次性：5 个珠宝品牌的数据来源探测（官网 + 几家能抓的买手店）。"""
import json, re, time, requests
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
H = {"User-Agent": UA, "Accept-Language": "ja-JP,ja;q=0.9,en;q=0.8"}
def get(u, accept="text/html"):
    time.sleep(1)
    try:
        r = requests.get(u, headers={**H, "Accept": accept}, timeout=25)
        return r
    except Exception as e:
        return None
sites = {
    "Cartier": ["https://www.cartier.com/ja-jp/", "https://www.cartier.com/en-us/jewelry/"],
    "Van Cleef & Arpels": ["https://www.vancleefarpels.com/jp/ja/", "https://www.vancleefarpels.com/us/en/"],
    "Chaumet": ["https://www.chaumet.com/jp_ja", "https://www.chaumet.com/us_en"],
    "Boucheron": ["https://www.boucheron.com/jp/", "https://www.boucheron.com/us/"],
    "Chopard": ["https://www.chopard.jp/", "https://www.chopard.com/en-us/"],
}
out = {}
for b, urls in sites.items():
    for u in urls:
        r = get(u)
        if r is None:
            out[u] = "ERR"; continue
        t = r.text
        root = re.match(r"https?://[^/]+", r.url).group(0)
        info = {"status": r.status_code, "final": r.url, "len": len(t),
                "jsonld_product": t.count('"@type":"Product"') + t.count('"@type": "Product"'),
                "shopify": "cdn.shopify.com" in t, "sfcc": "demandware" in t.lower(), "next": "__NEXT_DATA__" in t,
                "bot": bool(re.search(r"akamai|access denied|captcha|datadome|px-captcha|cf-chl", t.lower())),
                "links": [l for l in sorted(set(re.findall(r'href="(/[^"#?]{3,90})"', t))) if re.search(r"jewel|bijou|new|nouveau|ring|bague|collier|necklace|bracelet|earring|high", l, re.I)][:30]}
        sm = get(root + "/sitemap.xml", "application/xml")
        info["sitemap"] = (sm.status_code, re.findall(r"<loc>([^<]+)</loc>", sm.text)[:8]) if sm is not None else "ERR"
        if info["shopify"]:
            pj = get(root + "/products.json?limit=5", "application/json")
            info["products_json"] = pj.status_code if pj is not None else "ERR"
        out[u] = info
# retailers that worked before
for slug in ["cartier", "van-cleef-arpels", "chaumet", "boucheron", "chopard"]:
    for store in ["https://www.italist.com", "https://www.brownsfashion.com", "https://www.biffi.com", "https://www.julian-fashion.com"]:
        r = get(f"{store}/collections/{slug}/products.json?limit=250", "application/json")
        try:
            n = len(r.json().get("products", []))
        except Exception:
            n = r.status_code if r is not None else "ERR"
        if n:
            out[f"{store}:{slug}"] = n
json.dump(out, open("data/debug_jewelry.json", "w"), ensure_ascii=False, indent=1)
