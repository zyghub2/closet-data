"""closet 新品抓取：从各品牌官网（Shopify 公开商品接口）抓取女装新品，输出 data/products.json。

每天由 GitHub Actions 运行一次。只读取公开商品信息（名称、价格、颜色、图片链接、商品页链接），
不下载、不转存图片本身。
"""
import hashlib
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timezone

import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
H = {"User-Agent": UA, "Accept": "application/json", "Accept-Language": "ja-JP,ja;q=0.9,en;q=0.8"}

# 品牌 -> (店铺地址, 风格分组, 风格关键词)
SHOPIFY = {
    "The Row": ("https://www.therow.com", "D", "极简高级"),
    "Toteme": ("https://toteme.com", "D", "北欧极简"),
    "Akris": ("https://akris.com", "D", "极简优雅"),
    "Emilia Wickstead": ("https://emiliawickstead.com", "B", "英式优雅"),
    "Karl Lagerfeld": ("https://www.karllagerfeld.com", "C", "时髦利落"),
    "Jill Stuart": ("https://mix.tokyo", "B", "甜美少女"),
    "Issey Miyake": ("https://www.isseymiyake.com", "C", "褶皱设计感"),
    "eimy istoire": ("https://eimyistoire.com", "B", "日系名媛"),
}
# 官网拦截的品牌，改从 italist（意大利多品牌买手电商）的女装分区抓。价格和链接是 italist 的。
ITALIST = "https://www.italist.com"
ITALIST_BRANDS = {
    # 品牌: (italist 女装分区, 风格分组, 风格关键词)
    "Ralph Lauren": (["ralph-lauren-collection-women", "ralph-lauren-women", "polo-ralph-lauren-women"], "A", "美式学院"),
    "Dior": (["dior-women"], "B", "法式优雅"),
    "Celine": (["celine-women"], "C", "法式复古"),
    "Max Mara": (["max-mara-women", "s-max-mara-women", "sportmax-women", "weekend-max-mara-women"], "D", "极简高级"),
    "Brunello Cucinelli": (["brunello-cucinelli-women"], "D", "静奢"),
    "Jil Sander": (["jil-sander-women"], "D", "极简"),
    "Loro Piana": (["loro-piana-women"], "D", "静奢"),
    "Burberry": (["burberry-women"], "A", "英伦经典"),
    "Miu Miu": (["miu-miu-women"], "C", "复古学院"),
    "Loewe": (["loewe-women"], "C", "设计感"),
    "Fred Perry": (["fred-perry"], "A", "运动休闲"),   # 没有女装分区，下面按描述筛
    "Tory Burch": (["tory-burch-women"], "A", "美式轻奢"),  # 官网抓不到时的备用
    "Issey Miyake": (["issey-miyake-women", "pleats-please-issey-miyake-women", "pleats-please-women", "issey-miyake"], "C", "褶皱设计感"),  # 官网抓不到时的备用
}
# 没有女装分区的品牌：只收描述里明确写了女装的
ITALIST_STRICT = {"Fred Perry"}

# 官网新品页（页面里有 JSON-LD 商品数据）
JSONLD_SITES = {
    # Tory Burch 官网的图片服务器不让 App 直接加载，改用 italist（见 ITALIST_BRANDS）
}
ITALIST_KEEP = 60

# Jill Stuart 的店铺是 MIX.Tokyo，只要 JILL STUART 系列
VENDOR_FILTER = {"Jill Stuart": re.compile(r"jill", re.I)}

MAX_PAGES = 4          # 每家最多 4×250 件
KEEP_PER_BRAND = 80    # 每家保留最新的 80 件

# ---------- 分类 ----------
CATEGORY_RULES = [
    ("DRESS", r"\bdress|gown|jumpsuit|ワンピース|ドレス"),
    ("SKIRT", r"\bskirt|スカート"),
    ("COAT", r"\bcoat|jacket|blazer|trench|parka|gilet|vest|cape|outerwear|bomber|anorak|コート|ジャケット|ブルゾン|ベスト|ブレザー|ダウン"),
    ("PANTS", r"\bpant|trouser|\bjeans?\b|\bshorts\b|legging|culotte|パンツ|ショーツ|ジーンズ|デニム|トラウザー"),
    ("SHIRT", r"\bshirt|blouse|(?<!T)シャツ|ブラウス"),
    ("TOP", r"\bknit|sweater|cardigan|pullover|jumper|top\b|tops\b|tee\b|t-shirt|tank|polo|bodysuit|camisole|turtleneck|hoodie|sweatshirt|ニット|カーディガン|トップス|カットソー|セーター|プルオーバー|Tシャツ|タンク|ポロ"),
    ("BAG", r"\bbag|\btote|clutch|pouch|purse|crossbody|backpack|wallet|バッグ|トート|ポーチ|財布|ウォレット|クラッチ"),
    ("ACCESSORY", r"earring|necklace|bracelet|ring\b|jewel|belt|scarf|stole|hat\b|cap\b|beanie|glove|sunglass|hair|brooch|charm|keyring|key ring|socks?\b|tights|アクセサリー|ピアス|イヤリング|ネックレス|ベルト|ストール|マフラー|帽子|ブレスレット|リング|ジュエリー|チャーム|スカーフ"),
]
SKIP = re.compile(r"shoe|boot|sandal|sneaker|loafer|mule|pump|heel|slipper|flat\b|fragrance|perfume|candle|gift card|giftcard|e-gift|home|cushion|throw|blanket|swim|bikini|lingerie|bra\b|brief|パンプス|ブーツ|サンダル|スニーカー|靴", re.I)
MENS = re.compile(r"\b(men|mens|men's|man|menswear|homme|uomo|male)\b", re.I)
WOMENS = re.compile(r"\b(women|womens|women's|woman|womenswear|femme|donna|ladies|female|gender:women|gender women)\b", re.I)

