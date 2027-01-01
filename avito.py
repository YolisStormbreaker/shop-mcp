"""Avito: search and item details, read-only."""
import json
import re
import time
import urllib.parse

import pace
from cdp import tab_for
from shoplog import dump, log

SORT = {"default": None, "date": "104", "price": "1", "price_desc": "2"}

LIST_JS = r"""
(() => {
  const nb = s => String(s == null ? '' : s).replace(/&nbsp;/g, ' ').replace(/\u00a0/g, ' ');
  const t = s => nb(s).replace(/\s+/g, ' ').trim();
  const num = s => { const m = String(s == null ? '' : s).match(/\d[\d ]*/); return m ? m[0].replace(/\D/g, '') : ''; };
  const ru = s => { const m = String(s == null ? '' : s).replace(',', '.').match(/-?\d+(?:\.\d+)?/); return m ? (+m[0]).toFixed(1).replace('.', ',') : ''; };
  const blocked = /Доступ ограничен|проблема с IP|captcha/i.test(document.title + ' ' + (document.body?.innerText || '').slice(0, 600));
  // Services search is a buyer-pages-mfe page: the cards also ship their full server state. Goods search has no
  // such script, so every field below falls back to the card's DOM.
  const hd = {};
  try {
    const st = document.querySelector('script[data-mfe-state="true"]');
    const state = st ? JSON.parse(st.textContent) : null;
    for (const it of (state?.loaderData?.data?.catalog?.items || [])) if (it?.id != null) hd[String(it.id)] = it;
  } catch (e) {}
  const badge = x => { const a = t(x?.title || ''), b = t(x?.description || ''); return a && b ? a + ' (' + b + ')' : a; };
  const items = [...document.querySelectorAll('[data-marker="item"]')].map(el => {
    const a = el.querySelector('a[itemprop="url"], a[data-marker="item-title"]');
    const href = a ? a.href : '';
    const id = el.getAttribute('data-item-id') || '';
    const h = hd[id] || {};
    const iva = h.iva || {};
    const payloads = (key, comp) => (iva[key] || []).filter(s => !comp || s?.componentData?.component === comp).map(s => s?.payload || {});
    const priceEl = el.querySelector('[itemprop="price"]');
    let price = priceEl?.getAttribute('content') || '';
    if (!price && h.priceDetailed?.value != null) price = String(h.priceDetailed.value);
    // Redesigned cards (since ~2026-09-28) have no itemprop price: take the first "N ₽" of the price block,
    // the crossed-out old price and the bonus line come after it.
    if (!price) price = (t(el.querySelector('[class*="priceStep"]')?.textContent).match(/\d[\d ]*(?= ?₽)/) || [''])[0].replace(/\D/g, '');
    if (!price) price = num(t(el.querySelector('[data-marker="item-price"]')?.textContent));
    const oldEl = el.querySelector('[data-marker="old-price-value"]');
    const discEl = el.querySelector('[data-marker="discount-value"]');
    const old_price = num(t(oldEl?.textContent || '')) || num(h.priceWithoutDiscount?.value ?? h.priceWithoutDiscount ?? '');
    let discount = t(discEl?.textContent || '');
    if (!discount && h.discountPercent != null && Number(h.discountPercent) > 0) discount = '−' + Math.abs(Number(h.discountPercent)) + '%';
    let price_text = t(h.priceDetailed?.fullString || '');
    if (!price_text) price_text = t(el.querySelector('[data-marker="item-price-value"]')?.textContent || el.querySelector('[data-marker="item-price"]')?.textContent || '');
    const post = t(h.priceDetailed?.postfix || '');
    if (post && price_text && !price_text.includes(post)) price_text += ' ' + post;
    let date = t(el.querySelector('[data-marker="item-date"]')?.textContent || '');
    for (const p of payloads('DateInfoStep')) if (!date && (p.relative || p.absolute)) date = t(p.relative || p.absolute);
    const badges = [];
    for (const p of payloads('DateInfoStep')) for (const v of (p.vas || [])) if (v?.title) badges.push(t(v.title));
    const user = payloads('UserInfoStep');
    const sinfo = user.find(p => p?.profile) || {};
    const stype = user.find(p => typeof p?.value === 'string') || {};
    let seller = t(sinfo.profile?.title || '');
    let seller_url = t(sinfo.profile?.link || '').split('?')[0];
    let seller_type = t(stype.value || '');
    let reviewsRaw = t(sinfo.rating?.summary || '');
    let rating = t(sinfo.rating?.score != null ? ru(sinfo.rating.score) : '');
    if (!reviewsRaw) reviewsRaw = t(el.querySelector('[data-marker="seller-info/summary"]')?.textContent || '');
    if (!rating) rating = t(el.querySelector('[data-marker="seller-info/score"]')?.textContent || '');
    if (!seller || !seller_url) {
      const sa = [...el.querySelectorAll('a[href]')].find(x => /\/(brands|user)\//.test(x.getAttribute('href') || ''));
      if (sa) {
        seller = seller || t(sa.querySelector('p')?.textContent || sa.textContent);
        seller_url = seller_url || (sa.getAttribute('href') || '').split('?')[0];
      }
    }
    if (!seller_type) seller_type = t(el.querySelector('[data-marker="item-services-seller-type"]')?.textContent || '');
    for (const p of user) for (const b of (p?.badges || [])) { const x = badge(b); if (x) badges.push(x); }
    for (const step of ['BadgeBarStep', 'BadgesStep', 'BadgeStickerStep'])
      for (const p of payloads(step)) for (const b of (p?.badges || [])) { const x = badge(b); if (x) badges.push(x); }
    if (!badges.length) {
      for (const b of el.querySelectorAll('[data-marker^="badge-title-"]')) { const x = t(b.textContent); if (x) badges.push(x); }
      for (const b of el.querySelectorAll('[data-marker^="iva-item/"]')) { const x = t(b.textContent); if (x) badges.push(x); }
    }
    const bonus = t(el.querySelector('[data-marker="item/bonus-cashback"]')?.textContent || '');
    if (bonus) badges.push(bonus);
    if ([...el.querySelectorAll('span')].some(s => /^(Продвинуто|Реклама)$/.test(t(s.textContent)))) badges.push('Продвинуто');
    const catParts = [];
    const catName = t(h.category?.name || '');
    if (catName) catParts.push(catName);
    for (const p of payloads('SecondLineStep')) { const v = t(p?.value || ''); if (v && !catParts.includes(v)) catParts.push(v); }
    if (!catParts.length) { const line = t(el.querySelector('[data-marker="item-line"]')?.textContent || ''); if (line) catParts.push(line); }
    let city = t(payloads('GeoStep')[0]?.geoForItems?.formattedAddress || '');
    if (!city) city = t(el.querySelector('[data-marker="item-location"]')?.textContent || '');
    const slug = href ? new URL(href).pathname.split('/')[1] || '' : '';
    if (!city) city = t(h.location?.name || '') || slug;
    const description = t(payloads('DescriptionStep')[0]?.description || '');
    const delivery = [...el.querySelectorAll('p, span')].map(e => t(e.textContent)).find(s => /^Доставка/.test(s)) || '';
    const reserved = !!(h.isReserved || [...el.querySelectorAll('span')].some(s => t(s.textContent) === 'Забронировано'));
    const title = t(el.querySelector('[itemprop="name"]')?.textContent || a?.textContent || h.title);
    return {
      id, title, price, old_price, discount, price_text, date,
      city, city_slug: slug, category: catParts.join(' / '), delivery, rating,
      seller, seller_url, seller_type, seller_reviews: num(reviewsRaw), seller_closed: num(t(h.closedItemsText || '')),
      badges: [...new Set(badges.filter(Boolean))], description, reserved,
      url: href ? href.split('?')[0] : '',
    };
  });
  const total = t(document.querySelector('[data-marker="page-title/count"]')?.textContent);
  const u = new URL(location.href); u.searchParams.delete('context'); u.searchParams.delete('localPriority');
  return {blocked, total, url: decodeURI(u.toString()), items};
})()
"""

