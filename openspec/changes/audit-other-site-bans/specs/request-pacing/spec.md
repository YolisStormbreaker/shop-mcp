# Spec Delta

## ADDED Requirements

### Requirement: Проверка Ozon распознаётся по заголовку Antibot Challenge Page

Короткая страница с заголовком `Antibot Challenge Page` SHALL записываться `pace` как `check`, чтобы загрузка
через `tab.goto` или `capture` сразу останавливала Ozon до прохождения проверки пользователем.

#### Scenario: Antibot Challenge Page даёт check

- **WHEN** `pace.check_page("ozon", probe)` видит заголовок `Antibot Challenge Page` на короткой странице
- **THEN** записывается блокировка вида `check` с текстом «проверка Ozon (Antibot Challenge)» (`test_pace.PageSignTests.test_block_pages_are_recognised`)

### Requirement: 401 и 403 Перекрёстка не считаются ограничением частоты

`grocery.perekrestok._call` SHALL NOT записывать `pace.blocked` вида `throttle` после неавторизованного
401/403, даже если страница уже перезагружалась: это сессия или отказ API, а не просьба реже. Остановку
SHALL давать только страница проверки ServicePipe через `tab.goto` и `pace.check_page`.

#### Scenario: Отказ после обновления не останавливает группу

- **WHEN** `_call(tab, "get", "/basket")` получает 403 дважды, между попытками `_renew` обновил страницу без проверки
- **THEN** `pace.blocked` не вызывается, а ошибка возвращается вызывающему (`test_perekrestok.CallTests.test_still_refused_after_renewal`)

#### Scenario: Страница проверки по-прежнему останавливает

- **WHEN** после обновления страница Перекрёстка показывает `/xpvnsulc/`
- **THEN** бросается ошибка проверки ServicePipe, а при живом `tab.goto` её фиксирует `pace.check_page` (`test_perekrestok.TabTests.test_bot_check`, `test_perekrestok.CallTests.test_renewal_shows_the_bot_check`)

### Requirement: Повторный не-JSON Пятёрочки с HTTP-статусом записывается как check

Если API Пятёрочки после перезагрузки вкладки снова отвечает не-JSON с ненулевым HTTP-статусом (HTML-страница
WAF), `_get` SHALL записывать `pace.blocked("5ka", "check", ...)`; сетевой сбой со статусом 0 остановку MUST NOT
записывать.

#### Scenario: WAF дважды подряд

- **WHEN** `_get` получает 403 `<html>` и после перезагрузки вкладки снова 403 `<html>`
- **THEN** возвращается None, а в `pace` пишется `check` с «ответ 403 не JSON и после перезагрузки вкладки» (`test_pyaterochka.GetTests.test_waf_page_twice_records_check`)

#### Scenario: Сетевой сбой не считается проверкой

- **WHEN** первая попытка вернула 403 HTML, а вторая — статус 0 (сеть)
- **THEN** `pace.blocked` не вызывается (`test_pyaterochka.GetTests.test_waf_page_twice_is_no_answer`)

### Requirement: Клики отзывов и корзины Яндекс Маркета и AliExpress берут слот pace

Клики Яндекс Маркета, меняющие состояние (чип сортировки и вариант отзывов, догрузка отзывов, кнопка
«В корзину»), SHALL вызывать `pace.acquire("ym")` перед кликом; клик «В корзину» AliExpress SHALL вызывать
`pace.acquire("ali")`.

#### Scenario: Клики Маркета и AliExpress платятся бюджетом

- **WHEN** `ym._sorted_reviews` делает клики варианта/сортировки/догрузки, `ym._add` нажимает «В корзину», а `ali._click_js` кликает кнопку корзины
- **THEN** перед каждым кликом берётся слот соответствующего сайта (`test_paced.PacedTests.test_ym_review_clicks_take_slots`, `test_ym.YmReviewsTests.test_sort_clicks_take_a_slot`, `test_ym.YmAddToCartTests.test_the_buy_click_takes_a_slot`, `test_paced.PacedTests.test_page_requests`)
