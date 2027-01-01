"""AliExpress (aliexpress.ru): search via the site's own API, called from the logged-in tab.

Stops at the cart, never checks out.
"""
import datetime
import json
import re
import time

import pace
import textsearch
from cdp import resolve_short, site_tab
from shoplog import dump, log

SORTS = {"default": "", "orders": "total_tranpro_desc", "price": "price_asc", "price_desc": "price_desc"}


def _tab():
    return site_tab("aliexpress.ru", "https://aliexpress.ru/", "ali")


def _fetch(tab, path, body=None, method="POST", retried=False):
    pace.acquire("ali")
    opts = {"method": method, "credentials": "include", "headers": {"Content-Type": "application/json"}}
    if body is not None:
        opts["body"] = json.dumps(body)
    # Ali wraps fetch(): while its slider check (baxia-dialog) is open, the request waits for a
    # human and never settles.  Seen 2026-10-22 after a burst of review requests; a reload kept it.
    r = tab.js(f"Promise.race([fetch({json.dumps(path)}, {json.dumps(opts)}).then(async r => ({{s: r.status, b: await r.text()}})),"
               " new Promise(res => setTimeout(() => res(null), 25000))])", timeout=40)
    if r is None:
        if tab.js("!!document.querySelector('.baxia-dialog-content')"):
            pace.blocked("ali", "check", "слайдер AliExpress держит запросы")
            raise RuntimeError("⚠️ AliExpress показал проверку на бота (слайдер) и держит запросы: shop-chrome show, "
                               "пройти её во вкладке aliexpress.ru, shop-chrome hide")
        raise RuntimeError(f"AliExpress не ответил за 25 с на {path}")
    try:
        return json.loads(r["b"])
    except ValueError:
        pass
    saved = dump("ali", r["s"], r["b"])
    if retried:
        log.error("ali %s %s: %s again after reload, body %s", method, path, r["s"], saved)
        pace.blocked("ali", "check", f"ответ {r['s']} не JSON и после перезагрузки вкладки")
        raise RuntimeError(f"AliExpress ответил {r['s']} не-JSON и после перезагрузки вкладки "
                           f"(вероятно, проверка на бота: shop-chrome show). Ответ целиком: {saved}")
    # Same idea as Ozon: a real page load renews anti-bot cookies that fetch() cannot.
    log.warning("ali %s %s: %s non-JSON, body %s; reloading tab and retrying", method, path, r["s"], saved)
    tab.goto("https://aliexpress.ru/", "ali", wait_js="document.readyState === 'complete'")
    time.sleep(3)
    return _fetch(tab, path, body, method, retried=True)


def _find(o, key):
    """First dict value under `key` anywhere in o."""
    if isinstance(o, dict):
        if key in o:
            return o[key]
        o = list(o.values())
    if isinstance(o, list):
        for v in o:
            r = _find(v, key)
            if r is not None:
                return r
    return None


def _product(p):
    item = _find(p, "itemData") or {}
    pd = item.get("pdpInfo", {}).get("preloadedData", {})
    props = item.get("properties", {})
    exp = _find(item.get("trackingInfo", {}), "exp_attribute") or {}
    snippet = ""
    for la in _find(p, "layoutAreas") or []:
        if "delivery" in la.get("id", {}).get("name", ""):
            snippet = ", ".join(re.findall(r'"text": "([^"]+)"', json.dumps(la, ensure_ascii=False)))
    if not snippet and exp.get("snippet_delivery_eta"):
        ship = exp.get("delivery_price")
        snippet = f"{exp['snippet_delivery_eta']} дн., " + (f"{ship} ₽" if ship else "бесплатно")
    return {
        "id": props.get("id", ""),
        "sku": props.get("preselectSkuId", ""),
        "price": pd.get("price", {}).get("value", ""),
        "title": pd.get("title", ""),
        "rating": pd.get("rating", ""),
        "sold": pd.get("salesCount", "").replace(" купили", ""),
        "store": pd.get("store", {}).get("name", ""),
        "delivery": snippet,
        "by": _latest_date(snippet, exp.get("snippet_delivery_eta", "")),
    }


