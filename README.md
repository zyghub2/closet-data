# closet-data

closet App 用的新品数据。GitHub Actions 每天抓一次各品牌官网（官网拦截的品牌改用 italist 女装分区）公开的商品信息（名称、价格、颜色、商品图链接、商品页链接），写入 `data/products.json`。不转存图片。

App 读取：`https://raw.githubusercontent.com/zyghub2/closet-data/main/data/products.json`
