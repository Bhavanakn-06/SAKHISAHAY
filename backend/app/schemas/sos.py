"""Pydantic schemas for Emergency SOS Assistance."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GeoLocation(BaseModel):
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    accuracy: float | None = Field(default=None, ge=0.0)


class SOSTriggerRequest(BaseModel):
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    accuracy: float | None = Field(default=None, ge=0.0)
    message: str | None = Field(
        default="I need urgent assistance. Please contact me immediately. My location has been sent.",
        max_length=500,
    )
    recipient_email: str | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_input(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # If coordinates object is supplied by frontend
            coords = data.get("coordinates")
            if isinstance(coords, dict):
                if "latitude" in coords and coords["latitude"] is not None:
                    data["latitude"] = coords["latitude"]
                if "longitude" in coords and coords["longitude"] is not None:
                    data["longitude"] = coords["longitude"]
                if "accuracy" in coords and coords["accuracy"] is not None:
                    data["accuracy"] = coords["accuracy"]

            # If notes is provided instead of message
            if not data.get("message") and data.get("notes"):
                data["message"] = data["notes"]
        return data


class ContactAlertSnapshot(BaseModel):
    contact_id: str | None = None
    name: str
    phone: str
    relationship: str
    dispatch_status: str = "SENT"  # "PENDING" | "SENDING" | "SENT" | "DELIVERED" | "FAILED"
    dispatched_at: datetime | None = None
    error_message: str | None = None
    provider: str | None = None


class SOSResponse(BaseModel):
    id: str
    user_id: str
    status: Literal["ACTIVE", "RESOLVED", "CANCELLED"] = "ACTIVE"
    location: GeoLocation | None = None
    message: str | None = None
    contacts_notified: list[ContactAlertSnapshot] = []
    triggered_at: datetime
    resolved_at: datetime | None = None
    resolution_note: str | None = None
    sms_provider: str | None = "mock"
    delivery_summary: dict[str, int] | None = None

    model_config = ConfigDict(from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def compute_summary(cls, data: Any) -> Any:
        if isinstance(data, dict):
            notified = data.get("contacts_notified") or []
            counts: dict[str, int] = {"total": len(notified), "delivered": 0, "sent": 0, "failed": 0}
            for c in notified:
                st = str(c.get("dispatch_status", "")).upper()
                if st == "DELIVERED":
                    counts["delivered"] += 1
                elif st == "SENT":
                    counts["sent"] += 1
                elif st == "FAILED":
                    counts["failed"] += 1
            data["delivery_summary"] = counts
            if "sms_provider" not in data:
                data["sms_provider"] = (notified[0].get("provider") if notified else "mock")
        return data


class SOSResolveRequest(BaseModel):
    resolution_note: str | None = Field(
        default="Resolved safely by user", max_length=500
    )

    @model_validator(mode="before")
    @classmethod
    def normalize_resolve(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if not data.get("resolution_note") and data.get("resolution_notes"):
                data["resolution_note"] = data["resolution_notes"]
        return data


class SOSRetryRequest(BaseModel):
    alert_id: str | None = None


class ActiveSOSStatus(BaseModel):
    has_active_sos: bool
    sos: SOSResponse | None = None
