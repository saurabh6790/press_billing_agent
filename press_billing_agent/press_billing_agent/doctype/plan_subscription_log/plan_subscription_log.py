# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Immutable, append-only event log of plan changes.

A logged event is a historical fact and must never be rewritten. The controller
forbids any document re-save after creation; the two fields that legitimately
change over a segment's life — `effective_to` (closing a segment) and
`synced_to_central` (Central acknowledged) — are set via `frappe.db.set_value`,
which bypasses the document layer, so history itself is never edited.
"""

import frappe
from frappe.model.document import Document


class PlanSubscriptionLog(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw(
				"Plan Subscription Log is append-only; a logged event cannot be edited.",
				frappe.ValidationError,
			)
