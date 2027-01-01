# Tasks

- [x] 1.1 `pace.SIGNS`: `Antibot Challenge Page` → `check` Ozon; проверка — `test_pace.PageSignTests.test_block_pages_are_recognised`.
- [x] 1.2 `grocery/perekrestok.py`: убрать `pace.blocked(..., "throttle", ...)` на 401/403 после обновления; проверка — `test_perekrestok.CallTests.test_still_refused_after_renewal`, `test_perekrestok.TabTests.test_bot_check`.
- [x] 1.3 `grocery/pyaterochka.py`: повторный не-JSON с HTTP-статусом → `pace.blocked("5ka", "check", ...)`, сетевой сбой (0) не блокирует; проверка — `test_pyaterochka.GetTests`.
- [x] 1.4 `ym.py`: клики отзывов (`_sorted_reviews`, `_redraw`) и «В корзину» (`_add`) берут `pace.acquire("ym")`; проверка — `test_paced.PacedTests.test_ym_review_clicks_take_slots`, `test_ym.YmReviewsTests.test_sort_clicks_take_a_slot`, `test_ym.YmAddToCartTests.test_the_buy_click_takes_a_slot`.
- [x] 1.5 `ali.py`: `_click_js` берёт `pace.acquire("ali")`; проверка — `test_paced.PacedTests.test_page_requests`.
- [x] 2.1 `.venv/bin/python -B -m unittest` — 1299 OK.
- [x] 2.2 `openspec validate --all --strict`.