KIND_ZH = [
    (r"ワンピース|ドレス", "连衣裙"), (r"ブラウス", "衬衫"), (r"カーディガン", "开衫"), (r"ニット|セーター|プルオーバー", "针织衫"),
    (r"ジャケット", "夹克"), (r"コート", "大衣"), (r"スカート", "半身裙"), (r"パンツ", "长裤"), (r"バッグ", "手袋"),
    (r"trench", "风衣"), (r"blazer", "西装外套"), (r"parka|anorak", "派克大衣"), (r"bomber", "飞行员夹克"),
    (r"gilet|vest", "马甲"), (r"cape", "斗篷"), (r"coat", "大衣"), (r"jacket", "夹克"),
    (r"cardigan", "开衫"), (r"turtleneck", "高领毛衣"), (r"sweater|pullover|jumper|knit", "针织衫"),
    (r"sweatshirt|hoodie", "卫衣"), (r"t-shirt|tee\b", "T恤"), (r"tank|camisole", "吊带背心"), (r"polo", "Polo衫"),
    (r"bodysuit", "连体衣"), (r"blouse", "衬衫"), (r"shirt", "衬衫"), (r"top", "上衣"),
    (r"jumpsuit", "连体裤"), (r"gown", "礼服裙"), (r"maxi", "长裙"), (r"midi", "中长裙"), (r"mini", "短裙"), (r"dress", "连衣裙"),
    (r"pleat", "百褶裙"), (r"skirt", "半身裙"),
    (r"jean|denim", "牛仔裤"), (r"short", "短裤"), (r"legging", "打底裤"), (r"wide", "阔腿裤"), (r"trouser|pant", "长裤"),
    (r"tote", "托特包"), (r"clutch", "手拿包"), (r"crossbody|shoulder", "斜挎包"), (r"backpack", "双肩包"), (r"pouch", "小袋"), (r"wallet", "钱包"), (r"bag", "手袋"),
    (r"earring", "耳环"), (r"necklace", "项链"), (r"bracelet", "手镯"), (r"ring\b", "戒指"), (r"belt", "腰带"),
    (r"scarf|stole", "围巾"), (r"hat\b|cap\b|beanie", "帽子"), (r"glove", "手套"), (r"sunglass", "墨镜"), (r"hair", "发饰"),
]
CAT_ZH = {"SHIRT": "衬衫", "TOP": "上衣", "DRESS": "连衣裙", "SKIRT": "半身裙", "PANTS": "裤子", "COAT": "外套", "BAG": "包包", "ACCESSORY": "配饰"}

MATERIAL_ZH = [
    (r"cashmere|カシミヤ", "羊绒"), (r"alpaca", "羊驼毛"), (r"mohair", "马海毛"), (r"merino", "美利奴羊毛"),
    (r"wool|ウール", "羊毛"), (r"silk|シルク", "真丝"), (r"linen|リネン", "亚麻"), (r"leather|レザー", "皮革"),
    (r"suede|スエード", "麂皮"), (r"denim|デニム", "牛仔布"), (r"tweed|ツイード", "粗花呢"), (r"velvet|ベルベット", "丝绒"),
    (r"satin|サテン", "缎面"), (r"lace|レース", "蕾丝"), (r"poplin", "府绸"), (r"crepe", "绉纱"), (r"jersey", "针织"),
    (r"viscose|rayon|レーヨン", "粘胶"), (r"cotton|コットン", "棉"), (r"nylon|ナイロン", "尼龙"), (r"polyester|ポリエステル", "聚酯纤维"),
    (r"shearling", "羊羔毛"), (r"down\b", "羽绒"), (r"canvas|キャンバス", "帆布"), (r"tulle|チュール", "网纱"), (r"chiffon|シフォン", "雪纺"), (r"georgette", "乔其纱"), (r"boucl", "毛圈呢"), (r"knit|ニット", "针织"),
]
FIT_ZH = [
    (r"oversize", "廓形"), (r"relaxed|loose|wide", "宽松"), (r"slim|fitted|skinny", "修身"), (r"cropped", "短款"),
    (r"longline|long\b|maxi", "长款"), (r"midi", "中长"), (r"high[- ]waist", "高腰"), (r"wrap", "裹身"),
    (r"double[- ]breasted", "双排扣"), (r"single[- ]breasted", "单排扣"), (r"belted", "收腰"),
]
DETAIL_ZH = [
    (r"v-?neck", "V领"), (r"crew ?neck|round neck", "圆领"), (r"turtleneck|roll neck|mock neck", "高领"),
    (r"collar", "翻领"), (r"hood", "连帽"), (r"button", "纽扣"), (r"zip", "拉链"), (r"pleat", "褶裥"),
    (r"pocket", "口袋"), (r"puff sleeve|puffed", "泡泡袖"), (r"ruffle|frill", "荷叶边"), (r"bow\b", "蝴蝶结"),
    (r"fringe", "流苏"), (r"stripe", "条纹"), (r"check|plaid|tartan", "格纹"), (r"floral|flower", "碎花"),
    (r"embroider", "刺绣"), (r"sleeveless", "无袖"), (r"long sleeve", "长袖"), (r"short sleeve", "短袖"), (r"slit", "开衩"),
]

