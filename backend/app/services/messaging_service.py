"""Emergency SMS messaging service and provider abstractions.

Supports:
- Safe Mock / Demo Provider (default in development)
- Fast2SMS (Indian SMS gateway with Quick SMS and DLT compliance)
- Twilio (Global SMS gateway)
- MSG91 (Indian enterprise SMS gateway)
"""

import abc
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from backend.app.core.config import settings
from backend.app.core.logging import logger


def normalize_indian_mobile(phone: str) -> tuple[str, bool]:
    """
    Normalizes and validates an Indian mobile number.
    Returns (cleaned_10_digit_or_e164, is_valid).
    Valid Indian mobile numbers are 10 digits starting with 6, 7, 8, or 9.
    """
    if not phone:
        return "", False
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]

    if len(digits) == 10 and digits[0] in "6789":
        return digits, True
    return phone, False


def format_emergency_message(
    user_name: str | None,
    latitude: float | None,
    longitude: float | None,
    custom_message: str | None,
    timestamp: datetime | None = None,
) -> str:
    """Format standardized emergency SMS alert for Indian contacts."""
    sender = user_name.strip() if user_name and user_name.strip() else "A Sakhi Sahaya user"
    ts = (timestamp or datetime.now(UTC)).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines = [
        "🚨 EMERGENCY SOS - SAKHI SAHAYA 🚨",
        f"{sender} is in danger and needs your urgent assistance!",
    ]

    note = custom_message.strip() if custom_message and custom_message.strip() else "I need urgent assistance. Please contact or reach me immediately."
    lines.append(f"Message: {note}")

    if latitude is not None and longitude is not None:
        map_url = f"https://maps.google.com/?q={latitude:.6f},{longitude:.6f}"
        lines.append(f"GPS Location: {map_url} (Coords: {latitude:.5f},{longitude:.5f})")
    else:
        lines.append("GPS Location: Unavailable (Permission denied or device offline)")

    lines.append(f"Time: {ts}")
    lines.append("Emergency Services: Call 112 directly")
    return "\n".join(lines)


# ==============================================================================
# PROVIDER INTERFACE & IMPLEMENTATIONS
# ==============================================================================


