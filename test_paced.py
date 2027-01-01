"""Every channel to a shop asks the shared budget (pace) for its slot before it goes out: the requests inside a page,
the site's API from the host (WB's public JSON, ВкусВилл's API), and Авито's in-page batch at its size.
cdp's page loads and page_json are in test_cdp, the modules' own fetch helpers in their tests.
No requests to shops.  Run: .venv/bin/python -B -m unittest -v test_paced"""
import io
import json
import unittest
from unittest.mock import MagicMock, call, patch

import ali
import avito
import messenger
import orders
import reviews
import wb
import ym
from grocery import lavka, pyaterochka, samokat, vkusvill


class PacedTests(unittest.TestCase):
    def asks(self, module, fn, want):
        with patch.object(module, "pace") as pace:
            fn()
        self.assertEqual(pace.acquire.call_args_list, want)

    def test_page_requests(self):
        tab = MagicMock()
        tab.js.return_value = {}
        cases = [(avito, lambda: avito._shipping(tab, ["/a", "/b", "/c"]),
                  [call("avito"), call("avito"), call("avito")]),   # one slot per item, spaced by the budget
                 (avito, lambda: avito._shipping(tab, []), []),
                 (ali, lambda: ali._click_js(tab, "x"), [call("ali")]),
                 (lavka, lambda: lavka._post(tab, "cart/v1/retrieve", {}), [call("lavka")]),
                 (lavka, lambda: lavka._click(tab, ".plus"), [call("lavka")]),
                 (samokat, lambda: samokat._call(tab, "cart", {}), [call("samokat")]),
                 (vkusvill, lambda: vkusvill._cart(tab), [call("vkusvill")]),
                 (orders, lambda: orders._ali_detail(tab, "8100"), [call("ali")]),
                 (reviews, lambda: reviews._ali_first_page(tab), [call("ali")])]
        for module, fn, want in cases:
            with self.subTest(module.__name__, want=want):
                self.asks(module, fn, want)

    def test_the_site_s_api_from_this_host(self):
        reply = MagicMock()
        reply.__enter__.return_value = io.BytesIO(b'{"result": {"content": [{"text": "{\\"ok\\": true, \\"data\\": 1}"}]}}')
        with patch.object(wb.urllib.request, "urlopen", return_value=reply):
            self.asks(wb, lambda: wb._get("https://card.wb.ru/x"), [call("wb")])
        reply.__enter__.return_value = io.BytesIO(json.dumps({"result": {"content": [{"text": json.dumps({"ok": True, "data": 1})}]}}).encode())
        with patch.object(vkusvill.urllib.request, "urlopen", return_value=reply):
            self.asks(vkusvill, lambda: vkusvill._mcp("vkusvill_shops", {}), [call("vkusvill")])

    def test_cart_writes_and_rpc_take_slots(self):
        tab = MagicMock()
        tab.js.return_value = False
        with patch.object(pyaterochka, "pace") as pace, patch.object(pyaterochka, "_qty", return_value=0):
            pyaterochka._press(tab, pyaterochka.ADD, "97001")
        self.assertEqual(pace.acquire.call_args_list, [call("5ka")])
        with patch.object(samokat, "pace") as pace, patch.object(samokat, "_qty", return_value=0):
            samokat._set(tab, "p1", 2)
        self.assertEqual(pace.acquire.call_args_list, [call("samokat")])
        with patch.object(vkusvill, "pace") as pace:
            vkusvill._click(tab, "x", "1", 0)
        self.assertEqual(pace.acquire.call_args_list, [call("vkusvill")])
        tab = MagicMock()
        tab.js.return_value = {"out": [{"result": 1}, {"result": 2}]}
        with patch.object(messenger, "_on_avito"), patch.object(messenger, "pace") as pace:
            got = messenger._rpc(tab, ("m1", {}), ("m2", {}))
        self.assertEqual((got, pace.acquire.call_args_list), ([1, 2], [call("avito", cost=2)]))

    def test_ym_step_click_takes_a_slot(self):
        tab = MagicMock()
        tab.js.side_effect = [True, [10, 20], None]
        with patch.object(ym, "pace") as pace, patch.object(ym, "_row", return_value={"qty": 2}), \
                patch.object(ym.time, "sleep"):
            ym._step(tab, {"sku": "1", "qty": 1}, 1, "PLUS")
        self.assertEqual(pace.acquire.call_args_list, [call("ym")])

    def test_ym_review_clicks_take_slots(self):
        tab = MagicMock()
        tab.js.return_value = ""
        with patch.object(ym, "pace") as pace, patch.object(ym.time, "sleep"):
            ym._sorted_reviews(tab, "low", True)
        self.assertEqual(pace.acquire.call_args_list, [call("ym"), call("ym"), call("ym")])

    def test_vkusvill_filtered_search_fetches_the_sites_page_with_a_slot(self):
        tab = MagicMock()
        tab.js.return_value = []
        with patch.object(vkusvill, "_tab", return_value=tab), patch.object(vkusvill, "pace") as pace:
            got = vkusvill._filtered("сыр", "веган", "popular", 1, 10)
        self.assertEqual(got["items"], [])
        self.assertEqual(pace.acquire.call_args_list, [call("vkusvill")])


if __name__ == "__main__":
    unittest.main()
