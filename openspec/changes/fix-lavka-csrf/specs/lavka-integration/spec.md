# lavka-integration Specification

## ADDED Requirements

### Requirement: CSRF текущей страницы Яндекс Лавки

Запросы `grocery/lavka.py` к `/api/v1/providers/…` SHALL брать токен из
`window.__PAGE_PROPS__.authProxyCsrfToken` и передавать его в заголовке `X-Csrf-Token`;
старый `csrfToken`/`X-Csrf-Token-Bff` MUST NOT использоваться.

#### Scenario: Страница отдаёт новый токен

- **WHEN** `POST_JS` и запрос `service-info` выполняются на странице Лавки
- **THEN** оба используют `authProxyCsrfToken` и `X-Csrf-Token`, а поиск, карточка и корзина получают ответы API (`test_lavka.LavkaProductTests.test_post_uses_the_pages_current_csrf_header_and_token`, живой read-only прогон)
