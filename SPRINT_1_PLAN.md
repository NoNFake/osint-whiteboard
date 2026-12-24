# Sprint 1 Plan — `osint-whiteboard` (ponytail ultra)

Основа: аудит от `2026-12-25` + методология Byndyusoft (`experience-process-mapping`, `hypothesis-mapping`, `linked-swot`).
Принцип: **минимальный diff, 0 переписывания на React/WebGL/Vite, удаление лишнего раньше добавления нового.**

---

## Правила исполнения

- На каждую задачу — **отдельная ветка** (`fix/...` или `feat/...`) от `main`.
- После успешной проверки задачи — **скилл** в `.agents/skills/<skill-name>/SKILL.md` (в том же коммите).
- Короткий коммит + `git checkout main && git merge --no-ff <branch> -m "merge: <branch>"`.
- Обновлять чекбокс `[ ]` → `[x]` в этом файле по мере выполнения.

---

## Задачи

### 1. Безопасность API, git-рассинхрон и мёртвый scaffold
- **Ветка:** `fix/api-security-and-cleanup`
- **Скилл:** `.agents/skills/api-security-and-cleanup/SKILL.md`
- **Гипотеза:** если закрыть `GET /api/perf/log` под `OSINT_DEBUG`, добавить проверку `Host` / опционального `OSINT_TOKEN` (Bearer/query) и убрать мёртвые заглушки, случайный сайт или сетевой скан не сможет дёрнуть `subprocess` или прочитать `vault/`.
- **Шаги:**
  - [x] `api.py`: закрыть `GET /api/perf/log` проверкой `OSINT_DEBUG` (сейчас закрыт только `POST` на строке 155).
  - [x] `api.py`: добавить middleware проверки `Host` (`127.0.0.1` / `localhost` / `testserver`) и опционального `OSINT_TOKEN` (если задан в env — требовать `Authorization: Bearer <token>` или `?token=<token>` для `/api/*`).
  - [x] `api.py`: для `GET /api/vault/{sha256}` корректно отдавать бинарники (без обрезки/порчи UTF-8 при `?raw=1` или `FileResponse` по MIME).
  - [x] `git rm --cached OSINT_PLAN.md` (файл есть в `.gitignore`, но всё ещё отслеживается git).
  - [x] `src/osint_whiteboard/__init__.py`: заменить заглушку `print("Hello from osint-whiteboard!")` на запуск `uvicorn api:app` (или удалить `[project.scripts]` и `src/`, если CLI не нужен).
- **Проверка:**
  - `git ls-files OSINT_PLAN.md` → пусто.
  - `OSINT_TOKEN=secret` + `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/api/cases` → `401`.
  - С `OSINT_DEBUG=0` → `GET /api/perf/log` возвращает `[]` или `403`.

---

### 2. OPSEC ротации прокси и единый контракт рёбер/уверенности
- **Ветка:** `fix/proxy-rotation-and-contract`
- **Скилл:** `.agents/skills/proxy-rotation-and-contract/SKILL.md`
- **Гипотеза:** ротация `PROXY_POOL` в `core/username_scan.py` (вместо `pool[0]`) и единые значения `SAME_AVATAR` / `high|medium|low` в `core/db.py` уберут баны одного прокси и рассинхрон фильтров.
- **Шаги:**
  - [x] `core/username_scan.py`: заменить `_proxy_kw()` (`pool[0]`) на циклическую ротацию по `PROXY_POOL` (как в `core/runner.py:35-36`).
  - [x] `core/db.py`: заменить `same_avatar` → `SAME_AVATAR` и `SAME_AVATAR_CONFIDENCE = 0.85` → `"high"` (плюс миграция существующих строк при `connect()`).
  - [x] `core/db.py`: добавить `CONTRADICTS` в `EDGE_TYPES` (для фиксации противоречий между источниками).
  - [x] `core/db.py` + `api.py`: удалить неиспользуемые обещания про `max_depth` **или** честно пометить в UI, что `scope_note` — справочное поле.
- **Проверка:**
  - `uv run python -m core.db` → `db ok`.
  - Self-check `_proxy_kw()` возвращает разные прокси на 2 последовательных вызова при 2+ записях в `PROXY_POOL`.

---

