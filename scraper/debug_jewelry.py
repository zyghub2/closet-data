"""一次性：Chopard 的商品页结构。"""
import json, re, time, requests
H = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", "Accept-Language": "ja-JP,ja;q=0.9"}
out = {}
home = requests.get("https://www.chopard.com/ja-jp", headers=H, timeout=30).text
links = sorted(set(re.findall(r'href="(/ja-jp/[^"#?]{3,90})"', home)))
out["cat_links"] = [l for l in links if re.search(r"jewel|ジュエリー|ring|necklace|earring|bracelet|happy|ice-cube|new", l, re.I)][:40]
for l in out["cat_links"][:4]:
    time.sleep(1.5)
    r = requests.get("https://www.chopard.com" + l, headers=H, timeout=30); t = r.text
    out[l] = {"status": r.status_code, "jsonld": t.count('"@type":"Product"') + t.count('"@type": "Product"'),
              "tiles": len(re.findall(r'data-pid="', t)), "pids": re.findall(r'data-pid="([^"]+)"', t)[:5],
              "grid": re.findall(r'(/on/demandware\.store/[^"\']+(?:UpdateGrid|Search-Show)[^"\']*)', t)[:3],
              "imgs": re.findall(r'https://[^"\' ]+\.(?:jpg|png|webp)', t)[:3]}
p = re.findall(r'href="(/ja-jp/[a-z-]+/[^"]+\.html)"', home)[:1]
if p:
    t = requests.get("https://www.chopard.com" + p[0], headers=H, timeout=30).text
    out["pdp"] = {"url": p[0], "jsonld": re.findall(r'<script[^>]+ld\+json[^>]*>(.{0,800})', t, re.S)[:2]}
json.dump(out, open("data/debug_jewelry.json", "w"), ensure_ascii=False, indent=1)
