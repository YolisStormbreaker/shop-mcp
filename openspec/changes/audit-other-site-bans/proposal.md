# Proposal

## Why

После разбора блокировок Авито (31.12.2026) аудит остальных магазинов нашёл похожие ошибки:

- Ozon в сохранённой странице `logs/bodies/20260930-144444-ozon-403.html` отдаёт `Antibot Challenge Page`
  («Нам нужно убедиться, что вы не робот»), но в `pace.SIGNS` этого признака нет: загрузка страницы через
  `tab.goto`/`capture` не записывала остановку, пока `ozon._fetch` не получит второй не-JSON ответ;
- Перекрёсток после обновления страницы на 401/403 писал `pace.blocked("perekrestok", "throttle", ...)`,
  хотя по журналу это ещё и просто неавторизованное избранное (`403` дважды 29.10.2026) — такая запись
  останавливала всю группу ServicePipe на 30 минут с неверным советом «сайт просит реже»;
- Пятёрочка при повторном не-JSON ответе API (`403` HTML от WAF) возвращала «проверка на бота?» без записи
  в `pace`, как Озон/AliExpress/`page_json` до исправления;
- клики, вызывающие запросы сайта, не везде брали слот `pace`: сортировка/вариант отзывов и кнопка
  «В корзину» Яндекс Маркета, кнопка «В корзину» AliExpress.

## What Changes

- `pace.py`: `SIGNS` распознаёт заголовок `Antibot Challenge Page` как `check` Ozon.
- `grocery/perekrestok.py`: 401/403 после обновления больше не пишется как `throttle`; остановку даёт только
  страница проверки (через `tab.goto` → `pace.check_page`), а неавторизованные запросы возвращают ошибку.
- `grocery/pyaterochka.py`: повторный не-JSON ответ с HTTP-статусом (не сетевой сбой) пишет `pace` как `check`.
- `ym.py`: клики сортировки/варианта отзывов, догрузки отзывов и «В корзину» берут `pace.acquire("ym")`.
- `ali.py`: клик «В корзину» берёт `pace.acquire("ali")`.

### Вне рамок

- Живые сайты, Chrome и сеть тестами не затрагиваются; неизвестные страницы проверок (Lamoda, золотое яблоко,
  WB, DNS/Технопарк Qrator и др.) без сохранённого образца не получают выдуманных признаков в `pace.SIGNS`.
- Лимиты `pace.POLICY` не меняются; записи `blocks` в живом журнале не переписываются.

## Capabilities

### New Capabilities

- Нет.

### Modified Capabilities

- `request-pacing`: распознавание проверки Ozon; корректная классификация 401/403 Перекрёстка и не-JSON
  Пятёрочки; слоты `pace` для кликов Яндекс Маркета и AliExpress.

## Impact

- Код: `pace.py`, `grocery/perekrestok.py`, `grocery/pyaterochka.py`, `ym.py`, `ali.py`.
- Тесты: `test_pace.py`, `test_perekrestok.py`, `test_pyaterochka.py`, `test_paced.py`, `test_ym.py`.
- Проверка: `.venv/bin/python -B -m unittest`, `openspec validate --all --strict`.
