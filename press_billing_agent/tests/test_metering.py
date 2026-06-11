# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Edge-aggregated metering + push (issue #12)."""

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase

from press_billing_agent import metering, sync

RESOURCE = "srv-meter-1"
PSTART = "2026-06-01 00:00:00"
PEND = "2026-06-30 23:59:59"


class MeteringTestBase(IntegrationTestCase):
	def setUp(self):
		self._purge()

	def tearDown(self):
		self._purge()

	def _purge(self):
		# Isolate from any other Usage Meter rows (e.g. demo-seed data) — the push
		# tests scan ALL unsynced meters, so they must start from a clean slate.
		frappe.db.delete("Usage Meter")
		frappe.db.commit()


class TestCounterAndGauge(MeteringTestBase):
	def test_counter_sums_deltas_into_one_period_row(self):
		metering.record_counter(RESOURCE, "transfer", PSTART, PEND, 10)
		metering.record_counter(RESOURCE, "transfer", PSTART, PEND, 15)
		# One running-total row per (resource, meter, period); deltas summed.
		self.assertEqual(metering.running_total(RESOURCE, "counter", PSTART), 25)
		self.assertEqual(
			frappe.db.count("Usage Meter", {"resource_id": RESOURCE, "meter_type": "counter"}), 1
		)

	def test_gauge_integrates_value_over_days(self):
		# 10 GB held 3 days + 20 GB held 2 days = 30 + 40 = 70 GB-days.
		metering.record_gauge(RESOURCE, "snapshot", PSTART, PEND, 10, days=3)
		metering.record_gauge(RESOURCE, "snapshot", PSTART, PEND, 20, days=2)
		self.assertEqual(metering.running_total(RESOURCE, "gauge", PSTART), 70)

	def test_running_total_overwritten_then_collapses_at_close(self):
		metering.record_counter(RESOURCE, "transfer", PSTART, PEND, 40)
		name = metering.close_period(RESOURCE, "counter", PSTART)
		self.assertEqual(frappe.db.get_value("Usage Meter", name, "status"), "closed")
		self.assertEqual(frappe.db.get_value("Usage Meter", name, "quantity"), 40)

	def test_update_marks_row_unsynced(self):
		metering.record_counter(RESOURCE, "transfer", PSTART, PEND, 5)
		key = metering._idempotency_key(RESOURCE, "counter", PSTART)
		self.assertFalse(frappe.db.get_value("Usage Meter", {"idempotency_key": key}, "synced_to_central"))


class TestMeterPush(MeteringTestBase):
	@patch("press_billing_agent.sync.requests.post")
	def test_push_marks_synced_on_ack(self, mock_post):
		metering.record_counter(RESOURCE, "transfer", PSTART, PEND, 50)
		key = metering._idempotency_key(RESOURCE, "counter", PSTART)
		mock_post.return_value = MagicMock(status_code=200)
		mock_post.return_value.json.return_value = {"message": {"acknowledged": [key]}}

		result = sync.push_unsynced_meters()

		_, kwargs = mock_post.call_args
		self.assertIn("central.billing.platform.sync.receive_meter_rollups", kwargs["url"])
		sent = kwargs["json"]["meters"][0]
		self.assertEqual(sent["idempotency_key"], key)
		self.assertEqual(sent["quantity"], 50)
		self.assertEqual(result["acknowledged"], [key])
		self.assertTrue(frappe.db.get_value("Usage Meter", {"idempotency_key": key}, "synced_to_central"))

	@patch("press_billing_agent.sync.requests.post")
	def test_resync_after_quantity_change(self, mock_post):
		metering.record_counter(RESOURCE, "transfer", PSTART, PEND, 50)
		key = metering._idempotency_key(RESOURCE, "counter", PSTART)
		mock_post.return_value = MagicMock(status_code=200)
		mock_post.return_value.json.return_value = {"message": {"acknowledged": [key]}}
		sync.push_unsynced_meters()

		# A further sample re-opens the row for sync (running total grew).
		metering.record_counter(RESOURCE, "transfer", PSTART, PEND, 25)
		self.assertFalse(frappe.db.get_value("Usage Meter", {"idempotency_key": key}, "synced_to_central"))
		mock_post.reset_mock()
		mock_post.return_value = MagicMock(status_code=200)
		mock_post.return_value.json.return_value = {"message": {"acknowledged": [key]}}
		sync.push_unsynced_meters()
		sent = mock_post.call_args.kwargs["json"]["meters"][0]
		self.assertEqual(sent["quantity"], 75)  # replaced figure, not a second row
