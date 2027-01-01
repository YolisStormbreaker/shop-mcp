"""Лента (lenta.com): data the page itself fetches (capture.py), moved around with the site's own router.

The API (/api-gateway/v1) answers 400 to a plain fetch(): the site's interceptor adds the session token and
device headers. So we navigate inside the Angular app (pushState + popstate: no page load) and read the
responses its own requests get. For search the page's own POST /catalog/items is sent with our body (query,
sort, tag, page) through CDP Fetch — the headers stay the page's and are never read. Prices are in kopecks and
for the delivery store the site chose (Гипер Лента or Супер Лента zone of the user's address).
"""
import json
import math
import re
import time
import urllib.parse

from capture import capture
from cdp import site_tab
from shoplog import log

from .composition import nutrition_from_text
from .ids import NUMBER, first_group
from .limits import CAPPED

SITE = "https://lenta.com"
BLOCKED = "⚠️ Лента не отдала данные (проверка на бота или сайт не загрузился): shop-chrome show, открыть lenta.com, повторить."
NAV_JS = "history.pushState({}, '', %s); dispatchEvent(new PopStateEvent('popstate', {state: {}}))"
ITEMS = "*/api-gateway/v1/catalog/items"
SORT = {"popular": ("popular", "desc"), "price": ("price", "asc"), "price_desc": ("price", "desc"),
        "discount": ("sale", "desc"), "rating": ("rating", "desc")}
# Diet tags are categories at Лента (ids seen 2026-10-13), combined with the text query
DIET = {"без глютена": 221, "без лактозы": 13615, "вегетарианское": 13616, "веган": 13616, "фермерское": 13617,
        "много белка": 24940, "высокий белок": 24940, "диабетическое": 222, "халяль": 22305, "без сахара": 25612,
        "напитки без сахара": 25612, "шоколад без сахара": 17315, "хлеб без глютена": 25609}
ZONES_JS = """(() => { try { const s = JSON.parse(document.getElementById('ng-state').textContent);
  const m = Object.entries(s).find(([k]) => k.includes('/delivery/mode'));
  const d = m && (m[1].b || m[1].body || m[1]);
  return (d && d.zones || []).map(z => ({name: z.name, selected: z.isSelected, time: z.timeDisplay || z.time, min: z.minOrderAmount,
    prices: ((z.deliveryPrice || {}).b2c || []).map(p => [p.price, p.stage])})) } catch (e) { return [] } })()"""


def _tab():
    return site_tab("lenta.com", SITE + "/", "lenta", ready="!!document.querySelector('[ng-version]')")


def _nav(tab, path, patterns, rewrite=None, timeout=15):
    """Go to path inside the app and return the page's responses; the same path again would fetch nothing."""
    here = tab.js("location.pathname")
    if path.startswith("/search/") and here.startswith(path):
        # another query string fires the search (paging inside one query does not); the body is ours anyway
        path = path[:-1] + "%20/"
    elif path.startswith("/product/") and here.startswith("/product/") and here.rstrip("/").split("-")[-1] == path.rstrip("/").split("-")[-1]:
        tab.js(NAV_JS % json.dumps("/"))      # the same product id again fetches nothing: leave it first
        time.sleep(1.5)
    got = capture(tab, "lenta", None, patterns, timeout=timeout, rewrite=rewrite, js=NAV_JS % json.dumps(path))
    if len(got) < len(patterns):
        log.warning("lenta %s: got %s of %s", path, list(got), list(patterns))
    return got


def _rub(k):
    return round(k / 100, 2) if isinstance(k, (int, float)) else None


def _obj(d, key):
    return d.get(key) or {}


def _weighed(p):
    return _obj(p, "features").get("isWeight")


def _size(p):
    """A weighed item is sold in steps of its sale unit."""
    return f"{_obj(p, 'units').get('saleUnitQuantity', '')} кг" if _weighed(p) else _obj(p, "display").get("package") or ""


def _old(price, regular):
    return regular if regular and price and regular > price else None


def _listed(p):
    pr, rating = _obj(p, "prices"), _obj(p, "rating")
    price = _rub(pr.get("price"))
    return {"id": str(p.get("id")), "name": _obj(p, "display").get("name") or p.get("name", ""), "brand": "", "size": _size(p),
            "price": price, "old": _old(price, _rub(pr.get("priceRegular"))),
            "available": (p.get("count") or 0) > 0, "url": f"{SITE}/product/{p.get('slug') or 'x'}-{p.get('id')}/",
            "rating": rating.get("rate"), "reviews": rating.get("votes"), "ean": None,
            "_per_kg": _rub(pr.get("cost")) if _weighed(p) else None}


