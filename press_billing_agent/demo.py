# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Agent demo seed — the cluster-side mirror of the Central demo (#demo).

    bench --site agent.local execute press_billing_agent.demo.seed

For every Central team this builds the records an Agent actually owns: the pushed
Plan Cache (multi-region catalog), an immutable Plan Subscription Log per
resource (with one synced + a couple unsynced), Usage Meters (transfer counters
feeding the metered overage), cached Entitlement Tokens (active / suspended /
expired), and a handful of Sync Logs. Mirrors press_billing.demo_scenarios.
Idempotent.
"""

import json

import frappe

from press_billing_agent import events, metering
from press_billing_agent.sync import receive_plans

# (slug, title, vcpu, transfer_gb, inr_rate)
PLANS = [
	("plan-1vcpu", "Starter · 1 vCPU / 2 GB", 1, 100, 1500),
	("plan-2vcpu", "Basic · 2 vCPU / 4 GB", 2, 200, 3000),
	("plan-4vcpu", "Standard · 4 vCPU / 8 GB", 4, 400, 6000),
	("plan-8vcpu", "Pro · 8 vCPU / 16 GB", 8, 800, 12000),
	("plan-16vcpu", "Enterprise · 16 vCPU / 32 GB", 16, 1600, 24000),
]

# Mirror of the Central teams the Agent meters (team, cluster, plan, rate, currency, transfer_gb).
RESOURCES = [
	("acme-corp", "in-mumbai", "plan-8vcpu", 9360, "INR", 800),    # grandfathered rate
	("globex", "eu-frankfurt", "plan-16vcpu", 333.33, "EUR", 1600),
	("initech", "me-dubai", "plan-4vcpu", 83.13, "USD", 400),
	("umbrella", "eu-frankfurt", "plan-4vcpu", 7500, "INR", 400),  # INR → EU
	("wayne-ent", "me-dubai", "plan-2vcpu", 3450, "INR", 200),     # INR → ME
	("stark-ind", "in-mumbai", "plan-2vcpu", 3000, "INR", 200),
	("cyberdyne", "eu-frankfurt", "plan-2vcpu", 41.67, "EUR", 200),
	("hooli", "in-mumbai", "plan-1vcpu", 1500, "INR", 100),
	("soylent", "me-dubai", "plan-2vcpu", 41.57, "USD", 200),
]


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
		{
			"plan": slug, "title": title, "billing_cycle": "monthly",
			"rates": [{"cluster": None, "currency": "INR", "rate": inr}],
			"includes": [
				{"resource_type": "compute", "quantity": vcpu, "unit": "vCPU"},
				{"resource_type": "transfer", "quantity": transfer, "unit": "GB"},
			],
		}
		for slug, title, vcpu, transfer, inr in PLANS
	])


def _event_log():
	for team, cluster, plan, rate, currency, _gb in RESOURCES:
		resource = f"srv-{team}-1"
		events.record_event(team, resource, plan, rate, currency, "subscribed",
			cluster=cluster, effective_from="2025-09-01 00:00:00",
			changed_by=f"{team}@local", push=False)
	# acme reprovisioned once (a plan history segment), older row marked synced.
	events.record_event("acme-corp", "srv-acme-corp-1", "plan-8vcpu", 9360, "INR", "changed",
		cluster="in-mumbai", effective_from="2026-01-01 00:00:00", changed_by="acme-corp@local", push=False)
	for name in frappe.get_all("Plan Subscription Log",
			filters={"resource_id": "srv-acme-corp-1", "event_type": "subscribed"}, pluck="name"):
		frappe.db.set_value("Plan Subscription Log", name, "synced_to_central", 1)


def _meters():
	# Transfer counters feeding the current-month metered overage (qty = 125% of allowance).
	for team, _cluster, _plan, _rate, _currency, gb in RESOURCES:
		resource = f"srv-{team}-1"
		metering.record_counter(resource, "transfer", "2026-06-01 00:00:00",
			"2026-06-30 23:59:59", round(gb * 1.25), unit="GB")


def _tokens():
	now = frappe.utils.now_datetime()
	_token("acme-corp", suspend=0, terminate=0, expires_at=frappe.utils.add_to_date(now, hours=24))
	_token("globex", suspend=0, terminate=0, expires_at=frappe.utils.add_to_date(now, hours=24))
	_token("cyberdyne", suspend=1, terminate=0, expires_at=frappe.utils.add_to_date(now, hours=24))  # suspended → stopped
	_token("stark-ind", suspend=0, terminate=0, expires_at=frappe.utils.add_to_date(now, hours=-1))  # expired → keep running


def _token(team, suspend, terminate, expires_at):
	issued_at = frappe.utils.add_to_date(expires_at, hours=-24)
	payload = {
		"team": team, "cluster_slices": {"in-mumbai": {"max_spend": 1000000, "max_resource_count": 500}},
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
	for direction, status, count in (("push", "success", 9), ("push", "success", 6), ("push", "failed", 2)):
		frappe.get_doc({
			"doctype": "Sync Log", "direction": direction, "status": status,
			"endpoint": "/api/method/central.billing.platform.sync.receive_usage_events",
			"event_count": count, "synced_at": frappe.utils.now_datetime(),
			"error": "Connection timed out" if status == "failed" else None,
		}).insert(ignore_permissions=True)


def _wipe():
	for dt in ("Plan Subscription Log", "Usage Meter", "Sync Log", "Plan Cache", "Entitlement Token"):
		frappe.db.delete(dt)
	frappe.db.commit()