# ---------- 颜色 ----------
COLORS = [  # (正则, 中文, hex)
    (r"off[- ]?white|ivory|ecru|cream|chalk|bone|vanilla|オフホワイト|アイボリー", "米白色", "#EFE8DA"),
    (r"white|ホワイト", "白色", "#F4F2EE"),
    (r"black|noir|nero|ブラック", "黑色", "#232120"),
    (r"charcoal|anthracite|graphite", "炭灰色", "#4A4846"),
    (r"grey|gray|grigio|silver|グレー", "灰色", "#A6A3A0"),
    (r"navy|midnight|marine|ネイビー|紺", "藏青色", "#283246"),
    (r"camel|キャメル", "驼色", "#C19A6B"),
    (r"beige|sand|oat|oatmeal|stone|taupe|greige|ベージュ", "米色", "#D6C7AE"),
    (r"khaki|olive|army|moss|カーキ", "卡其绿", "#7C7A52"),
    (r"chocolate|espresso|brown|cocoa|coffee|mocha|tobacco|ブラウン", "棕色", "#6B4A35"),
    (r"tan|cognac|caramel|toffee", "焦糖色", "#A8744A"),
    (r"burgundy|bordeaux|wine|oxblood|merlot|ボルドー", "酒红色", "#6E2232"),
    (r"red|rouge|scarlet|cherry|レッド", "红色", "#B5332E"),
    (r"pink|rose|blush|fuchsia|magenta|ピンク", "粉色", "#E2B4BA"),
    (r"orange|rust|terracotta|オレンジ", "橙色", "#D0703A"),
    (r"yellow|lemon|butter|mustard|イエロー", "黄色", "#E2C35A"),
    (r"green|emerald|sage|mint|absinthe|pine|forest|グリーン", "绿色", "#5E8A62"),
    (r"light blue|sky|powder|baby blue|サックス", "浅蓝色", "#A9C1DA"),
    (r"denim|indigo", "牛仔蓝", "#4F6A8E"),
    (r"blue|cobalt|azure|ブルー", "蓝色", "#3E5E9A"),
    (r"purple|lilac|lavender|violet|mauve|plum|パープル", "紫色", "#8E7AA6"),
    (r"gold|ゴールド", "金色", "#C9A54A"),
    (r"multi|print|floral|stripe|check", "花色", "#C8B8A8"),
]


def color_info(name):
    n = (name or "").lower()
    for rx, zh, hx in COLORS:
        if re.search(rx, n):
            return zh, hx
    return name or "默认", "#CDBFAE"


COLOR_WORD = re.compile("|".join(rx for rx, _, _ in COLORS), re.I)


def title_color(title):
    """没有颜色选项时，从商品名里找颜色：「Wool coat black」「Dress in Light Blue Crepe」"""
    m = re.search(r"\s[—–]\s*([^—–]{2,40})$", title)
    if m:
        return m.group(1).strip()
    m = re.search(r"\bin ([A-Za-z][A-Za-z &/-]{2,40})$", title)
    if m and COLOR_WORD.search(m.group(1)):
        return m.group(1).strip()
    words = re.findall(r"[A-Za-z/-]+", title)
    tail = []
    for w in reversed(words):
        if COLOR_WORD.fullmatch(w.split("/")[0]) or all(COLOR_WORD.fullmatch(x) for x in w.split("/") if x):
            tail.insert(0, w)
        else:
            break
    return " ".join(tail)


def base_title(title):
    t = re.sub(r"\s[—–]\s*[^—–]{2,40}$", "", title)
    t = re.sub(r"\s+in [A-Za-z][A-Za-z &/-]{2,40}$", "", t)
    words = t.split()
    while words and all(COLOR_WORD.fullmatch(x) for x in re.split(r"[/-]", words[-1].lower()) if x):
        words.pop()
    return " ".join(words).strip().lower()


def merge_colorways(items):
    """把同款不同色（官网拆成多件商品的）合并成一件"""
    groups, order = {}, []
    for it in items:
        if len(it["colors"]) != 1 or not it["colors"][0]["nameEn"]:
            key = ("id", it["id"])
        else:
            key = (it["brand"], it["category"], base_title(it["name"]))
        if key in groups:
            g = groups[key]
            if all(c["nameEn"].lower() != it["colors"][0]["nameEn"].lower() for c in g["colors"]) and len(g["colors"]) < 6:
                g["colors"].append(it["colors"][0])
            g["publishedAt"] = max(g["publishedAt"], it["publishedAt"])
        else:
            groups[key] = it
            order.append(key)
    return [groups[k] for k in order]


