# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Agent-side synchronisation with Central.

The Agent receives plan pushes from Central and caches them locally so the
Bench Manager can render available plans without calling Central (display-only).
It also pushes its event log to Central: push-primary (on-demand the moment a
change occurs) with a daily catch-up for anything unacknowledged. Events are
marked `synced_to_central` only after Central acknowledges them.
"""

import json

import frappe
import requests

RECEIVE_USAGE_EVENTS_PATH = "/api/method/central.billing.platform.sync.receive_usage_events"
RECEIVE_METER_ROLLUPS_PATH = "/api/method/central.billing.platform.sync.receive_meter_rollups"

_METER_FIELDS = (
	"resource_id",
	"resource_type",
	"meter_type",
	"period_start",
	"period_end",
	"quantity",
	"unit",
	"status",
	"idempotency_key",
)

# Sync Log is an operational audit trail, not source-of-truth — it is pruned on a
# rolling window. The window is configurable (site config `sync_log_retention_days`);
# anything older than ~3 months is deleted by default.
DEFAULT_SYNC_LOG_RETENTION_DAYS = 90

_EVENT_FIELDS = (
	"name",
	"team",
	"resource_id",
	"cluster",
	"plan",
	"shown_rate",
	"currency",
	"event_type",
	"effective_from",
	"effective_to",
)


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
			"billing_cycle": plan.get("billing_cycle"),
			"rates_json": json.dumps(plan.get("rates", [])),
			"includes_json": json.dumps(plan.get("includes", [])),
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


# --- usage push (Agent -> Central) ------------------------------------------


def _central_headers() -> dict:
	"""Authorization header for Central, using the cluster-scoped API key."""
	key = frappe.conf.get("central_api_key")
	secret = frappe.conf.get("central_api_secret")
	if key and secret:
		return {"Authorization": f"token {key}:{secret}"}
	return {}


def _serialise_event(row) -> dict:
	"""Shape a log row for the wire. `name` is the idempotency key (event_id)."""
	event = {field: row.get(field) for field in _EVENT_FIELDS}
	event["event_id"] = event.pop("name")
	for key in ("effective_from", "effective_to"):
		if event.get(key):
			event[key] = str(event[key])
	return event


def _log_sync(status: str, count: int, error: str | None = None, endpoint: str = ""):
	frappe.get_doc(
		{
			"doctype": "Sync Log",
			"direction": "push",
			"endpoint": endpoint or RECEIVE_USAGE_EVENTS_PATH,
			"status": status,
			"event_count": count,
			"synced_at": frappe.utils.now_datetime(),
			"error": (error or "")[:140],
		}
	).insert(ignore_permissions=True)


def push_unsynced_events(swallow: bool = False) -> dict:
	"""Push every unacknowledged event to Central; mark synced only on ack.

	Idempotent: each event carries a stable `event_id` (the log row name), so a
	re-push of an already-locked event is a no-op on Central and is simply
	re-acknowledged. On-demand (after a change) and the daily catch-up both call
	this. With `swallow=True` a transport failure is logged, not raised, so an
	on-demand push never blocks event recording.
	"""
	rows = frappe.get_all(
		"Plan Subscription Log",
		filters={"synced_to_central": 0},
		fields=list(_EVENT_FIELDS),
		order_by="creation asc",
	)
	if not rows:
		return {"pushed": 0, "acknowledged": []}

	events = [_serialise_event(row) for row in rows]
	central_url = (frappe.conf.get("central_url") or "").rstrip("/")
	url = central_url + RECEIVE_USAGE_EVENTS_PATH

	try:
		response = requests.post(
			url=url, json={"events": events}, headers=_central_headers(), timeout=30
		)
		response.raise_for_status()
		acknowledged = (response.json().get("message") or {}).get("acknowledged", [])
	except Exception as e:  # transport / HTTP failure — leave rows unsynced
		_log_sync("failed", len(events), error=str(e), endpoint=url)
		if swallow:
			return {"pushed": len(events), "acknowledged": [], "error": str(e)}
		raise

	for event_id in acknowledged:
		frappe.db.set_value("Plan Subscription Log", event_id, "synced_to_central", 1)

	_log_sync("success", len(acknowledged), endpoint=url)
	return {"pushed": len(events), "acknowledged": acknowledged}


def push_unsynced_meters(swallow: bool = False) -> dict:
	"""Push every unacknowledged Usage Meter rollup to Central; mark synced on ack.

	Idempotent: each rollup carries a stable `idempotency_key` (resource, meter,
	period), so Central REPLACES the period figure on a re-push rather than
	adding — a catch-up after an Agent outage never double-counts.
	"""
	rows = frappe.get_all(
		"Usage Meter",
		filters={"synced_to_central": 0},
		fields=list(_METER_FIELDS),
		order_by="creation asc",
	)
	if not rows:
		return {"pushed": 0, "acknowledged": []}

	meters = []
	for row in rows:
		meter = dict(row)
		for key in ("period_start", "period_end"):
			if meter.get(key):
				meter[key] = str(meter[key])
		meters.append(meter)

	central_url = (frappe.conf.get("central_url") or "").rstrip("/")
	url = central_url + RECEIVE_METER_ROLLUPS_PATH
	try:
		response = requests.post(
			url=url, json={"meters": meters}, headers=_central_headers(), timeout=30
		)
		response.raise_for_status()
		acknowledged = (response.json().get("message") or {}).get("acknowledged", [])
	except Exception as e:
		_log_sync("failed", len(meters), error=str(e), endpoint=url)
		if swallow:
			return {"pushed": len(meters), "acknowledged": [], "error": str(e)}
		raise

	for key in acknowledged:
		name = frappe.db.get_value("Usage Meter", {"idempotency_key": key}, "name")
		if name:
			frappe.db.set_value("Usage Meter", name, "synced_to_central", 1)

	_log_sync("success", len(acknowledged), endpoint=url)
	return {"pushed": len(meters), "acknowledged": acknowledged}


def cleanup_sync_logs(retention_days: int | None = None) -> dict:
	"""Prune Sync Log rows older than the retention window.

	The window defaults to ~3 months and is overridable via site config
	(`sync_log_retention_days`) or an explicit argument. Sync Log is a rolling
	operational audit trail — the source of truth (the event log + Central's
	locks) is never touched here.
	"""
	days = int(
		retention_days
		or frappe.conf.get("sync_log_retention_days")
		or DEFAULT_SYNC_LOG_RETENTION_DAYS
	)
	cutoff = frappe.utils.add_days(frappe.utils.now_datetime(), -days)
	stale = frappe.get_all("Sync Log", filters={"creation": ["<", cutoff]}, pluck="name")
	for name in stale:
		frappe.delete_doc("Sync Log", name, force=True, ignore_permissions=True)
	return {"deleted": len(stale), "retention_days": days}
