# tool-reliability Specification

## ADDED Requirements

### Requirement: Повтор вызова при навигации вкладки

`Tab.js` SHALL один раз повторить `Runtime.evaluate` при ошибке «Inspected target navigated or closed»; устойчивая ошибка MUST быть проброшена.

#### Scenario: Вкладка начала навигацию во время вызова

- **WHEN** первый `Runtime.evaluate` падает с «navigated or closed», а следующий отвечает значением
- **THEN** `Tab.js` возвращает значение, не падая (`test_cdp.TabTests`, `test_dns`)

#### Scenario: Ошибка не транзиентная

- **WHEN** «navigated or closed» повторяется и на второй попытке
- **THEN** исключение пробрасывается (`test_cdp.TabTests`)

### Requirement: Устойчивый разбор карточек и ответов

Инструменты SHALL не падать на отсутствующих/нечисловых полях карточек и `null`-полях JSON: `doctorhead_search` читает цену/id через `.get` и терпимый рейтинг, `wb_item` принимает продавца списком, `orders` разворачивает `null`-блоки.

#### Scenario: Карточка Dr.Head без цены

- **WHEN** в карточке поиска нет ключа `price` или `id`
- **THEN** строка выводится с пустыми ячейками, без `KeyError` (`test_doctorhead.SearchTests`)

#### Scenario: Поставщик WB пришёл массивом

- **WHEN** сохранённый ответ поставщика — список словарей
- **THEN** `wb_item` выбирает поставщика по имени/первому и не падает (`test_wb.ItemTests`)

#### Scenario: Null-поля в заказах

- **WHEN** страница заказа содержит `totalPrice: null` или пустые атрибуты
- **THEN** заказ выводится без исключения (`test_orders`)

### Requirement: Понятные ответы на ошибки и валидация

Инструменты SHALL возвращать текст ошибки/отказа вместо протокольного исключения для разлогина WB, 417 Перекрёстка, тела HTTP 400 ВкусВилла, отсутствия размеров/региона Lamoda, нечисловой цены Digi и `quantity < 1` в `add_to_cart`.

#### Scenario: Разлогин WB в корзине

- **WHEN** страница WB показывает разлогин
- **THEN** `wb_cart`/мутаторы корзины возвращают текст `⚠️ не выполнен вход…`, не Raise (`test_wb.CartTests`)

#### Scenario: Ошибка удаления AliExpress

- **WHEN** после delete строка осталась в корзине
- **THEN** ответ начинается с `⚠️ удалено строк: … остались…` (`test_ali.CartTests`)

#### Scenario: Неположительный quantity

- **WHEN** `add_to_cart` получает `quantity <= 0`
- **THEN** возвращается текст о количестве от 1, запрос к сайту не уходит (`test_lenta`, `test_lavka`, `test_pyaterochka`, `test_vkusvill`, `test_perekrestok`, `test_samokat`, `test_goldapple`)

### Requirement: Точные фильтры и явные отказы продуктовых

Продуктовые SHALL сравнивать тег с названием фильтра точно (без подстрочной инверсии), `lavka` SHALL искать тег-атрибут без текстового запроса, `lenta_reviews` SHALL явно сообщать о неподдерживаемых параметрах, `vkusvill` SHALL включать тело HTTP-ошибки.

#### Scenario: Тег «сахар» не превращается в «без сахара»

- **WHEN** передан тег `сахар` и точного фильтра нет
- **THEN** применяется текстовый поиск, а не фильтр «без сахара» (`test_lenta`, `test_lavka`, `test_pyaterochka`, `test_perekrestok`, `test_samokat`)

#### Scenario: Неподдерживаемая сортировка Ленты

- **WHEN** `lenta.reviews` вызывают с `sort != useful` или `page != 1`
- **THEN** возвращается объяснение без запроса к сайту (`test_lenta`)

### Requirement: Короткие ссылки Ozon и AliExpress

`ozon_item`/`ozon_reviews`/корзина Ozon и `ali_item`/`ali_reviews`/корзина AliExpress SHALL принимать короткие ссылки `ozon.ru/t/…` и `ali.click/…`: одна навигация во вкладке под `pace`, чтение `location.href`, затем существующий разбор sku/id. Для обычных id/ссылок сетевых запросов добавляться MUST NOT; неразрешённая ссылка MUST давать понятную ошибку.

#### Scenario: Короткая ссылка Ozon

- **WHEN** передан `https://ozon.ru/t/…`, редирект приводит на `/product/<sku>/`
- **THEN** выполняется один `goto` с сайтом `ozon`, возвращается sku; обычный url не открывает вкладку, неразрешённая ссылка даёт `ValueError` (`test_ozon.ShortLinkTests`)

#### Scenario: Короткая ссылка AliExpress

- **WHEN** передан `https://ali.click/…`, редирект приводит на `/item/<id>.html`
- **THEN** выполняется один `goto` с сайтом `ali`, возвращается id товара; `ali.click` относится к бюджету `ali` (`test_ali.ShortLinkTests`, `test_pace.BlockTests.test_site_of_and_check_site`)

### Requirement: Гигиена логов и статуса

`logged()` SHALL не считать легенду `shop_limits` предупреждением; офлайн-тесты MUST NOT дописывать `logs/shop.log`; `shop_status` SHALL перехватывать `OSError`/`TimeoutExpired`.

#### Scenario: Полный прогон тестов не пишет в лог

- **WHEN** выполняется `.venv/bin/python -B -m unittest`
- **THEN** число строк `logs/shop.log` не меняется (`test_citilink`, `test_vkusvill`, `test_server`)
