"""Пятёрочка: search, product card and reviews from the site's API answers; the tab and the fetch; the cart, with
the buttons add_to_cart, remove_from_cart and set_cart_quantity would press on a fake product page.
No requests to shops.  Run: .venv/bin/python -B -m unittest -v test_pyaterochka"""
import re
import time
import unittest
from unittest.mock import MagicMock, call, patch
from urllib.parse import quote

from grocery import pyaterochka

API, REVIEWS = pyaterochka.API, pyaterochka.REVIEWS
STATE = {"store": "S1", "address": "Тестовая ул., 1"}
DEFAULT = ("⚠️ на 5ka.ru не задан адрес доставки: цены и наличие — для магазина по умолчанию сайта (35XY). "
           "Выбрать адрес можно на сайте.")
TREE = [{"id": "251C1", "name": "Молочное", "categories": [{"id": "251C2", "name": "Кефир"}]},
        {"id": "73C1", "name": "Здоровый выбор", "categories": [{"id": "73C2", "name": "Без лактозы, халяль"},
                                                                {"id": "73C3", "name": "Веган, без глютена"}]},
        {"id": "9C1", "name": "Сладости"}]
FACETS = ["Без лактозы, халяль", "Веган, без глютена"]
TREE_URL = f"{API}/v4/stores/S1/categories?mode=delivery&include_subcategories=1&include_restrict=true"
NOT_SORTED = "поиск сайта не сортирует: отсортирована полученная страница"


def listed(plu, name, regular=None, discount=None, **more):
    return {"plu": plu, "name": name, "prices": {"regular": regular, "discount": discount}, **more}


def row(plu, name, price, old=None, available=True, size="", rating=None, reviews=None):
    return {"id": str(plu), "name": name, "brand": "", "size": size, "price": price, "old": old, "available": available,
            "url": f"https://5ka.ru/product/{plu}/", "rating": rating, "reviews": reviews, "ean": None}


def site(answers, state=STATE):
    """_tab and _get stand-ins: _get answers with the value of the first key found in the URL, else None."""
    tab = MagicMock()
    tab.js.return_value = state
    get = MagicMock(side_effect=lambda t, url: next((a for k, a in answers.items() if k in url), None))
    return tab, get, patch.object(pyaterochka, "_tab", return_value=tab), patch.object(pyaterochka, "_get", get)


def run(fn, answers, *args, state=STATE, **kw):
    tab, get, p_tab, p_get = site(answers, state)
    with p_tab, p_get:
        got = fn(*args, **kw)
    tab.close.assert_called_once()
    return got, [c.args[1] for c in get.call_args_list]