### 3. Экспорт кейса с цепочкой доказывания (`?format=zip`)
- **Ветка:** `feat/export-zip-manifest`
- **Скилл:** `.agents/skills/export-zip-manifest/SKILL.md`
- **Гипотеза:** выгрузка `?format=zip` (stdlib `zipfile`, без новых зависимостей) с `report.md`, `manifest.sha256` и нужными файлами из `vault/` / `snapshots/` (строго без `sensitivity="restricted"`) позволит сдавать кейс как проверяемый пакет улик.
- **Шаги:**
  - [x] `api.py` (`GET /api/cases/{case_id}/export`): добавить ветку `format == "zip"`.
  - [x] Внутри архива: `report.md` (с датой экспорта, источником, `sha256` и относительными путями), `evidence/<file>`, `manifest.sha256`.
  - [x] Строго исключить все узлы/рёбра/комментарии с `sensitivity == "restricted"` и их файлы.
- **Проверка:**
  - `unzip -l export.zip` показывает `report.md`, `manifest.sha256`, `evidence/*`.
  - `sha256sum -c manifest.sha256` → 100% OK.
  - Restricted-узел отсутствует и в `report.md`, и в `evidence/`.

---

### 4. Чистка дубля сканера ников + 2 недостающих инфра-пивота (`crt_sh`, `trackers`)
- **Ветка:** `feat/infra-pivots-and-dedup`
- **Скилл:** `.agents/skills/infra-pivots-and-dedup/SKILL.md`
- **Гипотеза:** отказ от дубля сканера ников упростит поддержку, а `tools/crt_sh/` и `tools/trackers/` закроют главный пробел в инфра-разведке.
- **Шаги:**
  - [x] **Решение перед выполнением:** оставить `core/username_scan.py` (быстрее, `curl_cffi`, Matrix-виджет) и удалить `tools/maigret/` (либо оставить оба только если `maigret` реально нужен отдельно).
  - [x] Создать `tools/crt_sh/manifest.json` + `tools/crt_sh/run.py` (PEP 723, `crt.sh/?q=<domain>&output=json`, таймаут, `vault/<sha256>.bin`, `if __name__ == "__main__"`).
  - [x] Создать `tools/trackers/manifest.json` + `tools/trackers/run.py` (PEP 723, пассивный поиск GA `G-*`/`UA-*`, Yandex Metrika, AdSense `pub-*` в HTML).
  - [x] Обновить `README.md` (фактическое количество тулз).
- **Проверка:**
  - `uv run tools/crt_sh/run.py example.com --vault-dir ./vault` → валидный JSON контракта.
  - `uv run tools/trackers/run.py https://example.com --vault-dir ./vault` → валидный JSON контракта.

---

### 5. Клиппер (починить или убрать) + честный замер UI на 1 000 узлах
- **Ветка:** `fix/clipper-cors-and-ui-bench`
- **Скилл:** `.agents/skills/clipper-cors-and-ui-bench/SKILL.md`
- **Гипотеза:** сейчас `clipper/bookmarklet.js` не работает на HTTPS (нет CORS + хардкод `case_id: 1`). Починка CORS + выбор активного кейса (или удаление мёртвого клиппера) уберёт битый UX. Замер FPS в реальном браузере покажет, нужен ли вообще переход с DOM на Canvas/WebGL.
- **Шаги:**
  - [x] **Решение перед выполнением:** удалить `clipper/bookmarklet.js` (выбрано пользователем; Bulk IOC modal уже работает, `POST /api/clip` остаётся для локальных скриптов без CORS).
  - [x] Проанализировать реальный FPS из `perf.log`: 68–164 узлов → 1 824–3 033 DOM-элементов, `rn_ms` = 9.2–23.4 мс, `re_ms` ≤ 0.4 мс, FPS = 24–40 (узкое место — DOM-карточки).
  - [x] Добавить viewport culling + LOD (`vz < 0.35` → 1 DOM-тег на карточку, без off-screen карточек и бейджей/чипов) в `index.html` (ветка `fix/viewport-culling-lod`).
- **Проверка:**
  - Клип с тестовой страницы возвращает `200` без ошибок CORS (либо `clipper/` удалён и упомянут Bulk IOC).
  - Есть фактическая цифра FPS / времени рендера на 1 000 узлах.

---

### Вне Sprint 1 (осознанно отложено — YAGNI)
- Полноценное шифрование `vault/` / SQLite (SQLCipher) — делать только если на диске реально хранятся ПДн (`restricted`), иначе достаточно не класть туда паспорта/СНИЛС.
- Переписывание `index.html` на React/WebGL/Vite — только после фактического замера FPS из задачи 5.
- Чистка архивных `.agents/skills/*` — только по отдельному подтверждению пользователя.
