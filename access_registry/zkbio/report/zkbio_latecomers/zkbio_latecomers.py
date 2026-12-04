# Copyright (c) 2026, Access Registry contributors
# For license information, please see license.txt

"""СКУД: опоздания — кто пришёл позже порога (по умолчанию 09:00).

Опоздание — первое событие дня строго позже порога. Общая база и правила —
zkbio/report/common.py: только сотрудники с картой, основное место по умолчанию,
отсутствие комментарием, пустые даты — вчера (для Auto Email Report).
"""

import frappe
from frappe.utils import cint

from access_registry.zkbio.report.common import absence_map, base_persons, report_dates
from access_registry.zkbio.report.zkbio_attendance.zkbio_attendance import column

EVENTS_SQL = """
select e.person, date(e.event_time) as day,
	time_format(min(e.event_time), '%%H:%%i') as first_event,
	time_format(max(e.event_time), '%%H:%%i') as last_event,
	timestampdiff(minute, time(%(threshold)s), min(time(e.event_time))) as late_minutes
from `tabZKBio Event` e
where e.person in %(persons)s
	and e.event_time >= %(date_from)s and e.event_time < date_add(%(date_to)s, interval 1 day)
group by e.person, date(e.event_time)
order by day, e.person
"""


def execute(filters=None):
	filters = filters or {}
	date_from, date_to = report_dates(filters)
	threshold = filters.get("threshold") or "09:00"
	persons, employments = base_persons(filters)
	if not persons:
		return _columns(), []
	person_ids = [p.name for p in persons]
	rows = frappe.db.sql(
		EVENTS_SQL,
		{"persons": person_ids, "date_from": date_from, "date_to": date_to, "threshold": threshold},
		as_dict=True,
	)
	absences = absence_map(person_ids, date_from, date_to)
	names = {p.name: p.full_name for p in persons}
	show_weekends = filters.get("show_weekends")
	only_late = cint(filters.get("only_late", 1))
	result = []
	for row in rows:
		if not show_weekends and row.day.weekday() > 4:
			continue
		late = row.late_minutes if row.late_minutes and row.late_minutes > 0 else None
		if only_late and not late:
			continue
		row["late_minutes"] = late
		row["person_name"] = names.get(row.person) or ""
		row["department"] = (employments.get(row.person) or {}).get("department", "")
		row["comment"] = absences.get(row.person, {}).get(row.day, "")
		result.append(row)
	return _columns(), result


def _columns():
	return [
		column("day", "Дата", 95, "Date"),
		column("person_name", "Сотрудник", 220),
		column("department", "Подразделение", 180),
		column("first_event", "Приход", 90),
		column("late_minutes", "Опоздание, мин", 100, "Int"),
		column("last_event", "Уход", 90),
		column("comment", "Комментарий", 180),
	]
