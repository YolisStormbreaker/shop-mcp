"""stores.py: which store sells what — a store is a specialist (its categories) or broad (everything but); the answers
of shop_stores() and the routing lines of the server's instructions come from that one table.
Run: .venv/bin/python -B -m unittest -v test_stores"""
import unittest

import grocery
import pace
import stores
from stores import Store

TABLE = {"ozon": Store("Ozon", lacks={"used"}, note="маркетплейс"),
         "dns": Store("DNS", sells={"phones", "computers", "audio"}, note="техника"),
         "drhead": Store("Dr.Head", sells={"audio"}, core={"audio"}, note="наушники и Hi-Fi"),
         "avito": Store("Авито", sells={"used"})}


class StoreTests(unittest.TestCase):
    def test_a_store_is_either_a_specialist_or_broad_with_known_categories(self):
        for kw in ({}, {"sells": {"audio"}, "lacks": {"used"}}, {"sells": {"sound"}}, {"lacks": {"sound"}}, {"sells": set()},
                   {"sells": {"audio"}, "core": {"phones"}}, {"lacks": {"used"}, "core": {"used"}}):     # strong only in what it sells
            with self.subTest(kw), self.assertRaises(ValueError):
                Store("X", **kw)
        self.assertTrue(Store("X", lacks=set()).has("food"))          # a broad store that sells everything

    def test_has(self):
        self.assertEqual([TABLE["ozon"].has("audio"), TABLE["ozon"].has("used"), TABLE["dns"].has("phones"), TABLE["dns"].has("used")],
                         [True, False, True, False])

    def test_a_broad_store_with_no_exceptions_sells_everything(self):
        self.assertEqual(Store("X", lacks=set()).what(), "всё")

    def test_what_lists_a_specialist_categories_in_table_order(self):
        self.assertEqual(TABLE["dns"].what(), "phones, computers, audio")

    def test_the_real_table_is_well_formed(self):
        self.assertGreater(len(stores.STORES), 10)
        for key, s in stores.STORES.items():
            with self.subTest(key):
                self.assertTrue(s.name and s.note, key)
        for cat in stores.CATEGORIES:                                 # every category has somewhere to go
            self.assertTrue(stores.where(cat), cat)

    def test_every_store_on_the_map_is_in_the_pace_budget(self):
        for key in stores.STORES:
            sites = grocery.STORES if key == "grocery" else {key}
            for site in sites:
                with self.subTest(site=site):
                    self.assertIn(site, pace.POLICY)


class AnswerTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(setattr, stores, "STORES", stores.STORES)
        stores.STORES = TABLE

    def test_where_puts_the_stores_strong_in_it_first(self):
        self.assertEqual(stores.where("audio"), ["drhead", "dns", "ozon"])           # strong in audio, other specialists, the broad
        self.assertEqual(stores.where("phones"), ["dns", "ozon"])
        self.assertEqual(stores.where("used"), ["avito"])

    def test_one_category(self):
        self.assertEqual(stores.answer("audio").splitlines(),
                         ["audio — наушники, колонки, Hi-Fi и плееры, усилители и ЦАП, микрофоны",
                          "специализированные (сначала сильные в этой категории):",
                          "- Dr.Head (drhead_*) — наушники и Hi-Fi",
                          "- DNS (dns_*) — техника",
                          "широкий ассортимент:",
                          "- Ozon (ozon_*) — маркетплейс"])

    def test_the_whole_map(self):
        lines = stores.answer().splitlines()
        self.assertEqual(lines[0], "магазины и что в них искать (category — для shop_stores(category)):")
        self.assertIn("Ozon (ozon_*): всё, кроме used — маркетплейс", lines)
        self.assertIn("DNS (dns_*): phones, computers, audio — техника", lines)
        self.assertIn("категории:", lines)
        self.assertIn("audio — наушники, колонки, Hi-Fi и плееры, усилители и ЦАП, микрофоны", lines)

    def test_an_unknown_category_lists_the_known_ones(self):
        self.assertTrue(stores.answer("sound").startswith("нет такой категории «sound»: phones, computers, "), stores.answer("sound"))

    def test_routing_lines_name_the_specialists_of_each_category(self):
        self.assertEqual(stores.routing(), ["phones, computers: DNS", "audio: Dr.Head, DNS", "used: Авито",   # one line for one set
                                            "везде, кроме названного у них: Ozon"])


class RealTableTests(unittest.TestCase):
    def test_where_keeps_table_order_among_strong_specialists(self):
        keys = stores.where("appliances_small")
        self.assertEqual(keys[:4], ["mvideo", "eldorado", "holodilnik", "technopark"])    # all strong: table order
        self.assertTrue(all("appliances_small" in stores.STORES[k].core for k in keys[:4]))
        self.assertFalse(any("appliances_small" in stores.STORES[k].core for k in keys[4:]))

    def test_a_category_without_specialists_has_only_the_broad_section(self):
        lines = stores.answer("health").splitlines()
        self.assertEqual(lines[0], "health — " + stores.CATEGORIES["health"])
        self.assertEqual(lines[1], "широкий ассортимент:")
        self.assertNotIn("специализированные (сначала сильные в этой категории):", lines)
        self.assertEqual([line.split(" (")[0][2:] for line in lines[2:]],
                         ["Ozon", "Wildberries", "Яндекс Маркет", "ОНЛАЙН ТРЕЙД.РУ"])

    def test_routing_skips_categories_without_specialists(self):
        lines = stores.routing()
        with_specialists = {c for c in stores.CATEGORIES
                            if any(stores.STORES[k].lacks is None for k in stores.where(c))}
        listed = {c for line in lines[:-1] for c in line.split(":")[0].split(", ")}
        self.assertEqual(listed, with_specialists)
        self.assertFalse(with_specialists & {"hobby", "pets", "health"})
        for line in lines[:-1]:
            self.assertTrue(line.split(": ", 1)[1].strip(), line)
        self.assertTrue(lines[-1].startswith("везде, кроме названного у них:"))


if __name__ == "__main__":
    unittest.main()