ITEM_JS = r"""
(() => {
  const nb = s => String(s == null ? '' : s).replace(/&nbsp;/g, ' ').replace(/\u00a0/g, ' ');
  const t = s => nb(s).replace(/\s+/g, ' ').trim();
  const q = s => t(document.querySelector(s)?.textContent);
  const digits = s => (String(s == null ? '' : s).match(/\d[\d ]*/) || [''])[0].replace(/\D/g, '');
  const ru = s => { const m = String(s == null ? '' : s).replace(',', '.').match(/-?\d+(?:\.\d+)?/); return m ? (+m[0]).toFixed(1).replace('.', ',') : ''; };
  const rel = u => {
    try {
      const base = /^https?:/.test(location.origin || '') ? location.origin : 'https://www.avito.ru';
      return u ? new URL(u, base).pathname : '';
    } catch (e) { return String(u || '').split('?')[0]; }
  };
  const strip = s => t(String(s || '').replace(/<br\s*\/?>/gi, ' ').replace(/<\/p>/gi, ' ').replace(/<[^>]+>/g, ' '));
  let bi = {};
  try { bi = window.__staticRouterHydrationData?.loaderData?.['catalog-or-main-or-item']?.buyerItem || {}; } catch (e) {}
  const it = bi.item || {};
  const fp = it.formattedPrice || {};
  const domParams = [...document.querySelectorAll('[data-marker="item-view/item-params"] li')].map(li => t(li.textContent));
  const hydParams = ((bi.paramsBlock?.items || bi.paramsDto?.items || [])).map(x => {
    const title = t(x.title || ''), description = t(x.description || '');
    return title && description ? title + ': ' + description : title || description;
  }).filter(Boolean);
  const params = hydParams.length ? hydParams : domParams;
  const pickImage = o => o?.['640x480'] || o?.['1280x960'] || o?.['150x110'] || Object.values(o || {})[0] || '';
  let photos = (it.imageUrls || []).map(pickImage).filter(Boolean);
  if (!photos.length) {
    photos = [
      document.querySelector('meta[property="og:image"]')?.content,
      ...[...document.querySelectorAll('[data-marker*="image-frame"] [data-url], [data-marker*="image-frame"][data-url]')].map(e => e.dataset.url),
      ...[...document.querySelectorAll('[data-marker*="gallery"] img, [data-marker*="image-frame"] img, [data-marker*="image-preview"] img')].map(i => i.src),
    ];
  }
  photos = [...new Set(photos.filter(u => u && /img\.avito\.st/.test(u)))];
  let description = t(document.querySelector('[data-marker="item-view/item-description"]')?.innerText);
  if (!description) description = strip(it.descriptionHtml || it.description || '');
  const seller = t(bi.seller?.name || '') || t(bi.contactBarInfo?.publicProfileInfo?.itemSellerName || '') || q('[data-marker="seller-info/name"]');
  const seller_rating = t(bi.seller?.clickableRating?.score != null ? ru(bi.seller.clickableRating.score) : '') || q('[data-marker="seller-info/score"]');
  const seller_reviews = t(bi.seller?.clickableRating?.slot1 || '');
  const seller_url = rel(bi.publicProfile?.link || bi.contactBarInfo?.publicProfileInfo?.publicProfileLink || document.querySelector('[data-marker="seller-link/link"]')?.getAttribute('href') || '');
  let seller_type = t(bi.seller?.servicesSellerType?.title || '');
  if (!seller_type && bi.seller?.isCompany) seller_type = 'Компания';
  let seller_since = t(bi.contactBarInfo?.publicProfileInfo?.howOldInfo || '');
  if (!seller_since && /\d{4}/.test(String(bi.seller?.tenureSince || ''))) seller_since = 'На Авито с ' + t(bi.seller.tenureSince);
  const seller_reply = t(bi.seller?.replyTimeText || (bi.contactBarInfo?.contacts?.list || []).map(x => x?.value?.replyTime).find(Boolean) || '');
  const pub = bi.contactBarInfo?.publicProfileInfo?.publicProfile || bi.publicProfile || {};
  const seller_closed = pub.closedItemsCount != null ? String(pub.closedItemsCount) : '';
  const seller_items = t(pub.summary || bi.publicProfile?.summary || '');
  const badge = x => { const a = t(x?.title || ''), b = t(x?.description || ''); return a && b ? a + ' (' + b + ')' : a; };
  const collectBadges = bar => [...(bar?.badges || []), ...(bar?.iconsBadges || [])].map(badge).filter(Boolean);
  let badges = collectBadges(it.badgeBar);
  if (!badges.length) {
    for (const el of document.querySelectorAll('[data-marker^="badge-title-"]')) {
      const m = (el.getAttribute('data-marker') || '').replace('badge-title-', '');
      const desc = t(document.querySelector('[data-marker="badge-description-' + m + '"]')?.textContent || '');
      const title = t(el.textContent);
      if (title) badges.push(title && desc ? title + ' (' + desc + ')' : title);
    }
  }
  const seller_badges = collectBadges(it.sellerBadgeBar);
  let rating_score = t(bi.itemRatingStrip?.score != null ? ru(bi.itemRatingStrip.score) : '');
  let rating_summary = t(bi.itemRatingStrip?.slot1 || '');
  if (!rating_score || !rating_summary) {
    const stripEl = document.querySelector('[data-marker="item-rating-strip"]');
    if (stripEl) {
      if (!rating_score) rating_score = t(stripEl.querySelector('h1')?.textContent || '');
      if (!rating_summary) rating_summary = [...stripEl.querySelectorAll('p, span')].map(x => t(x.textContent)).find(s => /отзыв/i.test(s)) || '';
    }
  }
  const simple = (bi.itemReviews?.main?.reviews || []);
  const reviewEntries = bi.itemReviewsCommon?.main?.entries || [];
  const common = reviewEntries.filter(e => e?.type === 'reviewSeller').map(e => e?.value || {});
  const reviews_note = t(reviewEntries.filter(e => e?.type === 'banner').map(e => e?.value?.text || '').filter(Boolean).join(' '));
  const byId = {};
  for (const r of simple) if (r?.id != null) byId[String(r.id)] = r;
  let reviews = (common.length ? common : simple).map(r => {
    const s = byId[String(r.id)] || {};
    const text = t(r.text || s.text || (r.textSections || []).map(x => x?.text || '').join(' '));
    return {
      score: String(r.score ?? s.score ?? ''), date: t(r.rated || s.rated || ''), author: t(r.title || r.name || s.name || ''),
      stage: t(r.stageTitle || s.stageTitle || ''), item: t(r.itemTitle || s.itemTitle || ''), text,
    };
  }).filter(r => r.text || r.author);
  if (!reviews.length) {
    for (const el of [...document.querySelectorAll('[data-marker]')].filter(e => /^review\(\d+\)$/.test(e.getAttribute('data-marker') || ''))) {
      const m = el.getAttribute('data-marker');
      const qm = s => t(el.querySelector('[data-marker="' + m + '/' + s + '"]')?.textContent || '');
      const score = el.querySelector('[data-marker="' + m + '/score"] meta[itemprop="ratingValue"]')?.getAttribute('content') || '';
      const stageEl = el.querySelector('[data-marker="' + m + '/stage"]');
      const stage = t(stageEl?.childNodes?.[0]?.textContent || stageEl?.textContent || '');
      const text = qm('text-section/text') || t(el.querySelector('[data-marker="' + m + '/body"]')?.textContent || '');
      const rv = {score, date: qm('header/subtitle'), author: qm('header/title'), stage, item: qm('itemTitle'), text};
      if (rv.text || rv.author) reviews.push(rv);
    }
  }
  const price_list = [];
  for (const g of (it.priceList?.groups || []))
    for (const v of (g.values || []))
      price_list.push({title: t(v.title || ''), time: t(v.subTitle || ''), price: t(v.price || ''), unit: t(v.subPrice || '')});
  const education = (it.serviceEducation?.values || []).map(v => ({
    speciality: t(v.speciality || ''), institution: t(v.institution || ''), year: v.year != null ? String(v.year) : '',
  })).filter(v => v.speciality || v.institution);
  const category = (it.breadcrumbs || []).map(x => t(x?.name || x?.title || '')).filter(x => x && x !== 'Главная');
  const item_id = digits(q('[data-marker="item-view/item-id"]')) || (it.id != null ? String(it.id) : '');
  const date = q('[data-marker="item-view/item-date"]') || t(it.sortFormatedDate || '');
  const views_total = bi.viewStat?.totalViews != null ? String(bi.viewStat.totalViews) : digits(q('[data-marker="item-view/total-views"]'));
  const views_today = bi.viewStat?.todayViews != null ? String(bi.viewStat.todayViews) : digits(q('[data-marker="item-view/today-views"]'));
  let old_price = t(fp.oldString || '') || q('[data-marker="old-price-value"]');
  let disc = fp.discount;
  if (disc && typeof disc === 'object') disc = disc.value || disc.title || disc.text || '';
  let discount = t(disc || '') || q('[data-marker="discount-value"]');
  const price_text = t(fp.formatedString || '') || q('[data-marker="item-view/item-price"]');
  const price_value = fp.value != null ? String(fp.value) : (it.price != null ? String(it.price) : '');
  const metro = (it.geo?.references || []).map(r => {
    const name = t(r?.content || ''), walk = t(r?.afterWithIcon?.text || '');
    return name && walk ? name + ' (' + walk + ')' : name;
  }).filter(Boolean).join(', ');
  return {
    title: t(it.title || '') || q('[data-marker="item-view/title-info"]') || q('h1'),
    price: document.querySelector('[itemprop="price"]')?.getAttribute('content') || q('[data-marker="item-view/item-price"]') || price_value,
    price_text, price_value, old_price, discount,
    address: q('[itemprop="address"]') || q('[data-marker="delivery/location"]') || t(it.geo?.address || it.address || ''),
    metro,
    date: date.replace(/^\s*[·•]\s*/, ''),
    item_id, views_total, views_today, favorites: it.favoritesTotal != null ? String(it.favoritesTotal) : '',
    seller, seller_rating, seller_url, seller_type, seller_reviews, seller_since, seller_reply, seller_closed, seller_items,
    seller_badges, badges, params, description, photos,
    reserved: !!(bi.safeDealDesktop?.reserved || it.isReserved),
    rating_score, rating_summary, reviews, reviews_note, price_list, education, category,
  };
})()
"""


