# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import json

import frappe
from frappe.tests import IntegrationTestCase

from press_billing_agent.sync import receive_plans

SAMPLE_PLAN = {
	"plan": "bundle-2vcpu",
	"title": "2 vCPU",
	"billing_cycle": "monthly",
	"is_active": 1,
	"rates": [
		{"cluster": None, "currency": "USD", "rate": 40},
		{"cluster": None, "currency": "INR", "rate": 3200},
	],
	"includes": [
		{"resource_type": "compute", "quantity": 2, "unit": "vCPU"},
		{"resource_type": "memory", "quantity": 4, "unit": "GB"},
		{"resource_type": "disk", "quantity": 80, "unit": "GB"},
	],
}


class TestReceivePlans(IntegrationTestCase):
	def setUp(self):
		if frappe.db.exists("Plan Cache", "bundle-2vcpu"):
			frappe.delete_doc("Plan Cache", "bundle-2vcpu", force=True)

	def test_creates_plan_cache_row_with_rates_and_includes(self):
		receive_plans(plans=[SAMPLE_PLAN])

		cache = frappe.get_doc("Plan Cache", "bundle-2vcpu")
		self.assertEqual(cache.title, "2 vCPU")
		self.assertEqual(cache.billing_cycle, "monthly")
		self.assertTrue(cache.pushed_at)

		rates = {r["currency"]: r["rate"] for r in json.loads(cache.rates_json)}
		self.assertEqual(rates["USD"], 40)
		self.assertEqual(rates["INR"], 3200)
		self.assertEqual(json.loads(cache.includes_json)[0]["resource_type"], "compute")

	def test_repush_updates_same_row_without_duplicating(self):
		receive_plans(plans=[SAMPLE_PLAN])
		bumped = {**SAMPLE_PLAN, "rates": [{"cluster": None, "currency": "USD", "rate": 50}]}
		receive_plans(plans=[bumped])

		self.assertEqual(frappe.db.count("Plan Cache", {"name": "bundle-2vcpu"}), 1)
		rates = json.loads(frappe.db.get_value("Plan Cache", "bundle-2vcpu", "rates_json"))
		self.assertEqual(rates[0]["rate"], 50)
