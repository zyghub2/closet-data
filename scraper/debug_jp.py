"""一次性：CELFORD / ANAYI 列表页结构。"""
import json, re, time, requests
H = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", "Accept-Language": "ja-JP,ja;q=0.9", "Accept": "text/html"}
out = {}
for k, u in {"celford_new": "https://celford.com/Form/Product/ProductList.aspx?shop=&bid=&cicon=&swrd=&cat=&udns=2&sort=07",
             "anayi_home": "https://www.anayi.com/",
             "anayi_new": "https://www.anayi.com/shop/e/enewitem/", "anayi_list": "https://www.anayi.com/shop/goods/search.aspx?sort=nd"}.items():
    time.sleep(1.5)
    try:
        r = requests.get(u, headers=H, timeout=30)
    except Exception as e:
        out[k] = str(e)[:80]; continue
    r.encoding = r.apparent_encoding
    t = r.text
    i = max(t.find("ProductDetail"), t.find("goods/goods.aspx"), 0)
    out[k] = {"status": r.status_code, "final": r.url, "len": len(t),
              "detail_links": sorted(set(re.findall(r'href="([^"]*(?:ProductDetail|goods\.aspx|/g/)[^"]*)"', t)))[:8],
              "imgs": re.findall(r'(?:src|data-src)="([^"]+\.(?:jpg|jpeg|png|webp)[^"]*)"', t)[:8],
              "prices": re.findall(r'[¥￥][\s]*[0-9,]{3,}', t)[:8],
              "snippet": t[i:i+2500] if i else t[:1500],
              "scripts": re.findall(r'<script[^>]+src="([^"]+)"', t)[:10]}
json.dump(out, open("data/debug_jp.json", "w"), ensure_ascii=False, indent=1)
