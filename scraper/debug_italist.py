"""一次性：看看 italist 的商品字段长什么样（性别、品牌、类型、颜色）。"""
import json, requests
H = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", "Accept": "application/json"}
out = {}
for slug in ["max-mara", "celine", "polo-ralph-lauren"]:
    r = requests.get(f"https://www.italist.com/collections/{slug}/products.json?limit=250", headers=H, timeout=30)
    ps = r.json().get("products", [])
    out[slug] = {
        "n": len(ps),
        "cart": requests.get("https://www.italist.com/cart.js", headers=H, timeout=20).text[:300],
        "sample": [{k: p.get(k) for k in ["title", "handle", "vendor", "product_type", "tags", "options", "published_at", "created_at"]}
                   | {"variant0": (p.get("variants") or [{}])[0], "img0": (p.get("images") or [{}])[0].get("src"), "body": (p.get("body_html") or "")[:300]}
                   for p in ps[:6]],
        "types": sorted({p.get("product_type") or "" for p in ps})[:60],
        "tags_sample": sorted({t for p in ps for t in (p.get("tags") or [])})[:120],
    }
json.dump(out, open("data/debug_italist.json", "w"), ensure_ascii=False, indent=1)