SHIP_JS = r"""
(async (path) => {
  const t = s => (s || '').replace(/\s+/g, ' ').trim();
  const num = s => +s.replace(/\D/g, '');
  try {
    const resp = await fetch(path, {credentials: 'include'});
    const h = await resp.text();
    const d = new DOMParser().parseFromString(h, 'text/html');
    if (resp.status === 439 || /Доступ ограничен/.test(d.title)) return {blocked: true};
    // Reserved by another buyer: the Buy button reads "Товар зарезервирован", page state has isReserved:true.
    const reserved = /isReserved[\\"]*:true/.test(h) || /Товар зарезервирован/.test(h);
    // Avito swaps some Cyrillic letters in descriptions for Latin look-alikes ("нe cмог"); map them back.
    const lat = {a: 'а', c: 'с', e: 'е', o: 'о', p: 'р', x: 'х', y: 'у', k: 'к', m: 'м', t: 'т', h: 'н', b: 'в'};
    const desc = t(d.querySelector('[data-marker="item-view/item-description"]')?.textContent).toLowerCase().replace(/[aceopxykmthb]/g, c => lat[c]);
    const broken = /не работа|не запуска|не включа|не грузит|не загружа|на запчаст|как есть|неисправ/i.test(desc);
    const p = [...d.querySelectorAll('p')].find(e => /^Доставка (в|по) /.test(t(e.textContent)));
    if (!p) return {reserved, broken};
    const text = t(p.textContent);
    const full = p.querySelector('del');
    const disc = p.querySelector('[data-marker="delivery-item-condition-discount"]');
    const prices = (text.match(/\d[\d ]*(?= ?₽)/g) || []).map(num);
    return {text, reserved, broken, full: full ? num(full.textContent) : (prices[0] ?? null), wallet: disc ? num(disc.textContent) : null};
  } catch (e) { return {error: String(e)}; }
})
"""
SHIP_MAX = 5     # items per search whose delivery price we look up: each is a separate paced request
SHIP_TIMEOUT = 15
DELIVERY_BLOCK = "«Доступ ограничен» (Авито) на запросах доставки"


