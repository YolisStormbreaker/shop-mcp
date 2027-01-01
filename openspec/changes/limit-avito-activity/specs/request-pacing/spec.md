# Spec Delta

## ADDED Requirements

### Requirement: Страница «Доступ ограничен» Авито классифицируется как проверка

Страница Авито «Доступ ограничен: проблема с IP» с чекбоксом и капчей SHALL записываться `pace` как `check`, а не `throttle`: её проходит пользователь, после чего вызывается `./shop-pace clear avito`. Отказ SHALL вести к `shop-chrome show` → проверка → `shop-pace clear avito`. Тот же ответ на запросе доставки в `avito_search`, `watch` и `avito_item` SHALL тоже записываться как `check`, а `avito_item` SHALL показать предупреждение с советом пройти проверку.

#### Scenario: Признак Авито даёт вид check

- **WHEN** `pace.check_page("avito", probe)` видит заголовок или короткий текст «Доступ ограничен: проблема с IP»
- **THEN** записывается блокировка вида `check` с советом пройти проверку и выполнить `shop-pace clear avito`, а не `throttle` (`test_pace.PageSignTests.test_block_pages_are_recognised`, `test_pace.BlockTests.test_each_kind_says_what_to_do`)

#### Scenario: Проверка на запросе доставки тоже записывается как check

- **WHEN** `avito_search`, `watch` или `avito_item` получают `{blocked: true}` от запроса доставки
- **THEN** в `pace` пишется `check`, а карточка `avito_item` показывает «⚠️» и совет пройти проверку (`test_avito.SearchTests.test_security_check_midway`, `test_avito.ItemTests.test_delivery_lookup_block_is_recorded_and_shown`, `test_watch.MainTests.test_security_check_stops_the_run`)

### Requirement: Активность на Авито ограничена размером пакета и слотами pace

`avito_search` SHALL по умолчанию не запрашивать цены доставки (`shipping=0`), а переданное `shipping` SHALL зажиматься в `0…5` (`SHIP_MAX=5`). Каждый запрос цены доставки по объявлению SHALL быть отдельным запросом с собственным слотом `pace.acquire("avito")` и SHALL прекращать пакет при ответе о проверке Авито, не запрашивая остальные объявления. Страница объявления в `avito_item` SHALL читать доставку одним запросом со своим слотом.

#### Scenario: Поиск по умолчанию не гоняет запросы доставки

- **WHEN** вызывается `avito_search` без параметра `shipping`
- **THEN** делается одна загрузка страницы поиска, а запросы доставки не отправляются (`test_avito.SearchTests.test_default_does_not_fetch_delivery`)

#### Scenario: Пакет доставки ограничен и идёт по одному слоту pace

- **WHEN** `avito_search` получает `shipping=3` или `shipping=99`
- **THEN** запрашивается не больше 5 объявлений, перед каждым берётся отдельный слот `pace.acquire("avito")`, а при проверке Авито на очередном объявлении остальные не запрашиваются (`test_avito.SearchTests.test_shipping_is_clamped_to_ship_max`, `test_avito.ShippingTests.test_paths_go_to_the_page_script`, `test_avito.ShippingTests.test_security_check_stops_the_rest`, `test_avito.SearchTests.test_security_check_midway`, `test_paced.PacedTests.test_page_requests`, `test_watch.MainTests.test_shipping_batch_is_capped_to_ship_max`)

#### Scenario: Плановая проверка watch тоже укладывается в предел

- **WHEN** `watch` находит больше 5 новых объявлений
- **THEN** он проверяет не больше `SHIP_MAX` за запуск, по одному слоту на объявление; остальные остаются неотмеченными до следующего запуска (`test_watch.MainTests.test_shipping_batch_is_capped_to_ship_max`, `test_watch.MainTests.test_new_listings_working_first_then_cheapest`)