class SearchTests(unittest.TestCase):
    def setUp(self):
        p = patch.dict(pyaterochka._tree, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def search(self, answers, query="кефир", state=STATE, **kw):
        return run(pyaterochka.search, {"/categories?": TREE, **answers}, query, state=state, **kw)

    def test_text_search(self):
        got, urls = self.search({"&offset=0": {"products": [
            listed(101, "Кефир Тестовый 2,5% 900г", "99.99", "79.99", property_clarification="900г",
                   rating={"rating_average": 4.9, "rates_count": 120}),
            listed(102, "Кефир 1%", "60", is_available=False),
            listed(103, "Кефир 3,2%", "", "70", stock_limit="0"),
            {"plu": 104}]}})
        self.assertEqual(urls, [TREE_URL, f"{API}/v3/stores/S1/search?mode=delivery&include_restrict=true&q={quote('кефир')}&limit=12&offset=0"])
        self.assertEqual(got, {
            "items": [row(101, "Кефир Тестовый 2,5% 900г", 79.99, 99.99, size="900г", rating=4.9, reviews=120),
                      row(102, "Кефир 1%", 60.0, available=False), row(103, "Кефир 3,2%", 70.0, available=False), row(104, "", None)],
            "total": None, "facets": FACETS, "note": "", "url": "https://5ka.ru/search/?text=" + quote("кефир")})

    def test_text_search_reads_pages_of_12_until_a_short_one(self):
        full = [listed(200 + i, f"Кефир {i}", "50") for i in range(12)]
        got, urls = self.search({"&offset=0": {"products": full}, "&offset=12": {"products": full[:2]}, "&offset=24": {"products": full}})
        self.assertEqual([u.split("&")[-1] for u in urls[1:]], ["offset=0", "offset=12"])
        self.assertEqual(len(got["items"]), 14)

    def test_page_and_limit(self):
        full = [listed(200 + i, f"Кефир {i}", "50") for i in range(12)]
        got, urls = self.search({"&offset=12": {"products": full}}, page=2, limit=5)
        self.assertEqual([u.split("&")[-1] for u in urls[1:]], ["offset=12"])
        self.assertEqual([r["id"] for r in got["items"]], ["200", "201", "202", "203", "204"])

    def test_blocked_search(self):
        self.assertEqual(self.search({})[0], pyaterochka.BLOCKED)

    def test_the_page_is_sorted_here(self):
        page = {"&offset=0": {"products": [listed(1, "A", "200", "100", rating={"rating_average": 4.5}), listed(2, "B", "50"),
                                           {"plu": 3, "name": "C", "rating": {"rating_average": 5.0}},
                                           listed(4, "D", "100", "80", rating={"rating_average": 4.9})]}}
        for sort, ids in {"price": "2413", "price_desc": "1423", "discount": "1423", "rating": "3412"}.items():
            with self.subTest(sort):
                got, _ = self.search(page, sort=sort)
                self.assertEqual("".join(r["id"] for r in got["items"]), ids)
                self.assertEqual(got["note"], NOT_SORTED)

    def test_unknown_tag_is_searched_as_text(self):
        got, urls = self.search({"&offset=0": {"products": [listed(101, "Кефир фермерское", "90")]}}, tag="фермерское",
                                state={"store": "S1", "address": ""})
        self.assertEqual(urls[1], f"{API}/v3/stores/S1/search?mode=delivery&include_restrict=true&q={quote('кефир фермерское')}&limit=12&offset=0")
        self.assertEqual(got, {"items": [row(101, "Кефир фермерское", 90.0)], "total": None, "facets": FACETS,
                               "note": "тега «фермерское» среди разделов сайта нет — искал «кефир фермерское» текстом",
                               "url": "https://5ka.ru/search/?text=" + quote("кефир фермерское")})

    def test_tag_lists_the_site_section_filtered_by_the_query_words(self):
        got, urls = self.search({"&offset=0": {"products": [listed(1, "Кефир безлактозный 1%", "90"), listed(2, "Молоко безлактозное", "80")]},
                                 "&offset=12": {"products": []}, "&offset=24": {"products": [listed(3, "Биокефирный продукт", "70")]}},
                                query="Кефиры", tag="Без лактозы, халяль", sort="price")
        base = f"{API}/v2/stores/S1/categories/73C2/products?mode=delivery&include_restrict=true&order_by=price_asc&limit=12"
        self.assertEqual(urls, [TREE_URL, base + "&offset=0", base + "&offset=12"])
        self.assertEqual(got, {"items": [row(1, "Кефир безлактозный 1%", 90.0)], "total": None, "facets": FACETS,
                               "note": "раздел сайта «Без лактозы, халяль», отобраны названия со словами «Кефиры»",
                               "url": "https://5ka.ru/search/?text=" + quote("Кефиры")})

    def test_tag_alone_in_the_default_store(self):
        got, urls = self.search({"&offset=36": {"products": [listed(7, "Тофу", "120")]}}, query="", tag="ВЕГАН, БЕЗ ГЛЮТЕНА", page=2,
                                state={"store": "35XY", "address": "Уточните адрес доставки"})
        base = f"{API}/v2/stores/35XY/categories/73C3/products?mode=delivery&include_restrict=true&order_by=popularity&limit=12"
        self.assertEqual(urls[1:], [base + "&offset=36", base + "&offset=48"])
        self.assertEqual(got, {"items": [row(7, "Тофу", 120.0)], "total": None, "facets": FACETS,
                               "note": DEFAULT + "\nраздел сайта «Веган, без глютена»", "url": "https://5ka.ru/search/?text="})

    def test_a_partial_tag_is_searched_as_text(self):
        for tag in ("сахар", "лактоз"):
            with self.subTest(tag):
                got, urls = self.search({"&offset=0": {"products": [listed(101, "Кефир", "90")]}}, tag=tag)
                self.assertEqual(urls[-1], f"{API}/v3/stores/S1/search?mode=delivery&include_restrict=true&q={quote('кефир ' + tag)}&limit=12&offset=0")
                self.assertEqual(got["note"], f"тега «{tag}» среди разделов сайта нет — искал «кефир {tag}» текстом")

    def test_tag_section_the_site_did_not_answer_is_a_block_not_an_empty_shelf(self):
        self.assertEqual(self.search({}, query="кефир", tag="Без лактозы, халяль")[0], pyaterochka.BLOCKED)

    def test_site_sections_are_read_once_per_store(self):
        self.search({"&offset=0": {"products": []}})
        _, urls = self.search({"&offset=0": {"products": []}})
        self.assertNotIn(TREE_URL, urls)

    def test_no_site_sections(self):
        got, _ = run(pyaterochka.search, {"&offset=0": {"products": []}}, "кефир")
        self.assertEqual((got["items"], got["facets"]), ([], []))


CARD = {"plu": 97001, "name": "Кефир 2,5%", "property_clarification": "900 г", "is_available": True,
        "prices": [{"placement_type": "regular_primary", "value": "99.99"}, {"placement_type": "promotional_primary", "value": "79.99"},
                   {"placement_type": "regular_secondary", "value": 99.99}],
        "attributes": [{"name": "Бренд", "value": "Тестовая ферма"}, {"name": "Вес", "value": "0.9", "uom": "кг"},
                       {"name": "Жирность молочного продукта", "value": "2,5%"}, {"name": "Белки", "value": "3", "uom": "г"},
                       {"name": "Страна производства", "value": "Россия", "uom": None}],
        "nutrients": [{"text": "Белки", "value": "3"}, {"text": "жиры", "value": "2.5"}, {"text": "Углеводы", "value": "4"},
                      {"text": "ккал", "value": 53}, {"text": "Кальций", "value": "120"}, {"text": "Жиры", "value": "н/д"}, {"value": "1"}],
        "rating": {"rating_average": 4.9, "rates_count": 120},
        "image_links": {"normal": ["https://img/1.jpg?w=800", "https://img/2.jpg"]},
        "description": "  Кефир\n\n свежий  ", "ingredients": "молоко нормализованное, закваска"}
COUNT = {"content": {"rating": 4.8, "rating_count": 10, "reviews_count": 7, "five": 5, "four": 1, "one": 1}}
DELIVERY = "доставка: срок и цена — только в корзине на сайте после выбора адреса"


class ProductTests(unittest.TestCase):
    def product(self, card, count, id_or_url="97001", state=STATE):
        return run(pyaterochka.product, {"/products/": card, "/count?": count}, id_or_url, state=state)

    def test_full_card(self):
        got, urls = self.product(CARD, COUNT)
        self.assertEqual(urls, [f"{API}/v2/stores/S1/products/97001?mode=delivery&include_restrict=true",
                                f"{REVIEWS}/product-reviews/count?plu_id=97001"])
        self.assertEqual(got, {
            "id": "97001", "name": "Кефир 2,5%", "brand": "Тестовая ферма", "size": "900 г", "price": 79.99, "old": 99.99,
            "available": True, "url": "https://5ka.ru/product/97001/", "rating": 4.9, "reviews": 120, "ean": None,
            "photos": ["https://img/1.jpg", "https://img/2.jpg"], "description": "Кефир свежий",
            "composition": "молоко нормализованное, закваска", "nutrition": {"protein": 3.0, "fat": 2.5, "carbs": 4.0, "kcal": 53.0},
            "composition_extra": "Жирность молочного продукта: 2,5%",
            "extra": ["характеристики: Вес: 0.9 кг; Жирность молочного продукта: 2,5%; Страна производства: Россия",
                      "отзывов с текстом 7 (grocery_reviews), звёзды: 5★ 5 4★ 1 3★ 0 2★ 0 1★ 1", DELIVERY]})

    def test_bare_card_in_the_default_store(self):
        got, urls = self.product({"plu": 5, "prices": [{"placement_type": "regular_primary", "value": 49.9}]}, ["unexpected"],
                                 "https://5ka.ru/product/voda--5/", {"store": "35XY", "address": ""})
        self.assertEqual(urls[0], f"{API}/v2/stores/35XY/products/5?mode=delivery&include_restrict=true")
        self.assertEqual(got, {
            "id": "5", "name": "", "brand": "", "size": "", "price": 49.9, "old": None, "available": False,
            "url": "https://5ka.ru/product/5/", "rating": None, "reviews": None, "ean": None, "photos": [], "description": "",
            "composition": "", "nutrition": {}, "composition_extra": "", "extra": [DEFAULT, DELIVERY]})

    def test_promotion_without_a_regular_price(self):
        got, _ = self.product({"plu": 5, "prices": [{"placement_type": "promotional_primary", "value": "40"}]}, None)
        self.assertEqual((got["price"], got["old"]), (40.0, None))

    def test_any_link_or_plu(self):
        for id_or_url in (" 97001 ", "https://5ka.ru/product/97001/", "https://5ka.ru/product/kefir-2-5--97001/", "5ka.ru/product/kefir--97001"):
            with self.subTest(id_or_url):
                self.assertEqual(self.product(CARD, None, id_or_url)[0]["id"], "97001")

    def test_not_a_plu(self):
        with patch.object(pyaterochka, "_tab") as tab, self.assertRaises(ValueError):
            pyaterochka.product("https://5ka.ru/catalog/kefir/")
        tab.assert_not_called()

    def test_unknown_product(self):
        self.assertEqual(self.product({"code": "not_found"}, None)[0], "Пятёрочка: товар 97001 не найден")

    def test_site_did_not_answer(self):
        self.assertEqual(self.product(None, None)[0], pyaterochka.BLOCKED)


class ReviewsTests(unittest.TestCase):
    def reviews(self, count, listing, *args, **kw):
        return run(pyaterochka.reviews, {"/count?": count, "/product-reviews?": listing}, *args, **kw)

    def test_a_page_of_reviews(self):
        got, urls = self.reviews(COUNT, {"items": [{"date": "2026-09-01T10:00:00Z", "rate": 5, "likes": 3, "dislikes": 1,
                                                    "text": "Вкусный\n кефир "}, {"rate": 2, "text": None}], "has_next_page": True},
                                 "97001", sort="new", with_media=True, page=2, limit=2)
        self.assertEqual(urls, [f"{REVIEWS}/product-reviews/count?plu_id=97001",
                                f"{REVIEWS}/product-reviews?plu_id=97001&page=2&page_size=2&sort=newest"])
        self.assertEqual(got, "Пятёрочка · plu 97001: рейтинг 4.8 (10 оценок), отзывов с текстом 7 · 5★ 5 4★ 1 3★ 0 2★ 0 1★ 1\n"
                              "страница 2 по 2, сортировка new. Фото и имён авторов у отзывов Пятёрочки нет (with_media не применим)\n"
                              "дата\t★\tполезно +/−\tтекст\n"
                              "2026-09-01\t5\t+3/−1\tВкусный кефир\n"
                              "\t2\t+0/−0\t\n"
                              "есть ещё: page=3")

    def test_no_reviews(self):
        got, urls = self.reviews(None, {"items": [], "has_next_page": False}, "https://5ka.ru/product/voda--5/")
        self.assertEqual(urls[1], f"{REVIEWS}/product-reviews?plu_id=5&page=1&page_size=20&sort=useful")
        self.assertEqual(got, "Пятёрочка · plu 5: рейтинг — (0 оценок), отзывов с текстом 0 · 5★ 0 4★ 0 3★ 0 2★ 0 1★ 0\n"
                              "страница 1 по 20, сортировка useful. Фото и имён авторов у отзывов Пятёрочки нет\n"
                              "дата\t★\tполезно +/−\tтекст\n(отзывов нет)")

    def test_reviews_the_site_did_not_answer_are_a_block_not_none(self):
        self.assertEqual(self.reviews(COUNT, None, "97001")[0], pyaterochka.BLOCKED)

    def test_unknown_sort(self):
        with patch.object(pyaterochka, "_tab") as tab:
            self.assertEqual(pyaterochka.reviews("97001", sort="best"), "sort: одно из useful, new, high, low")
        tab.assert_not_called()


CHECK_PAGE = "!!document.getElementById('__NEXT_DATA__') || location.pathname.includes('/xpvnsulc/')"
HOME = call("https://5ka.ru/", "5ka", wait_js="!!document.getElementById('__NEXT_DATA__')")


class TabTests(unittest.TestCase):
    def tab(self, paths, host="5ka.ru"):
        tab = MagicMock()
        paths = iter(paths)
        tab.js.side_effect = lambda expr: next(paths) if expr == "location.pathname" else host
        with patch.object(pyaterochka, "tab_for", return_value=tab) as tab_for:
            got = pyaterochka._tab()
        tab_for.assert_called_once_with("5ka.ru")
        self.assertIs(got, tab)
        return tab

    def test_tab_on_the_site_stays(self):
        tab = self.tab(["/catalog/"], "5ka.ru")
        tab.goto.assert_not_called()
        tab.close.assert_not_called()

    def test_tab_elsewhere_goes_home(self):
        self.assertEqual(self.tab([None], None).goto.call_args_list, [HOME])

    def test_a_stale_bot_check_page_is_reloaded_once(self):
        tab = self.tab(["/xpvnsulc/abc", "/"])
        self.assertEqual(tab.goto.call_args_list, [call("https://5ka.ru/", "5ka", wait_js=CHECK_PAGE)])
        tab.close.assert_not_called()

    def test_a_bot_check_that_stays_is_reported(self):
        tab = MagicMock()
        tab.js.return_value = "/xpvnsulc/abc"
        with patch.object(pyaterochka, "tab_for", return_value=tab), self.assertRaises(RuntimeError) as e:
            pyaterochka._tab()
        self.assertEqual(str(e.exception), pyaterochka.CHECKED)
        tab.close.assert_called_once()


class GetTests(unittest.TestCase):
    def get(self, *answers):
        tab = MagicMock()
        tab.js.side_effect = list(answers)
        with patch.object(pyaterochka, "pace") as self.pace, patch.object(pyaterochka.time, "sleep") as sleep, \
                patch.object(pyaterochka, "log") as log:
            got = pyaterochka._get(tab, "https://5d.5ka.ru/api/x")
        return got, tab, sleep, log

    def test_json_answer(self):
        got, tab, sleep, log = self.get({"s": 200, "b": '{"products": []}'})
        self.assertEqual(got, {"products": []})
        self.assertIn('fetch("https://5d.5ka.ru/api/x", {credentials: \'include\'})', tab.js.call_args.args[0])
        sleep.assert_not_called()
        tab.goto.assert_not_called()
        log.warning.assert_not_called()

    def test_every_request_takes_a_slot_of_the_shared_budget(self):
        self.get({"s": 200, "b": "[]"})
        self.pace.acquire.assert_called_once_with("5ka")

    def test_waf_page_renews_the_cookies_once(self):
        got, tab, _, log = self.get({"s": 403, "b": "<html>"}, {"s": 200, "b": "[1]"})
        self.assertEqual(got, [1])
        self.assertEqual(tab.goto.call_args_list, [HOME])
        log.warning.assert_called_once_with("5ka %s: %s non-JSON%s", "https://5d.5ka.ru/api/x", 403, "")

    def test_waf_page_twice_is_no_answer(self):
        got, tab, _, log = self.get({"s": 403, "b": "<html>"}, {"s": 0, "b": "TypeError: Failed to fetch"})
        self.assertIsNone(got)
        self.assertEqual(tab.goto.call_args_list, [HOME])
        self.assertEqual(log.warning.call_args_list[1], call("5ka %s: %s non-JSON%s", "https://5d.5ka.ru/api/x", 0, " again"))
        self.pace.blocked.assert_not_called()     # a network failure is not a bot check

    def test_waf_page_twice_records_check(self):
        got, _, _, _ = self.get({"s": 403, "b": "<html>"}, {"s": 403, "b": "<html>"})
        self.assertIsNone(got)
        self.pace.blocked.assert_called_once_with("5ka", "check", "ответ 403 не JSON и после перезагрузки вкладки")


ADD, PLUS, MINUS, BIN = ("product-detail-add-to-cart-button", "cart-button-increment-button", "cart-button-decrement-button",
                         "cart-button-remove-button")
OTHER = {"plu": "5", "qty": 1.5, "price": 199.9, "total": 299.85, "name": "Яблоки", "uom": "кг", "gone": False}


class Shop:
    """The product page and the cart the site keeps in localStorage. Buttons follow the quantity (none in the cart:
    «в корзину»; one: «+» and the bin; more: «+» and «−»); a click changes the cart unless the site ignores that button;
    a reload (any load after the first) shows what the server kept, when `kept` says so."""
    def __init__(self, qty=0, absent=(), ignored=(), kept=(), modal=False):
        self.qty, self.absent, self.ignored, self.kept, self.modal = qty, set(absent), set(ignored), list(kept), modal
        self.clicks, self.gotos, self.closed = [], [], 0

    def buttons(self):
        shown = {ADD} if not self.qty else {PLUS, MINUS if self.qty > 1 else BIN}
        return shown - self.absent

    def js(self, expr):
        if expr == pyaterochka.CART_JS:
            mine = [{"plu": "97001", "qty": float(self.qty), "price": 79.99, "total": 79.99 * self.qty, "name": "Кефир", "uom": "шт",
                     "gone": False}]
            return {"total": 777.5, "items": [OTHER] + (mine if self.qty else [])}
        if expr == "document.querySelector('h1')?.innerText || ''":
            return "Кефир 2,5%"
        if expr == "!!document.querySelector('[data-qa=\"delivery-modal\"]')":
            return self.modal
        if expr == pyaterochka.STATE_JS:
            return STATE
        qa = re.search(r'data-qa="([\w-]+)"', expr).group(1)
        assert "b.click()" in expr and "product-card-" in expr, expr      # the product's own button, not a card's below
        if qa not in self.buttons():
            return False
        self.clicks.append(qa)
        if qa not in self.ignored:
            self.qty = {ADD: 1, PLUS: self.qty + 1, MINUS: self.qty - 1, BIN: 0}[qa]
        return True

    def goto(self, url, site, wait_js=None):
        self.gotos.append((url, site, wait_js))
        if len(self.gotos) > 1 and self.kept:
            self.qty = self.kept.pop(0)

    def close(self):
        self.closed += 1


PAGE = ("https://5ka.ru/product/97001/", "5ka",
        "!!document.querySelector('[data-qa=\"product-detail-add-to-cart-button\"], [data-qa=\"cart-button-with-item\"]')")
RELOAD = ("https://5ka.ru/product/97001/", "5ka", "!!document.getElementById('__NEXT_DATA__')")
ADDED = "в корзине Пятёрочки: Кефир 2,5% — {} шт; корзина 777.5 ₽"
NOT_ADDED = "Пятёрочка не положила «Кефир 2,5%» в корзину (нет в наличии?)"
NOT_REMOVED = "не удалось убрать «Кефир 2,5%» из корзины Пятёрочки"


def change(fn, shop, *args):
    """fn(*args) on the shop's page: (answer, buttons clicked, pages loaded); the tab is closed once."""
    with patch.object(pyaterochka, "_tab", return_value=shop), patch.object(pyaterochka.time, "sleep"):
        got = fn(*args)
    assert shop.closed == 1
    return got, shop.clicks, shop.gotos


class AddToCartTests(unittest.TestCase):
    def test_add_presses_the_add_button_then_plus(self):
        got, clicks, gotos = change(pyaterochka.add_to_cart, Shop(), "https://5ka.ru/product/kefir--97001/", 3)
        self.assertEqual(clicks, [ADD, PLUS, PLUS])
        self.assertEqual(gotos, [PAGE, RELOAD])
        self.assertEqual(got, ADDED.format(3))

    def test_add_on_top_of_the_cart_presses_plus(self):
        got, clicks, _ = change(pyaterochka.add_to_cart, Shop(qty=2), "97001")
        self.assertEqual((got, clicks), (ADDED.format(3), [PLUS]))

    def test_the_answer_is_what_the_server_kept(self):
        got, clicks, _ = change(pyaterochka.add_to_cart, Shop(kept=[2]), "97001", 3)
        self.assertEqual((got, clicks), (ADDED.format(2), [ADD, PLUS, PLUS]))

    def test_quantity_is_one_to_thirty(self):
        for quantity, presses in ((1, 1), ("4", 4), (99, 30)):
            with self.subTest(quantity):
                got, clicks, _ = change(pyaterochka.add_to_cart, Shop(), "97001", quantity)
                self.assertEqual((len(clicks), got), (presses, ADDED.format(presses)))

    def test_quantity_below_one_is_refused_without_a_tab(self):
        for quantity in (0, -2):
            with self.subTest(quantity), patch.object(pyaterochka, "_tab") as tab:
                self.assertEqual(pyaterochka.add_to_cart("97001", quantity), "quantity — сколько штук положить в корзину, от 1")
            tab.assert_not_called()

    def test_no_add_button(self):
        got, clicks, gotos = change(pyaterochka.add_to_cart, Shop(absent=[ADD]), "97001", 2)
        self.assertEqual((got, clicks, gotos), (NOT_ADDED, [], [PAGE, RELOAD]))

    def test_add_button_the_site_ignores(self):
        got, clicks, _ = change(pyaterochka.add_to_cart, Shop(ignored=[ADD]), "97001", 2)
        self.assertEqual((got, clicks), (NOT_ADDED, [ADD]))

    def test_each_press_waits_until_the_cart_changes_at_most_six_seconds(self):
        for shop, waits in ((Shop(), [0.5, 0.5]), (Shop(ignored=[ADD]), [0.5] * 12)):
            with self.subTest(waits=len(waits)), patch.object(pyaterochka, "_tab", return_value=shop), \
                    patch.object(pyaterochka.time, "sleep") as sleep:
                pyaterochka.add_to_cart("97001", 2)
            self.assertEqual(sleep.call_args_list, [call(s) for s in [2] + waits + [3, 2]])   # hydration, presses, the reload

    def test_no_plus_on_top_of_the_cart(self):
        got, clicks, _ = change(pyaterochka.add_to_cart, Shop(qty=1, absent=[PLUS]), "97001", 2)
        self.assertEqual((got, clicks), (NOT_ADDED, []))

    def test_the_site_asks_for_an_address(self):
        got, clicks, gotos = change(pyaterochka.add_to_cart, Shop(modal=True), "97001", 3)
        self.assertEqual((clicks, gotos), ([ADD], [PAGE]))
        self.assertEqual(got, "Пятёрочка просит адрес доставки: выберите его на 5ka.ru (shop-chrome show), потом повторите")

    def test_not_a_plu(self):
        with patch.object(pyaterochka, "_tab") as tab, self.assertRaises(ValueError):
            pyaterochka.add_to_cart("https://5ka.ru/catalog/kefir/")
        tab.assert_not_called()


class RemoveFromCartTests(unittest.TestCase):
    def test_minus_down_to_the_bin(self):
        got, clicks, gotos = change(pyaterochka.remove_from_cart, Shop(qty=3), "https://5ka.ru/product/kefir--97001/")
        self.assertEqual((clicks, gotos), ([MINUS, MINUS, BIN], [PAGE, RELOAD]))
        self.assertEqual(got, "убрано из корзины Пятёрочки: Кефир 2,5%")

    def test_a_second_round_when_the_server_kept_some(self):
        got, clicks, gotos = change(pyaterochka.remove_from_cart, Shop(qty=2, kept=[1]), "97001")
        self.assertEqual((clicks, gotos), ([MINUS, BIN, BIN], [PAGE, RELOAD, RELOAD]))
        self.assertEqual(got, "убрано из корзины Пятёрочки: Кефир 2,5%")

    def test_kept_after_both_rounds(self):
        got, clicks, gotos = change(pyaterochka.remove_from_cart, Shop(qty=1, kept=[1, 1]), "97001")
        self.assertEqual((got, clicks, gotos), (NOT_REMOVED, [BIN, BIN], [PAGE, RELOAD, RELOAD]))

    def test_minus_the_site_ignores_stops_the_round(self):
        got, clicks, _ = change(pyaterochka.remove_from_cart, Shop(qty=2, ignored=[MINUS]), "97001")
        self.assertEqual((got, clicks), (NOT_REMOVED, [MINUS] * 2))

    def test_no_buttons(self):
        got, clicks, gotos = change(pyaterochka.remove_from_cart, Shop(qty=1, absent=[BIN]), "97001")
        self.assertEqual((got, clicks, gotos), (NOT_REMOVED, [], [PAGE, RELOAD, RELOAD]))

    def test_not_in_the_cart(self):
        got, clicks, gotos = change(pyaterochka.remove_from_cart, Shop(), "97001")
        self.assertEqual((got, clicks, gotos), ("«Кефир 2,5%» в корзине Пятёрочки нет", [], [PAGE, RELOAD]))

    def test_in_the_cart_only_after_the_reload(self):
        got, clicks, gotos = change(pyaterochka.remove_from_cart, Shop(kept=[2]), "97001")
        self.assertEqual((got, clicks, gotos), ("убрано из корзины Пятёрочки: Кефир 2,5%", [MINUS, BIN], [PAGE, RELOAD, RELOAD]))

    def test_not_a_plu(self):
        with patch.object(pyaterochka, "_tab") as tab, self.assertRaises(ValueError):
            pyaterochka.remove_from_cart("кефир")
        tab.assert_not_called()


CARD_URL = f"{API}/v2/stores/S1/products/97001?mode=delivery&include_restrict=true"
ADDRESS = "Пятёрочка просит адрес доставки: выберите его на 5ka.ru (shop-chrome show), потом повторите"


def kept(have, want, why):
    return f"⚠️ в корзине {have} шт., а не {want}: Кефир 2,5% — {why}"


class SetCartQuantityTests(unittest.TestCase):
    def set(self, shop, quantity, card=None):
        """set_cart_quantity on the shop's page with the product card the site would give: (answer, clicks, pages, card URLs)."""
        with patch.object(pyaterochka, "_get", return_value=card) as get:
            got = change(pyaterochka.set_cart_quantity, shop, "https://5ka.ru/product/kefir--97001/", quantity)
        return got + ([c.args[1] for c in get.call_args_list],)

    def test_from_the_cart_count_to_the_new_one(self):
        for qty, want, clicks, gotos, answer in (
                (3, 1, [MINUS, MINUS], [PAGE, RELOAD], ADDED.format(1)),          # fewer: «−»
                (1, 3, [PLUS, PLUS], [PAGE, RELOAD], ADDED.format(3)),            # more: «+» for the difference
                (2, "2", [], [PAGE], ADDED.format(2)),                            # the same: no press, no reload
                (2, 0, [MINUS, BIN], [PAGE, RELOAD], "убрано из корзины Пятёрочки: Кефир 2,5%"),   # 0: remove_from_cart
                (0, 2, [], [PAGE], "«Кефир 2,5%» в корзине Пятёрочки нет")):
            with self.subTest(qty=qty, want=want):
                self.assertEqual(self.set(Shop(qty=qty), want), (answer, clicks, gotos, []))

    def test_a_second_round_when_the_server_kept_another_count(self):
        self.assertEqual(self.set(Shop(qty=1, kept=[2]), 3), (ADDED.format(3), [PLUS] * 3, [PAGE, RELOAD, RELOAD], []))

    def test_kept_after_both_rounds(self):
        self.assertEqual(self.set(Shop(qty=30, kept=[29, 29]), 28),
                         (kept(29, 28, "Пятёрочка не подтвердила изменение"), [MINUS] * 3, [PAGE, RELOAD, RELOAD], []))

    def test_more_than_the_site_gives_names_its_limit(self):
        limits = {"max_qty_per_order": "10.0", "stock_limit": "59.00"}
        for qty, card, why in ((10, limits, "Пятёрочка продаёт не больше 10 шт. в один заказ"),
                               (11, limits, "Пятёрочка продаёт не больше 10 шт. в один заказ"),
                               (3, {**limits, "stock_limit": "3.00"}, "в магазине всего 3 шт."),
                               (3, limits, "Пятёрочка не подтвердила изменение"),
                               (3, None, "Пятёрочка не подтвердила изменение")):
            with self.subTest(qty=qty, card=card):
                got, clicks, gotos, urls = self.set(Shop(qty=qty, ignored=[PLUS]), 12, card)
                self.assertEqual((got, urls), (kept(qty, 12, why), [CARD_URL]))
                self.assertEqual((clicks, gotos), ([PLUS] * (24 - 2 * qty), [PAGE, RELOAD, RELOAD]))

    def test_thirty_presses_a_call(self):
        for shop, want, why in ((Shop(qty=1), 99, "не больше 30 нажатий за вызов — вызови ещё раз"),
                                (Shop(qty=1, kept=[30]), 31, "Пятёрочка не подтвердила изменение")):   # 30 were enough
            with self.subTest(want):
                got = self.set(shop, want, {})
                self.assertEqual(got, (kept(shop.qty, want, why), [PLUS] * 30, [PAGE, RELOAD], [CARD_URL]))

    def test_the_site_asks_for_an_address(self):
        self.assertEqual(self.set(Shop(qty=1, modal=True), 3), (ADDRESS, [PLUS], [PAGE], []))

    def test_below_zero(self):
        with patch.object(pyaterochka, "_tab") as tab:
            self.assertEqual(pyaterochka.set_cart_quantity("97001", -1), "quantity — сколько штук оставить в строке, от 0 (0 убирает строку)")
        tab.assert_not_called()


class CartTests(unittest.TestCase):
    def cart(self, answer):
        tab = MagicMock()
        tab.js.return_value = answer
        with patch.object(pyaterochka, "_tab", return_value=tab), patch.object(pyaterochka.time, "sleep") as sleep:
            got = pyaterochka.cart()
        self.assertEqual(tab.goto.call_args_list, [HOME])
        tab.js.assert_called_once_with(pyaterochka.CART_JS)
        tab.close.assert_called_once()
        sleep.assert_called_once_with(1.5)
        return got

    def test_cart(self):
        got = self.cart({"total": 459.83, "items": [
            {"plu": "97001", "qty": 2.0, "price": 79.99, "total": 159.98, "name": "Кефир 2,5%", "uom": "шт", "gone": False}, OTHER,
            {"plu": "7", "qty": 1, "price": None, "total": 0, "name": "Хлеб", "uom": None, "gone": True}]})
        self.assertEqual(got, "корзина Пятёрочки: итого 459.83 ₽\nplu\tкол-во\tцена ₽\tсумма ₽\tназвание\n"
                              "97001\t2 шт\t79.99\t159.98\tКефир 2,5%\n"
                              "5\t1.5 кг\t199.9\t299.85\tЯблоки\n"
                              "7\t1 \tNone\t0\tХлеб — нет в наличии")

    def test_empty_cart(self):
        self.assertEqual(self.cart({"items": []}), "корзина Пятёрочки пуста")


if __name__ == "__main__":
    unittest.main()
