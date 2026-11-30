"""Emergency SOS service logic with Indian SMS messaging and retry capabilities."""

from datetime import UTC, datetime
from typing import Any

from backend.app.core.exceptions import BadRequestException, NotFoundException
from backend.app.core.logging import logger
from backend.app.repositories.audit_repo import AuditRepository
from backend.app.repositories.contact_repo import ContactRepository
from backend.app.repositories.sos_repo import SOSRepository
from backend.app.repositories.user_repo import UserRepository
from backend.app.schemas.sos import SOSTriggerRequest
from backend.app.services.messaging_service import MessagingService


class SOSService:
    def __init__(
        self,
        sos_repo: SOSRepository,
        contact_repo: ContactRepository,
        audit_repo: AuditRepository,
        user_repo: UserRepository | None = None,
        messaging_service: MessagingService | None = None,
    ) -> None:
        self.sos_repo = sos_repo
        self.contact_repo = contact_repo
        self.audit_repo = audit_repo
        self.user_repo = user_repo
        self.messaging_service = messaging_service or MessagingService()

    async def trigger_sos(
        self, user_id: str, data: SOSTriggerRequest
    ) -> dict[str, Any]:
        # 1. Fetch user's registered emergency contacts
        contacts = await self.contact_repo.list_by_user(user_id)
        if not contacts:
            raise BadRequestException(
                "No emergency contacts registered. Please add at least one emergency contact before triggering SOS.",
                code="NO_CONTACTS_SAVED",
            )

        # 2. Fetch user's real name if user_repo is provided
        user_name: str | None = None
        if self.user_repo:
            try:
                user = await self.user_repo.get_by_id(user_id)
                if user:
                    user_name = user.get("full_name") or user.get("name")
            except Exception as u_err:
                logger.debug(f"Could not retrieve user name for SOS: {u_err}")

        # 3. Dispatch emergency alert to all saved contacts via messaging service
        contacts_snapshot = await self.messaging_service.dispatch_emergency_alert(
            contacts=contacts,
            user_name=user_name,
            latitude=data.latitude,
            longitude=data.longitude,
            message=data.message,
        )

        now = datetime.now(UTC)
        location_doc = None
        if data.latitude is not None and data.longitude is not None:
            location_doc = {
                "latitude": data.latitude,
                "longitude": data.longitude,
                "accuracy": data.accuracy,
            }

        sos_doc = {
            "user_id": user_id,
            "status": "ACTIVE",
            "location": location_doc,
            "message": data.message,
            "contacts_notified": contacts_snapshot,
            "sms_provider": self.messaging_service.provider.name,
            "triggered_at": now,
            "resolved_at": None,
            "resolution_note": None,
        }

        # If already active, resolve previous one with a superseded note
        active_previous = await self.sos_repo.get_active_by_user(user_id)
        if active_previous:
            await self.sos_repo.resolve_active_by_user(
                user_id, note="Superseded by new SOS trigger"
            )

        record = await self.sos_repo.create(sos_doc)

        # 4. Optional background email notification
        try:
            from backend.app.core.config import settings
            from backend.app.services.notification_service import NotificationService

            notifier = NotificationService()
            recipients = set(settings.sos_alert_recipients)
            if getattr(data, "recipient_email", None) and "@" in data.recipient_email:
                recipients.add(data.recipient_email.strip())
            admin_target = settings.ADMIN_EMAIL or settings.FIRST_ADMIN_EMAIL
            if admin_target:
                recipients.add(admin_target.strip())

            lat_val = data.latitude or 0.0
            lon_val = data.longitude or 0.0
            for target_email in recipients:
                await notifier.send_sos_alert_email(
                    to_email=target_email,
                    user_name=user_name or f"SAKHISAHAY User ({user_id})",
                    user_email=admin_target or target_email,
                    latitude=lat_val,
                    longitude=lon_val,
                    message=data.message,
                )
        except Exception as email_err:
            logger.debug(f"Optional email notification skipped: {email_err}")

        # 5. Audit log
        await self.audit_repo.log_action(
            action="SOS_TRIGGERED",
            resource="sos_alerts",
            actor_id=user_id,
            resource_id=record["id"],
            metadata={
                "lat": data.latitude,
                "lon": data.longitude,
                "contacts_count": len(contacts_snapshot),
                "sms_provider": self.messaging_service.provider.name,
            },
        )
        return record

    async def get_active_sos(self, user_id: str) -> dict[str, Any] | None:
        return await self.sos_repo.get_active_by_user(user_id)

    async def retry_failed_sos_messages(
        self, user_id: str, alert_id: str | None = None
    ) -> dict[str, Any]:
        """
        Retries emergency SMS dispatch ONLY to contacts with 'FAILED' status.
        Never duplicates messages to contacts who already received them.
        """
        if alert_id:
            active = await self.sos_repo.get_by_id(alert_id)
            if not active or active.get("user_id") != user_id:
                raise NotFoundException("SOS alert not found or access denied.", code="NOT_FOUND")
        else:
            active = await self.sos_repo.get_active_by_user(user_id)
            if not active:
                raise NotFoundException("No active SOS emergency found for this user.", code="NO_ACTIVE_SOS")

        contacts_notified = active.get("contacts_notified", [])
        failed_contacts = [c for c in contacts_notified if c.get("dispatch_status") == "FAILED"]
        if not failed_contacts:
            return active

        # Retrieve user name
        user_name: str | None = None
        if self.user_repo:
            try:
                user = await self.user_repo.get_by_id(user_id)
                if user:
                    user_name = user.get("full_name") or user.get("name")
            except Exception:
                pass

        loc = active.get("location") or {}
        updated_snapshots, retried_count = await self.messaging_service.retry_failed_alerts(
            existing_snapshots=contacts_notified,
            user_name=user_name,
            latitude=loc.get("latitude"),
            longitude=loc.get("longitude"),
            message=active.get("message"),
        )

        now = datetime.now(UTC)
        oid = self.sos_repo.to_object_id(active["id"])
        await self.sos_repo.collection.update_one(
            {"_id": oid},
            {"$set": {"contacts_notified": updated_snapshots, "updated_at": now}},
        )

        await self.audit_repo.log_action(
            action="SOS_RETRY_FAILED",
            resource="sos_alerts",
            actor_id=user_id,
            resource_id=active["id"],
            metadata={"retried_count": retried_count},
        )

        updated_doc = await self.sos_repo.collection.find_one({"_id": oid})
        return self.sos_repo.map_id(updated_doc)

    async def resolve_sos(
        self, user_id: str, resolution_note: str | None = None
    ) -> dict[str, Any]:
        active = await self.sos_repo.get_active_by_user(user_id)
        if not active:
            raise NotFoundException(
                "No active SOS emergency found for this user.", code="NO_ACTIVE_SOS"
            )

        resolved = await self.sos_repo.resolve_active_by_user(user_id, resolution_note)
        if not resolved:
            raise NotFoundException(
                "Failed to resolve SOS alert.", code="SOS_RESOLUTION_FAILED"
            )

        await self.audit_repo.log_action(
            action="SOS_RESOLVED",
            resource="sos_alerts",
            actor_id=user_id,
            resource_id=resolved["id"],
            metadata={"note": resolution_note},
        )
        return resolved
