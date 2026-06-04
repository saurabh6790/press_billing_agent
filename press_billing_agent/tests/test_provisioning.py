# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from press_billing_agent import provisioning
from press_billing_agent.sync import receive_plans
from press_billing_agent.tests.test_sync import SAMPLE_PLAN


class TestClusterSubscribe(IntegrationTestCase):
	def setUp(self):
		receive_plans(plans=[SAMPLE_PLAN])  # idempotent upsert
		# Start from a clean slate for the team under test.
		for name in frappe.get_all(
			"Plan Subscription Log", filters={"team": "prov-team"}, pluck="name"
		):
			frappe.delete_doc("Plan Subscription Log", name, force=True)

	# don't let the on-demand push reach the network during the test
	def _subscribe(self, **kw):
		with patch("press_billing_agent.sync.push_unsynced_events", return_value={}):
			return provisioning.subscribe(**kw)

	def test_resolve_rate_falls_back_to_cluster_agnostic(self):
		# SAMPLE_PLAN carries cluster:null rates for USD/INR.
		self.assertEqual(provisioning.resolve_rate("bundle-2vcpu", "INR", "in-mumbai"), 3200)
		self.assertEqual(provisioning.resolve_rate("bundle-2vcpu", "USD"), 40)

	def test_resolve_rate_missing_currency_raises(self):
		with self.assertRaises(frappe.ValidationError):
			provisioning.resolve_rate("bundle-2vcpu", "EUR")

	def test_subscribe_mints_resource_and_records_subscribed_event(self):
		res = self._subscribe(team="prov-team", plan="bundle-2vcpu", currency="INR", cluster="in-mumbai")

		self.assertEqual(res["resource_id"], "srv-prov-team-1")
		self.assertEqual(res["shown_rate"], 3200)

		log = frappe.get_doc("Plan Subscription Log", res["event"])
		self.assertEqual(log.event_type, "subscribed")
		self.assertEqual(log.resource_id, "srv-prov-team-1")
		self.assertEqual(log.shown_rate, 3200)
		self.assertIsNone(log.effective_to)  # an open, active segment

	def test_resource_id_increments_per_team(self):
		first = self._subscribe(team="prov-team", plan="bundle-2vcpu", currency="USD")
		second = self._subscribe(team="prov-team", plan="bundle-2vcpu", currency="USD")
		self.assertEqual(first["resource_id"], "srv-prov-team-1")
		self.assertEqual(second["resource_id"], "srv-prov-team-2")

	def test_subscribe_unknown_plan_raises(self):
		with self.assertRaises(frappe.ValidationError):
			self._subscribe(team="prov-team", plan="no-such-plan", currency="INR")

	def test_subscribe_options_lists_plan_currencies(self):
		opts = provisioning.subscribe_options()
		bundle = next(p for p in opts["plans"] if p["plan"] == "bundle-2vcpu")
		self.assertEqual(bundle["currencies"], ["INR", "USD"])