def _latest_date(snippet, eta):
    """'до 10 дней' / '11-14' -> latest arrival date as 04.10."""
    days = re.findall(r"(\d+)\s*(?:дн|день|дня|дней)", snippet) or re.findall(r"\d+", eta or "")
    if not days:
        return ""
    return (datetime.date.today() + datetime.timedelta(days=max(map(int, days)))).strftime("%d.%m")


def search(query, price_min=None, price_max=None, sort="default", limit=30):
    if sort not in SORTS:
        raise ValueError(f"sort: одно из {tuple(SORTS)}")
    body = {"catId": "", "searchInfo": "", "searchText": query, "page": 1, "storeIds": [], "pgChildren": [],
            "aeBrainIds": [], "searchTrigger": "search_bar", "mainFilters": "", "source": "direct"}
    if SORTS[sort]:
        body["sortType"] = SORTS[sort]
    if price_min:
        body["minPrice"] = int(price_min)
    if price_max:
        body["maxPrice"] = int(price_max)
    tab = _tab()
    items, seen, pages = [], set(), 1
    try:
        while len(items) < limit and body["page"] <= min(pages, 5):
            d = _fetch(tab, "/aer-webapi/v1/search", body).get("data") or {}
            pages = (d.get("pagination") or {}).get("totalPages", 1)
            for p in (d.get("productsFeed") or {}).get("productsV2") or []:
                x = _product(p)
                if x["id"] and x["id"] not in seen:
                    seen.add(x["id"])
                    items.append(x)
            body["page"] += 1
    finally:
        tab.close()
    rows = [f"{i+1}\t{x['id']}\t{x['sku']}\t{x['price']}\t{x['title'][:110]}\t{x['rating']}\t{x['sold']}\t{x['by']}\t{x['delivery']}\t{x['store']}"
            for i, x in enumerate(items[:limit])]
    head = ("AliExpress · товар: https://aliexpress.ru/item/<id>.html\n"
            "«привезут до» = сегодня + максимальный срок из карточки; точная дата — в ali_item; "
            "число отзывов поиск AliExpress не отдаёт — смотри ali_item или ali_reviews\n"
            "#\tid\tsku\tцена ₽\tназвание\tрейтинг\tкупили\tпривезут до\tдоставка (срок, цена)\tмагазин")
    return head + "\n" + ("\n".join(rows) if rows else "(пусто)")


# ---------- product page, cart ----------

MONTHS = "января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря"
PROP = '[class*="SkuPropertyItem__skuProp"]'
_BTN = "[...document.querySelectorAll('button')].filter(b => %s && b.getBoundingClientRect().height > 0).pop()"
CART_BTN = _BTN % "b.innerText.trim() === 'В корзину'"
# Some items sell only through the separate combo cart, which needs 1+1 items to check out;
# their page has «В комбо-корзину\n<price>» instead of «В корзину».
COMBO_BTN = _BTN % "b.innerText.trim().startsWith('В комбо-корзину')"
PAGE_READY = _BTN % "/^(В корзину|В комбо-корзину|Купить сейчас)/.test(b.innerText.trim())"


SHORT_LINK = re.compile(r"^https?://(?:www\.)?ali\.click/[^/?#]+")
SHORT_ERROR = "короткая ссылка не привела на товар: {url!r}"


def _item_id(id_or_url):
    m = re.search(r"(?:item/(?:\d+_)?)?(\d{9,})", str(id_or_url))
    if not m:
        raise ValueError(f"не нашёл id товара в {id_or_url!r}")
    return m.group(1)


def _click_js(tab, js_elem):
    """element.click() in the page.  Not a CDP mouse event: once the mini's display sleeps
    Chrome counts every tab as hidden, and there Input.dispatchMouseEvent waits 5 s for a
    frame and the click is lost (2026-09-30: every variant came back as the first one)."""
    pace.acquire("ali")                    # the click sends the add-to-cart request
    return bool(tab.js(f"(e => {{ if (!e) return false; e.scrollIntoView({{block: 'center'}}); e.click(); return true; }})({js_elem})"))


def _open_item(tab, item_id, sku=None):
    url = f"https://aliexpress.ru/item/{item_id}.html" + (f"?sku_id={sku}" if sku else "")
    tab.goto(url, "ali", wait_js=f"!!({PAGE_READY}) || document.body.innerText.includes('Нет в наличии')")
    time.sleep(1.2)