def first_match(rules, text, default=""):
    for rx, zh in rules:
        if re.search(rx, text, re.I):
            return zh
    return default


def all_matches(rules, text, limit=4):
    seen = []
    for rx, zh in rules:
        if re.search(rx, text, re.I) and zh not in seen:
            seen.append(zh)
        if len(seen) >= limit:
            break
    return seen


def clean_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def sized(src, w=700):
    if not src:
        return None
    if src.startswith("//"):
        src = "https:" + src
    return src + ("&" if "?" in src else "?") + f"width={w}"


BAG_WORD = re.compile(r"\bbag\b|\btote\b|clutch|バッグ|トート|ポーチ|クラッチ", re.I)


def categorize(p):
    title = p.get("title") or ""
    if BAG_WORD.search(title) and not SKIP.search(title):
        return "BAG"
    ptype = p.get("product_type") or ""
    if SKIP.search(ptype) or SKIP.search(title):
        return None
    # 商品名最具体，先看商品名，再看商品类型和标签
    for src in (title, ptype, " ".join(p.get("tags") or [])):
        for cat, rx in CATEGORY_RULES:
            if re.search(rx, src, re.I):
                return cat
    return None


# ---------- 高级珠宝（App 里单独的「珠宝」页） ----------
JEWELRY_SHOPIFY = {
    "Chaumet": ("https://www.chaumet.com/ja-jp", "法式高级珠宝"),  # 日本站：日文商品名、日元价格
}
JEWELRY_RULES = [
    ("BROOCH", r"brooch|broche|ブローチ"),
    ("EARRING", r"earring|ear ring|boucles|stud|hoop|ear cuff|ピアス|イヤリング"),
    ("NECKLACE", r"necklace|pendant|collier|choker|chain|sautoir|ネックレス|ペンダント"),
    ("BRACELET", r"bracelet|bangle|cuff|ブレスレット|バングル"),
    ("RING", r"\bring|bague|band\b|alliance|solitaire|リング|指輪"),
]
JEWELRY_SKIP = re.compile(r"watch|montre|clock|tiara|diadem|gift card|card holder|cufflink|time", re.I)
METALS = [  # (正则, 中文, hex)
    (r"white gold|or blanc|ホワイトゴールド", "白金", "#E3E1DC"),
    (r"rose gold|pink gold|or rose|ピンクゴールド", "玫瑰金", "#E3B8A6"),
    (r"yellow gold|or jaune|イエローゴールド", "黄金", "#D8B04C"),
    (r"platinum|platine|プラチナ", "铂金", "#D9D9D6"),
    (r"silver|argent|シルバー", "银色", "#C9CACC"),
]
GEMS_ZH = [
    (r"diamond|diamant|ダイヤ", "钻石"), (r"pearl|perle|パール", "珍珠"), (r"emerald|émeraude|エメラルド", "祖母绿"),
    (r"sapphire|saphir|サファイア", "蓝宝石"), (r"ruby|rubis|ルビー", "红宝石"), (r"onyx", "缟玛瑙"),
    (r"mother-of-pearl|nacre", "珍珠母贝"), (r"malachite", "孔雀石"), (r"lapis", "青金石"), (r"spinel", "尖晶石"),
]
KIND_JEWELRY = {"RING": "戒指", "NECKLACE": "项链", "EARRING": "耳环", "BRACELET": "手链", "BROOCH": "胸针"}


def jewelry_type(p):
    text = (p.get("title") or "") + " " + (p.get("product_type") or "") + " " + " ".join(p.get("tags") or [])
    if JEWELRY_SKIP.search((p.get("title") or "") + " " + (p.get("product_type") or "")):
        return None
    for cat, rx in JEWELRY_RULES:
        if re.search(rx, text, re.I):
            return cat
    return None


def scrape_jewelry_shopify(brand, base, style):
    s = requests.Session()
    s.headers.update(H)
    currency = None
    try:
        currency = s.get(base + "/cart.js", timeout=20).json().get("currency")
    except Exception:  # noqa: BLE001
        pass
    raw = []
    for page in range(1, MAX_PAGES + 1):
        r = s.get(f"{base}/products.json", params={"limit": 250, "page": page}, timeout=30)
        r.raise_for_status()
        items = r.json().get("products", [])
        raw.extend(items)
        time.sleep(1.5)
        if len(items) < 250:
            break
    out = []
    for p in raw:
        cat = jewelry_type(p)
        images = p.get("images") or []
        if not cat or not images:
            continue
        variants = p.get("variants") or [{}]
        try:
            price = round(float(variants[0].get("price") or 0))
        except ValueError:
            price = 0
        text = (p.get("title") or "") + " " + clean_html(p.get("body_html"))[:800]
        metals = [(zh, hx) for rx, zh, hx in METALS if re.search(rx, text, re.I)] or [("金色", "#D8B04C")]
        zh, hx = metals[0]
        gems = all_matches(GEMS_ZH, text, 3)
        published = p.get("published_at") or p.get("created_at") or ""
        out.append({
            "id": int(p["id"]), "brand": brand, "group": "J", "category": cat,
            "name": p.get("title") or "",
            "kind": KIND_JEWELRY[cat], "style": style,
            "material": " ".join([zh] + gems[:1]),
            "fit": "", "details": " · ".join(gems),
            "colors": [{"name": zh, "nameEn": zh, "hex": hx, "image": sized(images[0]["src"], 800)}],
            "price": price or None, "currency": currency or "",
            "url": f"{base}/products/{p.get('handle')}", "source": "official",
            "releaseDate": published[:10] or None, "publishedAt": to_epoch_ms(published),
        })
    out.sort(key=lambda x: x["publishedAt"], reverse=True)
    return out[:120]


