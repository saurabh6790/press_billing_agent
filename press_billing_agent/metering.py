# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Edge-aggregated metering (issue #12).

The Agent reads the cluster's raw metrics and rolls them up **locally** — Central
never stores a raw sample. Two meter types aggregate by opposite math:

  - counter (e.g. transfer GB) — billed on the SUM of deltas.
  - gauge   (e.g. snapshot GB) — billed on the INTEGRAL over time (GB-days).

One row per (resource_id, meter_type, period): a running total overwritten as
samples arrive (the live forecast), collapsing to the final figure at close.
The row count is bounded — this is what keeps v2 off v1's 10M-sample path. Each
local update marks the row unsynced so the (idempotent) push re-ships it.
"""

import frappe


def _idempotency_key(resource_id: str, meter_type: str, period_start) -> str:
	day = frappe.utils.getdate(period_start)
	return f"{resource_id}:{meter_type}:{day.isoformat()}"


def _upsert(resource_id, resource_type, meter_type, period_start, period_end, unit):
	key = _idempotency_key(resource_id, meter_type, period_start)
	name = frappe.db.get_value("Usage Meter", {"idempotency_key": key}, "name")
	if name:
		return frappe.get_doc("Usage Meter", name)
	return frappe.get_doc(
		{
			"doctype": "Usage Meter",
			"resource_id": resource_id,
			"resource_type": resource_type,
			"meter_type": meter_type,
			"period_start": period_start,
			"period_end": period_end,
			"unit": unit,
			"quantity": 0,
			"status": "open",
			"idempotency_key": key,
		}
	)


def record_counter(resource_id, resource_type, period_start, period_end, delta, unit="GB", sampled_at=None):
	"""Add a counter delta (e.g. bytes transferred since the last sample).

	Counter billing is the sum of deltas, so each sample accumulates.
	"""
	meter = _upsert(resource_id, resource_type, "counter", period_start, period_end, unit)
	meter.quantity = frappe.utils.flt(meter.quantity) + frappe.utils.flt(delta)
	meter.last_sampled_at = sampled_at or frappe.utils.now_datetime()
	meter.synced_to_central = 0
	meter.save(ignore_permissions=True)
	return meter.name


def record_gauge(resource_id, resource_type, period_start, period_end, value, days, unit="GB", sampled_at=None):
	"""Add a gauge interval: `value` held for `days` days contributes value*days
	GB-days to the integral. The caller supplies the interval; the Agent keeps
	only the running integral, never the samples."""
	meter = _upsert(resource_id, resource_type, "gauge", period_start, period_end, unit)
	meter.quantity = frappe.utils.flt(meter.quantity) + frappe.utils.flt(value) * frappe.utils.flt(days)
	meter.last_sampled_at = sampled_at or frappe.utils.now_datetime()
	meter.synced_to_central = 0
	meter.save(ignore_permissions=True)
	return meter.name


def running_total(resource_id, meter_type, period_start):
	"""The live running total for the forecast (0 if no row yet)."""
	key = _idempotency_key(resource_id, meter_type, period_start)
	return frappe.utils.flt(frappe.db.get_value("Usage Meter", {"idempotency_key": key}, "quantity"))


def close_period(resource_id, meter_type, period_start):
	"""Collapse the running total to the final figure for the period."""
	key = _idempotency_key(resource_id, meter_type, period_start)
	name = frappe.db.get_value("Usage Meter", {"idempotency_key": key}, "name")
	if name:
		frappe.db.set_value(
			"Usage Meter", name, {"status": "closed", "synced_to_central": 0}, update_modified=True
		)
	return name
