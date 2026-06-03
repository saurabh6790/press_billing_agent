# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Cluster operator dashboard — read views over the Agent's local state.

The Agent is thin and holds no money; this surfaces what it IS authoritative for:
the immutable event log (what ran), edge-aggregated usage meters, the cached
plan catalog, cached entitlement tokens (+ the enforcement decision), and the
sync trail to Central.
"""

import frappe

from press_billing_agent.entitlement import enforcement_state


@frappe.whitelist()
def summary() -> dict:
	return {
		"resources": len(set(frappe.get_all("Plan Subscription Log", pluck="resource_id"))),
		"events": frappe.db.count("Plan Subscription Log"),
		"unsynced_events": frappe.db.count("Plan Subscription Log", {"synced_to_central": 0}),
		"meters": frappe.db.count("Usage Meter"),
		"unsynced_meters": frappe.db.count("Usage Meter", {"synced_to_central": 0}),
		"plans": frappe.db.count("Plan Cache"),
		"tokens": frappe.db.count("Entitlement Token"),
		"last_sync": frappe.db.get_value("Sync Log", {}, "synced_at", order_by="creation desc"),
	}


@frappe.whitelist()
def event_log() -> list[dict]:
	return frappe.get_all(
		"Plan Subscription Log",
		fields=["resource_id", "plan", "shown_rate", "currency", "event_type",
				"effective_from", "effective_to", "cluster", "synced_to_central"],
		order_by="effective_from desc")


@frappe.whitelist()
def usage_meters() -> list[dict]:
	return frappe.get_all(
		"Usage Meter",
		fields=["resource_id", "resource_type", "meter_type", "quantity", "unit",
				"status", "period_start", "synced_to_central"],
		order_by="creation desc")


@frappe.whitelist()
def plan_cache() -> list[dict]:
	return frappe.get_all("Plan Cache", fields=["name", "title", "billing_cycle", "pushed_at"], order_by="name")


@frappe.whitelist()
def entitlements() -> list[dict]:
	rows = []
	for t in frappe.get_all("Entitlement Token", fields=["team", "suspend", "terminate", "issued_at", "expires_at"]):
		rows.append({**t, "enforcement": enforcement_state(t.team)})
	return rows


@frappe.whitelist()
def sync_log(limit: int = 50) -> list[dict]:
	return frappe.get_all(
		"Sync Log",
		fields=["direction", "endpoint", "status", "event_count", "synced_at", "error"],
		order_by="creation desc", limit=limit)