# 同时卖男装的品牌：必须有明确的女装标记才收
MIXED_GENDER = {"The Row", "Karl Lagerfeld", "Issey Miyake"}
# 某些品牌不要的分类
SKIP_CATEGORY = {"Jill Stuart": {"BAG", "ACCESSORY"}, "Tory Burch": {"BAG", "ACCESSORY"}}
# 配饰只要首饰和围巾
JEWELRY_SCARF = re.compile(r"earring|necklace|bracelet|bangle|\bring\b|rings\b|brooch|jewel|pendant|choker|anklet|\bcuff\b|"
                           r"scarf|scarves|stole|shawl|foulard|muffler|ピアス|イヤリング|ネックレス|ブレスレット|リング|ブローチ|ジュエリー|スカーフ|ストール|マフラー", re.I)


NOT_JEWELRY = re.compile(r"belt|\btie\b|\bcap\b|hat\b|beanie|glove|mitten|sunglass|eyewear|keyring|key ring|charm|hair|clip|socks?\b|tights|umbrella|phone|case|card holder|ベルト|帽子|キャップ|手袋|サングラス", re.I)


def accessory_ok(p_or_name):
    if isinstance(p_or_name, str):
        return bool(JEWELRY_SCARF.search(p_or_name)) and not NOT_JEWELRY.search(p_or_name)
    title = p_or_name.get("title") or ""
    if JEWELRY_SCARF.search(title):
        return True
    if NOT_JEWELRY.search(title):
        return False
    return bool(JEWELRY_SCARF.search(p_or_name.get("product_type") or ""))


def is_womens(p, brand="", strict=False):
    text = " ".join([p.get("product_type") or "", " ".join(p.get("tags") or []), p.get("title") or "", p.get("handle") or ""])
    text = text.replace("-", " ").replace("_", " ")
    women, men = bool(WOMENS.search(text)), bool(MENS.search(text))
    if strict or brand in MIXED_GENDER:
        return women
    if women:
        return True
    return not men


MENS_BODY = re.compile(r"\b(men's|mens|for men|masculine|gentleman)\b", re.I)
WOMENS_BODY = re.compile(r"\b(women's|womens|for women|feminine|her)\b", re.I)


def looks_mens(p):
    """italist 女装分区里偶尔混进男装：看标签和描述再排除一次"""
    tags = p.get("tags") or []
    if any(t == "Men" or t.startswith("Men >") for t in tags):
        return True
    if any(t == "Women" or t.startswith("Women >") for t in tags):
        return False
    body = clean_html(p.get("body_html"))
    return bool(MENS_BODY.search(body)) and not WOMENS_BODY.search(body)


def color_options(p):
    opts = p.get("options") or []
    idx = None
    for o in opts:
        if re.search(r"colou?r|カラー|色", o.get("name", ""), re.I):
            idx = o.get("position")
            break
    images = p.get("images") or []
    if idx is None:
        img = images[0]["src"] if images else None
        return [{"nameEn": "", "image": img}]
    key = f"option{idx}"
    out, seen = [], {}
    for v in p.get("variants") or []:
        cname = v.get(key)
        if not cname or cname in seen:
            continue
        vids = {x["id"] for x in p["variants"] if x.get(key) == cname}
        img = None
        if v.get("featured_image"):
            img = v["featured_image"].get("src")
        if not img:
            for im in images:
                if vids & set(im.get("variant_ids") or []):
                    img = im["src"]
                    break
        if not img:
            slug = re.sub(r"[^a-z0-9]", "", cname.lower())
            for im in images:
                if slug and slug in re.sub(r"[^a-z0-9]", "", (im.get("src") or "").lower()):
                    img = im["src"]
                    break
        seen[cname] = True
        out.append({"nameEn": cname, "image": img})
    if images:
        for o in out:
            o["image"] = o["image"] or images[0]["src"]
    return out[:6]


def to_epoch_ms(s):
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
    except Exception:  # noqa: BLE001
        return 0