def _pdp_state(tab):
    lines = [l.strip() for l in tab.js("document.body.innerText").splitlines() if l.strip()]
    deliv = []
    for i, l in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if re.match(rf"^\d+(?:[–-]\d+)?\s+(?:{MONTHS})", l) and len(l) < 60 and re.fullmatch(r"Бесплатно|[\d\s\u00a0,]+₽", nxt):
            deliv.append(f"{l} — {nxt.lower()}")
    props = tab.js(f"""[...document.querySelectorAll('{PROP}')].map(p => p.querySelector('[class*="propNameWrap"]')?.innerText.replace(/\\s+/g, ' ').trim())""")
    price = tab.js("""(() => { const l = document.body.innerText.split('\\n').map(s => s.trim());
        const i = l.findIndex(s => s === 'В корзину'); return l.slice(0, i > 0 ? i : 200).find(s => /^[\\d\\s\\u00a0,]+₽$/.test(s)) || ''; })()""")
    return {"title": tab.js("document.querySelector('h1')?.innerText.trim() || ''"), "price": price,
            "delivery": list(dict.fromkeys(deliv)), "props": props,
            "sku": (re.search(r"sku_id=(\d+)", tab.js("location.search")) or [None, ""])[1],
            "in_stock": bool(tab.js(f"!!({CART_BTN})")), "combo": bool(tab.js(f"!!({COMBO_BTN})"))}


def _product_data(tab, item_id):
    return _fetch(tab, f"/aer-jsonapi/v1/bx/pdp/web/productData?productId={item_id}&sourceId=0&sku_id=0", method="GET")


def _skus(tab, item_id, d=None):
    """Every variant from the product API: [{label, sku, price, stock, props}], no clicking.

    Clicking through options (the old way) does nothing in a background tab and returned the
    default variant for every option (seen 2026-09-30).
    """
    d = d or _product_data(tab, item_id)
    info = (d.get("data") or {}).get("skuInfo") or {}
    values = {v["id"]: (p["name"], v) for p in info.get("propertyList") or [] for v in p.get("values") or []}
    out = []
    for s in info.get("priceList") or []:
        props = [values[i] for i in str(s.get("skuPropIds") or "").split(",") if i in values]
        out.append({
            "label": "; ".join(f"{n}: {(v.get('displayName') or v['name']).strip()}" for n, v in props),
            "props": {n.lower(): {v["name"].strip().lower(), (v.get("displayName") or "").strip().lower()} for n, v in props},
            "sku": str(s.get("skuId")),
            "price": (s.get("activityAmount") or {}).get("formatted") or (s.get("amount") or {}).get("formatted") or "",
            "stock": s.get("availQuantity") or 0,
        })
    return out


def _sku_for(variants, options):
    """The one variant whose properties have all the given values (name or display name, any case)."""
    hits = [v for v in variants if all(str(val).strip().lower() in v["props"].get(k.lower(), ()) for k, val in options.items())]
    if len(hits) != 1:
        found = "подходит несколько" if hits else "нет такого варианта"
        raise ValueError(f"{found} для {options}; варианты: " + " | ".join(v["label"] for v in (hits or variants)))
    return hits[0]["sku"]


# Characteristics and the seller's description are rendered into the page, not fetched by an API.
CONTENT_JS = """({chars: document.querySelector('#characteristics_anchor')?.innerText || '',
  desc: document.querySelector('#content_anchor')?.innerText || '',
  imgs: [...(document.querySelector('#content_anchor')?.querySelectorAll('img') || [])].map(i => i.src || i.dataset.src).filter(Boolean)})"""


