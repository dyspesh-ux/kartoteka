// Copyright (c) 2026, Access Registry contributors
// For license information, please see license.txt

frappe.query_reports["ZKBio Presence"] = {
	filters: [
		{ fieldname: "date_from", label: __("С даты"), fieldtype: "Date" },
		{ fieldname: "date_to", label: __("По дату"), fieldtype: "Date" },
		{
			fieldname: "threshold",
			label: __("Начало дня (опоздание после)"),
			fieldtype: "Data",
			default: "09:00",
			description: __("Пустые даты — вчера; порог, например 9:10 или 9:30"),
		},
		{ fieldname: "department", label: __("Подразделение"), fieldtype: "Link", options: "HR Department" },
		{ fieldname: "include_part_time", label: __("Включая совместителей"), fieldtype: "Check" },
		{ fieldname: "only_issues", label: __("Только опоздавшие и без отметок"), fieldtype: "Check" },
		{ fieldname: "show_weekends", label: __("Показывать выходные"), fieldtype: "Check" },
	],
};
