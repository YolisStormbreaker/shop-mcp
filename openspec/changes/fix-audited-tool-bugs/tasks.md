# Tasks

- [x] 1.1 `cdp.py`: ретрай `Tab.js` при «navigated or closed»; `onlinetrade`/`ym` `json.dumps(old)`; проверка — `test_cdp`, `test_onlinetrade`, `test_dns`, `test_ym`.
- [x] 1.2 Магазины: `doctorhead` безопасные поля/рейтинг/фото, `eldorado` пустой товар, `goldapple` `— ₽` и `quantity>=1`, `digi` цена, `technopark` ошибка отзывов, `citilink` `— ₽`; проверка — `test_doctorhead`, `test_eldorado`, `test_goldapple`, `test_pitergsm`, `test_technopark`, `test_citilink`.
- [x] 1.3 Продуктовые: точные теги, `lavka` тег без запроса, `vkusvill` тело HTTP-ошибки, `perekrestok` 417/None, `quantity>=1`, `lenta_reviews`; проверка — `test_grocery`, `test_lenta`, `test_pyaterochka`, `test_vkusvill`, `test_lavka`, `test_perekrestok`, `test_samokat`.
- [x] 1.4 Платформа: `wb_item` список продавца, `wb_*_cart` разлогин текстом, `ali` проверка удаления, `lamoda` «нет размеров»/geo, `orders` null-поля, `shop_limits` предупреждения, `shop_status` сбой, `ozon` f-string; проверка — `test_server`, `test_wb`, `test_ali`, `test_lamoda`, `test_ozon`, `test_orders`.
- [x] 1.5 Тесты не пишут в `logs/shop.log`; проверка — полный `unittest` не меняет число строк лога.
- [x] 1.6 Короткие ссылки `ozon.ru/t/…` и `ali.click/…`: `cdp.resolve_short` через вкладку под `pace`, вызовы в `ozon.py`/`ali.py`, `ali.click` в `pace.SITE_HOSTS`; проверка — `test_ozon.ShortLinkTests`, `test_ali.ShortLinkTests`, `test_pace`; `deslop-please --lang python --json` без новых находок, `dryer` без дубля `ozon`/`ali`.
- [x] 2.1 Живые read-only проверки Dr.Head (поиск/карточка/отзывы) и WB (карточка) после исправлений.
- [x] 2.2 `.venv/bin/python -B -m unittest` — 1344 OK.
- [x] 2.3 `openspec validate --all --strict`.