def _shipping(tab, paths):
    """Delivery offer for each item path, read from the item HTML without navigating.

    Each item takes its own pace slot, so look-ups are spaced by the shared budget and a burst
    never leaves the page. Shorter than paths if Avito started its security check: the rest were not asked.
    """
    out = []
    for path in paths:
        pace.acquire("avito")               # one page request per item, spaced by the shared budget
        r = tab.js(f"{SHIP_JS}({json.dumps(path)})", timeout=SHIP_TIMEOUT)
        out.append(r)
        if r and r.get("blocked"):
            break
    return out


def _ship_cell(s):
    """('3127 кошельком / 7919', 3127) — the cell text and the cheapest delivery price."""
    if s and s.get("blocked"):
        return "проверка Авито", None
    if not s or s.get("error") or s.get("full") is None:
        return "", None
    cheapest = min(x for x in (s["full"], s["wallet"]) if x is not None)
    cell = f"{s['wallet']} кошельком / {s['full']}" if s["wallet"] is not None else str(s["full"])
    return cell, cheapest


def search_url(query, region, price_min, price_max, sort, page, delivery):
    qs = {"q": query}
    if price_min:
        qs["pmin"] = int(price_min)
    if price_max:
        qs["pmax"] = int(price_max)
    if SORT.get(sort):
        qs["s"] = SORT[sort]
    if page > 1:
        qs["p"] = page
    if delivery:
        qs["d"] = 1
    return f"https://www.avito.ru/{region}?" + urllib.parse.urlencode(qs)


