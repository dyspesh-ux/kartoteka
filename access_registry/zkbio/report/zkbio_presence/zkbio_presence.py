# Copyright (c) 2026, Access Registry contributors
# For license information, please see license.txt

"""СКУД: посещаемость — сводный отчёт для руководства, строка «сотрудник × рабочий день».

База — список работающих, а не события: у людей без проходов строка есть с
комментарием «Нет отметок» или с его отсутствием из ЗУП. Отсутствие учитывается
только по основному трудоустройству (или без ссылки на него).
"""

import frappe
from frappe.utils import add_days, cint, getdate

from access_registry.zkbio.report.zkbio_attendance.zkbio_attendance import column, report_dates

MAIN_KIND = "ОсновноеМестоРаботы"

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

ABSENCES_SQL = """
select a.person, a.date_from, coalesce(a.date_to, a.until_expected, a.date_from) as date_to, a.state
from `tabHR Absence` a
left join `tabEmployment` emp on emp.name = a.employment
where a.cancelled = 0 and a.person in %(persons)s
	and a.date_from <= %(date_to)s
	and coalesce(a.date_to, a.until_expected, a.date_from) >= %(date_from)s
	and (a.employment is null or a.employment = '' or emp.employment_kind_code = %(main_kind)s)
"""


def employments_map():
	"""person → {"department": title, "main": bool} by active employments."""
	titles = dict(
		frappe.get_all("HR Department", fields=["name", "title"], as_list=True, limit_page_length=0)
	)
	result = {}
	for row in frappe.get_all(
		"Employment",
		filters={"status": "Работает", "missing": 0},
		fields=["person", "department", "employment_kind_code"],
		limit_page_length=0,
	):
		entry = result.setdefault(row.person, {"department": "", "main": False})
		if row.employment_kind_code == MAIN_KIND:
			entry["main"] = True
			if row.department:
				entry["department"] = titles.get(row.department, row.department)
		elif not entry["department"] and row.department:
			entry["department"] = titles.get(row.department, row.department)
	return result


def absence_map(persons, date_from, date_to):
	"""person → {date: state} of absences on the main employment (or unlinked)."""
	if not persons:
		return {}
	rows = frappe.db.sql(
		ABSENCES_SQL,
		{"persons": persons, "date_from": date_from, "date_to": date_to, "main_kind": MAIN_KIND},
		as_dict=True,
	)
	result = {}
	for row in rows:
		day = max(getdate(row.date_from), date_from)
		end = min(getdate(row.date_to), date_to)
		while day <= end:
			result.setdefault(row.person, {})[day] = row.state
			day = add_days(day, 1)
	return result


def execute(filters=None):
	filters = filters or {}
	date_from, date_to = report_dates(filters)
	threshold = filters.get("threshold") or "09:00"
	employments = employments_map()
	include_part_time = cint(filters.get("include_part_time"))
	department_filter = filters.get("department") or ""
	carded = set(
		frappe.get_all(
			"ZKBio Person",
			filters={"missing_in_source": 0, "person": ["is", "set"]},
			pluck="person",
			limit_page_length=0,
		)
	)
	persons = []
	for row in frappe.get_all(
		"Person", filters={"status": "Работает"}, fields=["name", "full_name"], limit_page_length=0
	):
		if row.name not in carded:  # отчёт — только по сотрудникам с картой СКУД
			continue
		emp = employments.get(row.name)
		if not include_part_time and (not emp or not emp["main"]):
			continue
		persons.append(row)

	# department filter is applied on the HR Department link, not the title
	department_title = ""
	if department_filter:
		department_title = frappe.db.get_value("HR Department", department_filter, "title") or ""
	persons = [
		p
		for p in persons
		if not department_filter or (employments.get(p.name) or {}).get("department", "") == department_title
	]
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
	days = []
	day = date_from
	while day <= date_to:
		if show_weekends or day.weekday() <= 4:
			days.append(day)
		day = add_days(day, 1)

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
			row = {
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
			result.append(row)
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
