# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import frappe
from frappe.tests import IntegrationTestCase

from press_billing_agent.sync import receive_plans
from press_billing_agent.tests.test_sync import SAMPLE_PLAN


class TestPlanCacheReadOnlyLocally(IntegrationTestCase):
	def setUp(self):
		if frappe.db.exists("Plan Cache", "bundle-2vcpu"):
			frappe.delete_doc("Plan Cache", "bundle-2vcpu", force=True)

		self.local_user = "plancache_local@example.com"
		if not frappe.db.exists("User", self.local_user):
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": self.local_user,
					"first_name": "Local",
					"roles": [{"role": "System Manager"}],
				}
			)
			user.insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_central_push_writes_but_local_user_cannot(self):
		# Central's push populates the cache (ignore_permissions).
		receive_plans(plans=[SAMPLE_PLAN])
		self.assertTrue(frappe.db.exists("Plan Cache", "bundle-2vcpu"))

		# A local desk user (even System Manager) cannot create or edit it.
		frappe.set_user(self.local_user)
		self.assertFalse(frappe.has_permission("Plan Cache", "write"))
		self.assertFalse(frappe.has_permission("Plan Cache", "create"))

		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{"doctype": "Plan Cache", "__newname": "plan-local-forge", "title": "forged"}
			).insert()
