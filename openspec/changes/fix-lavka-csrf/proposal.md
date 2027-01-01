# Proposal

## Why

Яндекс Лавка обновила страницу: токен CSRF переехал из `window.__PAGE_PROPS__.csrfToken` в
`window.__PAGE_PROPS__.authProxyCsrfToken`, а заголовок — с `X-Csrf-Token-Bff` на `X-Csrf-Token`.
Из-за этого каждый запрос `_post` получал `401 INVALID_CSRF_TOKEN`, превращался в
`no page state`, и `grocery_search`/`grocery_item`/`grocery_cart`/`grocery_favorites` для
Лавки отвечали `BLOCKED` («капча или сайт не загрузился»).

## What Changes

- `grocery/lavka.py`: `POST_JS` читает `authProxyCsrfToken` и отправляет `X-Csrf-Token`;
  запрос `service-info` в `product()` использует те же токен и заголовок; обновлён docstring.
- `test_lavka.py`: тест закрепляет новый токен/заголовок в `POST_JS`.

### Вне рамок

- Логика поиска, карточек, корзин и избранного не меняется.
- Живые мутирующие проверки корзины/избранного не выполнялись; проверены read-only поиск,
  карточка и чтение корзины, плюс офлайн-тесты.

## Capabilities

### New Capabilities

- `lavka-integration`: CSRF-токен и заголовок запросов к API Яндекс Лавки.

### Modified Capabilities

- Нет.

## Impact

- Код: `grocery/lavka.py`.
- Тесты: `test_lavka.py` (офлайн); полный набор `.venv/bin/python -B -m unittest`.
- Проверка: `openspec validate --all --strict`.