def scrape_shopify(brand, base, group, style, collections=None, source="official", keep=KEEP_PER_BRAND, womens_only=False):
    s = requests.Session()
    s.headers.update(H)
    currency = None
    try:
        currency = s.get(base + "/cart.js", timeout=20).json().get("currency")
    except Exception:  # noqa: BLE001
        pass
    raw, seen_ids = [], set()
    for path in ([f"/collections/{c}" for c in collections] if collections else [""]):
        for page in range(1, (2 if collections else MAX_PAGES) + 1):
            r = s.get(f"{base}{path}/products.json", params={"limit": 250, "page": page}, timeout=30)
            if r.status_code == 404:
                break
            r.raise_for_status()
            items = r.json().get("products", [])
            for it in items:
                if it["id"] not in seen_ids:
                    seen_ids.add(it["id"])
                    raw.append(it)
            time.sleep(1.5)
            if len(items) < 250:
                break
    vf = VENDOR_FILTER.get(brand)
    out = []
    for p in raw:
        if vf and not vf.search(p.get("vendor") or ""):
            continue
        if womens_only:
            if looks_mens(p):
                continue
            if brand in ITALIST_STRICT and not WOMENS_BODY.search(clean_html(p.get("body_html")) + " " + (p.get("title") or "")) \
                    and not re.search(r"dress|skirt", p.get("title") or "", re.I):
                continue
        elif not is_womens(p, brand):
            continue
        cat = categorize(p)
        if not cat or cat in SKIP_CATEGORY.get(brand, ()):
            continue
        if cat == "ACCESSORY" and not accessory_ok(p):
            continue
        variants = p.get("variants") or []
        if not variants or not any(v.get("available", True) for v in variants):
            continue
        try:
            price = round(float(variants[0].get("price") or 0))
        except ValueError:
            price = 0
        body = clean_html(p.get("body_html"))[:600]
        text = " ".join([p.get("title") or "", body])
        colors = []
        for c in color_options(p):
            name_en = c["nameEn"] or title_color(p.get("title") or "")
            zh, hx = color_info(name_en)
            colors.append({"name": zh if name_en else "默认", "nameEn": name_en, "hex": hx, "image": sized(c["image"])})
        colors = [c for c in colors if c["image"]]   # 没图的颜色不要
        if not colors:
            continue
        # 同一中文颜色名去重（例如两种黑色），保留第一张图
        uniq, names = [], set()
        for c in colors:
            label = c["name"] if c["name"] not in names else f'{c["name"]}（{c["nameEn"]}）'
            names.add(c["name"])
            uniq.append({**c, "name": label})
        published = p.get("published_at") or p.get("created_at") or ""
        kind = first_match(KIND_ZH, p.get("title") or "", "") or first_match(KIND_ZH, p.get("product_type") or "", CAT_ZH[cat])
        out.append({
            "id": int(p["id"]),
            "brand": brand,
            "group": group,
            "category": cat,
            "name": strip_brand(p.get("title") or "", p.get("vendor") or brand),
            "kind": kind,
            "style": style,
            "material": first_match(MATERIAL_ZH, p.get("title") or "", "") or first_match(MATERIAL_ZH, body, ""),
            "fit": " · ".join(all_matches(FIT_ZH, p.get("title") or "", 2) or all_matches(FIT_ZH, body, 2)),
            "details": " · ".join(all_matches(DETAIL_ZH, text, 4)),
            "colors": uniq,
            "price": price or None,
            "currency": currency or "",
            "url": f"{base}/products/{p.get('handle')}",
            "source": source,
            "releaseDate": published[:10] or None,
            "publishedAt": to_epoch_ms(published),
        })
    out.sort(key=lambda x: x["publishedAt"], reverse=True)
    out = merge_colorways(out)
    return out[:keep]


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def scrape_jsonld(brand, base, paths, group, style):
    """官网新品页里的 JSON-LD Product：名称、图片、价格、颜色、链接"""
    s = requests.Session()
    s.headers.update({**H, "Accept": "text/html"})
    seen, items = set(), []
    for path in paths:
        r = s.get(base + path, timeout=30)
        r.raise_for_status()
        for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', r.text, re.S):
            try:
                data = json.loads(html.unescape(block.strip()))
            except Exception:  # noqa: BLE001
                continue
            for o in _walk(data):
                if o.get("@type") != "Product" or not o.get("name"):
                    continue
                offers = o.get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                url = o.get("url") or offers.get("url") or ""
                if url.startswith("/"):
                    url = base + url
                key = url or o["name"]
                if key in seen:
                    continue
                seen.add(key)
                img = o.get("image")
                if isinstance(img, list):
                    img = img[0] if img else None
                if isinstance(img, dict):
                    img = img.get("url")
                items.append({"o": o, "offers": offers, "url": url, "img": img})
        time.sleep(1.5)
    out, now = [], int(time.time() * 1000)
    for i, it in enumerate(items):
        o, name = it["o"], it["o"]["name"]
        cat = None
        for cat_, rx in CATEGORY_RULES:
            if re.search(rx, name, re.I):
                cat = cat_
                break
        if not cat or SKIP.search(name) or not it["img"] or cat in SKIP_CATEGORY.get(brand, ()):
            continue
        if cat == "ACCESSORY" and not accessory_ok(name):
            continue
        cname = o.get("color") or title_color(name)
        zh, hx = color_info(cname)
        try:
            price = round(float(it["offers"].get("price") or 0))
        except (TypeError, ValueError):
            price = 0
        img = it["img"] if it["img"].startswith("http") else "https:" + it["img"]
        text = name + " " + clean_html(o.get("description"))[:600]
        out.append({
            "id": int(hashlib.md5((brand + it["url"] + name).encode()).hexdigest()[:13], 16),
            "brand": brand, "group": group, "category": cat, "name": name,
            "kind": first_match(KIND_ZH, name, "") or CAT_ZH[cat],
            "style": style,
            "material": first_match(MATERIAL_ZH, text, ""),
            "fit": " · ".join(all_matches(FIT_ZH, text, 2)),
            "details": " · ".join(all_matches(DETAIL_ZH, text, 4)),
            "colors": [{"name": zh if cname else "默认", "nameEn": cname or "", "hex": hx, "image": img}],
            "price": price or None,
            "currency": it["offers"].get("priceCurrency") or "JPY",
            "url": it["url"] or base,
            "source": "official",
            "releaseDate": None,
            "publishedAt": now - i * 60_000,  # 保持官网新品页的顺序
        })
    return merge_colorways(out)[:KEEP_PER_BRAND]


