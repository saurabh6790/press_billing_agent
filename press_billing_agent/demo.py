# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Agent demo seed — the cluster-side records behind the Central scenarios.

    bench --site agent.local execute press_billing_agent.demo.seed

Builds: a Plan Cache (pushed catalog), an immutable Plan Subscription Log with
multi-segment history (subscribed → changed → cancelled, some unsynced), Usage
Meters (a counter and a gauge running total), cached Entitlement Tokens (active /
suspended / expired), and a few Sync Logs. Idempotent.
"""

import json

import frappe

from press_billing_agent import events, metering
from press_billing_agent.sync import receive_plans

CLUSTER = "ap-south-1"
PLAN = "bundle-2vcpu"


def seed() -> dict:
	_wipe()
	_plan_cache()
	_event_log()
	_meters()
	_tokens()
	_sync_logs()
	frappe.db.commit()
	return {
		"plan_cache": frappe.db.count("Plan Cache"),
		"event_log": frappe.db.count("Plan Subscription Log"),
		"usage_meters": frappe.db.count("Usage Meter"),
		"tokens": frappe.db.count("Entitlement Token"),
		"sync_logs": frappe.db.count("Sync Log"),
	}


def _plan_cache():
	receive_plans(plans=[
		{"plan": PLAN, "title": "2 vCPU Bundle", "billing_cycle": "monthly",
		 "rates": [{"cluster": None, "currency": "USD", "rate": 40}, {"cluster": None, "currency": "INR", "rate": 3200}],
		 "includes": [{"resource_type": "compute", "quantity": 2, "unit": "vCPU"},
					  {"resource_type": "transfer", "quantity": 100, "unit": "GB"}]},
		{"plan": "bundle-4vcpu", "title": "4 vCPU Bundle", "billing_cycle": "monthly",
		 "rates": [{"cluster": None, "currency": "INR", "rate": 4800}],
		 "includes": [{"resource_type": "compute", "quantity": 4, "unit": "vCPU"}]},
	])


def _event_log():
	# Resource with a plan-change history (two active segments) + a cancelled one.
	events.record_event("demo", "srv-demo-web-1", PLAN, 3200, "INR", "subscribed",
		cluster=CLUSTER, effective_from="2026-05-01 00:00:00", changed_by="demo@local", push=False)
	events.record_event("demo", "srv-demo-web-1", "bundle-4vcpu", 4800, "INR", "changed",
		cluster=CLUSTER, effective_from="2026-06-12 00:00:00", changed_by="demo@local", push=False)
	events.record_event("demo", "srv-demo-cache-1", PLAN, 3200, "INR", "subscribed",
		cluster=CLUSTER, effective_from="2026-05-10 00:00:00", changed_by="demo@local", push=False)
	events.record_event("demo", "srv-demo-cache-1", PLAN, 3200, "INR", "cancelled",
		cluster=CLUSTER, effective_from="2026-06-05 00:00:00", changed_by="demo@local", push=False)
	# Mark the closed/older rows synced; leave the latest active one unsynced.
	for name in frappe.get_all("Plan Subscription Log",
			filters={"resource_id": "srv-demo-cache-1"}, pluck="name"):
		frappe.db.set_value("Plan Subscription Log", name, "synced_to_central", 1)


def _meters():
	# Counter (transfer GB, summed) + gauge (snapshot GB-days, integral).
	metering.record_counter("srv-demo-web-1", "transfer", "2026-06-01 00:00:00",
		"2026-06-30 23:59:59", 90, unit="GB")
	metering.record_counter("srv-demo-web-1", "transfer", "2026-06-01 00:00:00",
		"2026-06-30 23:59:59", 60, unit="GB")  # running total → 150 GB
	metering.record_gauge("srv-demo-web-1", "snapshot", "2026-06-01 00:00:00",
		"2026-06-30 23:59:59", 20, days=3, unit="GB")  # 60 GB-days


def _tokens():
	now = frappe.utils.now_datetime()
	_token("demo", suspend=0, terminate=0,
		expires_at=frappe.utils.add_to_date(now, hours=24))            # active → running
	_token("demo-suspended", suspend=1, terminate=0,
		expires_at=frappe.utils.add_to_date(now, hours=24))            # suspend → stopped
	_token("demo-expired", suspend=0, terminate=0,
		expires_at=frappe.utils.add_to_date(now, hours=-1))            # expired → keep running


def _token(team, suspend, terminate, expires_at):
	issued_at = frappe.utils.add_to_date(expires_at, hours=-24)
	payload = {
		"team": team, "cluster_slices": {CLUSTER: {"max_spend": 50000, "max_resource_count": 50}},
		"allowed_plans": [], "allowed_resource_types": [],
		"suspend": suspend, "terminate": terminate,
		"issued_at": issued_at.isoformat(), "expires_at": expires_at.isoformat(),
	}
	if frappe.db.exists("Entitlement Token", team):
		frappe.delete_doc("Entitlement Token", team, force=True)
	frappe.get_doc({
		"doctype": "Entitlement Token", "team": team, "payload_json": json.dumps(payload),
		"signature": "demo-signature", "issued_at": issued_at, "expires_at": expires_at,
		"suspend": suspend, "terminate": terminate, "verified": 1,
	}).insert(ignore_permissions=True)


def _sync_logs():
	for direction, status, count in (("push", "success", 4), ("push", "success", 1), ("push", "failed", 2)):
		frappe.get_doc({
			"doctype": "Sync Log", "direction": direction, "status": status,
			"endpoint": "/api/method/press_billing.sync.receive_usage_events",
			"event_count": count, "synced_at": frappe.utils.now_datetime(),
			"error": "Connection timed out" if status == "failed" else None,
		}).insert(ignore_permissions=True)


def _wipe():
	for dt in ("Plan Subscription Log", "Usage Meter", "Sync Log"):
		frappe.db.delete(dt)
	for team in ("demo", "demo-suspended", "demo-expired"):
		if frappe.db.exists("Entitlement Token", team):
			frappe.delete_doc("Entitlement Token", team, force=True)
	frappe.db.commit()
