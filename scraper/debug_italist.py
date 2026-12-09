"""一次性：确认 italist 怎么区分男女装。"""
import json, collections, time, traceback, requests
H = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", "Accept": "application/json"}
def n(url):
    time.sleep(1)
    try:
        r = requests.get(url, headers=H, timeout=30)
        return r.status_code, len(r.json().get("products", [])) if r.status_code == 200 else 0
    except Exception as e:
        return str(e)[:60], 0
out = {"slugs": {}, "gender_tags": {}, "body_gender": {}}
for b in ["polo-ralph-lauren", "celine", "dior", "jil-sander", "brunello-cucinelli", "vivienne-westwood", "loro-piana"]:
  try:
      for pat in ["women-{b}", "{b}-women", "womens-{b}", "{b}-womens", "{b}/women", "{b}/Women", "{b}/womens", "women/{b}"]:
          s = pat.format(b=b)
          out["slugs"][s] = n(f"https://www.italist.com/collections/{s}/products.json?limit=250")
      time.sleep(1)
      try:
          ps = requests.get(f"https://www.italist.com/collections/{b}/products.json?limit=250", headers=H, timeout=30).json()["products"]
      except Exception:
          out.setdefault("errors", []).append(traceback.format_exc()[-300:])
          continue
      c = collections.Counter()
      bg = collections.Counter()
      for p in ps:
          tags = p.get("tags") or []
          g = "men" if any(t == "Men" or t.startswith("Men >") for t in tags) else "women" if any(t == "Women" or t.startswith("Women >") for t in tags) else "?"
          c[g] += 1
          body = (p.get("body_html") or "").lower()
          bg["body-women" if any(w in body for w in ["women", "woman", "her ", "feminine"]) else "body-men" if any(w in body for w in [" men", "man's", "his ", "masculine"]) else "body-?"] += 1
      out["gender_tags"][b] = dict(c)
      out["body_gender"][b] = dict(bg)
  except Exception:
    out.setdefault("errors", []).append(traceback.format_exc()[-300:])
json.dump(out, open("data/debug_italist.json", "w"), ensure_ascii=False, indent=1)
