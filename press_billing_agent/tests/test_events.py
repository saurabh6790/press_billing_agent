# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Agent event log + push (issue #03)."""

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from press_billing_agent import events, sync

RESOURCE = "srv-event-1"
PLAN = "bundle-2vcpu"


def make_plan_cache(name=PLAN):
	if not frappe.db.exists("Plan Cache", name):
		frappe.get_doc(
			{
				"doctype": "Plan Cache",
				"__newname": name,
				"title": "2 vCPU",
				"billing_cycle": "monthly",
				"rates_json": "[]",
				"includes_json": "[]",
				"pushed_at": frappe.utils.now_datetime(),
			}
		).insert(ignore_permissions=True)


class EventTestBase(IntegrationTestCase):
	def setUp(self):
		make_plan_cache()
		for name in frappe.get_all("Plan Subscription Log", pluck="name"):
			frappe.delete_doc("Plan Subscription Log", name, force=True)

	def record(self, event_type, resource_id=RESOURCE, rate=40, **kw):
		# push=False keeps recording isolated from transport in log-shape tests.
		return events.record_event(
			team="team-1",
			resource_id=resource_id,
			plan=PLAN,
			shown_rate=rate,
			currency="USD",
			event_type=event_type,
			cluster="ap-south-1",
			push=False,
			**kw,
		)


class TestRecordEvent(EventTestBase):
	def test_subscribed_opens_an_active_segment(self):
		name = self.record("subscribed")
		row = frappe.get_doc("Plan Subscription Log", name)
		self.assertEqual(row.resource_id, RESOURCE)
		self.assertEqual(row.shown_rate, 40)
		self.assertEqual(row.event_type, "subscribed")
		self.assertTrue(row.effective_from)
		self.assertIsNone(row.effective_to)  # active
		self.assertFalse(row.synced_to_central)

	def test_log_row_is_append_only(self):
		name = self.record("subscribed")
		row = frappe.get_doc("Plan Subscription Log", name)
		row.shown_rate = 999
		with self.assertRaises(frappe.ValidationError):
			row.save(ignore_permissions=True)

	def test_changed_closes_prior_segment_and_opens_new(self):
		first = self.record("subscribed", rate=40)
		second = self.record("changed", rate=60)

		self.assertIsNotNone(frappe.db.get_value("Plan Subscription Log", first, "effective_to"))
		new_row = frappe.get_doc("Plan Subscription Log", second)
		self.assertEqual(new_row.shown_rate, 60)
		self.assertIsNone(new_row.effective_to)  # the new active segment

	def test_cancelled_closes_the_open_segment(self):
		first = self.record("subscribed")
		self.record("cancelled")
		self.assertIsNotNone(frappe.db.get_value("Plan Subscription Log", first, "effective_to"))
		# No active (open) segment remains for the resource.
		open_rows = frappe.get_all(
			"Plan Subscription Log",
			filters={"resource_id": RESOURCE, "effective_to": ["is", "not set"]},
		)
		self.assertEqual(open_rows, [])


class TestPushUnsyncedEvents(EventTestBase):
	@patch("press_billing_agent.sync.requests.post")
	def test_push_marks_synced_only_on_ack(self, mock_post):
		name = self.record("subscribed")
		# Central acks this event_id.
		mock_post.return_value = MagicMock(status_code=200)
		mock_post.return_value.json.return_value = {"message": {"acknowledged": [name]}}

		result = sync.push_unsynced_events()

		self.assertEqual(mock_post.call_count, 1)
		_, kwargs = mock_post.call_args
		self.assertIn("central.billing.platform.sync.receive_usage_events", kwargs["url"])
		sent = kwargs["json"]["events"][0]
		self.assertEqual(sent["event_id"], name)
		self.assertEqual(sent["resource_id"], RESOURCE)
		self.assertEqual(result["acknowledged"], [name])
		self.assertTrue(frappe.db.get_value("Plan Subscription Log", name, "synced_to_central"))

	@patch("press_billing_agent.sync.requests.post")
	def test_unacknowledged_event_stays_unsynced(self, mock_post):
		name = self.record("subscribed")
		mock_post.return_value = MagicMock(status_code=200)
		mock_post.return_value.json.return_value = {"message": {"acknowledged": []}}

		sync.push_unsynced_events()
		self.assertFalse(frappe.db.get_value("Plan Subscription Log", name, "synced_to_central"))

	@patch("press_billing_agent.sync.requests.post")
	def test_synced_events_are_not_repushed(self, mock_post):
		name = self.record("subscribed")
		mock_post.return_value = MagicMock(status_code=200)
		mock_post.return_value.json.return_value = {"message": {"acknowledged": [name]}}
		sync.push_unsynced_events()

		mock_post.reset_mock()
		result = sync.push_unsynced_events()
		self.assertEqual(result["pushed"], 0)
		mock_post.assert_not_called()

	@patch("press_billing_agent.sync.requests.post", side_effect=ConnectionError("central down"))
	def test_on_demand_push_failure_does_not_block_recording(self, mock_post):
		# push=True with Central unreachable: the row is still recorded, unsynced.
		name = events.record_event(
			team="team-1",
			resource_id=RESOURCE,
			plan=PLAN,
			shown_rate=40,
			currency="USD",
			event_type="subscribed",
			cluster="ap-south-1",
		)
		self.assertTrue(frappe.db.exists("Plan Subscription Log", name))
		self.assertFalse(frappe.db.get_value("Plan Subscription Log", name, "synced_to_central"))


class TestCleanupSyncLogs(IntegrationTestCase):
	def _sync_log(self, age_days):
		doc = frappe.get_doc(
			{
				"doctype": "Sync Log",
				"direction": "push",
				"endpoint": "/x",
				"status": "success",
				"event_count": 1,
				"synced_at": frappe.utils.now_datetime(),
			}
		).insert(ignore_permissions=True)
		# Backdate creation directly (the rolling window keys off creation).
		old = frappe.utils.add_days(frappe.utils.now_datetime(), -age_days)
		frappe.db.set_value("Sync Log", doc.name, "creation", old, update_modified=False)
		return doc.name

	def test_prunes_logs_older_than_retention_window(self):
		fresh = self._sync_log(age_days=10)
		stale = self._sync_log(age_days=120)  # > 90-day default

		result = sync.cleanup_sync_logs()

		self.assertEqual(result["retention_days"], 90)
		self.assertTrue(frappe.db.exists("Sync Log", fresh))
		self.assertFalse(frappe.db.exists("Sync Log", stale))

	def test_retention_window_is_configurable(self):
		row = self._sync_log(age_days=40)
		# A tighter 30-day window prunes the 40-day-old row.
		result = sync.cleanup_sync_logs(retention_days=30)
		self.assertEqual(result["retention_days"], 30)
		self.assertFalse(frappe.db.exists("Sync Log", row))
