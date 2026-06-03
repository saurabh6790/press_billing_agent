# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import base64
import json

import frappe
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from frappe.tests import IntegrationTestCase

from press_billing_agent.entitlement import can_provision, enforcement_state, receive_token

TEAM = "team-ent"


def keypair():
	key = Ed25519PrivateKey.generate()
	public = base64.b64encode(
		key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
	).decode()
	return key, public


def sign(private_key, payload):
	message = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
	return base64.b64encode(private_key.sign(message)).decode()


def token_payload(expires_in_hours=24, suspend=0, terminate=0, slices=None, plans=None, rtypes=None):
	now = frappe.utils.now_datetime()
	return {
		"team": TEAM,
		"cluster_slices": slices or {"ap-south-1": {"max_spend": 300, "max_resource_count": 5}},
		"allowed_plans": plans or [],
		"allowed_resource_types": rtypes or [],
		"suspend": suspend,
		"terminate": terminate,
		"issued_at": now.isoformat(),
		"expires_at": frappe.utils.add_to_date(now, hours=expires_in_hours).isoformat(),
	}


def store_token(payload):
	"""Insert a cached token directly (bypasses receive_token) for enforcement tests."""
	if frappe.db.exists("Entitlement Token", TEAM):
		frappe.delete_doc("Entitlement Token", TEAM, force=True)
	frappe.get_doc(
		{
			"doctype": "Entitlement Token",
			"team": TEAM,
			"payload_json": json.dumps(payload),
			"signature": "x",
			"issued_at": payload["issued_at"],
			"expires_at": payload["expires_at"],
			"suspend": payload["suspend"],
			"terminate": payload.get("terminate", 0),
			"verified": 1,
		}
	).insert(ignore_permissions=True)


class TestReceiveToken(IntegrationTestCase):
	def setUp(self):
		if frappe.db.exists("Entitlement Token", TEAM):
			frappe.delete_doc("Entitlement Token", TEAM, force=True)
		self.private_key, self.public_key = keypair()
		frappe.conf.entitlement_public_key = self.public_key

	def test_verifies_offline_and_caches(self):
		payload = token_payload()
		receive_token(TEAM, payload, sign(self.private_key, payload))

		self.assertTrue(frappe.db.exists("Entitlement Token", TEAM))
		self.assertEqual(frappe.db.get_value("Entitlement Token", TEAM, "verified"), 1)

	def test_invalid_signature_is_rejected_and_not_cached(self):
		payload = token_payload()
		forged = sign(self.private_key, {**payload, "cluster_slices": {"x": {"max_spend": 9999}}})

		with self.assertRaises(frappe.ValidationError):
			receive_token(TEAM, payload, forged)
		self.assertFalse(frappe.db.exists("Entitlement Token", TEAM))


class TestCanProvision(IntegrationTestCase):
	def test_allows_under_cap(self):
		store_token(token_payload())
		self.assertTrue(can_provision(TEAM, "ap-south-1", requested_spend=100))

	def test_denies_over_spend_cap(self):
		store_token(token_payload())
		self.assertFalse(
			can_provision(TEAM, "ap-south-1", requested_spend=100, current_slice_spend=250)
		)

	def test_denies_over_resource_count(self):
		store_token(token_payload())
		self.assertFalse(
			can_provision(TEAM, "ap-south-1", requested_spend=10, current_resource_count=5)
		)

	def test_denies_cluster_not_in_slices(self):
		store_token(token_payload())
		self.assertFalse(can_provision(TEAM, "us-east-1", requested_spend=10))

	def test_denies_plan_not_allowed(self):
		store_token(token_payload(plans=["bundle-a"]))
		self.assertFalse(can_provision(TEAM, "ap-south-1", requested_spend=10, plan="bundle-b"))
		self.assertTrue(can_provision(TEAM, "ap-south-1", requested_spend=10, plan="bundle-a"))

	def test_suspend_denies_all(self):
		store_token(token_payload(suspend=1))
		self.assertFalse(can_provision(TEAM, "ap-south-1", requested_spend=1))

	def test_expired_token_denies_new_provision(self):
		store_token(token_payload(expires_in_hours=-1))
		self.assertFalse(can_provision(TEAM, "ap-south-1", requested_spend=1))

	def test_no_token_denies(self):
		if frappe.db.exists("Entitlement Token", TEAM):
			frappe.delete_doc("Entitlement Token", TEAM, force=True)
		self.assertFalse(can_provision(TEAM, "ap-south-1", requested_spend=1))


class TestEnforcementState(IntegrationTestCase):
	"""enforcement_state decides what to do with RUNNING resources (#14) — distinct
	from can_provision, which gates new ones."""

	def setUp(self):
		if frappe.db.exists("Entitlement Token", TEAM):
			frappe.delete_doc("Entitlement Token", TEAM, force=True)

	def test_normal_token_keeps_running(self):
		store_token(token_payload())
		self.assertEqual(enforcement_state(TEAM), "running")

	def test_suspend_directive_stops(self):
		store_token(token_payload(suspend=1))
		self.assertEqual(enforcement_state(TEAM), "stopped")

	def test_terminate_directive_terminates(self):
		store_token(token_payload(suspend=1, terminate=1))
		self.assertEqual(enforcement_state(TEAM), "terminated")

	def test_expired_token_keeps_running_not_stopped(self):
		# Central unreachable (stale token) must NOT stop a customer's resources.
		store_token(token_payload(expires_in_hours=-1, suspend=1))
		self.assertEqual(enforcement_state(TEAM), "running")

	def test_no_token_keeps_running(self):
		self.assertEqual(enforcement_state(TEAM), "running")
