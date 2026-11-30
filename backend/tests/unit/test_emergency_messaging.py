"""Unit and flow tests for Emergency SOS messaging, mock providers, and retry mechanism."""

import asyncio
import sys
from pathlib import Path

# Ensure the parent directory containing 'backend' is in sys.path
_parent_dir = str(Path(__file__).resolve().parent.parent.parent.parent)
if _parent_dir not in sys.path:
    sys.path.insert(0, _parent_dir)
_backend_dir = str(Path(__file__).resolve().parent.parent.parent)
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

import mongomock_motor
import pytest
from backend.app.core.exceptions import BadRequestException
from backend.app.repositories.audit_repo import AuditRepository
from backend.app.repositories.contact_repo import ContactRepository
from backend.app.repositories.sos_repo import SOSRepository
from backend.app.repositories.user_repo import UserRepository
from backend.app.schemas.sos import SOSTriggerRequest
from backend.app.services.messaging_service import (
    MessagingService,
    MockSMSProvider,
    format_emergency_message,
    normalize_indian_mobile,
)
from backend.app.services.sos_service import SOSService


def test_normalize_indian_mobile():
    """Test mobile number normalization and validation for Indian numbers."""
    valid, is_ok = normalize_indian_mobile("9876543210")
    assert is_ok is True
    assert valid == "9876543210"

    valid_prefix, is_ok = normalize_indian_mobile("+91 9876543210")
    assert is_ok is True
    assert valid_prefix == "9876543210"

    valid_zero, is_ok = normalize_indian_mobile("09876543210")
    assert is_ok is True
    assert valid_zero == "9876543210"

    invalid_short, is_ok = normalize_indian_mobile("12345")
    assert is_ok is False

    invalid_digit, is_ok = normalize_indian_mobile("4876543210")
    assert is_ok is False


def test_format_emergency_message():
    """Test standard emergency message formatting with and without GPS."""
    # 1. With location
    msg_with_loc = format_emergency_message(
        user_name="Priya Sharma",
        latitude=12.9716,
        longitude=77.5946,
        custom_message="Please hurry!",
    )
    assert "🚨 EMERGENCY SOS - SAKHI SAHAYA 🚨" in msg_with_loc
    assert "Priya Sharma is in danger" in msg_with_loc
    assert "https://maps.google.com/?q=12.971600,77.594600" in msg_with_loc
    assert "Message: Please hurry!" in msg_with_loc
    assert "Call 112 directly" in msg_with_loc

    # 2. Without location (denied permission)
    msg_no_loc = format_emergency_message(
        user_name="Anita",
        latitude=None,
        longitude=None,
        custom_message="Need assistance",
    )
    assert "Location: Unavailable" in msg_no_loc
    assert "Anita is in danger" in msg_no_loc


def test_mock_sms_provider_dispatch():
    """Test that MockSMSProvider simulates delivery and returns message ID."""
    async def _run():
        provider = MockSMSProvider()
        res = await provider.send_sms("9876543210", "Test Emergency Message")
        assert res["status"] == "DELIVERED"
        assert res["provider"] == "mock"
        assert res["message_id"] is not None
        assert res["error"] is None

    asyncio.run(_run())


def test_sos_service_missing_contacts():
    """Test that triggering SOS without registered contacts raises BadRequestException."""
    async def _run():
        client = mongomock_motor.AsyncMongoMockClient()
        test_db = client["test_db_missing"]
        sos_repo = SOSRepository(test_db)
        contact_repo = ContactRepository(test_db)
        audit_repo = AuditRepository(test_db)
        user_repo = UserRepository(test_db)

        service = SOSService(sos_repo, contact_repo, audit_repo, user_repo=user_repo)

        with pytest.raises(BadRequestException) as exc_info:
            await service.trigger_sos("user_123", SOSTriggerRequest(latitude=12.9, longitude=77.5))
        assert exc_info.value.code == "NO_CONTACTS_SAVED"

    asyncio.run(_run())


def test_sos_service_trigger_and_retry():
    """Test full SOS trigger, mock dispatching, and retry without duplicate sending."""
    async def _run():
        client = mongomock_motor.AsyncMongoMockClient()
        test_db = client["test_db_trigger"]
        sos_repo = SOSRepository(test_db)
        contact_repo = ContactRepository(test_db)
        audit_repo = AuditRepository(test_db)
        user_repo = UserRepository(test_db)

        # 1. Create a user
        user = await user_repo.create(
            {
                "full_name": "Deepa Roy",
                "email": "deepa@example.com",
                "password_hash": "hash123",
                "role": "USER",
            }
        )
        user_id = user["id"]

        # 2. Save two emergency contacts (one valid, one invalid number to test failure handling)
        c1 = await contact_repo.create(
            {
                "user_id": user_id,
                "name": "Mother",
                "phone": "9876543210",
                "relationship": "Family",
            }
        )
        c2 = await contact_repo.create(
            {
                "user_id": user_id,
                "name": "Friend",
                "phone": "12345",  # Invalid number -> fails validation
                "relationship": "Friend",
            }
        )

        messaging_svc = MessagingService(provider=MockSMSProvider())
        service = SOSService(
            sos_repo,
            contact_repo,
            audit_repo,
            user_repo=user_repo,
            messaging_service=messaging_svc,
        )

        # 3. Trigger SOS
        record = await service.trigger_sos(
            user_id,
            SOSTriggerRequest(latitude=12.9716, longitude=77.5946, message="Help me please"),
        )

        assert record["status"] == "ACTIVE"
        assert len(record["contacts_notified"]) == 2

        # Check statuses: c1 delivered, c2 failed
        c1_snap = next(c for c in record["contacts_notified"] if c["name"] == "Mother")
        c2_snap = next(c for c in record["contacts_notified"] if c["name"] == "Friend")
        assert c1_snap["dispatch_status"] == "DELIVERED"
        assert c2_snap["dispatch_status"] == "FAILED"

        # 4. Now fix the friend's phone number
        await contact_repo.update_by_user(c2["id"], user_id, {"phone": "9876543211"})
        c2_snap["phone"] = "9876543211"
        await sos_repo.collection.update_one(
            {"_id": sos_repo.to_object_id(record["id"])},
            {"$set": {"contacts_notified": [c1_snap, c2_snap]}},
        )

        # 5. Retry failed contacts
        retried_record = await service.retry_failed_sos_messages(user_id, record["id"])
        assert len(retried_record["contacts_notified"]) == 2

        c1_retried = next(c for c in retried_record["contacts_notified"] if c["name"] == "Mother")
        c2_retried = next(c for c in retried_record["contacts_notified"] if c["name"] == "Friend")

        # Mother was already DELIVERED -> untouched, not duplicated!
        assert c1_retried["dispatch_status"] == "DELIVERED"
        # Friend is now DELIVERED!
        assert c2_retried["dispatch_status"] == "DELIVERED"

    asyncio.run(_run())


if __name__ == "__main__":
    print("Testing normalize_indian_mobile...")
    test_normalize_indian_mobile()
    print("Testing format_emergency_message...")
    test_format_emergency_message()
    print("Testing mock_sms_provider_dispatch...")
    test_mock_sms_provider_dispatch()
    print("Testing sos_service_missing_contacts...")
    test_sos_service_missing_contacts()
    print("Testing sos_service_trigger_and_retry...")
    test_sos_service_trigger_and_retry()
    print("ALL TESTS PASSED SUCCESSFULLY!")

