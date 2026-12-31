"""Receipt result keys/values follow the Swift `requireSecurityField` rule."""

import base64
from dataclasses import replace

import pytest

from meshkit import ed25519
from meshkit.models import MeshSignature
from meshkit.receipt import MeshReceipt, MeshReceiptSigner, MeshReceiptTrust, verify_receipt
from test_trust import CAPABILITY, NOW, PUBLIC_KEY_B64, REQUEST_SEED, expect_code, signed_request

KEY_ID = "target-k1"
TARGET_APP_ID = "app.dailymart"
TRUST = MeshReceiptTrust(
    target_app_id=TARGET_APP_ID,
    target_bundle_id=CAPABILITY.target_bundle_id,
    receipt_signing_algorithm="Ed25519",
    receipt_signing_key_id=KEY_ID,
    public_key_base64=PUBLIC_KEY_B64,
)

INVALID_TEXT = {
    "empty": "",
    "leading space": " paid",
    "trailing space": "paid ",
    "internal newline": "pa\nid",
    "internal tab": "pa\tid",
    "internal DEL": "pa\x7fid",
    "internal U+200B": "pa\u200bid",
    "internal U+0085": "pa\u0085id",
    "leading U+200B": "\u200bpaid",
    "leading U+00A0": "\u00a0paid",
    "internal U+2028": "pa\u2028id",
    "internal U+2029": "pa\u2029id",
    "internal U+202E": "pa\u202eid",
}
INVALID_RESULTS = [
    pytest.param(result, id=f"{part}: {name}")
    for name, text in INVALID_TEXT.items()
    for part, result in (("value", {"order": text}), ("key", {text: "paid"}))
]
VALID_RESULTS = [
    {},
    {"order_id": "ord-0001", "status": "paid"},
    {"order note": "leave at door"},
    {"메모": "문 앞\u00a0배송"},
]


def make_receipt(result):
    return MeshReceiptSigner.from_seed(KEY_ID, REQUEST_SEED).make_receipt(
        receipt_id="rcpt-0001",
        request=signed_request(),
        target_app_id=TARGET_APP_ID,
        target_bundle_id=CAPABILITY.target_bundle_id,
        status="completed",
        result=result,
        nonce="receipt-nonce-0001",
        timestamp="2026-08-24T09:00:00Z",
    )


def sign_unchecked(result):
    """Build a correctly signed receipt without the signer's result validation."""
    request = signed_request()
    unsigned = MeshReceipt(
        receipt_id="rcpt-0001",
        request_id=request.request_id,
        capability_id=request.target.capability_id,
        target_app_id=TARGET_APP_ID,
        target_bundle_id=CAPABILITY.target_bundle_id,
        request_payload_hash=request.payload_hash,
        status="completed",
        result=result,
        nonce="receipt-nonce-0001",
        timestamp="2026-08-24T09:00:00Z",
        signature=MeshSignature("Ed25519", KEY_ID, ""),
    )
    signature = ed25519.sign(
        unsigned.signing_input().encode("utf-8"), ed25519.private_key_from_seed(REQUEST_SEED)
    )
    value = base64.b64encode(signature).decode("ascii")
    return replace(unsigned, signature=MeshSignature("Ed25519", KEY_ID, value))


@pytest.mark.parametrize("result", VALID_RESULTS)
def test_accepts_valid_result(result):
    receipt = make_receipt(result)
    assert receipt == sign_unchecked(result)
    assert verify_receipt(receipt, TRUST, request=signed_request(), now=NOW) == receipt
    assert MeshReceipt.decoded(receipt.encoded()) == receipt


@pytest.mark.parametrize("result", INVALID_RESULTS)
def test_make_receipt_rejects_invalid_result(result):
    expect_code("invalid_security_field", lambda: make_receipt(result))


@pytest.mark.parametrize("result", INVALID_RESULTS)
def test_verify_receipt_rejects_invalid_result(result):
    receipt = sign_unchecked(result)
    expect_code("invalid_security_field", lambda: verify_receipt(receipt, TRUST, now=NOW))


@pytest.mark.parametrize("result", INVALID_RESULTS)
def test_decoded_rejects_invalid_result(result):
    encoded = sign_unchecked(result).encoded()
    expect_code("invalid_security_field", lambda: MeshReceipt.decoded(encoded))