class BaseSMSProvider(abc.ABC):
    """Abstract SMS provider interface."""

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Provider identifier."""

    @abc.abstractmethod
    async def send_sms(self, phone: str, message: str) -> dict[str, Any]:
        """
        Dispatches SMS to target phone.
        Returns:
            {
                "status": "SENT" | "DELIVERED" | "FAILED",
                "provider": str,
                "message_id": str | None,
                "error": str | None,
            }
        """


class MockSMSProvider(BaseSMSProvider):
    """
    Mock / Safe Demo SMS provider.
    Simulates real delivery without consuming credits or contacting telecom networks.
    """

    @property
    def name(self) -> str:
        return "mock"

    async def send_sms(self, phone: str, message: str) -> dict[str, Any]:
        mock_id = f"demo_{uuid.uuid4().hex[:10]}"
        logger.info(
            f"[DEMO SMS SIMULATION] Provider=Mock | MessageId={mock_id} | To={phone}\n"
            f"--- Content ---\n{message}\n----------------"
        )
        return {
            "status": "DELIVERED",
            "provider": self.name,
            "message_id": mock_id,
            "error": None,
        }


class Fast2SMSProvider(BaseSMSProvider):
    """
    Fast2SMS Provider for Indian numbers.
    Supports Quick SMS route ('q') and DLT template route.
    """

    @property
    def name(self) -> str:
        return "fast2sms"

    async def send_sms(self, phone: str, message: str) -> dict[str, Any]:
        api_key = settings.FAST2SMS_API_KEY
        if not api_key:
            return {
                "status": "FAILED",
                "provider": self.name,
                "message_id": None,
                "error": "Fast2SMS API key not configured (FAST2SMS_API_KEY).",
            }

        digits, is_valid = normalize_indian_mobile(phone)
        if not is_valid:
            return {
                "status": "FAILED",
                "provider": self.name,
                "message_id": None,
                "error": f"Invalid 10-digit Indian mobile number: {phone}",
            }

        url = "https://www.fast2sms.com/dev/bulkV2"
        headers = {
            "authorization": api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "route": settings.FAST2SMS_ROUTE or "q",
            "message": message,
            "language": "english",
            "flash": 0,
            "numbers": digits,
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(url, json=payload, headers=headers)
                data = res.json()
                if res.status_code == 200 and data.get("return") is True:
                    req_id = data.get("request_id") or f"f2s_{uuid.uuid4().hex[:8]}"
                    return {
                        "status": "SENT",
                        "provider": self.name,
                        "message_id": str(req_id),
                        "error": None,
                    }
                err_msg = data.get("message") or res.text
                return {
                    "status": "FAILED",
                    "provider": self.name,
                    "message_id": None,
                    "error": f"Fast2SMS API error: {err_msg}",
                }
        except Exception as exc:
            logger.exception("Fast2SMS dispatch exception")
            return {
                "status": "FAILED",
                "provider": self.name,
                "message_id": None,
                "error": f"Network exception: {str(exc)}",
            }


class TwilioSMSProvider(BaseSMSProvider):
    """
    Twilio SMS Provider for international / Indian E.164 numbers.
    """

    @property
    def name(self) -> str:
        return "twilio"

    async def send_sms(self, phone: str, message: str) -> dict[str, Any]:
        account_sid = settings.TWILIO_ACCOUNT_SID
        auth_token = settings.TWILIO_AUTH_TOKEN
        from_number = settings.TWILIO_FROM_NUMBER

        if not (account_sid and auth_token and from_number):
            return {
                "status": "FAILED",
                "provider": self.name,
                "message_id": None,
                "error": "Twilio credentials incomplete (ACCOUNT_SID, AUTH_TOKEN, FROM_NUMBER).",
            }

        digits, is_valid = normalize_indian_mobile(phone)
        e164_phone = f"+91{digits}" if is_valid else (phone if phone.startswith("+") else f"+{phone}")

        url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
        data = {
            "From": from_number,
            "To": e164_phone,
            "Body": message,
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(url, data=data, auth=(account_sid, auth_token))
                res_data = res.json()
                if res.status_code in (200, 201):
                    msg_id = res_data.get("sid")
                    status_raw = res_data.get("status", "sent").lower()
                    status = "DELIVERED" if status_raw == "delivered" else "SENT"
                    return {
                        "status": status,
                        "provider": self.name,
                        "message_id": msg_id,
                        "error": None,
                    }
                err_msg = res_data.get("message") or res.text
                return {
                    "status": "FAILED",
                    "provider": self.name,
                    "message_id": None,
                    "error": f"Twilio API error ({res.status_code}): {err_msg}",
                }
        except Exception as exc:
            logger.exception("Twilio dispatch exception")
            return {
                "status": "FAILED",
                "provider": self.name,
                "message_id": None,
                "error": f"Network exception: {str(exc)}",
            }


class MSG91Provider(BaseSMSProvider):
    """
    MSG91 Indian DLT compliant SMS gateway.
    """

    @property
    def name(self) -> str:
        return "msg91"

    async def send_sms(self, phone: str, message: str) -> dict[str, Any]:
        auth_key = settings.MSG91_AUTH_KEY
        if not auth_key:
            return {
                "status": "FAILED",
                "provider": self.name,
                "message_id": None,
                "error": "MSG91 auth key not configured (MSG91_AUTH_KEY).",
            }

        digits, is_valid = normalize_indian_mobile(phone)
        if not is_valid:
            return {
                "status": "FAILED",
                "provider": self.name,
                "message_id": None,
                "error": f"Invalid Indian mobile number: {phone}",
            }

        url = "https://control.msg91.com/api/v5/flow/"
        headers = {
            "authkey": auth_key,
            "content-type": "application/json",
        }
        payload = {
            "template_id": settings.MSG91_DLT_TE_ID,
            "sender": settings.MSG91_SENDER_ID,
            "short_url": "1",
            "recipients": [
                {
                    "mobiles": f"91{digits}",
                    "message": message,
                }
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.post(url, json=payload, headers=headers)
                data = res.json()
                if res.status_code == 200 and data.get("type") == "success":
                    return {
                        "status": "SENT",
                        "provider": self.name,
                        "message_id": data.get("message"),
                        "error": None,
                    }
                err_msg = data.get("message") or res.text
                return {
                    "status": "FAILED",
                    "provider": self.name,
                    "message_id": None,
                    "error": f"MSG91 error: {err_msg}",
                }
        except Exception as exc:
            return {
                "status": "FAILED",
                "provider": self.name,
                "message_id": None,
                "error": str(exc),
            }


# ==============================================================================
# MESSAGING SERVICE ORCHESTRATOR
# ==============================================================================


class MessagingService:
    """High-level emergency messaging orchestrator."""

    def __init__(self, provider: BaseSMSProvider | None = None) -> None:
        self.provider = provider or self._get_default_provider()

    @staticmethod
    def _get_default_provider() -> BaseSMSProvider:
        # If demo mode is desired or provider is explicitly 'mock'
        chosen = (settings.SMS_PROVIDER or "mock").strip().lower()
        if chosen == "fast2sms":
            return Fast2SMSProvider()
        if chosen == "twilio":
            return TwilioSMSProvider()
        if chosen == "msg91":
            return MSG91Provider()
        return MockSMSProvider()

    async def dispatch_emergency_alert(
        self,
        contacts: list[dict[str, Any]],
        user_name: str | None,
        latitude: float | None,
        longitude: float | None,
        message: str | None,
    ) -> list[dict[str, Any]]:
        """
        Dispatches emergency SMS to all provided contacts.
        Returns a snapshot list with per-contact delivery status.
        """
        now = datetime.now(UTC)
        sms_text = format_emergency_message(
            user_name=user_name,
            latitude=latitude,
            longitude=longitude,
            custom_message=message,
            timestamp=now,
        )

        snapshots: list[dict[str, Any]] = []

        for contact in contacts:
            raw_phone = contact.get("phone") or contact.get("phone_number") or ""
            c_name = contact.get("name", "Emergency Contact")
            c_rel = contact.get("relationship", "Other")
            c_id = contact.get("id") or str(contact.get("_id", ""))

            digits, is_valid = normalize_indian_mobile(raw_phone)
            if not is_valid:
                snapshots.append(
                    {
                        "contact_id": c_id,
                        "name": c_name,
                        "phone": raw_phone,
                        "relationship": c_rel,
                        "dispatch_status": "FAILED",
                        "dispatched_at": now,
                        "error_message": "Invalid Indian mobile number format.",
                        "provider": self.provider.name,
                    }
                )
                continue

            # Send via active provider
            res = await self.provider.send_sms(raw_phone, sms_text)
            snapshots.append(
                {
                    "contact_id": c_id,
                    "name": c_name,
                    "phone": f"+91{digits}",
                    "relationship": c_rel,
                    "dispatch_status": res.get("status", "SENT"),
                    "dispatched_at": now,
                    "error_message": res.get("error"),
                    "provider": res.get("provider", self.provider.name),
                }
            )

        return snapshots

    async def retry_failed_alerts(
        self,
        existing_snapshots: list[dict[str, Any]],
        user_name: str | None,
        latitude: float | None,
        longitude: float | None,
        message: str | None,
    ) -> tuple[list[dict[str, Any]], int]:
        """
        Retries emergency SMS dispatch ONLY to contacts with dispatch_status == 'FAILED'.
        Never sends duplicates to contacts that have 'SENT' or 'DELIVERED'.
        Returns (updated_snapshots, retried_count).
        """
        now = datetime.now(UTC)
        sms_text = format_emergency_message(
            user_name=user_name,
            latitude=latitude,
            longitude=longitude,
            custom_message=message,
            timestamp=now,
        )

        updated: list[dict[str, Any]] = []
        retried_count = 0

        for item in existing_snapshots:
            # If already successful, keep intact to prevent spam/duplicate SMS
            if item.get("dispatch_status") in ("SENT", "DELIVERED"):
                updated.append(item)
                continue

            # Attempt retry for FAILED or PENDING
            retried_count += 1
            raw_phone = item.get("phone", "")
            digits, is_valid = normalize_indian_mobile(raw_phone)
            if not is_valid:
                item_copy = dict(item)
                item_copy["dispatched_at"] = now
                item_copy["error_message"] = "Invalid Indian mobile number format."
                updated.append(item_copy)
                continue

            res = await self.provider.send_sms(raw_phone, sms_text)
            item_copy = dict(item)
            item_copy["dispatch_status"] = res.get("status", "SENT")
            item_copy["dispatched_at"] = now
            item_copy["error_message"] = res.get("error")
            item_copy["provider"] = res.get("provider", self.provider.name)
            updated.append(item_copy)

        return updated, retried_count
