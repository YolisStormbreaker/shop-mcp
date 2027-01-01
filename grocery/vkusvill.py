"""ВкусВилл (vkusvill.ru): the store's public catalog API for search and cards, the user's tab for the rest.

VkusVill runs a public MCP server (https://mcp.vkusvill.ru/mcp, stateless JSON-RPC, no auth for the catalog,
60 calls a minute). It is the only place with sugar («в том числе сахара», even added sugar) and its prices
matched the logged-in site in every sample (2026-10-13), so search and cards come from it over plain HTTPS —
shop-mcp calls it itself, no MCP connector to install. Stock at the user's address, reviews, cart and favorites
are the site's, read in the logged-in tab (cookies), with the site's own buttons for the cart.
"""
import json
import math
import re
import time
import urllib.parse
import urllib.request

import pace
from cdp import site_tab
from shoplog import log

from .composition import nutrition_from_text
from .ids import NUMBER, first_group
from .limits import CAPPED

MCP = "https://mcp.vkusvill.ru/mcp"
SITE = "https://vkusvill.ru"
SORT = {"popular": "popularity", "price": "price_asc", "price_desc": "price_desc", "rating": "rating", "discount": "popularity"}
# site filters of the search page (F[DEF_n]); the rest of the diet tags are category facets, searched as text
DEF = {"веган": 5, "без добавленного сахара": 6, "без сахара": 6, "только вкусвилл": 3}


