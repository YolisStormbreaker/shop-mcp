# Spec Delta

## MODIFIED Requirements

### Requirement: Ассортимент специалиста или широкого магазина

Магазин SHALL быть либо специалистом (`sells` перечисляет категории, которые он продаёт), либо широким (`lacks` перечисляет категории, которых нет; пустой `lacks` означает «продаёт всё»). `has(category)` SHALL проверять наличие категории, а `what()` SHALL описывать ассортимент: список категорий специалиста, «всё, кроме …» широкого магазина или «всё».

#### Scenario: Проверка наличия категории

- **WHEN** у широкого магазина Ozon спрашивают наличие `audio` и `used`, а у специалиста DNS — `phones` и `used`
- **THEN** Ozon отвечает «есть» для `audio` и «нет» для `used`, DNS — «есть» для `phones` и «нет» для `used` (`test_stores.StoreTests.test_has`)

#### Scenario: Описание ассортимента в карте магазинов

- **WHEN** выводится вся карта магазинов
- **THEN** строка Ozon содержит `всё, кроме used`, а строка DNS перечисляет его категории (`test_stores.AnswerTests.test_the_whole_map`)

#### Scenario: Широкий магазин без исключений

- **WHEN** у широкого магазина `Store("X", lacks=set())` вызывается `what()`
- **THEN** возвращается `всё` (`test_stores.StoreTests.test_a_broad_store_with_no_exceptions_sells_everything`)

#### Scenario: Список категорий специалиста в what()

- **WHEN** у специалиста DNS вызывается `what()`
- **THEN** возвращается перечисление его категорий в порядке `CATEGORIES`: `phones, computers, audio` (`test_stores.StoreTests.test_what_lists_a_specialist_categories_in_table_order`)

### Requirement: Порядок магазинов в категории

`where(category)` SHALL возвращать магазины категории в порядке: сначала специалисты, сильные в этой категории (`core`), затем остальные специалисты, затем широкие магазины; внутри каждой группы SHALL сохраняться порядок таблицы `STORES`.

#### Scenario: Специалисты сильные в категории идут первыми

- **WHEN** запрашивается `where("audio")`
- **THEN** возвращается `["drhead", "dns", "ozon"]`: сильный в аудио Dr.Head, затем специалист DNS, затем широкий Ozon (`test_stores.AnswerTests.test_where_puts_the_stores_strong_in_it_first`)

#### Scenario: Специалист и широкий магазин в порядке таблицы

- **WHEN** запрашивается `where("phones")` на тестовой таблице
- **THEN** возвращается `["dns", "ozon"]`: специалист DNS идёт перед широким Ozon (`test_stores.AnswerTests.test_where_puts_the_stores_strong_in_it_first`)

#### Scenario: Категория только с широким магазином

- **WHEN** запрашивается `where("tv_photo")` на тестовой таблице
- **THEN** возвращается `["ozon"]`, потому что специалиста в этой категории в таблице нет, а широкий Ozon её продаёт (`test_stores.AnswerTests` использует ту же таблицу `TABLE`)

#### Scenario: Несколько сильных специалистов сохраняют порядок таблицы

- **WHEN** запрашивается `where("appliances_small")` на реальной таблице `stores.STORES`
- **THEN** сильные специалисты идут в порядке таблицы: `mvideo`, `eldorado`, `holodilnik`, `technopark`, и все они стоят раньше остальных специалистов и широких магазинов (`test_stores.RealTableTests.test_where_keeps_table_order_among_strong_specialists` на реальной таблице)

### Requirement: Ответ shop_stores

`stores.answer(category="")` SHALL при пустой категории возвращать карту всех магазинов и список категорий, а при заданной — магазины категории, разделённые на специализированные и широкий ассортимент. Для неизвестной категории SHALL возвращаться `нет такой категории «…»:` с перечислением известных категорий.

#### Scenario: Ответ по одной категории

- **WHEN** выводится `answer("audio")` на тестовой таблице
- **THEN** строки содержат описание категории, раздел «специализированные (сначала сильные в этой категории):» с Dr.Head и DNS и раздел «широкий ассортимент:» с Ozon (`test_stores.AnswerTests.test_one_category`)

#### Scenario: Вся карта магазинов

- **WHEN** выводится `answer()` без категории
- **THEN** первая строка — `магазины и что в них искать (category — для shop_stores(category)):`, далее строки магазинов и раздел `категории:` (`test_stores.AnswerTests.test_the_whole_map`)

#### Scenario: Неизвестная категория

- **WHEN** запрашивается `answer("sound")`
- **THEN** ответ начинается с `нет такой категории «sound»:` и перечисляет известные категории (`test_stores.AnswerTests.test_an_unknown_category_lists_the_known_ones`)

#### Scenario: Категория без специалистов

- **WHEN** запрашивается `answer("health")` на реальной таблице
- **THEN** вывод содержит строку категории и раздел «широкий ассортимент:» с магазинами Ozon, Wildberries, Яндекс Маркет и ОНЛАЙН ТРЕЙД.РУ, а раздел «специализированные…» отсутствует (`test_stores.RealTableTests.test_a_category_without_specialists_has_only_the_broad_section`)

### Requirement: Строки маршрутизации инструкций

`stores.routing()` SHALL формировать строки для инструкций сервера: категории с одинаковым набором специалистов SHALL объединяться в одну строку, после них SHALL идти одна строка широких магазинов `везде, кроме названного у них: …`. Сервер SHALL подставлять эти строки в `INSTRUCTIONS` вместо `<ROUTING>`.

#### Scenario: Одинаковые наборы специалистов объединяются

- **WHEN** вызывается `routing()` на тестовой таблице
- **THEN** возвращаются `["phones, computers: DNS", "audio: Dr.Head, DNS", "used: Авито", "везде, кроме названного у них: Ozon"]` (`test_stores.AnswerTests.test_routing_lines_name_the_specialists_of_each_category`)

#### Scenario: Категории без специалистов не дают пустых строк

- **WHEN** вызывается `routing()` на реальной таблице, где у `hobby`, `pets` и `health` нет специалистов
- **THEN** ни одна строка не начинается с этих категорий и не содержит пустого списка после двоеточия; последняя строка начинается с `везде, кроме названного у них:` (`test_stores.RealTableTests.test_routing_skips_categories_without_specialists`)

### Requirement: Подключение нового магазина в бюджет и каталог

Новый сайт SHALL сначала добавляться в `pace.POLICY` (для неизученного — `NEW`), а подключённый магазин SHALL вноситься в `stores.STORES`: что продаёт (категории из `CATEGORIES`, у маркетплейса — «всё, кроме»), в чём силён (`core`) и короткое примечание. Без записи в обоих местах магазин для агента не существует.

#### Scenario: Новый магазин проходит оба шага

- **WHEN** подключается новый магазин
- **THEN** он добавлен и в `pace.POLICY` (для изучения через `netlog.py`/`bundles.py`), и в `stores.STORES` с категориями, сильными сторонами и примечанием; проверка — `test_stores.py`, `test_pace.py` и `test_server.py`

#### Scenario: Все магазины карты есть в бюджете

- **WHEN** проверяются ключи `stores.STORES` против `pace.POLICY`
- **THEN** каждый магазин, кроме агрегата `grocery`, есть в `pace.POLICY`, а каждый продуктовый магазин из `grocery.STORES` (`lenta`, `samokat`, `lavka`, `perekrestok`, `5ka`, `vkusvill`) есть в `pace.POLICY` (`test_stores.StoreTests.test_every_store_on_the_map_is_in_the_pace_budget`)
