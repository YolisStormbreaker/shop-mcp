# Proposal

## Why

Baseline-спека `store-catalog` зафиксировала правила `stores.py`, но несколько краевых
случаев не покрыты офлайн-тестами: `what()` широкого магазина без исключений, устойчивый
порядок `where()` внутри группы сильных специалистов, ответ и маршрутизация для категории
без специалистов, а также синхронность `stores.STORES` и бюджета `pace.POLICY`.
Пилотное изменение добавляет эти проверки и уточняет сценарии спеки, не меняя поведение
кода.

## What Changes

- Расширить `test_stores.py` офлайн-тестами краевых правил `stores.py`.
- Обновить delta-спеку `store-catalog`: добавить сценарии к существующим требованиям.
- Код `stores.py` и других модулей не меняется.

### Вне рамок

- Живые сайты, Chrome и сеть не затрагиваются.
- Поведение маршрутизации и формат ответов не меняются.

## Capabilities

### New Capabilities

- Нет.

### Modified Capabilities

- `store-catalog`: уточнены сценарии для `what()`, устойчивого порядка `where()`,
  категории без специалистов в `answer()`/`routing()` и проверки связи `STORES` с
  `pace.POLICY`.

## Impact

- Тесты: `test_stores.py` (только новые офлайн-проверки).
- Спека: `openspec/specs/store-catalog/spec.md` после архивации.
- Проверка: `.venv/bin/python -B -m unittest -v test_stores` и
  `openspec validate --all --strict`.