def scrape_celford():
    """CELFORD 官网（w2 商城）新品列表页：按商品编号把各颜色合并成一件"""
    base = "https://celford.com"
    s = requests.Session()
    s.headers.update({**H, "Accept": "text/html"})
    groups, order = {}, []
    for page in (1, 2, 3):
        r = s.get(f"{base}/Form/Product/ProductList.aspx",
                  params={"shop": "", "bid": "", "cicon": "", "swrd": "", "cat": "", "udns": "2", "sort": "07", "pno": page}, timeout=30)
        r.raise_for_status()
        t = r.text
        parts = re.split(r'(?=<a[^>]+href="/Form/Product/ProductDetail\.aspx\?shop=0&amp;pid=)', t)
        for part in parts[1:]:
            m = re.match(r'<a[^>]+href="(/Form/Product/ProductDetail\.aspx\?shop=0&amp;pid=(\w+)&amp;vid=(\w+))"', part)
            img = re.search(r'data-src="(https://[^"]+_L\.jpg)"', part[:3000])
            alt = re.search(r'alt="([^"]+)"', part[:3000])
            if not m or not img or not alt:
                continue
            url, pid, vid = html.unescape(m.group(1)), m.group(2), m.group(3)
            price = re.search(r'(?:&yen;|¥|￥)\s*(?:<[^>]+>\s*)*([0-9]{1,3}(?:,[0-9]{3})+)|([0-9]{1,3}(?:,[0-9]{3})+)\s*(?:<[^>]+>\s*)*円', part[:8000])
            g = groups.get(pid)
            if g is None:
                g = groups[pid] = {"name": html.unescape(alt.group(1)), "url": base + url, "imgs": [], "price": None}
                order.append(pid)
            if img.group(1) not in g["imgs"]:
                g["imgs"].append(img.group(1))
            if price and not g["price"]:
                g["price"] = int((price.group(1) or price.group(2)).replace(",", ""))
        time.sleep(1.5)
    out, now = [], int(time.time() * 1000)
    for i, pid in enumerate(order):
        g = groups[pid]
        name = g["name"]
        cat = "BAG" if BAG_WORD.search(name) else None
        for c, rx in ([] if cat else CATEGORY_RULES):
            if re.search(rx, name, re.I):
                cat = c
                break
        if not cat or SKIP.search(name) or (cat == "ACCESSORY" and not accessory_ok(name)):
            continue
        colors = [{"name": "默认" if k == 0 else f"默认{k + 1}", "nameEn": "", "hex": "#CDBFAE", "image": u}
                  for k, u in enumerate(g["imgs"][:6])]
        out.append({
            "id": int(hashlib.md5(("CELFORD" + pid).encode()).hexdigest()[:13], 16),
            "brand": "CELFORD", "group": "B", "category": cat, "name": name,
            "kind": first_match(KIND_ZH, name, "") or CAT_ZH[cat], "style": "日系名媛",
            "material": first_match(MATERIAL_ZH, name, ""), "fit": " · ".join(all_matches(FIT_ZH, name, 2)),
            "details": " · ".join(all_matches(DETAIL_ZH, name, 3)),
            "colors": colors, "price": g["price"], "currency": "JPY",
            "url": g["url"], "source": "official", "releaseDate": None,
            "publishedAt": now - i * 60_000,
        })
    return out[:KEEP_PER_BRAND]


def strip_brand(title, vendor):
    """italist 的商品名带品牌前缀：「Max Mara Gradi Coat — Beige」→「Gradi Coat — Beige」"""
    for v in sorted({vendor, "Polo Ralph Lauren", "Ralph Lauren Collection", "Ralph Lauren", "S Max Mara", "Sportmax", "'S Max Mara", "Weekend Max Mara", "Max Mara"}, key=len, reverse=True):
        if v and title.lower().startswith(v.lower() + " "):
            return title[len(v) + 1:]
    return title


