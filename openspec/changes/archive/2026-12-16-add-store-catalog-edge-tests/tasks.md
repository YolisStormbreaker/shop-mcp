# Tasks

## 1. Тесты и спека

- [x] 1.1 Добавить в `test_stores.py` офлайн-тесты `what()` для `lacks=set()` и списка категорий специалиста, устойчивого порядка `where()` среди сильных специалистов, ответа/маршрутизации для категории без специалистов и наличия всех магазинов в `pace.POLICY`; проверка — `.venv/bin/python -B -m unittest -v test_stores`.
- [x] 1.2 Обновить delta-спеку `store-catalog` сценариями этих проверок; проверка — `openspec validate add-store-catalog-edge-tests --strict`.

## 2. Проверка и ревью

- [x] 2.1 Получить review от `reviewer`: дельта спеки против diff `test_stores.py` и baseline-спеки; устранить замечания; повторная проверка — `.venv/bin/python -B -m unittest` и `openspec validate --all --strict`.

## Workflow follow-up

- Архивация изменения после review: `openspec archive add-store-catalog-edge-tests --yes`, затем проверить, что `openspec/specs/store-catalog/spec.md` обновлён и `openspec validate --all --strict` проходит.