def _search(tab, query, sort, limit, offset, mc=None, cat=None):
    body = {"query": query, "filters": {"checkbox": [], "multicheckbox": mc or [], "range": []},
            "sort": {"type": SORT[sort][0], "order": SORT[sort][1]}, "limit": limit, "offset": offset}
    if cat:
        body["categoryId"] = cat
    got = _nav(tab, _search_path(query), {"s": ["re:/api-gateway/v1/catalog/items$"]}, rewrite=(ITEMS, lambda u: (u, json.dumps(body, ensure_ascii=False))))
    return got.get("s")


def _search_path(query):
    return "/search/" + urllib.parse.quote(query or "товары") + "/"     # a tag-only search runs on «товары»


def search(query, tag=None, sort="popular", page=1, limit=30):
    limit = min(limit, 40)
    tab = _tab()
    try:
        d, note = _tagged(tab, query, tag, sort, limit, (page - 1) * limit)
    finally:
        tab.close()
    if d is None:
        return BLOCKED
    return _found(d, note, query, page, limit)


def _tagged(tab, query, tag, sort, limit, offset):
    """The search's answer with the tag applied, and how it was applied."""
    cat = _diet(tag)
    d = _search(tab, query, cat=cat, sort=sort, limit=limit, offset=offset)
    if d is None or not tag:
        return d, ""
    if cat:
        return d, f"раздел Ленты «{next(k for k, v in DIET.items() if v == cat)}» + запрос «{query}»"
    hit = _facet(d, tag)
    if hit:     # a value of the search's own facets («Сахар: без добавления сахара», «Тип продукта: …»)
        f, v = hit
        return (_search(tab, query, mc=[{"key": f["key"], "valueIds": [v["id"]]}], sort=sort, limit=limit, offset=offset) or d,
                f"фильтр Ленты «{f['name']}: {v['value']}»")
    return (_search(tab, f"{query} {tag}", sort=sort, limit=limit, offset=offset) or d,
            f"тега «{tag}» у Ленты для этого запроса нет — искал «{query} {tag}» текстом")


def _diet(tag):
    key = (tag or "").strip().lower()
    return next((v for k, v in DIET.items() if k.lower() == key), None) if key else None


def _checkboxes(d):
    return _obj(d, "filters").get("multicheckbox") or []


def _facet(d, tag):
    key = (tag or "").strip().lower()
    return next(((f, v) for f in _checkboxes(d) for v in f.get("values") or []
                 if str(v.get("value", "")).strip().lower() == key), None)


def _found(d, note, query, page, limit):
    rows = [_listed(p) for p in d.get("items") or []]
    for r in rows:
        r.pop("_per_kg")      # a weighed item's price is for its sale step, which is its size
    total = d.get("total")
    if total and total > page * limit:
        note += ("\n" if note else "") + f"есть следующая страница: page={page + 1}"
    return {"items": rows, "total": total, "note": note.strip(), "facets": _facets(d),
            "url": SITE + _search_path(query)}


def _facets(d):
    facets = list(DIET) + [f"{f['name']}: " + " / ".join(str(v.get("value")) for v in f["values"][:6])
                           for f in _checkboxes(d) if f.get("key") not in ("brand", "rating") and f.get("values")]
    return facets[:40]


def _id(id_or_url):
    return first_group(id_or_url, "нужен id товара Ленты или ссылка https://lenta.com/product/<название>-<id>/", r"-(\d+)/?(?:\?|$)", NUMBER)


def product(id_or_url):
    pid = _id(id_or_url)
    tab = _tab()
    try:
        got = _nav(tab, f"/product/x-{pid}/", {"p": [f"re:/api-gateway/v1/catalog/items/{pid}(\\?|$)"]})
        zones = tab.js(ZONES_JS) or []
    finally:
        tab.close()
    c = got.get("p")
    if not c:
        c, zones = _rendered(pid, zones)
    if not c or not c.get("id"):
        return f"Лента: карточка {pid} не пришла (неверный id или проверка на бота)"
    return _card(c, zones)


def _rendered(pid, zones):
    """The app keeps a card it has shown and does not fetch it again: a full load has it server-rendered."""
    tab = _tab()
    try:
        tab.goto(f"{SITE}/product/x-{pid}/", "lenta", wait_js="!!document.getElementById('ng-state')")
        return tab.js(rf"""(() => {{ const s = JSON.parse(document.getElementById('ng-state').textContent);
            const m = Object.entries(s).find(([k]) => /\/catalog\/items\/{pid}($|[?|])/.test(k));
            return m ? (m[1].b || m[1].body || m[1]) : null }})()"""), zones or tab.js(ZONES_JS) or []
    finally:
        tab.close()