def main():
    products, status = [], {}
    for brand, (base, group, style) in SHOPIFY.items():
        try:
            items = scrape_shopify(brand, base, group, style)
            if not items and brand in ITALIST_BRANDS:
                raise RuntimeError("官网没有可用商品")
            products.extend(items)
            status[brand] = {"ok": True, "count": len(items)}
            print(f"{brand}: {len(items)}")
        except Exception as e:  # noqa: BLE001
            status[brand] = {"ok": False, "count": 0, "error": f"{type(e).__name__}: {e}"[:200]}
            print(f"{brand}: FAILED {e}", file=sys.stderr)
        time.sleep(2)
    try:
        items = scrape_celford()
        products.extend(items)
        status["CELFORD"] = {"ok": True, "count": len(items)}
        print(f"CELFORD: {len(items)}")
    except Exception as e:  # noqa: BLE001
        status["CELFORD"] = {"ok": False, "count": 0, "error": f"{type(e).__name__}: {e}"[:200]}
    time.sleep(2)
    for brand, (base, style) in JEWELRY_SHOPIFY.items():
        try:
            items = scrape_jewelry_shopify(brand, base, style)
            products.extend(items)
            status[brand] = {"ok": True, "count": len(items), "kind": "jewelry"}
            print(f"{brand} (珠宝): {len(items)}")
        except Exception as e:  # noqa: BLE001
            status[brand] = {"ok": False, "count": 0, "kind": "jewelry", "error": f"{type(e).__name__}: {e}"[:200]}
        time.sleep(2)
    for brand, (base, paths, group, style) in JSONLD_SITES.items():
        try:
            items = scrape_jsonld(brand, base, paths, group, style)
            if items:
                products.extend(items)
                status[brand] = {"ok": True, "count": len(items)}
                print(f"{brand} (官网): {len(items)}")
        except Exception as e:  # noqa: BLE001
            print(f"{brand} 官网失败: {e}", file=sys.stderr)
        time.sleep(2)
    for brand, (cols, group, style) in ITALIST_BRANDS.items():
        if status.get(brand, {}).get("ok"):   # 官网已经抓到了，不用 italist
            continue
        try:
            items = scrape_shopify(brand, ITALIST, group, style, collections=cols, source="italist",
                                   keep=ITALIST_KEEP, womens_only=True)
            products.extend(items)
            status[brand] = {"ok": True, "count": len(items), "source": "italist"}
            print(f"{brand} (italist): {len(items)}")
        except Exception as e:  # noqa: BLE001
            status[brand] = {"ok": False, "count": 0, "source": "italist", "error": f"{type(e).__name__}: {e}"[:200]}
            print(f"{brand}: FAILED {e}", file=sys.stderr)
        time.sleep(2)
    # 某家失败时沿用上一次的数据，避免整家消失
    prev_path = "data/products.json"
    if os.path.exists(prev_path):
        try:
            prev = json.load(open(prev_path, encoding="utf-8"))
            for brand, st in status.items():
                if not st["ok"]:
                    kept = [p for p in prev.get("products", []) if p["brand"] == brand]
                    products.extend(kept)
                    st["count"] = len(kept)
                    st["stale"] = True
        except Exception:  # noqa: BLE001
            pass
    # ---------- 累积：以前抓到的商品都保留，只新增当天新出现的 ----------
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    prev_items = []
    if os.path.exists(prev_path):
        try:
            prev_items = json.load(open(prev_path, encoding="utf-8")).get("products", [])
        except Exception:  # noqa: BLE001
            prev_items = []
    prev_by_id = {p["id"]: p for p in prev_items}
    seen, merged = set(), []
    for p in products:
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        p["firstSeen"] = prev_by_id.get(p["id"], {}).get("firstSeen") or today
        merged.append(p)
    new_today = sum(1 for p in merged if p["firstSeen"] == today and p["id"] not in prev_by_id)
    configured = set(SHOPIFY) | set(ITALIST_BRANDS) | set(JSONLD_SITES) | set(JEWELRY_SHOPIFY) | {"CELFORD"}
    for p in prev_items:
        if p["id"] in seen or p["brand"] not in configured:
            continue
        # 旧商品也按现在的规则过一遍（例如某品牌只要衣服、配饰只要首饰和围巾）
        if p["category"] in SKIP_CATEGORY.get(p["brand"], ()):
            continue
        if p["category"] == "ACCESSORY" and not accessory_ok(p["name"]):
            continue
        if not any(c.get("image") for c in p.get("colors", [])):
            continue
        p.setdefault("firstSeen", p.get("releaseDate") or today)
        seen.add(p["id"])
        merged.append(p)
    products = merged
    for b in status:
        status[b]["total"] = sum(1 for p in products if p["brand"] == b)
    print(f"累积 {len(products)} 件，今天新增 {new_today} 件")
    data = {
        "version": 1,
        "newToday": new_today,
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "brands": status,
        "products": products,
    }
    os.makedirs("data", exist_ok=True)
    with open(prev_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    total = len(products)
    summary = f"## closet 抓取\n\n共 {total} 件\n\n" + "\n".join(
        f"- {b}: {s['count']}" + ("（抓取失败，沿用上次数据）" if s.get("stale") else "") + (f" ({s.get('error')})" if not s["ok"] else "")
        for b, s in status.items())
    from collections import Counter
    for b in status:
        its = [x for x in products if x["brand"] == b]
        if not its:
            continue
        cats = Counter(x["category"] for x in its)
        cur = Counter(x["currency"] for x in its)
        summary += f"\n\n**{b}** {dict(cur)} {dict(cats)}\n"
        for x in its[:3]:
            summary += (f"\n- {x['releaseDate']} {x['name']} / {x['category']} / {x['price']} / "
                        f"{x['kind']}·{x['material']}·{x['fit']}·{x['details']} / "
                        + ", ".join(c['name'] + '(' + c['nameEn'] + ')' for c in x['colors']) + f" / img={'Y' if x['colors'][0]['image'] else 'N'}")
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(summary + "\n")
    if total == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
