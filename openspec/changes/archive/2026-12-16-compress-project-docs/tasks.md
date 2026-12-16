# Tasks

## 1. Чистка документации

- [x] 1.1 Сжать `CLAUDE.md` до указателя на `AGENTS.md` и OpenSpec плюс неотложные правила безопасности со ссылками на `openspec/specs/request-pacing/spec.md` и `openspec/specs/store-catalog/spec.md`; убрать продублированные нормативные абзацы и устаревшее утверждение о пределах ServicePipe; проверка — чтение файла и `openspec validate --all --strict`.
- [x] 1.2 В `README.md` убрать дублирующие нормативные абзацы из «как устроено», «бережного режима» и «разработки», заменив их ссылками на `openspec/config.yaml` и `openspec/specs/request-pacing/spec.md`; сохранить пользовательскую документацию и команды; проверка — чтение diff `git diff -- README.md`.

## 2. Проверка и ревью

- [x] 2.1 Получить review от `reviewer`: `CLAUDE.md` и `README.md` не противоречат `openspec/specs/`, `AGENTS.md` и `openspec/config.yaml`, нормативные правила не потеряны; устранить замечания; повторная проверка — `.venv/bin/python -B -m unittest` и `openspec validate --all --strict`.

## Workflow follow-up

- Архивация изменения после review: `openspec archive compress-project-docs --yes`, затем финальная проверка `.venv/bin/python -B -m unittest` и `openspec validate --all --strict`.