def _mcp(tool, args):
    pace.acquire("vkusvill")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}}).encode()
    # its anti-bot answers 403 to the default «Python-urllib» agent (any other name passes, 2026-10-13)
    req = urllib.request.Request(MCP, data=body, headers={"Content-Type": "application/json", "User-Agent": "shop-mcp/1.0",
                                                          "MCP-Protocol-Version": "2025-03-26",
                                                          "Accept": "application/json, text/event-stream"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode()
    except urllib.error.HTTPError as e:
        if e.code == 429:                            # 60 calls a minute: stop everyone instead of retrying into it
            raise pace.blocked("vkusvill", "throttle", f"HTTP 429 от API ВкусВилла (просит паузу {e.headers.get('X-RateLimit-Reset') or '?'} с)") from e
        body = _body(e)
        log.warning("vkusvill MCP %s: HTTP %s %s", tool, e.code, body)
        raise RuntimeError(f"ВкусВилл API: HTTP {e.code}" + (f": {body}" if body else "")) from e
    if raw.startswith("event:") or "\ndata:" in raw:    # an SSE answer: take its data line
        raw = next(l[5:] for l in raw.splitlines() if l.startswith("data:"))
    d = json.loads(raw)
    res = json.loads(d["result"]["content"][0]["text"])
    if not res.get("ok"):
        raise RuntimeError(f"ВкусВилл API: {res.get('error')}")
    return res["data"]


def _body(e, limit=300):
    """The start of an HTTPError's response body, whitespace-collapsed, for the message and the log."""
    try:
        raw = e.read()
    except Exception:
        return ""
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw or "")
    return " ".join(text.split())[:limit]


def _clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", (s or "").replace("&nbsp;", " ").replace("&quot;", '"'))).strip()


def _size(p):
    w = p.get("weight") or {}
    if w.get("value"):
        v = float(w["value"])
        return f"{v:g} {w.get('unit')}" if w.get("unit") != "кг" or v >= 1 else f"{v * 1000:g} г"
    return "1 кг" if p.get("unit") == "кг" else ""      # sold by weight: the price is per kilogram


def _listed(p):
    pr, rt = p.get("price") or {}, p.get("rating") or {}
    return {"id": str(p["id"]), "name": _clean(p.get("name")), "brand": p.get("brand") or "", "size": _size(p),
            "price": pr.get("current"), "old": pr.get("old"), "available": True,
            "url": p.get("url") or f"{SITE}/goods/{p.get('slug', 'x')}-{p['id']}/",
            "rating": rt.get("average") and round(rt["average"], 2), "reviews": rt.get("count"), "ean": None}


def _tab():
    return site_tab("vkusvill.ru", SITE + "/", "vkusvill")


# Stock is per delivery address and only in the logged-in site's HTML; fetched in the tab, parsed there.
STOCK_JS = r"""(async (url) => {
  const html = await (await fetch(url, {credentials: 'include'})).text();
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const t = s => (s || '').replace(/\s+/g, ' ').trim();
  const cards = [...doc.querySelectorAll('.ProductCard[data-id]')].map(c => [c.dataset.id, t(c.querySelector('.ProductCard__Rest')?.textContent),
    +(c.querySelector('.js-delivery__basket--add')?.dataset.max ?? -1)]);
  const one = doc.querySelector('.ProductLkRest');
  return {cards, rest: one ? t(one.textContent) : null, max: +(doc.querySelector('.Product__buy .js-delivery__basket--add, .js-delivery__basket--add')?.dataset.max ?? -1),
          delivery: t(doc.querySelector('.HeaderATDToggler._type .HeaderATDToggler__TextInner')?.textContent), authed: doc.querySelector('#bx-user-authed')?.value === 'Y'};
})"""


def _site(url):
    try:
        tab = _tab()
    except Exception as e:
        log.warning("vkusvill tab: %s", e)
        return None
    try:
        pace.acquire("vkusvill")
        return tab.js(f"{STOCK_JS}({json.dumps(url)})", timeout=40)
    except pace.Refused:
        raise
    except Exception as e:
        log.warning("vkusvill site %s: %s", url, e)
        return None
    finally:
        tab.close()


def _gone(rest, mx):
    return mx == 0 or bool(re.search(r"не остал|нет в наличии|закончил", rest or "", re.I))


FACETS = list(DEF) + ["без глютена", "без лактозы", "мало жира", "много белка"]
SITE_SORT = {"price": "cat_search__CATALOG_3", "price_desc": "cat_search__CATALOG_10", "rating": "cat_search__CATALOG_5"}


def _search_url(q):
    return SITE + "/search/?" + urllib.parse.urlencode(q)


def search(query, tag=None, sort="popular", page=1, limit=30):
    if tag and tag.lower() in DEF:
        return _filtered(query, tag, sort, page, limit)
    note = ""
    if tag:
        note = f"«{tag}» — фильтр разделов сайта, а не поиска: искал «{query} {tag}» текстом"
        query = f"{query} {tag}".strip()
    items, total = _found(query, sort, page, limit)
    url = _search_url({"type": "products", "q": query})
    # stock at the user's address: one look at the site's own search page (first 24 hits)
    if _restock(items, _site(url)):
        note += ("\n" if note else "") + "наличие — для адреса пользователя (по первым 24 товарам сайта)"
    return {"items": items[:limit], "total": total, "note": note.strip(), "facets": list(FACETS), "url": url}


def _found(query, sort, page, limit):
    """The catalog API's hits for this page of `limit` (it gives 10 a call) and its total."""
    n = math.ceil(min(limit, 40) / 10)
    items, total = [], None
    for pg in range((page - 1) * n + 1, page * n + 1):
        d = _mcp("vkusvill_products_search", {"q": query, "page": pg, "limit": 10, "sort": SORT[sort], "vvonly": 0})
        items += [_listed(p) for p in d.get("items") or []]
        meta = d.get("meta") or {}
        total = meta.get("total")
        if not meta.get("has_more"):
            break
    if sort == "discount":
        items.sort(key=lambda x: (x["price"] or 0) / (x["old"] or x["price"] or 1))
    return items, total


def _restock(items, st):
    """Marks the items the site's search page shows as gone; False when the page did not load."""
    if not st:
        return False
    rest = {i: (r, m) for i, r, m in st["cards"]}
    for x in items:
        if x["id"] in rest:
            x["available"] = not _gone(*rest[x["id"]])
    return True


def _filtered(query, tag, sort, page, limit):
    # a site filter: the site's own search page (24 per page), with stock for the user's address
    q = {"type": "products", "q": query, f"F[DEF_{DEF[tag.lower()]}]": 1, "sf4": "Y", "sort": SITE_SORT.get(sort, "cat_search__CATALOG_15")}
    if page > 1:
        q.update(rf4="Y", PAGEN_1=page)
    url = _search_url(q)
    tab = _tab()
    try:
        pace.acquire("vkusvill")
        cards = tab.js(f"""(async (url) => {{ const doc = new DOMParser().parseFromString(await (await fetch(url, {{credentials: 'include'}})).text(), 'text/html');
          const t = s => (s || '').replace(/\\s+/g, ' ').trim();
          return [...doc.querySelectorAll('.ProductCard[data-id]')].map(c => ({{id: c.dataset.id, name: t(c.querySelector('.js-product-v-tizer__title-text')?.textContent),
            size: t(c.querySelector('.ProductCard__linkWeight')?.textContent), price: +t(c.querySelector('.js-datalayer-catalog-list-price')?.textContent).replace(/[^\\d.]/g, ''),
            old: +t(c.querySelector('.js-datalayer-catalog-list-price-old')?.textContent).replace(/[^\\d.]/g, ''), rest: t(c.querySelector('.ProductCard__Rest')?.textContent),
            max: +(c.querySelector('.js-delivery__basket--add')?.dataset.max ?? -1), rating: t(c.querySelector('.ProductCard__ratingText')?.textContent),
            href: c.querySelector('a[href*="/goods/"]')?.getAttribute('href') || ''}})) }})({json.dumps(url)})""", timeout=40) or []
    finally:
        tab.close()
    return {"items": [_site_card(c) for c in cards][:limit], "total": None,
            "note": f"фильтр ВкусВилла «{tag}», наличие — для адреса пользователя", "facets": list(FACETS), "url": url}


def _site_card(c):
    """One card of the site's search page, as the catalog API's hits are listed."""
    return {"id": c["id"], "name": c["name"], "brand": "", "size": c["size"], "price": c["price"] or None,
            "old": c["old"] if c["old"] and c["old"] > (c["price"] or 0) else None, "available": not _gone(c["rest"], c["max"]),
            "url": SITE + c["href"] if c["href"].startswith("/") else c["href"], "rating": c["rating"] or None, "reviews": None, "ean": None}


def _id(id_or_url):
    return first_group(id_or_url, "нужен id товара ВкусВилла или ссылка https://vkusvill.ru/goods/<название>-<id>/", r"-(\d+)/?(?:\?|$)", NUMBER)


def product(id_or_url):
    d = _mcp("vkusvill_product_details", {"id": int(_id(id_or_url))})
    p = _listed(d)
    return _card(p, d, _site(p["url"]))


def _card(p, d, st):
    props = {_clean(x.get("name")): x.get("value") or "" for x in d.get("properties") or []}
    parts, nut_raw = _compositions(_prop(props, "Состав")), _prop(props, "Пищевая")
    if st:
        p["available"] = not _gone(st.get("rest"), st.get("max"))
    p.update(photos=[i.get("large") for i in d.get("images") or [] if i.get("large")], description=_clean(d.get("description")),
             composition=parts[0] if parts else "", nutrition=nutrition_from_text(_clean(nut_raw)),
             composition_extra=_clean(nut_raw) if "сахар" in nut_raw.lower() else "",
             extra=[x for x in (_discount(d), _stock(st), _suppliers(parts), *_facts(props)) if x])
    return p


def _prop(props, name):
    return next((v for k, v in props.items() if k.startswith(name)), "")


def _compositions(raw):
    # «<Supplier>:<text>;<br>[<Supplier2>:…]» — one composition per supplier
    return [re.sub(r"^[^:]{2,80}?:", "", _clean(x), count=1).strip(" ;") for x in re.split(r"<br\s*/?>", raw) if _clean(x)]


def _suppliers(parts):
    """The card keeps the first supplier's composition and mentions the others."""
    return len(parts) > 1 and f"поставщиков {len(parts)}, у остальных состав: " + " || ".join(parts[1:])[:600]


def _discount(d):
    pr = d.get("price") or {}
    if not (pr.get("discount_info") or pr.get("discount_percent")):
        return ""
    pct = pr.get("discount_percent")
    return f"скидка {f'{pct}% ' if pct else ''}{_clean(pr.get('discount_info'))}".strip()


def _stock(st):
    return st and "на адрес пользователя: " + (st.get("rest") or "наличие не указано") + (f"; доставка: {st['delivery']}" if st.get("delivery") else "")


FACTS = ("Аллергены по производителям", "Срок годности", "Страна производства", "Изготовитель")


def _facts(props):
    return [f"{k}: {_clean(v)[:200]}" for k in FACTS if (v := _prop(props, k))]


REVIEW_SORTS = {"useful": "pr__likes_max", "new": "pr__comment_new", "high": "pr__rating_max", "low": "pr__rating_min"}
REVIEWS_JS = r"""(async (url) => {
  const r = await (await fetch(url, {headers: {'X-Requested-With': 'XMLHttpRequest'}, credentials: 'include'})).json();
  const doc = new DOMParser().parseFromString(r.html || '', 'text/html');
  const t = s => (s || '').replace(/\s+/g, ' ').trim();
  return {more: !!doc.querySelector('.js-product-api-reviews-load-more'), items: [...doc.querySelectorAll('.ReviewsApiCat4ListItem')].map(e => ({
    rate: t(e.querySelector('.ReviewsApiCat4ListItemRate')?.textContent) || (e.querySelector('[class*=Rate] [class*=_active], [class*=Rate] ._full')?.parentElement?.querySelectorAll('._active, ._full').length || ''),
    date: t(e.querySelector('[class*=CardDate]')?.textContent).split('·')[0].trim(), text: t(e.querySelector('.js-product-api-review-body')?.textContent),
    likes: t(e.querySelector('.js-product-api-reviews-like-count')?.textContent)}))};
})"""


def reviews(id_or_url, sort="useful", with_media=False, page=1, limit=10):
    if sort not in REVIEW_SORTS:
        return f"sort: одно из {', '.join(REVIEW_SORTS)}"
    pid = _id(id_or_url)
    url = SITE + "/ajax/product_comments/from_api/comments_load_page_v3.php?" + urllib.parse.urlencode(
        {"id": pid, "sort": REVIEW_SORTS[sort], "brand": "", "filter": 0, "page": page, "isInited": "N" if page == 1 else "Y"})
    tab = _tab()
    try:
        pace.acquire("vkusvill")
        d = tab.js(f"{REVIEWS_JS}({json.dumps(url)})", timeout=40) or {}
    finally:
        tab.close()
    p = _listed(_mcp("vkusvill_product_details", {"id": int(pid)}))
    rows = [f"{x['date']}\t{x['rate']}\t{x['likes']}\t{x['text']}" for x in d.get("items") or []]
    return (f"ВкусВилл · {p['name']}: рейтинг {p['rating'] or '—'} ({p['reviews'] or 0} оценок)\n"
            f"страница {page} по 10, сортировка {sort}; фото в отзывах ВкусВилла нет" + ("; есть ещё: page=" + str(page + 1) if d.get("more") else "")
            + "\nдата\t★\tполезно\tтекст\n" + ("\n".join(rows) if rows else "(отзывов нет)"))


# Cart: read by the site's dropdown endpoint; changed by the site's own buttons (element.click() works in the hidden tab).
CART_JS = r"""(async () => {
  const r = await (await fetch('/ajax/dropdown_basket.php?isInited=N', {headers: {'X-Requested-With': 'XMLHttpRequest'}, credentials: 'include'})).json();
  const m = (r.html || '').match(/basketPageData\s*=\s*JSON\.parse\('([\s\S]*?)'\)/);
  if (!m) return {basket: {}};
  const d = JSON.parse(Function("return '" + m[1] + "'")());
  return {basket: Object.fromEntries(Object.values(d.basket || {}).map(i => [String(i.PRODUCT_ID), {q: +i.Q, price: +i.PRICE, total: +i.TOTAL, name: i.NAME, unit: i.UNIT, can: i.CAN_BUY, max: +i.MAX_Q}])),
          totals: d.totals || {}};
})()"""


def _cart(tab):
    pace.acquire("vkusvill")
    return tab.js(CART_JS, timeout=40) or {"basket": {}}


def cart():
    tab = _tab()
    try:
        c = _cart(tab)
    finally:
        tab.close()
    return _cart_text(c["basket"])


def _cart_text(basket):
    if not basket:
        return "корзина ВкусВилла пуста"
    return ("корзина ВкусВилла\nid\tкол-во\tцена ₽\tсумма ₽\tназвание\n"
            + "\n".join(f"{i}\t{x['q']:g} {x['unit'] or ''}\t{x['price']}\t{x['total']}\t{x['name']}{'' if x['can'] in (True, 'Y', 'true') else ' — нельзя купить'}"
                        for i, x in basket.items()))


def _q(tab, pid):
    return (_cart(tab)["basket"].get(str(pid)) or {}).get("q") or 0


def _el(sel):
    return f"document.querySelector({json.dumps(sel)})"


def _click(tab, el, pid, before):
    """Click the element the JS expression el gives and wait (up to 7 s) until the cart shows a new quantity; False when
    there is no such element."""
    pace.acquire("vkusvill")               # the click is a cart write, the read-back is another request
    if not tab.js(f"(() => {{ const b = {el}; if (!b) return false; b.click(); return true }})()"):
        return False
    for _ in range(14):
        time.sleep(0.5)
        if _q(tab, pid) != before:
            break
    return True


def _add_buttons(pid, start, quantity):
    """The elements to click for quantity (1..30, one for less than 1): the product's add button when it is not in the cart yet, its «+» for
    the rest."""
    add = f".js-delivery__basket--add[data-id='{pid}'], .js-delivery__basket--add[data-xmlid='{pid}']"
    # «+» has no data of its own: it sits next to the product's add button, in the same CartButton block
    plus = f"({_el(add)}?.closest('.CartButton, [class*=CartButton]:not([class*=CartButton__])') || document).querySelector('.Q_Up')"
    return ([plus] if start else [_el(add)]) + [plus] * (min(int(quantity), 30) - 1)


def _minus(pid):
    return _el(f".js-delivery__basket--row[data-product-id='{pid}'] .Q_Down")


def _open(tab, pid, more):
    """The product page, where add_to_cart's buttons are, for more pieces; the cart page, with the line's «−», for fewer."""
    if more:
        tab.goto(f"{SITE}/goods/x-{pid}/", "vkusvill", wait_js="!!document.querySelector('.js-delivery__basket--add')")
    else:
        tab.goto(f"{SITE}/cart/", "vkusvill", wait_js="document.readyState === 'complete'")
    time.sleep(1.5)


def _press(tab, pid, els):
    """Click els in turn, each waiting for the cart to change; stop at one that is missing or changes nothing."""
    q = _q(tab, pid)
    for el in els:
        if not _click(tab, el, pid, q):
            return
        q, before = _q(tab, pid), q
        if q == before:
            return


def add_to_cart(id_or_url, quantity=1):
    if int(quantity) < 1:
        return "quantity — сколько штук положить в корзину, от 1"
    pid = _id(id_or_url)
    tab = _tab()
    try:
        _open(tab, pid, True)
        name = tab.js("document.querySelector('h1')?.innerText || ''")
        start = _q(tab, pid)
        _press(tab, pid, _add_buttons(pid, start, quantity))
        n = _q(tab, pid)
    finally:
        tab.close()
    if n <= start:
        return f"ВкусВилл не положил «{name}» в корзину (нет в наличии на адрес пользователя?)"
    return f"в корзине ВкусВилла: {name} — {n:g}"


def set_cart_quantity(id_or_url, quantity):
    if int(quantity) < 0:
        return "quantity — сколько штук оставить в строке, от 0 (0 убирает строку)"
    if not int(quantity):
        return remove_from_cart(id_or_url)
    pid, want = _id(id_or_url), int(quantity)
    tab = _tab()
    try:
        line = _cart(tab)["basket"].get(pid) or {}
        if not line.get("q"):
            return f"товара {pid} в корзине ВкусВилла нет"
        after = _set(tab, pid, line["q"], want)
    finally:
        tab.close()
    return _set_text(line["name"], line["q"], after, want)


def _set(tab, pid, q, want):
    """The cart's line after the presses from q pieces to want: «+» as add_to_cart presses it, or the cart row's «−»
    (it removes nothing here, so there is no undo window to wait out); 30 presses at most."""
    els = _add_buttons(pid, q, want - q) if want > q else [_minus(pid)] * min(int(q - want), 30)
    if els:
        _open(tab, pid, want > q)
        _press(tab, pid, els)
    return _cart(tab)["basket"].get(pid) or {}


def _set_text(name, start, line, want):
    now = line.get("q") or 0
    if now == want:
        return f"в корзине ВкусВилла: {name} — {now:g}"
    return f"⚠️ в корзине {now:g} шт., а не {want}: {name} — {_short(line, start, now, want)}"


def _short(line, start, now, want):
    """Why the line holds now pieces, not want: the site's stock at the user's address, the 30 presses of a call, or the
    site did not take the change."""
    mx = line.get("max")
    if mx and want > now >= mx:
        return f"на адрес пользователя есть только {mx:g} шт."
    if abs(want - start) > 30:
        return CAPPED
    return "ВкусВилл не подтвердил изменение"


def remove_from_cart(id_or_url):
    pid = _id(id_or_url)
    tab = _tab()
    try:
        _open(tab, pid, False)
        minus = _minus(pid)
        pressed = 0
        while pressed < 40:
            q = _q(tab, pid)
            if not q or not _click(tab, minus, pid, q):
                break
            pressed += 1
        time.sleep(5)                    # the site removes a line 4 s after its last «−» (undo window)
        left = _q(tab, pid)
    finally:
        tab.close()
    if left:
        return f"не удалось убрать товар {pid} из корзины ВкусВилла"
    return f"убрано из корзины ВкусВилла: {pid}" if pressed else f"товара {pid} в корзине ВкусВилла нет"


FAV_JS = r"""(async () => {
  const doc = new DOMParser().parseFromString(await (await fetch('/favorites/?tab=products', {credentials: 'include'})).text(), 'text/html');
  const t = s => (s || '').replace(/\s+/g, ' ').trim();
  return [...doc.querySelectorAll('.ProductCard[data-id]')].map(c => ({id: c.dataset.id, name: t(c.querySelector('.js-product-v-tizer__title-text')?.textContent),
    price: t(c.querySelector('.js-datalayer-catalog-list-price')?.textContent), rest: t(c.querySelector('.ProductCard__Rest')?.textContent)}));
})()"""


def favorites():
    tab = _tab()
    try:
        pace.acquire("vkusvill")
        items = tab.js(FAV_JS, timeout=40) or []
    finally:
        tab.close()
    if not items:
        return "избранное ВкусВилла пусто"
    return "избранное ВкусВилла\nid\tцена ₽\tналичие\tназвание\n" + "\n".join(f"{x['id']}\t{x['price']}\t{x['rest']}\t{x['name']}" for x in items)


def favorite(id_or_url, remove=False):
    """The site's own favorites call (a cookie-session form POST without a token) — the same the heart button sends."""
    pid = _id(id_or_url)
    tab = _tab()
    try:
        pace.acquire("vkusvill")             # the change, then separately the list read back
        r = tab.js(_favorite_js(pid, remove))
        pace.acquire("vkusvill")
        ids = [x["id"] for x in tab.js(FAV_JS, timeout=40) or []]
    finally:
        tab.close()
    if (pid in ids) == remove:
        log.warning("vkusvill favorite %s %s: %s", pid, remove, r)
        return "ВкусВилл не изменил избранное"
    return f"{'убрано из избранного' if remove else 'в избранном'} ВкусВилла: {pid}"


def _favorite_js(pid, remove):
    return f"""fetch('/ajax/favorites/add-remove.php', {{method: 'POST', credentials: 'include',
            headers: {{'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}},
            body: new URLSearchParams({{id: {json.dumps(pid)}, xmlid: {json.dumps(pid)}, command: {json.dumps('remove' if remove else 'add')}, notNeedHtml: 'false'}})}})
            .then(async r => ({{s: r.status, b: (await r.text()).slice(0, 300)}}))"""
