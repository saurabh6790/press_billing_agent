# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import json

import frappe
from frappe.tests import IntegrationTestCase

from press_billing_agent.sync import receive_plans

SAMPLE_PLAN = {
	"plan": "plan-2vcpu",
	"title": "2 vCPU",
	"plan_type": "base",
	"billing_cycle": "monthly",
	"currency": "USD",
	"is_active": 1,
	"display_price": 40,
	"resources": [
		{
			"resource_type": "compute",
			"unit": "vCPU",
			"quantity_included": 2,
			"price_per_unit": 10,
			"metered_rate": 0,
			"billing_interval": "monthly",
			"billing_type": "fixed",
		}
	],
}


class TestReceivePlans(IntegrationTestCase):
	def setUp(self):
		if frappe.db.exists("Plan Cache", "plan-2vcpu"):
			frappe.delete_doc("Plan Cache", "plan-2vcpu", force=True)

	def test_creates_plan_cache_row_with_display_price(self):
		receive_plans(plans=[SAMPLE_PLAN])

		cache = frappe.get_doc("Plan Cache", "plan-2vcpu")
		self.assertEqual(cache.title, "2 vCPU")
		self.assertEqual(cache.currency, "USD")
		self.assertEqual(cache.unit_price, 40)
		self.assertEqual(cache.billing_interval, "monthly")
		self.assertTrue(cache.pushed_at)
		self.assertEqual(json.loads(cache.resources_json)[0]["resource_type"], "compute")

	def test_repush_updates_same_row_without_duplicating(self):
		receive_plans(plans=[SAMPLE_PLAN])
		receive_plans(plans=[{**SAMPLE_PLAN, "display_price": 50}])

		self.assertEqual(frappe.db.count("Plan Cache", {"name": "plan-2vcpu"}), 1)
		self.assertEqual(frappe.db.get_value("Plan Cache", "plan-2vcpu", "unit_price"), 50)
