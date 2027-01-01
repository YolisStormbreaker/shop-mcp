# Tasks

- [x] 1.1 `pace.SIGNS`: «Доступ ограничен» Авито — `check`; проверка — `test_pace.PageSignTests.test_block_pages_are_recognised`, `test_pace.BlockTests.test_each_kind_says_what_to_do`.
- [x] 1.2 `avito.py`: `shipping=0` по умолчанию, зажим в `SHIP_MAX=5`, `SHIP_JS` на один путь и `_shipping` по слоту `pace.acquire("avito")` на объявление; проверка — `test_avito`, `test_paced`, `test_watch`.
- [x] 1.3 `server.py`: `avito_search(shipping=0)` и обновлённые инструкция/докстринг; проверка — `test_server`, полный набор.
- [x] 1.4 Ответ `{blocked: true}` на запросе доставки — `check` в `avito_search`, `avito_item` и `watch`; `avito_item` показывает предупреждение; проверка — `test_avito`, `test_watch`, `test_pace`.
- [x] 2.1 `.venv/bin/python -B -m unittest` — 1295 OK.
- [x] 2.2 `openspec validate --all --strict`.
- [x] 2.3 Живое: пользователь прошёл проверку; `./shop-pace clear avito` — остановки в журнале нет (истекла).
