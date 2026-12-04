# Copyright (c) 2026, Access Registry contributors
# For license information, please see license.txt

"""СКУД: посещаемость — сводный отчёт для руководства, строка «сотрудник × рабочий день».

База — список работающих с картой СКУД, а не события: у людей без проходов строка
есть с комментарием «Нет отметок» или с его отсутствием из ЗУП. Общие правила
(карты, основное место, отсутствия, даты) — в zkbio/report/common.py.
"""

import frappe
from frappe.utils import cint

from access_registry.zkbio.report.common import absence_map, base_persons, report_dates, workdays
from access_registry.zkbio.report.zkbio_attendance.zkbio_attendance import column

EVENTS_SQL = """
select e.person, date(e.event_time) as day,
	time_format(min(e.event_time), '%%H:%%i') as first_event,
	time_format(max(e.event_time), '%%H:%%i') as last_event,
	count(*) as events_count,
	timestampdiff(minute, time(%(threshold)s), min(time(e.event_time))) as late_minutes
from `tabZKBio Event` e
where e.person in %(persons)s
	and e.event_time >= %(date_from)s and e.event_time < date_add(%(date_to)s, interval 1 day)
group by e.person, date(e.event_time)
"""


def execute(filters=None):
	filters = filters or {}
	date_from, date_to = report_dates(filters)
	threshold = filters.get("threshold") or "09:00"
	persons, employments = base_persons(filters)
	if not persons:
		return _columns(), []
	person_ids = [p.name for p in persons]

	events = {}
	for row in frappe.db.sql(
		EVENTS_SQL,
		{"persons": person_ids, "date_from": date_from, "date_to": date_to, "threshold": threshold},
		as_dict=True,
	):
		events[(row.person, row.day)] = row
	absences = absence_map(person_ids, date_from, date_to)
	names = {p.name: p.full_name for p in persons}

	show_weekends = cint(filters.get("show_weekends"))
	only_issues = cint(filters.get("only_issues"))
	days = workdays(date_from, date_to, show_weekends)

	result = []
	for person_id in person_ids:
		dept = (employments.get(person_id) or {}).get("department", "")
		for day in days:
			event = events.get((person_id, day))
			absence = absences.get(person_id, {}).get(day, "")
			late = event.late_minutes if event and event.late_minutes and event.late_minutes > 0 else None
			comment = absence or ("" if event else "Нет отметок")
			if only_issues and not late and (event or absence):
				continue
			result.append(
				{
					"day": day,
					"person": person_id,
					"person_name": names.get(person_id) or "",
					"department": dept,
					"first_event": event.first_event if event else None,
					"last_event": event.last_event if event else None,
					"late_minutes": late,
					"events_count": event.events_count if event else 0,
					"comment": comment,
				}
			)
	result.sort(key=lambda r: (r["day"], r["person_name"]))
	return _columns(), result


def _columns():
	return [
		column("day", "Дата", 95, "Date"),
		column("person_name", "Сотрудник", 220),
		column("department", "Подразделение", 180),
		column("first_event", "Приход", 90),
		column("last_event", "Уход", 90),
		column("late_minutes", "Опоздание, мин", 100, "Int"),
		column("comment", "Комментарий", 180),
	]
