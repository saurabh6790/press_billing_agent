# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Entitlement enforcement at the cluster.

Central pushes a signed token; the Agent verifies it offline and caches it, then
enforces the cap on provisioning locally — no live call to Central. The cluster
knows only the cap (numbers); tier semantics live on Central.
"""

import frappe

from press_billing_agent.signing import verify_payload


@frappe.whitelist()
def receive_token(team: str, payload, signature: str) -> dict:
	"""Central → Agent token push. Verify offline, then cache. Reject if invalid."""
	if isinstance(payload, str):
		payload = frappe.parse_json(payload)

	if not verify_payload(payload, signature):
		frappe.local.response.http_status_code = 400
		frappe.throw("Invalid entitlement token signature", frappe.ValidationError)

	values = {
		"payload_json": frappe.as_json(payload),
		"signature": signature,
		"issued_at": payload.get("issued_at"),
		"expires_at": payload.get("expires_at"),
		"suspend": 1 if payload.get("suspend") else 0,
		"terminate": 1 if payload.get("terminate") else 0,
		"verified": 1,
	}
	if frappe.db.exists("Entitlement Token", team):
		doc = frappe.get_doc("Entitlement Token", team)
		doc.update(values)
	else:
		doc = frappe.get_doc({"doctype": "Entitlement Token", "team": team, **values})
	doc.save(ignore_permissions=True)

	return {"verified": True}


def can_provision(
	team: str,
	cluster: str,
	requested_spend,
	requested_resource_count: int = 1,
	plan: str | None = None,
	resource_type: str | None = None,
	current_slice_spend=0,
	current_resource_count: int = 0,
	now=None,
) -> bool:
	"""Enforce the cached cap on a NEW provision (projected run-rate = current + requested).

	Only gates new provisions — it never stops running resources. When the token
	is expired (and Central is unreachable, so no refresh), new provisions are
	denied but running ones are left untouched.
	"""
	if not frappe.db.exists("Entitlement Token", team):
		return False

	token = frappe.get_doc("Entitlement Token", team)
	now = frappe.utils.get_datetime(now or frappe.utils.now_datetime())
	if token.expires_at and frappe.utils.get_datetime(token.expires_at) < now:
		return False
	if token.suspend:
		return False

	payload = frappe.parse_json(token.payload_json)

	slice_cap = (payload.get("cluster_slices") or {}).get(cluster)
	if not slice_cap:
		return False  # cluster not entitled

	if (current_slice_spend + requested_spend) > (slice_cap.get("max_spend") or 0):
		return False

	max_count = slice_cap.get("max_resource_count")
	if max_count and (current_resource_count + requested_resource_count) > max_count:
		return False

	allowed_plans = payload.get("allowed_plans") or []
	if allowed_plans and plan not in allowed_plans:
		return False

	allowed_resource_types = payload.get("allowed_resource_types") or []
	if allowed_resource_types and resource_type not in allowed_resource_types:
		return False

	return True


def enforcement_state(team: str, now=None) -> str:
	"""What the cluster should DO with a team's *running* resources right now.

	Distinct from can_provision (which gates new provisions). Driven only by a
	deliberate Central directive on the cached token:

	- `terminate` flag  -> "terminated"  (after the suspend window)
	- `suspend` flag    -> "stopped"     (power-off, data preserved)
	- otherwise         -> "running"

	Crucially, an *expired* token (Central unreachable, no refresh) yields
	"running" — we never stop a customer's resources for our own outage; only a
	live, deliberate directive does.
	"""
	if not frappe.db.exists("Entitlement Token", team):
		return "running"

	token = frappe.get_doc("Entitlement Token", team)
	now = frappe.utils.get_datetime(now or frappe.utils.now_datetime())
	if token.expires_at and frappe.utils.get_datetime(token.expires_at) < now:
		return "running"  # stale directive is not enforced — keep running

	if token.terminate:
		return "terminated"
	if token.suspend:
		return "stopped"
	return "running"
