# Tasks

## 1. Общий журнал и ядро

- [x] 1.1 Вынести живой журнал в `SHARED_DB` с миграцией `cache/pace.sqlite`; тестовый режим распознавать по `unittest`/`pytest`; WAL и `busy_timeout`; проверка — `test_pace.SuiteTests`, `test_pace`.
- [x] 1.2 Добавить группы бюджета ServicePipe/Яндекс, повторную проверку остановки после сна, дедупликацию `blocked`, транзакционный `clear` без снятия бана; проверка — `test_pace`.
- [x] 1.3 Ужесточить ServicePipe до `3/15/45` с паузами 15/20 с и тестом ниже счётчиков инцидента; проверка — `test_pace`.

## 2. Закрыть обходы

- [x] 2.1 Добавить `pace.acquire`/проверку остановок в `messenger`, `grocery/lavka`, `grocery/vkusvill`, `grocery/samokat`, `grocery/pyaterochka`, `ym`, `watch`, `cdp.Tab.heal`; проверка — `test_paced`, `test_cdp`, профильные тесты.
- [x] 2.2 Проверять принадлежность URL сайту в `Tab.goto`, `capture`, `netlog.record`; проверка — профильные тесты.
- [x] 2.3 Прокинуть `pace.Refused` в `wb`, исправить пагинацию Messenger, пустую корзину Gold Apple и остановку no-op кликов Пятёрочки; проверка — профильные тесты.

## 3. Проверка

- [x] 3.1 `.venv/bin/python -B -m unittest` — все тесты проходят.
- [x] 3.2 `openspec validate --all --strict`.
- [x] 3.3 Ревью `reviewer`: F1 (группа Яндекса брала политику запрашивающего) и F2 (гонка миграции) исправлены, добавлены тесты для пробелов F3; повторная проверка — `.venv/bin/python -B -m unittest` (1291 OK), `openspec validate --all --strict`.
- [ ] 3.4 Архивация изменения после финального ревью.
