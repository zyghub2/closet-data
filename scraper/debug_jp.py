"""一次性：日系品牌官网探测。"""
import json, re, time, requests
H = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", "Accept-Language": "ja-JP,ja;q=0.9"}
urls = ["https://arpege-story.com/", "https://www.arpege-story.com/",
        "https://www.eimyistoire.com/", "https://eimyistoire.com/", "https://runway-webstore.com/", "https://www.runway-webstore.com/",
        "https://celford.com/", "https://www.celford.com/", "https://usagi-online.com/", "https://www.usagi-online.com/",
        "https://www.anayi.com/", "https://anayi.com/", "https://www.anayi.co.jp/", "https://store.anayi.co.jp/",
        "https://www.laissepasse.jp/", "https://debutdefiore.com/"]
out = {}
for u in urls:
    time.sleep(1)
    try:
        r = requests.get(u, headers={**H, "Accept": "text/html"}, timeout=25)
    except Exception as e:
        out[u] = f"ERR {type(e).__name__}"; continue
    t = r.text; root = re.match(r"https?://[^/]+", r.url).group(0)
    info = {"status": r.status_code, "final": r.url, "len": len(t), "shopify": "cdn.shopify.com" in t,
            "jsonld_product": t.count('"@type":"Product"') + t.count('"@type": "Product"'),
            "title": (re.search(r"<title>([^<]{0,80})", t) or [None, ""])[1],
            "links": [l for l in sorted(set(re.findall(r'href="((?:https?://[^"]+)?/[^"#]{3,100})"', t))) if re.search(r"new|item|product|goods|brand|category|ladies|women|list", l, re.I)][:25]}
    if info["shopify"]:
        try:
            pj = requests.get(root + "/products.json?limit=250", headers={**H, "Accept": "application/json"}, timeout=25).json()["products"]
            info["products_json"] = len(pj); info["vendors"] = sorted({p.get("vendor") for p in pj})[:20]
        except Exception as e:
            info["products_json"] = str(e)[:60]
    out[u] = info
json.dump(out, open("data/debug_jp.json", "w"), ensure_ascii=False, indent=1)
