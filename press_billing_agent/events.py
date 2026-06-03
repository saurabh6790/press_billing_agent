# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Agent event log — the source-of-truth spine.

The Agent is authoritative for *what actually ran*. Every plan change for a
resource is recorded as an immutable Plan Subscription Log row carrying the
stable `resource_id` and the `shown_rate` displayed at provision time. Central
locks that rate. The Agent holds no financial logic — it records numbers and
reports them.
"""

import frappe


def _open_segment(resource_id: str):
	"""The currently-active log row for a resource (effective_to is null)."""
	names = frappe.get_all(
		"Plan Subscription Log",
		filters={"resource_id": resource_id, "effective_to": ["is", "not set"]},
		order_by="creation desc",
		pluck="name",
	)
	return names[0] if names else None


def record_event(
	team: str,
	resource_id: str,
	plan: str,
	shown_rate,
	currency: str,
	event_type: str,
	cluster: str | None = None,
	effective_from=None,
	changed_by: str | None = None,
	push: bool = True,
) -> str:
	"""Append an event for a resource and (best-effort) push it to Central.

	- `subscribed` opens a new active segment.
	- `changed` closes the prior open segment and opens a new active one.
	- `cancelled` closes the prior open segment and records a terminal marker.

	Returns the new log row's name. The on-demand push never blocks recording:
	a failed push leaves the row unsynced for the daily catch-up.
	"""
	effective_from = effective_from or frappe.utils.now_datetime()

	if event_type in ("changed", "cancelled"):
		prior = _open_segment(resource_id)
		if prior:
			frappe.db.set_value("Plan Subscription Log", prior, "effective_to", effective_from)

	doc = frappe.get_doc(
		{
			"doctype": "Plan Subscription Log",
			"team": team,
			"resource_id": resource_id,
			"cluster": cluster,
			"plan": plan,
			"shown_rate": shown_rate,
			"currency": currency,
			"event_type": event_type,
			"effective_from": effective_from,
			"effective_to": effective_from if event_type == "cancelled" else None,
			"changed_by": changed_by or frappe.session.user,
		}
	).insert(ignore_permissions=True)

	if push:
		from press_billing_agent import sync

		sync.push_unsynced_events(swallow=True)

	return doc.name
