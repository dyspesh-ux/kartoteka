# Copyright (c) 2026, Access Registry contributors
# For license information, please see license.txt

"""СКУД: без проходов — у кого есть карта СКУД, но событий за период не было.

База — только сотрудники с картой СКУД (zkbio/report/common.py); полностью
покрытые отсутствием (основное трудоустройство) исключаются, у частично
отсутствующих видно число дней. Пустые даты — вчера.
"""

import frappe

from access_registry.zkbio.report.common import absence_map, base_persons, report_dates
from access_registry.zkbio.report.zkbio_attendance.zkbio_attendance import column

WITH_EVENTS_SQL = """
select distinct person from `tabZKBio Event`
where person in %(persons)s
	and event_time >= %(date_from)s and event_time < date_add(%(date_to)s, interval 1 day)
"""

LAST_EVENT_SQL = """
select person, max(event_time) as last_event from `tabZKBio Event`
where person in %(persons)s
group by person
"""


def execute(filters=None):
	filters = filters or {}
	date_from, date_to = report_dates(filters)
	persons, employments = base_persons(filters)
	if not persons:
		return _columns(), []
	person_ids = [p.name for p in persons]
	with_events = {
		r[0]
		for r in frappe.db.sql(
			WITH_EVENTS_SQL, {"persons": person_ids, "date_from": date_from, "date_to": date_to}
		)
	}
	last_event = dict(frappe.db.sql(LAST_EVENT_SQL, {"persons": person_ids}, as_list=True))
	absences = absence_map(person_ids, date_from, date_to)
	period_days = (date_to - date_from).days + 1
	result = []
	for row in persons:
		if row.name in with_events:
			continue
		absence_days = len(absences.get(row.name, {}))
		if absence_days >= period_days:
			continue  # отсутствует весь период — и так понятно, почему нет проходов
		result.append(
			{
				"person": row.name,
				"person_name": row.full_name,
				"department": (employments.get(row.name) or {}).get("department", ""),
				"absence_days": absence_days,
				"last_event": last_event.get(row.name),
			}
		)
	result.sort(key=lambda r: r["person_name"])
	return _columns(), result


def _columns():
	return [
		column("person_name", "Сотрудник", 220),
		column("department", "Подразделение", 180),
		column("absence_days", "Дней отсутствия", 90, "Int"),
		column("last_event", "Последний проход", 150, "Datetime"),
	]
