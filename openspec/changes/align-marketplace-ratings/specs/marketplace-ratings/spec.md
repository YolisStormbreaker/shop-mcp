# marketplace-ratings Specification

## ADDED Requirements

### Requirement: Рейтинг в поиске Яндекса отдельными колонками

`ym_search` SHALL выводить рейтинг, число оценок и число покупок отдельными колонками `рейтинг`, `оценок`, `купили`, разбирая строку карточки вида «4.8 (10) · 100 купили»; при отсутствии части данных соответствующая колонка остаётся пустой.

#### Scenario: Строка рейтинга разобрана

- **WHEN** карточка Яндекса содержит строку «4.8 (10) · 100 купили»
- **THEN** колонки содержат `4.8`, `10`, `100` (`test_ym.YmSearchTests.test_page_of_cards_without_duplicates`, `test_ym.YmSearchTests.test_rating_count_and_purchases_are_parsed`)

#### Scenario: Неполная строка не ломает разбор

- **WHEN** строка рейтинга пустая или содержит только часть полей
- **THEN** недостающие значения пустые, лишний разделитель `·` игнорируется (`test_ym.YmSearchTests.test_rating_count_and_purchases_are_parsed`, `test_ym.YmSearchTests.test_empty_page`)

### Requirement: Рейтинг и оценки в карточке Яндекса

`ym_item` SHALL выводить рейтинг и число оценок раздельно: `рейтинг: 4.9 · оценок: 13K`; при отсутствии рейтинга строка не выводится.

#### Scenario: Полная карточка с рейтингом

- **WHEN** карточка отдаёт `4.9 (13K) ·`
- **THEN** вывод содержит `рейтинг: 4.9 · оценок: 13K` (`test_ym.YmItemTests.test_full_card`)

#### Scenario: Карточка без рейтинга

- **WHEN** рейтинг на карточке пустой
- **THEN** строка рейтинга отсутствует и остальной вывод не меняется (`test_ym.YmItemTests.test_bare_card_by_relative_link`)

### Requirement: Ограничение числа отзывов в поиске AliExpress обозначено

`ali_search` SHALL сообщать в шапке выдачи, что рейтинг есть, а число отзывов поиск AliExpress не отдаёт; число отзывов остаётся в `ali_item` и `ali_reviews`. Дополнительные запросы для этого MUST NOT выполняться.

#### Scenario: Шапка поиска AliExpress

- **WHEN** выводится результат `ali_search`
- **THEN** вторая строка шапки содержит фразу про число отзывов и ссылку на `ali_item`/`ali_reviews` (`test_ali.SearchTests.test_rows_across_pages`)

### Requirement: Рейтинг и отзывы на местах у пяти маркетплейсов

`ozon_search`, `ozon_item`, `ozon_reviews`, `wb_search`, `wb_item`, `wb_reviews`, `ali_item`,
`ali_reviews`, `ym_search`, `ym_item`, `ym_reviews`, `lamoda_search`, `lamoda_item`,
`lamoda_reviews` SHALL отдавать рейтинг товара и отзывы (текст, звёзды, дату и автора в записи)
в объёме, который даёт сайт; распределение звёзд SHALL быть у Ozon, Wildberries и Яндекса.

#### Scenario: Существующие тесты подтверждают рейтинг и отзывы

- **WHEN** выполняются тесты пяти модулей
- **THEN** поиск и карточка содержат рейтинг/отзывы, а инструменты отзывов возвращают сводку и строки отзывов (`.venv/bin/python -B -m unittest test_ozon test_wb test_ali test_ym test_lamoda`)
