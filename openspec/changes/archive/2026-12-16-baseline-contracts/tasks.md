# Tasks

## 1. Baseline-спеки

- [x] 1.1 Сверить каждое требование `specs/request-pacing/spec.md` и `specs/store-catalog/spec.md` с `CLAUDE.md`, `README.md`, `pace.py`, `stores.py`, `netlog.py`, `bundles.py`, `server.py` и тестами; проверить, что все сценарии WHEN/THEN наблюдаемы; подтверждение — `openspec validate baseline-contracts --strict` и `.venv/bin/python -B -m unittest`.
- [x] 1.2 Получить fidelity review от `reviewer`: он сверяет тексты спек с `CLAUDE.md`, `README.md` и тестами; устранить расхождения; повторная проверка — `openspec validate --all --strict`.

## 2. Проверка

- [x] 2.1 Прогнать `.venv/bin/python -B -m unittest` (все тесты офлайн, `pace.OFF` — подтверждается `test_pace.SuiteTests`) и `openspec validate --all --strict`; оба должны завершиться с кодом 0.

## Workflow follow-up

- Архивация изменения: выполнить `openspec archive baseline-contracts` (или перенос в `changes/archive/YYYY-MM-DD-baseline-contracts/` с обновлением основных спек) только после прохождения reviewer и валидации; убедиться, что `openspec/specs/request-pacing/spec.md` и `openspec/specs/store-catalog/spec.md` созданы.
- Следом создать отдельное пилотное изменение (офлайн-тест или небольшой фикс по итогам сверки baseline) по той же цепочке proposal → specs → design → tasks → review → archive.
