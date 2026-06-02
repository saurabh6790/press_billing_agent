# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt
"""Offline Ed25519 verification of Central-issued entitlement tokens.

The Agent only ever verifies (with the public key); it cannot mint tokens. The
canonical encoding must match Central's signing side exactly.
"""

import base64
import json

import frappe
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def canonical(payload: dict) -> bytes:
	return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def verify_payload(payload: dict, signature_b64: str, public_key_b64: str | None = None) -> bool:
	public_key_b64 = public_key_b64 or frappe.conf.get("entitlement_public_key")
	if not public_key_b64:
		frappe.throw("entitlement_public_key is not configured in site config")
	try:
		public_key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64))
		public_key.verify(base64.b64decode(signature_b64), canonical(payload))
		return True
	except (InvalidSignature, ValueError):
		return False