SKIP = {232, 233, 234, 238, 242, 84, 236}


def _value(attrs, i):
    return _obj(attrs, i).get("value") or ""


def _attributes(c):
    """(attributes by id, values by alias, «name: value» of those without a field of their own)"""
    attrs = {a.get("id"): a for a in c.get("attributes") or []}
    by_alias = {a.get("alias"): a.get("value") for a in c.get("attributes") or [] if a.get("alias")}
    return attrs, by_alias, [f"{a.get('name')}: {a.get('value')}" for i, a in attrs.items() if i not in SKIP and a.get("value")]


def _card(c, zones):
    attrs, by_alias, info = _attributes(c)
    p = _listed(c)
    per_kg = p.pop("_per_kg")
    p.update(brand=by_alias.get("brand") or "", photos=_photos(c), description=re.sub(r"<[^>]+>", " ", _value(attrs, 242)).strip(),
             composition=_value(attrs, 232) or by_alias.get("ingredients") or "",
             nutrition=nutrition_from_text(" ; ".join(str(_value(attrs, i)) for i in (233, 234))),   # the two are swapped on some cards
             composition_extra="; ".join(x for x in info if re.search(r"^(Сахар|Содержание|Веганское|Фермерская)", x)),
             extra=_extra(c, per_kg, zones, info))
    return p


def _extra(c, per_kg, zones, info):
    return [x for x in (_discount(c), per_kg and f"весовой товар: {per_kg} ₽/кг, шаг {_obj(c, 'units').get('saleUnitQuantity')} кг",
                        c.get("count") and f"в наличии до {c['count']} шт", _delivery(zones),
                        info and "характеристики: " + "; ".join(info), _reviews_line(c)) if x]


def _photos(c):
    return [u for u in (i.get("large") or i.get("original") for i in c.get("images") or []) if u]


def _discount(c):
    titles = [b.get("title") for b in _obj(c, "badges").get("discount") or [] if b.get("title")]
    return "скидка " + ", ".join(titles) if titles else ""


def _delivery(zones):
    """The zone the site chose for the user's address, or every zone when it chose none."""
    sel = [z for z in zones if z.get("selected")] or zones
    if not sel:
        return ""
    return "доставка: " + "; ".join(
        f"{z['name']} {z.get('time') or ''}, заказ от {z.get('min')} ₽, доставка " + ", ".join(f"{pr} ₽ от {st} ₽" for pr, st in z.get("prices") or [])
        for z in sel)


def _reviews_line(c):
    revs = [r for r in c.get("reviews") or [] if r.get("text")]
    if not revs:
        return ""
    return f"отзывы (первые {len(revs)}, ещё — grocery_reviews): " + " | ".join(
        f"{r.get('rating')}★ {' '.join(r['text'].split())[:200]}" for r in revs)


def reviews(id_or_url, sort="useful", with_media=False, page=1, limit=5):
    """The first five reviews come with the card; the site pages them by five: no sorting, photos or paging."""
    asked = [w for w, on in (("sort", sort != "useful"), ("with_media", bool(with_media)), ("page", page != 1)) if on]
    if asked:
        return (f"Лента отдаёт с карточкой только 5 последних отзывов: {', '.join(asked)} не поддерживаются "
                "(sort — только useful, with_media и page — нет); вызови grocery_reviews без них")
    p = product(id_or_url)
    if isinstance(p, str):
        return p
    line = next((x for x in p.get("extra") or [] if x.startswith("отзывы")), "")
    return (f"Лента · {p['name']}: рейтинг {p.get('rating') or '—'} ({p.get('reviews') or 0} оценок)\n"
            "Лента отдаёт с карточкой 5 последних отзывов; фото в отзывах у Ленты нет\n" + (line or "(отзывов нет)"))


