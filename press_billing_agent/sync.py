# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Agent-side synchronisation with Central.

The Agent receives plan pushes from Central and caches them locally so the
Bench Manager can render available plans without calling Central. The cache is
display-only: the Agent computes nothing with the price.
"""

import json

import frappe


@frappe.whitelist()
def receive_plans(plans) -> dict:
	"""Upsert pushed plans into the local Plan Cache (idempotent).

	Called by Central (cluster-scoped Agent API key). Each plan keeps Central's
	immutable identity as the Plan Cache name, so a re-push updates the same row.
	"""
	if isinstance(plans, str):
		plans = frappe.parse_json(plans)

	received = []
	for plan in plans:
		name = plan["plan"]
		values = {
			"title": plan.get("title"),
			"currency": plan.get("currency"),
			"unit_price": plan.get("display_price"),
			"billing_interval": plan.get("billing_cycle"),
			"resources_json": json.dumps(plan.get("resources", [])),
			"pushed_at": frappe.utils.now_datetime(),
		}

		if frappe.db.exists("Plan Cache", name):
			doc = frappe.get_doc("Plan Cache", name)
			doc.update(values)
		else:
			doc = frappe.get_doc({"doctype": "Plan Cache", "__newname": name, **values})

		doc.save(ignore_permissions=True)
		received.append(name)

	return {"received": received}