def item(id_or_url, sku=None, list_variants=True, full=False):
    item_id = resolve_short(id_or_url, "ali", SHORT_LINK, _item_id, SHORT_ERROR, _tab)
    tab = _tab()
    try:
        _open_item(tab, item_id, sku)
        st = _pdp_state(tab)
        content = tab.js(CONTENT_JS)
        d = _product_data(tab, item_id)
        variants = _skus(tab, item_id, d) if list_variants else []
    finally:
        tab.close()
    data = d.get("data") or {}
    stock = ("" if st["in_stock"] else " · только комбо-корзина (купить можно от 2 товаров из комбо)"
             if st["combo"] else " · НЕТ В НАЛИЧИИ")
    lines = [st["title"], f"id {item_id} · sku {st['sku']} · {st['price']}" + stock,
             "выбрано: " + "; ".join(p for p in st["props"] if p)]
    lines += ["доставка:"] + [f"  {d}" for d in st["delivery"]] if st["delivery"] else ["доставка: не нашёл на странице"]
    pr, rating = data.get("price") or {}, data.get("rating") or {}
    if pr.get("discount"):
        lines.append(f"скидка {pr['discount']}%: {pr.get('formattedActivityPrice')} вместо {pr.get('formattedPrice')} (диапазон — по всем вариантам)")
    lines.append(f"рейтинг {rating.get('middle') or '—'}, отзывов {data.get('reviews') or 0}, "
                 f"{(data.get('tradeInfo') or {}).get('formatTradeCount') or 'покупок —'}"
                 + (f" · бренд {(data.get('productInfo') or {}).get('brand')}" if (data.get("productInfo") or {}).get("brand") else ""))
    if variants:
        lines.append("варианты (свойства\tsku\tцена\tостаток):")
        lines += [f"  {v['label']}\t{v['sku']}\t{v['price']}\t{v['stock'] or 'нет'}" for v in variants]
    gallery = data.get("gallery") or []
    photos = [g["imageUrl"] for g in gallery if g.get("imageUrl")]
    if photos:
        lines.append("фото (shop_images): " + " ".join(photos[:10]))
    videos = [g["videoUrl"] for g in gallery if g.get("videoUrl")]
    if videos:
        lines.append("видео: " + " ".join(videos))
    if content.get("imgs"):
        lines.append("картинки в описании (shop_images): " + " ".join(content["imgs"][:8]))
    lines.append("отзывы: ali_reviews")
    chars = content.get("chars", "").split("\n")[1:]          # first line is the heading
    if chars:
        lines.append("характеристики: " + "; ".join(f"{a}: {b}" for a, b in zip(chars[::2], chars[1::2])))
    desc = re.sub(r"\n\s*\n+", "\n", content.get("desc", "")).strip()
    if desc:
        lines.append("описание продавца:\n" + (desc if full else desc[:2500]))
    return "\n".join(lines)


REVIEW_SORTS = {"useful": 1, "new": 2, "high": 3, "low": 4}   # values of the site's own sort chips


QUERY_PAGES = 8             # with query: up to 80 reviews scanned


def reviews(id_or_url, sort="useful", with_media=False, page=1, query=None):
    """The site's review list API (RedReviewsProductFeedbackList widget). pageSize other than 10 → «Неверный запрос».
    query has no server side: it reads on from `page` and keeps the matches."""
    if sort not in REVIEW_SORTS:
        return f"sort: одно из {', '.join(REVIEW_SORTS)}"
    item_id = resolve_short(id_or_url, "ali", SHORT_LINK, _item_id, SHORT_ERROR, _tab)
    alts = textsearch.alts(query)
    tab = _tab()
    rows, scanned, pages = [], 0, 0
    try:
        while True:
            if pages:
                time.sleep(1.5)     # on top of _fetch's gap: a burst of pages brought the slider (upstream, 2026-10-22)
            r = _fetch(tab, "/aer-jsonapi/review/v5/desktop/product-reviews",
                       {"productKey": {"id": item_id, "sourceId": 0}, "pagination": {"pageNum": page + pages, "pageSize": 10},
                        "sort": REVIEW_SORTS[sort], "filters": [1] if with_media else [], "skuFilter": []})
            if r.get("error"):
                break
            batch = (r.get("data") or {}).get("reviews") or []
            scanned, pages = scanned + len(batch), pages + bool(batch)   # an empty last page is not a page read
            rows += _review_rows(batch, alts)
            if not query or len(rows) >= 30 or len(batch) < 10 or pages >= QUERY_PAGES:
                break
        data = _product_data(tab, item_id).get("data") or {}
    finally:
        tab.close()
    if r.get("error") and not pages:
        return f"AliExpress не отдал отзывы: {r['error'].get('message')}"
    total = int(data.get("reviews") or 0)
    where = ((f"страницы {page}–{page + pages - 1}" if pages > 1 else f"страница {page}")
             + f": «{query}» нашлось в {len(rows)} из {scanned}"
             + (f"; дальше сайт ответил «{r['error'].get('message')}»" if r.get("error") else "")
             if query else f"страница {page} из {max(1, -(-total // 10))} (по 10; с фильтром страниц меньше)")
    head = (f"AliExpress · товар {item_id}: рейтинг {(data.get('rating') or {}).get('middle') or '—'}, отзывов {total}\n"
            f"{where}, сортировка {sort}"
            f"{', только с фото' if with_media else ''}. У отзывов в ответе API только фото, видео нет.\n"
            "дата\t★\tполезно\tвариант\tавтор\tтекст\tфото (shop_images)")
    return head + "\n" + ("\n".join(rows) if rows else "(отзывов нет)")