# Cart and favorites: the legacy cart API signs its body with the session token, so we press the page's own
# buttons (element.click() works in the hidden tab) on a fully loaded product page and read the site's answers.
DEC = "[...document.querySelectorAll('button[automation-id=goods-card-delete-btn]')].find(b => !b.closest('lu-product-card, lu-sidebar-cart-item'))"
INC = "[...document.querySelectorAll('button[automation-id=goods-card-add-btn]')].find(b => !b.closest('lu-product-card, lu-sidebar-cart-item'))"
ADD = "document.querySelector('div.add-to-cart button.lui-button')"
HEART = "document.querySelector('button.product-page-favorite-btn')"
UNCHECKED = "{}: Лента не отдала корзину, и не видно, что получилось — проверь grocery_cart, прежде чем повторять"
CARD_JS = r"""(pid => { try { const s = JSON.parse(document.getElementById('ng-state').textContent);
  const m = Object.entries(s).find(([k]) => new RegExp('/catalog/items/' + pid + '($|[?|])').test(k));
  const c = m && (m[1].b || m[1].body || m[1]); return c ? {name: (c.display || {}).name || c.name, fav: !!(c.features || {}).isFavorite, count: c.count} : null } catch (e) { return null } })"""


def _goods(cart_lookup):
    cl = (((cart_lookup or {}).get("Body") or {}).get("CartList") or [{}])[0]
    # the cart writes some ids with a leading zero («052602» for 52602)
    return {str(g.get("GoodsItemId")).lstrip("0") or "0": g for g in cl.get("Goods") or []}, cl


def _lookup(got):
    """_goods of the page's cartLookup; None when it did not come, which is not an empty cart."""
    return None if got.get("c") is None else _goods(got["c"])


def _load(tab, pid):
    """Full load of the product page: the cart (cartLookup, sent on every load) and the card from ng-state."""
    got = capture(tab, "lenta", f"{SITE}/product/x-{pid}/", {"c": ["/api/rest/cartLookup"]}, timeout=20)
    time.sleep(1.5)
    return _lookup(got), tab.js(f"{CARD_JS}({json.dumps(pid)})")


def _press(tab, js, what="m", url="/api/rest/cartItemModify"):
    return capture(tab, "lenta", None, {what: [url]}, timeout=10, js=f"({js}).click()").get(what)


def _presses(tab, buttons):
    """Press each of buttons in turn, up to the first one that is not on the page; how many were pressed."""
    for i, b in enumerate(buttons):
        if not tab.js(f"!!({b})"):
            return i
        _press(tab, b)
        time.sleep(0.8)
    return len(buttons)


def _quantity(goods, pid):
    return float((goods.get(pid) or {}).get("Quantity") or 0)


def cart():
    tab = _tab()
    try:
        got = capture(tab, "lenta", SITE + "/", {"c": ["/api/rest/cartLookup"]}, timeout=20)
    finally:
        tab.close()
    lookup = _lookup(got)
    if lookup is None:
        return BLOCKED
    goods, cl = lookup
    if not goods:
        return "корзина Ленты пуста"
    rows = [f"{i}\t{g.get('Quantity')}\t{g.get('Price')}\t{g.get('PriceTotal') or ''}\t{g.get('Name') or ''}" for i, g in goods.items()]
    return (f"корзина Ленты: позиций {cl.get('PositionsCount')}, итого {cl.get('TotalCost')} ₽"
            + (f", доставка {cl.get('DeliveryPrice')} ₽" if cl.get("DeliveryPrice") is not None else "")
            + "\nid\tшт\tцена ₽\tсумма ₽\tназвание\n" + "\n".join(rows))


def add_to_cart(id_or_url, quantity=1):
    if int(quantity) < 1:
        return "quantity — сколько штук положить в корзину, от 1"
    pid = _id(id_or_url)
    tab = _tab()
    try:
        lookup, card = _load(tab, pid)
        if not card:
            return f"Лента: товар {pid} не открылся"
        if lookup is None:
            return BLOCKED
        have = _quantity(lookup[0], pid)
        n = min(int(quantity), 30)      # 0 or less: the first button alone
        pressed = _presses(tab, [INC if have else ADD] + [INC] * (n - 1))
        if not pressed:
            return f"Лента: кнопки «{'+' if have else 'В корзину'}» на странице {card['name']} нет (нет в наличии?)"
        lookup, _ = _load(tab, pid)
    finally:
        tab.close()
    return _added(card["name"], lookup, pid, have) + (f"\nнажато {pressed} из {n}: потом кнопки «+» на странице не стало (больше нет в наличии?)"
                                                      if pressed < n else "")


def _added(name, lookup, pid, have):
    if lookup is None:
        return UNCHECKED.format(name)
    if _quantity(lookup[0], pid) <= have:
        return f"Лента не положила {name} в корзину"
    return _line(name, lookup, pid)


def _line(name, lookup, pid):
    goods, cl = lookup
    g = goods[pid]
    return f"в корзине Ленты: {name} — {g.get('Quantity')} шт × {g.get('Price')} ₽; итого корзины {cl.get('TotalCost')} ₽"


