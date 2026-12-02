# ZKBio Presence (сводный отчёт «СКУД: посещаемость») Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Единый отчёт для руководства: приход/уход, опоздание, «нет отметок» и отсутствие по основному месту работы — одной таблицей «человек × рабочий день».

**Architecture:** Новый Script Report `ZKBio Presence`: SQL-агрегаты событий (переиспользование `_query`/`report_dates` из `zkbio_attendance`) + список работающих с видом занятости + отсутствия по основному трудоустройству; сборка строк в Python. Рассылка — штатный Auto Email Report (умолчания: вчера, 09:00).

**Tech Stack:** Frappe v15 Script Reports, MariaDB.

**Spec:** `docs/superpowers/specs/2026-12-02-zkbio-presence-design.md`

## Global Constraints

- Python 3.10+, Ruff: строка 110, табы, двойные кавычки; `ruff check` + `ruff format --check` перед коммитом.
- Код и комментарии — на английском; интерфейс и сообщения — на русском.
- Тесты: `bench --site test.localhost run-tests --app access_registry` (rsync рабочего дерева в WSL-бенч).
- Правила отчёта: уволенные не показываются никогда; выходные — weekday <= 4 до флага; отсутствие — только `HR Absence` основного трудоустройства (или без ссылки на него); опоздание — строго позже порога.

## Review Focus

1. Отсутствие, привязанное к трудоустройству-совместительству, НЕ даёт комментария (человек с основным местом будет «Нет отметок») → `test_absence_only_main_employment` (Task 1).
2. Сотрудник с двумя трудоустройствами (основное + совместительство) не теряется и не дублируется → тот же тест/фикстура (Task 1).
3. Человек с событиями и с отсутствием на тот же день: события и комментарий видны одновременно → фикстура/тест `test_absent_with_events_kept` (Task 1).
4. `only_issues` не выкидывает пришедших вовремя и отсутствующих → `test_only_issues` (Task 1).
5. Дата в будущем (суббота этой недели) корректно скрывается фильтром выходных → `test_weekends` (Task 1, переиспользует MON/SAT из test_zkbio).

---

### Task 1: Отчёт `ZKBio Presence`

**Files:**
- Create: `access_registry/zkbio/report/zkbio_presence/{__init__.py,zkbio_presence.json,zkbio_presence.js,zkbio_presence.py}`
- Modify: `access_registry/access_registry/workspace/скуд/скуд.json` (ссылка Report, link_count 8)
- Test: `access_registry/tests/test_zkbio.py` (TestZKBioPresenceReport)

**Interfaces:**
- Consumes: `report_dates(filters)` из `zkbio_attendance` (умолчание вчера), `column`, `department_map`; `Employment` (status, employment_kind_code, missing), `HR Absence` (employment, cancelled, date_from/date_to/until_expected), MON/SAT-хелперы тестов.
- Produces: `zkbio_presence.execute(filters) -> (columns, rows)`; колонки: `day, person_name, person, department, first_event, last_event, late_minutes, events_count, comment`.

- [ ] **Step 1: failing tests**

Фикстура (сервер `TSKDPS`, MON/SAT из модуля): Employment-хелпер `make_employment(person, kind, guid)` (source «ZUP1», status «Работает», missing 0). Люди: «Основной» (основное + события 09:20 MON pin 801), «Совместитель» (только kind «Совместительство», без событий), «Отпускная» (основное + HR Absence на его Employment на MON, без событий), «Безотметок» (основное, без событий), «Сдвумя» (основное + совместительство, события 08:50 MON pin 802), «Отпусксовм» (основное + отсутствие, привязанное к его совместительству, без событий).

```python
class TestZKBioPresenceReport(FrappeTestCase):
	def test_base_rows_and_comment(self):
		# MON: все с основным местом есть; Безотметок → comment "Нет отметок";
		# Отпускная → comment "Отпуск ежегодный"; Основной → comment "", first_event "09:20"
	def test_late_minutes(self):
		# Основной late_minutes == 20 (порог по умолчанию 09:00)
	def test_parttimers_hidden_by_default_shown_with_flag(self):
		# Совместителя нет; include_part_time=1 → есть с "Нет отметок"
	def test_absence_only_main_employment(self):
		# Отпусксовм → comment "Нет отметок" (его отсутствие — по совместительству)
	def test_absent_with_events_kept(self):
		# Отпускная с событием в MON: строка есть, и comment, и first_event заполнены
	def test_only_issues(self):
		# only_issues=1 → Основной (опоздал) и Безотметок; нет Сдвумя (вовремя) и Отпускной
	def test_weekends(self):
		# период MON..SAT: без show_weekends строк SAT нет; с флагом — есть
```

- [ ] **Step 2: run — FAIL** (модуля zkbio_presence нет)

- [ ] **Step 3: реализация**

`zkbio_presence.py`:
- `employments_map() -> dict`: person → {"department": title, "main": bool} по активным (status «Работает», missing 0) Employment; main = любое с `employment_kind_code == "ОсновноеМестоРаботы"`; department — из основного, иначе первого.
- SQL событий за период (по образцу `_query`, но без фильтров выходных/отсутствий и без join Person-фильтра уволенных — люди задаются списком): group by person, date(event_time) → first/last (time_format), count, late_minutes (timestampdiff к `%(threshold)s`).
- `absence_map(persons, date_from, date_to)`: HR Absence cancelled=0, пересечение с периодом, `employment = ""` OR Employment.employment_kind_code = "ОсновноеМестоРаботы" → person → {date: state}.
- `execute(filters)`: persons (`status = Работает`; без include_part_time — только main), дни периода (weekday <= 4 без show_weekends), сборка строк: события/пусто; comment = absence_state or ("Нет отметок" если нет событий); late_minutes None при «вовремя/нет событий»; only_issues → late_minutes или (нет событий и нет отсутствия).

- [ ] **Step 4: run — PASS**
- [ ] **Step 5: Commit** `feat(zkbio): presence report (one row per worker per day)`

---

### Task 2: Документация и полный прогон

**Files:** `README.md` (строка в таблице отчётов + рассылка теперь может идти сводкой), `docs/architecture.md` (строка про сводку).

- [ ] **Step 1:** ruff check + format — чисто
- [ ] **Step 2:** полный прогон на чистом сайте — OK
- [ ] **Step 3:** Commit `docs(zkbio): presence report in README and architecture`