def _review_rows(batch, alts):
    rows = []
    for x in batch:
        root = x.get("root") or {}
        text = root.get("text") or ""
        add = x.get("additional") or {}
        if add.get("text"):
            text += f" | дополнение: {add['text']}"
        text += "".join(f" | ответ: {c.get('text', '')}" for c in root.get("comments") or [] if c.get("text"))
        variant = (x.get("product") or {}).get("skuProperties") or ""
        if not textsearch.match(variant + " " + text, alts):
            continue
        photos = [i["url"] for i in (root.get("images") or []) + (add.get("images") or []) if i.get("url")]
        rows.append(f"{root.get('date', '')}\t{root.get('grade', '')}\t{(x.get('interaction') or {}).get('likesAmount', 0)}\t"
                    f"{variant}\t{(x.get('reviewer') or {}).get('name', '')}\t"
                    f"{' '.join(text.split())}\t{' '.join(photos)}")
    return rows


def _count(tab):
    r = _fetch(tab, "/aer-jsonapi/v2/cart/count", {})
    return (r.get("data") or {}).get("count")


def add_to_cart(id_or_url, sku=None, options=None):
    item_id = resolve_short(id_or_url, "ali", SHORT_LINK, _item_id, SHORT_ERROR, _tab)
    tab = _tab()
    try:
        if options:
            sku = _sku_for(_skus(tab, item_id), options)
        _open_item(tab, item_id, sku)
        st = _pdp_state(tab)
        if not st["in_stock"] and st["combo"]:
            return (f"не добавлено: «{st['title'][:80]}» продаётся только через комбо-корзину "
                    "(отдельная корзина, оформить можно от 2 товаров) — положи вручную")
        if not st["in_stock"]:
            return f"не добавлено: «{st['title'][:80]}» нет в наличии для {st['props']}"
        before = _count(tab)
        if not _click_js(tab, CART_BTN):
            return f"не добавлено: не нашёл кнопку «В корзину» на странице «{st['title'][:80]}»"
        after = before
        for _ in range(10):
            time.sleep(0.7)
            after = _count(tab)
            if after != before:
                break
    finally:
        tab.close()
    status = "добавлено" if after != before else "позиций в корзине не прибавилось (такой вариант уже лежал в корзине — проверь ali_cart)"
    return (f"{status}: {st['title'][:90]}\nsku {st['sku']} · {st['price']} · {'; '.join(p for p in st['props'] if p)}\n"
            "доставка: " + " | ".join(st["delivery"]))


CART_ROWS_JS = r"""[...document.querySelectorAll('[class*="ProductWrapper__w"]')].map(r => ({
  cart_id: (r.querySelector('[id^="cart-item-"]')?.id || '').replace('cart-item-', ''),
  link: r.querySelector('a[href*="/item/"]')?.href || '',
  checked: !!r.querySelector('input[type=checkbox]')?.checked,
  lines: r.innerText.split('\n').map(s => s.trim()).filter(Boolean),
}))"""


def _open_cart(tab):
    tab.goto("https://aliexpress.ru/cart", "ali", wait_js="document.body.innerText.includes('Корзина')")
    time.sleep(1.5)