def _cell(v):
    """TSV cell: lists joined with '; ', whitespace and tabs flattened."""
    if isinstance(v, (list, tuple, set)):
        v = "; ".join(str(x) for x in v if x not in (None, ""))
    return re.sub(r"\s+", " ", str(v if v is not None else "").replace("\u00a0", " ")).strip()


def _values(v):
    """A field that may come as a list or a string, for '; ' joined output."""
    if isinstance(v, (list, tuple, set)):
        return [str(x).strip() for x in v if x not in (None, "") and str(x).strip()]
    return [str(v).strip()] if v not in (None, "") and str(v).strip() else []


def _present(v):
    return v not in (None, "") and str(v).strip() != ""


def search(query, region="sankt-peterburg", price_min=None, price_max=None,
           sort="default", page=1, limit=30, delivery=False, shipping=0):
    shipping = max(0, min(int(shipping), SHIP_MAX))
    url = search_url(query, region, price_min, price_max, sort, page, delivery)
    tab = tab_for("avito.ru")
    try:
        tab.goto(url, "avito", wait_js="document.querySelector('[data-marker=\"item\"], [data-marker=\"page-title/count\"]')")
        r = tab.js(LIST_JS)
        if r["blocked"]:
            saved = dump("avito", "block", tab.js("document.documentElement.outerHTML"))
            log.warning("avito search %s: block or captcha, page %s", r["url"], saved)
            pace.blocked("avito", "check", "проверка Авито на странице поиска")
        items = r["items"][:limit]
        ship = [None] * len(items)
        note = ""
        if shipping and not r["blocked"]:
            idx = [i for i, x in enumerate(items) if x["delivery"] and x["url"]][:shipping]
            got = _shipping(tab, [urllib.parse.urlparse(items[i]["url"]).path for i in idx])
            for i, s in zip(idx, got):
                ship[i] = s
            if got and (got[-1] or {}).get("blocked"):
                log.warning("avito shipping: 439 after %d of %d items, search %s", len(got) - 1, len(idx), r["url"])
                pace.blocked("avito", "check", DELIVERY_BLOCK)
                note = ("\n⚠️ Авито включил проверку «Доступ ограничен» — цену доставки узнали не для всех. "
                        "Попроси пользователя пройти её (shop-chrome show), затем выполни "
                        f"{pace.ROOT}/shop-pace clear avito.")
            elif len([x for x in items if x["delivery"] and x["url"]]) > len(idx):   # the ones we would look up
                note = f"\nцена доставки — только у первых {len(idx)} объявлений с доставкой (shipping={shipping})"
    finally:
        tab.close()
    if r["blocked"]:
        return f"Авито показал блокировку или капчу: {r['url']}. Попроси пользователя: shop-chrome show, пройти проверку во вкладке Авито, затем shop-chrome hide."
    # Reserved items can't be bought: a card marks it too ("Забронировано" / isReserved), not only its page.
    reserved = [x for x, s in zip(items, ship) if (s and s.get("reserved")) or x.get("reserved")]
    rows = []
    for i, (x, s) in enumerate((x, s) for x, s in zip(items, ship)
                               if not ((s and s.get("reserved")) or x.get("reserved"))):
        cell, cheapest = _ship_cell(s)
        price = int(x["price"]) if str(x["price"]).isdigit() else None
        total = price + cheapest if price is not None and cheapest is not None else ""
        rows.append("\t".join([_cell(v) for v in (
            i + 1, x.get("id"), x.get("price"), x.get("price_text"), x.get("old_price"), x.get("discount"),
            cell, total, x.get("title"), x.get("category"), x.get("city"), x.get("delivery"), x.get("seller"),
            x.get("rating"), x.get("seller_reviews"), x.get("seller_type"), x.get("seller_closed"),
            x.get("badges"), x.get("date"), x.get("url", "").replace("https://www.avito.ru", ""),
        )]))
    head = (f"{r['total'] or len(r['items'])} найдено · {r['url']}\n"
            "ссылки относительно https://www.avito.ru; доставка ₽ — в город из профиля Авито; итого = цена + самая дешёвая доставка; "
            "цена — числом, цена текстом/скидка/метки — как на карточке, остальное — у продавца\n"
            "#\tid\tцена\tцена текстом\tстарая цена\tскидка\tдоставка ₽\tитого\tназвание\tкатегория\tгород\t"
            "доставка\tпродавец\tрейтинг продавца\tотзывов\tтип продавца\tзавершено\tметки\tкогда\tссылка")
    if reserved:
        note += f"\nскрыто зарезервированных: {len(reserved)} ({', '.join(str(x.get('id') or x['url'].rsplit('_', 1)[-1]) for x in reserved)})"
    return head + "\n" + ("\n".join(rows) if rows else "(пусто)") + note


