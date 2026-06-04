# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Cluster-side provisioning — where a subscription is actually born.

The Agent is authoritative for *what ran*: subscribing a resource to a plan is a
cluster action, not a Central one. This mints a stable `resource_id`, resolves
the rate to *show* from the locally cached catalog ([[catalog-bundle-addon-model]]
rates), and appends a `subscribed` segment to the immutable event log — which is
pushed to Central, where it becomes the Price Lock. The Agent holds no money; it
records the number it showed and reports it.
"""

import json

import frappe

from press_billing_agent import events


def _rates(plan: str) -> list[dict]:
	return json.loads(frappe.db.get_value("Plan Cache", plan, "rates_json") or "[]")


def resolve_rate(plan: str, currency: str, cluster: str | None = None):
	"""The rate to show for a plan in a currency, from the cached catalog.

	Prefers a cluster-specific rate, then falls back to the cluster-agnostic
	(``cluster: null``) rate Central pushed for that currency.
	"""
	rates = _rates(plan)
	for want in (cluster, None):
		for r in rates:
			if r.get("currency") == currency and r.get("cluster") == want:
				return r["rate"]
	frappe.throw(f"No cached rate for plan {plan} in {currency}", frappe.ValidationError)


def _mint_resource_id(team: str) -> str:
	"""Next free `srv-<team>-N` for this team (simulates provisioning a resource)."""
	prefix = f"srv-{team}-"
	existing = frappe.get_all(
		"Plan Subscription Log",
		filters={"resource_id": ["like", f"{prefix}%"]},
		pluck="resource_id",
		distinct=True,
	)
	highest = 0
	for rid in existing:
		suffix = rid[len(prefix):]
		if suffix.isdigit():
			highest = max(highest, int(suffix))
	return f"{prefix}{highest + 1}"


@frappe.whitelist()
def subscribe_options() -> dict:
	"""Form data for the cluster subscribe action: plans (+ their currencies),
	known teams, and known clusters — all from local state."""
	plans = []
	for p in frappe.get_all("Plan Cache", fields=["name", "title", "rates_json"], order_by="name"):
		currencies = sorted({r["currency"] for r in json.loads(p.rates_json or "[]")})
		plans.append({"plan": p.name, "title": p.title, "currencies": currencies})

	teams = set(frappe.get_all("Plan Subscription Log", pluck="team"))
	teams |= set(frappe.get_all("Entitlement Token", pluck="team"))
	clusters = {c for c in frappe.get_all("Plan Subscription Log", pluck="cluster") if c}

	return {
		"plans": plans,
		"teams": sorted(t for t in teams if t),
		"clusters": sorted(clusters),
	}


@frappe.whitelist()
def subscribe(team: str, plan: str, currency: str, cluster: str | None = None) -> dict:
	"""Subscribe a (newly minted) resource for `team` to `plan`.

	Resolves the shown rate from the cached catalog, appends a `subscribed`
	event (which best-effort pushes to Central) and returns the new resource.
	"""
	if frappe.session.user == "Guest":
		frappe.throw("Login required to subscribe", frappe.PermissionError)

	team = (team or "").strip()
	if not team:
		frappe.throw("Team is required", frappe.ValidationError)
	if not frappe.db.exists("Plan Cache", plan):
		frappe.throw(f"Unknown plan {plan}", frappe.ValidationError)

	cluster = cluster or None
	rate = resolve_rate(plan, currency, cluster)
	resource_id = _mint_resource_id(team)

	event = events.record_event(
		team=team,
		resource_id=resource_id,
		plan=plan,
		shown_rate=rate,
		currency=currency,
		event_type="subscribed",
		cluster=cluster,
	)

	return {
		"resource_id": resource_id,
		"team": team,
		"plan": plan,
		"shown_rate": rate,
		"currency": currency,
		"cluster": cluster,
		"event": event,
	}
