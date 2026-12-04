# Copyright (c) 2026, Access Registry contributors
# For license information, please see license.txt

"""СКУД: приходы и уходы — дни, когда сотрудник с картой реально отметился.

Те же база людей и правила, что у «СКУД: посещаемости» (zkbio/report/common.py):
только сотрудники с картой СКУД, по умолчанию основное место работы, отсутствие
по основному трудоустройству видно комментарием, пустые даты — вчера.
"""

import frappe

from access_registry.zkbio.report.common import absence_map, base_persons, report_dates

EVENTS_SQL = """
select e.person, date(e.event_time) as day,
	time_format(min(e.event_time), '%%H:%%i') as first_event,
	time_format(max(e.event_time), '%%H:%%i') as last_event,
	count(*) as events_count
from `tabZKBio Event` e
where e.person in %(persons)s
	and e.event_time >= %(date_from)s and e.event_time < date_add(%(date_to)s, interval 1 day)
group by e.person, date(e.event_time)
order by day, e.person
"""


def column(fieldname, label, width=0, fieldtype="Data", options=None):
	col = {"fieldname": fieldname, "label": label, "fieldtype": fieldtype}
	if width:
		col["width"] = width
	if options:
		col["options"] = options
	return col


def execute(filters=None):
	filters = filters or {}
	date_from, date_to = report_dates(filters)
	persons, employments = base_persons(filters)
	if not persons:
		return _columns(), []
	person_ids = [p.name for p in persons]
	rows = frappe.db.sql(
		EVENTS_SQL, {"persons": person_ids, "date_from": date_from, "date_to": date_to}, as_dict=True
	)
	absences = absence_map(person_ids, date_from, date_to)
	names = {p.name: p.full_name for p in persons}
	show_weekends = filters.get("show_weekends")
	result = []
	for row in rows:
		if not show_weekends and row.day.weekday() > 4:
			continue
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
		column("last_event", "Уход", 90),
		column("comment", "Комментарий", 180),
	]