def _reveal_address(tab):
    """Address is hidden behind the "Узнать подробности" map button; click it and diff page text."""
    before = set(tab.js("document.body.innerText").splitlines())
    if not tab.click('[data-marker="item-map-button"]'):
        return "", ""
    new = []
    for _ in range(8):
        time.sleep(0.6)
        new = [l.strip() for l in tab.js("document.body.innerText").splitlines()
               if l.strip() and l not in before and "Яндекс" not in l]
        if any(not re.search(r"до \d+ мин", l) for l in new):
            break
    metro = [re.sub(r"(до \d+ мин)\.?", r" (\1)", l) for l in new if re.search(r"до \d+ мин", l)]
    addr = [l for l in new if not re.search(r"до \d+ мин", l)]
    return (addr[-1] if addr else ""), ", ".join(metro)


def item(url, full=False):
    tab = tab_for("avito.ru")
    try:
        tab.goto(url, "avito", wait_js="document.querySelector('h1')")
        r = tab.js(ITEM_JS)
        if not r["title"]:
            saved = dump("avito", "item", tab.js("document.documentElement.outerHTML"))
            log.warning("avito item %s: no title, page %s", url, saved)
        pace.acquire("avito")
        r["ship"] = tab.js(f"{SHIP_JS}(location.pathname)", timeout=SHIP_TIMEOUT)
        if (r["ship"] or {}).get("blocked"):
            log.warning("avito item %s: 439 on delivery lookup", url)
            pace.blocked("avito", "check", DELIVERY_BLOCK)
        if not r["address"]:
            if tab.visible():
                r["address"], r["metro"] = _reveal_address(tab)
            else:  # the address opens on a click, and clicks do nothing in a tab that is not on screen
                r["address"] = "не раскрыт: вкладка Авито не на экране (нужно shop-chrome show и открыть вкладку avito.ru)"
    finally:
        tab.close()
    price = str(r["price"]).replace("₽", "").strip()
    if _present(r.get("price_text")):
        price_line = _cell(r["price_text"])
    else:
        price_line = f"{price} ₽"
    lines = [f"{r['title']} — {price_line}"]
    if (r.get("ship") or {}).get("reserved") or r.get("reserved"):
        lines.append("⛔ ЗАРЕЗЕРВИРОВАН другим покупателем — сейчас купить нельзя")
    if _present(r.get("address")):
        lines.append(f"адрес: {r['address']}")
    if _present(r.get("metro")):
        lines.append(f"метро: {r['metro']}")
    if _present(r.get("date")):
        lines.append(f"дата: {r['date'].lstrip('· ')}")
    if _present(r.get("item_id")):
        lines.append(f"id: {r['item_id']}")
    if _present(r.get("views_total")) or _present(r.get("views_today")):
        v = str(r.get("views_total") or "")
        if _present(r.get("views_today")):
            v = (v + " " if v else "") + f"(+{r['views_today']} сегодня)"
        lines.append(f"просмотры: {v}".strip())
    if _present(r.get("favorites")):
        lines.append(f"в избранном: {r['favorites']}")
    if _present(r.get("old_price")) or _present(r.get("discount")):
        parts = []
        if _present(r.get("discount")):
            parts.append(str(r["discount"]))
        if _present(r.get("old_price")):
            parts.append(f"было {r['old_price']}")
        lines.append("скидка: " + ", ".join(parts))
    category = _values(r.get("category"))
    if category:
        lines.append("категория: " + " → ".join(category))
    reviews = r.get("reviews") or []
    if _present(r.get("rating_summary")) or _present(r.get("rating_score")) or reviews:
        head = " · ".join(_cell(x) for x in (r.get("rating_score"), r.get("rating_summary")) if _present(x))
        if reviews:
            head += (f" ({len(reviews)} на странице)" if head else f"{len(reviews)} на странице")
        lines.append("отзывы: " + head)
        if _present(r.get("reviews_note")):
            lines.append("  примечание: " + _cell(r["reviews_note"]))
        for n, rv in enumerate(reviews, 1):
            meta = [_cell(rv.get(k)) for k in ("score", "date", "author", "stage", "item") if _present(rv.get(k))]
            if meta and _present(rv.get("score")) and not str(rv["score"]).startswith("★"):
                meta[0] = "★" + meta[0]
            text = _cell(rv.get("text"))
            lines.append(f"  {n}. " + " · ".join(meta) + (f": {text}" if text else ""))
    seller_main = " ".join(x for x in (r.get("seller"), r.get("seller_rating")) if _present(x))
    extras = [_cell(x) for x in (r.get("seller_type"), r.get("seller_reviews"), r.get("seller_since"),
                                 r.get("seller_reply")) if _present(x)]
    if _present(r.get("seller_closed")):
        extras.append(f"завершено объявлений: {r['seller_closed']}")
    if _present(r.get("seller_items")):
        extras.append(_cell(r["seller_items"]))
    if _present(r.get("seller_url")):
        extras.append(f"профиль: {_cell(r['seller_url'])}")
    seller_line = " · ".join([x for x in [seller_main, *extras] if _present(x)])
    if seller_line:
        lines.append(f"продавец: {seller_line}")
    badges = _values(r.get("badges"))
    if badges:
        lines.append("метки: " + "; ".join(badges))
    seller_badges = _values(r.get("seller_badges"))
    if seller_badges:
        lines.append("метки продавца: " + "; ".join(seller_badges))
    s = r.get("ship")
    if s and s.get("text"):
        _, cheapest = _ship_cell(s)
        raw_base = str(r.get("price_value") or r["price"]).replace("₽", "").strip()
        clean_base = re.sub(r"[\s\u00a0]+", "", raw_base)
        base = int(clean_base) if clean_base.isdigit() else None
        lines.append(f"доставка: {s['text']}" + (f" → итого от {base + cheapest} ₽" if base is not None and cheapest is not None else ""))
    if r.get("params"):
        lines.append("параметры: " + "; ".join(r["params"]))
    price_list = r.get("price_list") or []
    if price_list:
        cells = []
        for v in price_list:
            bits = [x for x in (_cell(v.get("title")), _cell(v.get("time")),
                                _cell(v.get("price")) + (f" {_cell(v['unit'])}" if _present(v.get("unit")) else "")) if x]
            if bits:
                cells.append(" — ".join(bits))
        if cells:
            lines.append("прайс-лист: " + "; ".join(cells))
    education = r.get("education") or []
    if education:
        cells = [" · ".join(x for x in (_cell(v.get("speciality")), _cell(v.get("institution")), _cell(v.get("year"))) if x)
                 for v in education]
        lines.append("образование: " + "; ".join(x for x in cells if x))
    if r.get("photos"):
        lines.append("фото (shop_images): " + " ".join(r["photos"][:10]))
    if s and s.get("blocked"):
        lines.append("⚠️ Авито включил проверку «Доступ ограничен» — цену доставки не узнали. "
                     f"Попроси пользователя пройти её (shop-chrome show), затем выполни {pace.ROOT}/shop-pace clear avito.")
    lines.append("\n" + (r["description"] if full else r["description"][:2500]))
    return "\n".join(lines)
