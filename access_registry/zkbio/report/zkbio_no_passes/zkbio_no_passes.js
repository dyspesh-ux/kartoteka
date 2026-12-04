// Copyright (c) 2026, Access Registry contributors
// For license information, please see license.txt

frappe.query_reports["ZKBio No Passes"] = {
	filters: [
		{ fieldname: "date_from", label: __("С даты"), fieldtype: "Date" },
		{ fieldname: "date_to", label: __("По дату"), fieldtype: "Date" },
		{ fieldname: "department", label: __("Подразделение"), fieldtype: "Link", options: "HR Department" },
		{ fieldname: "include_part_time", label: __("Включая совместителей"), fieldtype: "Check" },
	],
};