def remove_from_cart(id_or_url):
    pid = _id(id_or_url)
    got = _set(pid, 0)
    if isinstance(got, str):
        return got
    name, lookup, _ = got
    return f"не удалось убрать {name} из корзины Ленты" if pid in lookup[0] else f"убрано из корзины Ленты: {name}"


def set_cart_quantity(id_or_url, quantity):
    """quantity is the line's count as grocery_cart shows it: Лента's own Quantity, which for a weighed line is its
    weight (0.5 for half a kilo). The difference is pressed one unit a press, rounded up (0.5 -> 2 is two «+»), and
    the reply says what the cart then holds."""
    if quantity < 0:
        return "quantity — сколько штук оставить в строке, от 0 (0 убирает строку)"
    pid = _id(id_or_url)
    got = _set(pid, quantity)
    if isinstance(got, str):
        return got
    name, lookup, why = got
    now = _quantity(lookup[0], pid)
    if now != quantity:
        return f"⚠️ в корзине {now:g} шт., а не {quantity:g}: {name} — {why}"
    return _line(name, lookup, pid) if now else f"убрано из корзины Ленты: {name}"


GONE = {DEC: "кнопки «−» на странице не стало", INC: "кнопки «+» на странице не стало (больше нет в наличии?)"}


def _set(pid, quantity):
    """Press «−» or «+» on the product page by the difference between the cart's count and quantity, at most 30 times:
    (name, the cart then, why it may not hold quantity), or the reply when there was nothing to press."""
    tab = _tab()
    try:
        lookup, card = _load(tab, pid)
        name = (card or {}).get("name") or pid
        if lookup is None:
            return BLOCKED
        have = _quantity(lookup[0], pid)
        if not have:
            return f"{name} в корзине Ленты нет"
        # shortcut: «−» and «+» are taken to move one unit, as remove_from_cart always did; a weighed line whose button
        # moves its sale step (0.5 kg) ends elsewhere and the reply shows it — read units.saleUnitQuantity once seen live
        buttons = [DEC if quantity < have else INC] * min(math.ceil(abs(quantity - have)), 30)
        pressed = _presses(tab, buttons)      # «−» at one unit removes the line
        if buttons:
            lookup, _ = _load(tab, pid)
    finally:
        tab.close()
    if lookup is None:
        return UNCHECKED.format(name)
    return name, lookup, _why(buttons, pressed, abs(quantity - have))


def _why(buttons, pressed, diff):
    """The page took the button away, 30 presses were not enough, or the site did not say."""
    if pressed < len(buttons):
        return GONE[buttons[0]]
    return CAPPED if diff > 30 else "Лента не подтвердила изменение"


def _favorite_ids(tab):
    """The user's favorites, from the list page's own request on a full load (moving there inside the app
    fetched nothing more than once; the card's isFavorite in the server-rendered page lags behind: it still
    said false right after an add, 2026-10-13)."""
    return capture(tab, "lenta", SITE + "/my-account/favorites/", {"f": ["re:/catalog/items/favorites$"]}, timeout=20).get("f")


def favorites():
    tab = _tab()
    try:
        d = _favorite_ids(tab)
    finally:
        tab.close()
    if d is None:
        return "Лента не отдала избранное"
    rows = [_listed(p) for p in d.get("items") or []]
    if not rows:
        return "избранное Ленты пусто"
    return f"избранное Ленты ({d.get('total')})\nid\tцена ₽\tналичие\tназвание\n" + "\n".join(
        f"{r['id']}\t{r['price']}\t{'' if r['available'] else 'нет в наличии'}\t{r['name']}" for r in rows)


def favorite(id_or_url, remove=False):
    pid = _id(id_or_url)
    tab = _tab()
    try:
        d = _favorite_ids(tab)
        if d is None:
            return "Лента не отдала избранное"
        _, card = _load(tab, pid)
        if not card:
            return f"Лента: товар {pid} не открылся"
        return _heart(tab, card["name"], any(str(p.get("id")) == pid for p in d.get("items") or []), remove)
    finally:
        tab.close()


def _heart(tab, name, now, remove):
    """Press the card's heart, now: the product is in favorites; what to say."""
    if now != remove:      # already as asked
        return f"{name} {'уже в избранном' if now else 'и так не в избранном'} Ленты"
    r = _press(tab, HEART, "f", "/catalog/items/favorites/" + ("delete" if remove else "add"))
    if not (r or {}).get("result"):
        return "Лента не изменила избранное"
    return f"{'убрано из избранного' if remove else 'в избранном'} Ленты: {name}"
