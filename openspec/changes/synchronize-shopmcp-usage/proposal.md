# Proposal

## Why

Аудит всех модулей shop-mcp 26.12.2026 показал: общий журнал `pace` уже сериализует
процессы через sqlite, но часть путей к магазинам идёт мимо него, блокировки не
распространяются на сайты с тем же WAF/IP, тестовый режим определялся только по
`argv[0]` (из-за этого `unittest`-прогон из другого раннера записал ложную остановку
Авито в живой журнал), а живой журнал лежал внутри одного checkout. Также 26.12
проверка ServicePipe пришла после 13 запросов в минуту, а бан — после 48 за 10 минут.

## What Changes

- `pace.py`: журнал в общем для всех checkout/worktree месте
  (`~/Library/Application Support/shop-pace/pace.sqlite`, переопределяется
  `SHOP_PACE_DB`), с одноразовой миграцией старого `cache/pace.sqlite`; тестовый режим
  распознаётся также по загруженным `unittest`/`pytest`; WAL и busy_timeout; повторная
  проверка остановки после ожидания слота; ServicePipe-сайты и Яндекс-сайты делят
  бюджет (`GROUPS`); блокировка не записывается дважды одним видом и не теряет гонку
  с `clear`; `clear` работает в транзакции и не снимает бан без `--ban`; проверка
  принадлежности URL сайту (`SITE_HOSTS`, `check_site`).
- Пределы ServicePipe: `3/15/45` за 1/10/60 мин, паузы `api` 15 с и `page` 20 с
  (ниже счётчиков инцидента `13/22/22` и `4/48/70`).
- Закрыты пути мимо `pace`: RPC и отправка в `messenger.py` (плюс защита пагинации),
  второй `fetch` в карточке Лавки, клики-записи корзин Лавки/Пятёрочки/ВкусВилла/
  Яндекс Маркета, `SET_JS` Самоката, фильтрованный поиск ВкусВилла, `Tab.heal()`
  (пауза и проверка страницы), `watch.py` (лимит пакета и запись 439), повторный
  `pace.Refused` в `wb._history/_card`, капча Яндекс Маркета.
- Исправлены мелкие ошибки: `clear` без флага, гонка `blocked`, `_find_tab` по
  hostname, утечка lock при ошибке `heal`, пустая корзина Gold Apple без cart-id,
  защита от бесконечной пагинации чатов.

### Вне рамок

- Живые сайты, Chrome, корзины и сеть не затрагиваются тестами.
- Текущая блокировка Перекрёстка до 05:22 не снимается; `--ban` по-прежнему только
  решение пользователя.
- Весовые товары (`417` на `/basket/plu…/plus`) и CDN-картинки — отдельные задачи.

## Capabilities

### New Capabilities

- Нет.

### Modified Capabilities

- `request-pacing`: общий журнал вне checkout, общий бюджет для групп сайтов,
  безусловная остановка после ожидания слота, безопасный `clear`, проверка URL↔сайт,
  закрытые пути кликов/RPC/fetch, пределы ServicePipe ниже инцидента.

## Impact

- Код: `pace.py`, `cdp.py`, `capture.py`, `netlog.py`, `messenger.py`, `ym.py`, `wb.py`,
  `watch.py`, `goldapple.py`, `grocery/{lavka,samokat,pyaterochka,vkusvill}.py`.
- Тесты: `test_pace.py`, `test_paced.py`, `test_cdp.py`, `test_pyaterochka.py`,
  `test_goldapple.py`, `test_vkusvill.py`.
- Проверка: `.venv/bin/python -B -m unittest`, `openspec validate --all --strict`.