def _cart_text(tab):
    rows = tab.js(CART_ROWS_JS)
    if not rows:
        return "корзина AliExpress пуста"
    out = ["корзина AliExpress (✓ = выбран к оформлению)", "cart_id\t✓\tid товара\tшт\tцена\tназвание\tдоставка"]
    for r in rows:
        ln = r["lines"]
        price = next((x for x in ln if "₽" in x), "")
        qty = _row_qty(r) or ""
        deliv = next((x for x in ln if x.lower().startswith("доставка")), "")
        m = re.search(r"item/(?:\d+_)?(\d+)", r["link"])
        out.append(f"{r['cart_id']}\t{'✓' if r['checked'] else ''}\t{m.group(1) if m else ''}\t{qty}\t{price}\t{ln[0][:90] if ln else ''}\t{deliv}")
    body = [l.strip() for l in tab.js("document.body.innerText").splitlines() if l.strip()]
    i = next((k for k, l in enumerate(body) if l == "К оформлению"), None)
    if i:
        out.append("итого к оформлению: " + " · ".join(body[max(0, i - 4):i]))
    return "\n".join(out)


def cart():
    tab = _tab()
    try:
        _open_cart(tab)
        return _cart_text(tab)
    finally:
        tab.close()


def remove_from_cart(cart_id_or_item_id):
    """Removes one cart line. Keeps the other lines' ✓ selection as it was."""
    key = str(cart_id_or_item_id)
    tab = _tab()
    try:
        _open_cart(tab)
        rows = tab.js(CART_ROWS_JS)
        hit = _hits(rows, key)
        if not hit:
            return f"в корзине нет строки {key}\n" + _cart_text(tab)
        ids = [r["cart_id"] for r in hit]
        keep = [r["cart_id"] for r in rows if r["checked"] and r["cart_id"] not in ids]
        _fetch(tab, "/aer-jsonapi/v4/cart/hot/items/delete",
               {"ids": ids, "selection": keep, "selectAll": False, "currentPage": 1, "sortType": 2})
        _open_cart(tab)
        # the delete answer says nothing about what happened: the cart read again does
        left = [r["cart_id"] for r in (tab.js(CART_ROWS_JS) or []) if r["cart_id"] in ids]
        gone = len(ids) - len(left)
        head = (f"удалено строк: {gone}" if not left
                else f"⚠️ удалено строк: {gone} из {len(ids)}, остались: {', '.join(left)}")
        return head + "\n" + _cart_text(tab)
    finally:
        tab.close()


def _row_qty(r):
    """The pieces on a cart line: its last text line, the number in its counter."""
    ln = r["lines"]
    return int(ln[-1]) if ln and ln[-1].isdigit() else 0


def _hits(rows, key):
    """The cart lines of a cart_id or of an item id (all its variants)."""
    return [r for r in (rows or []) if r["cart_id"] == key or re.search(rf"item/(?:\d+_)?{key}\b", r["link"])]


def set_cart_quantity(cart_id_or_item_id, quantity):
    """quantity pieces on one cart line, by the cart page's own count request; 0 removes the line.
    Keeps the lines' ✓ selection as it was, as remove does."""
    if int(quantity) < 0:
        return "quantity — сколько штук оставить в строке, от 0 (0 убирает строку)"
    if not int(quantity):
        return remove_from_cart(cart_id_or_item_id)
    key = str(cart_id_or_item_id).strip()
    tab = _tab()
    try:
        _open_cart(tab)
        rows = tab.js(CART_ROWS_JS)
        hit = _hits(rows, key)
        if len(hit) != 1:
            return ("у товара несколько строк в корзине (варианты), укажи cart_id" if hit else f"в корзине нет строки {key}") + "\n" + _cart_text(tab)
        line = hit[0]
        if _row_qty(line) != int(quantity):
            _fetch(tab, "/aer-jsonapi/v4/cart/hot/items/quantity",
                   {"itemId": line["cart_id"], "quantity": int(quantity), "selection": [r["cart_id"] for r in rows if r["checked"]],
                    "selectAll": False, "currentPage": 1, "sortType": 2})
            _open_cart(tab)
        return _quantity_text(tab, line["cart_id"], int(quantity))
    finally:
        tab.close()


def _quantity_text(tab, cart_id, want):
    now = next((_row_qty(r) for r in tab.js(CART_ROWS_JS) if r["cart_id"] == cart_id), 0)
    head = f"в корзине {now} шт.: строка {cart_id}" if now == want else \
        f"⚠️ в корзине {now} шт., а не {want}: строка {cart_id} — AliExpress не подтвердил изменение"
    return head + "\n" + _cart_text(tab)
