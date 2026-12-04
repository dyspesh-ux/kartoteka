"""Shared pieces of СКУД reports: one base of people and one set of rules.

Every СКУД report covers only employees with a linked СКУД card, by default only
their main employment; absences count only on the main employment and show up as
a comment; empty report dates mean «yesterday» (what Auto Email Report sends daily).
"""

import frappe
from frappe.utils import add_days, cint, getdate

MAIN_KIND = "ОсновноеМестоРаботы"


def report_dates(filters) -> tuple:
	"""Period of any СКУД report: both dates optional, the default is yesterday."""
	yesterday = add_days(getdate(), -1)
	date_from = getdate(filters.get("date_from")) if filters.get("date_from") else yesterday
	date_to = getdate(filters.get("date_to")) if filters.get("date_to") else yesterday
	return date_from, date_to


def carded_person_ids() -> set:
	"""Employees with a linked СКУД card (ZKBio Person, not missing in source)."""
	return set(
		frappe.get_all(
			"ZKBio Person",
			filters={"missing_in_source": 0, "person": ["is", "set"]},
			pluck="person",
			limit_page_length=0,
		)
	)


def employments_map() -> dict:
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


def base_persons(filters) -> tuple[list, dict]:
	"""Working employees with a СКУД card, per the report filters.

	Returns (rows of {name, full_name}, employments_map). Department filter compares
	the HR Department title; «Включая совместителей» keeps non-main employments.
	"""
	employments = employments_map()
	carded = carded_person_ids()
	include_part_time = cint(filters.get("include_part_time"))
	department_title = ""
	if filters.get("department"):
		department_title = frappe.db.get_value("HR Department", filters["department"], "title") or ""
	persons = []
	for row in frappe.get_all(
		"Person", filters={"status": "Работает"}, fields=["name", "full_name"], limit_page_length=0
	):
		if row.name not in carded:
			continue
		emp = employments.get(row.name)
		if not include_part_time and (not emp or not emp["main"]):
			continue
		if department_title and (emp or {}).get("department", "") != department_title:
			continue
		persons.append(row)
	return persons, employments


ABSENCES_SQL = """
select a.person, a.date_from, coalesce(a.date_to, a.until_expected, a.date_from) as date_to, a.state
from `tabHR Absence` a
left join `tabEmployment` emp on emp.name = a.employment
where a.cancelled = 0 and a.person in %(persons)s
	and a.date_from <= %(date_to)s
	and coalesce(a.date_to, a.until_expected, a.date_from) >= %(date_from)s
	and (a.employment is null or a.employment = '' or emp.employment_kind_code = %(main_kind)s)
"""


def absence_map(persons, date_from, date_to) -> dict:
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


def workdays(date_from, date_to, show_weekends=False) -> list:
	"""Days of the period; weekends are dropped unless asked for."""
	days = []
	day = date_from
	while day <= date_to:
		if show_weekends or day.weekday() <= 4:
			days.append(day)
		day = add_days(day, 1)
	return days
