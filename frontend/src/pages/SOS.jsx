import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import "../styles/SOS.css";

/* ---------- Inline SVG icons ---------- */

const svgBase = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": "true",
  focusable: "false",
};

const ShieldIcon = ({ size = 24 }) => (
  <svg {...svgBase} width={size} height={size}>
    <path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3z" />
    <path d="M9 12l2 2 4-4" />
  </svg>
);

const ArrowLeftIcon = () => (
  <svg {...svgBase} width="18" height="18" strokeWidth="2">
    <path d="M19 12H5" />
    <path d="M11 6l-6 6 6 6" />
  </svg>
);

const UsersIcon = () => (
  <svg {...svgBase} width="24" height="24">
    <circle cx="9" cy="8" r="3.5" />
    <path d="M2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6" />
    <path d="M16 4.7a3.5 3.5 0 010 6.6" />
    <path d="M18 14.3c2.3.6 3.5 2.5 3.5 5.7" />
  </svg>
);

const PinIcon = () => (
  <svg {...svgBase} width="24" height="24">
    <path d="M12 21s-7-6.2-7-11.5A7 7 0 0119 9.5C19 14.8 12 21 12 21z" />
    <circle cx="12" cy="9.5" r="2.5" />
  </svg>
);

const MessageIcon = () => (
  <svg {...svgBase} width="24" height="24">
    <path d="M4 5h16a1 1 0 011 1v10a1 1 0 01-1 1H9l-5 4V6a1 1 0 011-1z" />
    <path d="M8 10h8" />
    <path d="M8 13h5" />
  </svg>
);

const InfoIcon = () => (
  <svg {...svgBase} width="22" height="22">
    <circle cx="12" cy="12" r="9" />
    <path d="M12 11v5" />
    <path d="M12 7.5v.01" />
  </svg>
);

const CheckIcon = () => (
  <svg {...svgBase} width="26" height="26" strokeWidth="2.2">
    <circle cx="12" cy="12" r="9" />
    <path d="M8 12.5l2.7 2.7L16 9.8" />
  </svg>
);

const AlertTriangleIcon = () => (
  <svg {...svgBase} width="24" height="24" stroke="#E65100">
    <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
    <line x1="12" y1="9" x2="12" y2="13" />
    <line x1="12" y1="17" x2="12.01" y2="17" />
  </svg>
);

const PhoneCallIcon = () => (
  <svg {...svgBase} width="18" height="18">
    <path d="M22 16.92v3a2 2 0 01-2.18 2 19.79 19.79 0 01-8.63-3.07 19.5 19.5 0 01-6-6 19.79 19.79 0 01-3.07-8.67A2 2 0 014.11 2h3a2 2 0 012 1.72 12.84 12.84 0 00.7 2.81 2 2 0 01-.45 2.11L8.09 9.91a16 16 0 006 6l1.27-1.27a2 2 0 012.11-.45 12.84 12.84 0 002.81.7A2 2 0 0122 16.92z" />
  </svg>
);

const MESSAGE_PREVIEW =
  "🚨 EMERGENCY SOS - SAKHI SAHAYA 🚨\n[Your Name] is in danger and needs your urgent assistance!\nMessage: I need urgent assistance. Please contact or reach me immediately.\nGPS Location: [Google Maps Link or Unavailable]\nTime: [Current Timestamp]\nEmergency Services: Call 112 directly";

const getLocationErrorMessage = (error) => {
  switch (error.code) {
    case 1:
      return "Location permission denied. Emergency alerts will still be sent without GPS coordinates.";
    case 2:
      return "GPS signal unavailable. Emergency alerts will still be sent without GPS coordinates.";
    case 3:
      return "Location acquisition timed out. Alert will be sent without coordinates.";
    default:
      return "Unable to detect precise coordinates. Alert will be sent without coordinates.";
  }
};

/* ---------- Page Component ---------- */

function SOS() {
  const [showConfirm, setShowConfirm] = useState(false);
  const [showNoContactsModal, setShowNoContactsModal] = useState(false);
  const [activeAlert, setActiveAlert] = useState(null);
  const [contacts, setContacts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [isTriggering, setIsTriggering] = useState(false);
  const [isResolving, setIsResolving] = useState(false);
  const [isRetrying, setIsRetrying] = useState(false);
  const [serverError, setServerError] = useState("");
  const [successNotice, setSuccessNotice] = useState("");

  const [locationStatus, setLocationStatus] = useState("idle"); // idle | loading | success | error
  const [coordinates, setCoordinates] = useState(null);
  const [locationError, setLocationError] = useState("");

  const sosButtonRef = useRef(null);
  const cancelButtonRef = useRef(null);

  useEffect(() => {
    async function initSosPage() {
      try {
        setLoading(true);
        const [contactsRes, activeRes] = await Promise.allSettled([
          api.get("/contacts"),
          api.get("/sos/active"),
        ]);

        if (contactsRes.status === "fulfilled") {
          const list = Array.isArray(contactsRes.value)
            ? contactsRes.value
            : contactsRes.value?.items || [];
          setContacts(list);
        }

        if (activeRes.status === "fulfilled" && activeRes.value) {
          const alertObj =
            activeRes.value.sos ||
            (activeRes.value.has_active_sos ? activeRes.value.sos : null) ||
            (activeRes.value.id ? activeRes.value : null);
          setActiveAlert(alertObj);
        }
      } catch (err) {
        setServerError("Failed to initialize SOS status: " + (err.message || String(err)));
      } finally {
        setLoading(false);
      }
    }

    initSosPage();
  }, []);

  /* Dialog keyboard handling: focus Cancel on open, close on Escape. */
  useEffect(() => {
    if (!showConfirm && !showNoContactsModal) return undefined;
    cancelButtonRef.current?.focus();

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        setShowConfirm(false);
        setShowNoContactsModal(false);
        sosButtonRef.current?.focus();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [showConfirm, showNoContactsModal]);

  const openConfirm = () => {
    setServerError("");
    setSuccessNotice("");

    // Guard: Require at least one emergency contact
    if (contacts.length === 0) {
      setShowNoContactsModal(true);
      return;
    }

    // Attempt background geolocation detection if not already acquired
    if ("geolocation" in navigator && !coordinates) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          setCoordinates({
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracy: pos.coords.accuracy,
          });
          setLocationStatus("success");
          setLocationError("");
        },
        (err) => {
          setLocationStatus("error");
          setLocationError(getLocationErrorMessage(err));
        },
        { enableHighAccuracy: true, timeout: 5000, maximumAge: 60000 }
      );
    }
    setShowConfirm(true);
  };

  const cancelConfirm = () => {
    setShowConfirm(false);
    sosButtonRef.current?.focus();
  };

  const handleTriggerSOS = async () => {
    setIsTriggering(true);
    setServerError("");
    setSuccessNotice("");

    const payload = {
      coordinates: coordinates
        ? {
            latitude: coordinates.latitude,
            longitude: coordinates.longitude,
            accuracy: coordinates.accuracy,
          }
        : null,
      notes: "Emergency SOS triggered by user from web app.",
    };

    try {
      const alert = await api.post("/sos/trigger", payload);
      setActiveAlert(alert);
      setShowConfirm(false);
      setSuccessNotice("Emergency alert successfully dispatched to your saved emergency contacts.");
    } catch (err) {
      setServerError(err.message || "Failed to trigger emergency SOS alert.");
    } finally {
      setIsTriggering(false);
    }
  };

  const handleRetryFailed = async () => {
    if (!activeAlert) return;
    setIsRetrying(true);
    setServerError("");
    setSuccessNotice("");

    try {
      const updated = await api.post("/sos/retry-failed", { alert_id: activeAlert.id });
      setActiveAlert(updated);
      setSuccessNotice("Retried failed alerts. Contacts who already received alerts were not duplicated.");
    } catch (err) {
      setServerError(err.message || "Failed to retry alerts.");
    } finally {
      setIsRetrying(false);
    }
  };

  const handleResolveSOS = async () => {
    if (!activeAlert) return;
    setIsResolving(true);
    setServerError("");
    setSuccessNotice("");

    try {
      await api.post("/sos/resolve", {
        resolution_notes: "Alert resolved safely by user.",
      });
      setActiveAlert(null);
      setCoordinates(null);
      setLocationStatus("idle");
      setSuccessNotice("Emergency alert resolved. You are marked as safe.");
    } catch (err) {
      setServerError(err.message || "Failed to resolve SOS alert.");
    } finally {
      setIsResolving(false);
    }
  };

  const requestLocation = () => {
    if (!("geolocation" in navigator)) {
      setLocationStatus("error");
      setLocationError("Your browser does not support Geolocation.");
      return;
    }

    setLocationStatus("loading");
    setLocationError("");

    navigator.geolocation.getCurrentPosition(
      (position) => {
        setCoordinates({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          accuracy: position.coords.accuracy,
        });
        setLocationStatus("success");
      },
      (error) => {
        setCoordinates(null);
        setLocationError(getLocationErrorMessage(error));
        setLocationStatus("error");
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  };

  const hasFailedContacts = activeAlert?.contacts_notified?.some(
    (c) => (c.dispatch_status || "").toUpperCase() === "FAILED"
  );

  return (
    <div className="sos-page">
      <header className="sos-header">
        <div className="sos-header-inner">
          <div className="sos-brand">
            <span className="sos-brand-mark">
              <ShieldIcon />
            </span>
            <span className="sos-brand-name">SAKHISAHAY</span>
          </div>
          <Link to="/dashboard" className="sos-back-link">
            <ArrowLeftIcon />
            <span>Back to Dashboard</span>
          </Link>
        </div>
      </header>

      <main className="sos-main">
        {/* National emergency 112 notice */}
        <div className="sos-notice" role="note">
          <span className="sos-notice-icon">
            <InfoIcon />
          </span>
          <p>
            <strong>In immediate life-threatening danger?</strong> Call national emergency services:{" "}
            <strong>112 directly</strong>.{" "}
            <a href="tel:112" className="sos-notice-link">
              Call 112
            </a>
          </p>
        </div>

        {/* Missing emergency contacts warning banner */}
        {!loading && contacts.length === 0 && (
          <div className="sos-no-contacts-banner" role="alert">
            <AlertTriangleIcon />
            <div>
              <strong>No Emergency Contacts Saved!</strong>
              <p>
                You must add at least one trusted emergency contact so Sakhi Sahaya can dispatch
                emergency SMS alerts when you press SOS.
              </p>
              <Link to="/emergency-contacts" className="sos-btn-add-contacts">
                Add Emergency Contacts Now →
              </Link>
            </div>
          </div>
        )}

        {/* Server error banner */}
        {serverError && (
          <div
            className="sos-notice"
            role="alert"
            style={{
              backgroundColor: "#FFEBEE",
              borderColor: "#EF9A9A",
              color: "#C62828",
              marginBottom: "1rem",
            }}
          >
            <strong>Error:</strong> {serverError}
          </div>
        )}

        {/* Success notice */}
        {successNotice && (
          <div
            className="sos-notice"
            role="status"
            style={{
              backgroundColor: "#E8F5E9",
              borderColor: "#A5D6A7",
              color: "#2E7D32",
              marginBottom: "1rem",
            }}
          >
            <strong>✓</strong> {successNotice}
          </div>
        )}

        {/* Emergency SOS trigger hero section */}
        <section className="sos-hero" aria-labelledby="sos-title">
          <h1 id="sos-title" className="sos-title">
            Emergency SOS Assistance
          </h1>
          <p className="sos-lead">
            Pressing the SOS button instantly records an emergency alert, captures your location (if
            allowed), and dispatches emergency SMS alerts to all your registered trusted contacts.
          </p>

          <div className="sos-button-wrap">
            <button
              type="button"
              ref={sosButtonRef}
              className="sos-button"
              onClick={openConfirm}
              disabled={Boolean(activeAlert) || isTriggering}
              aria-haspopup="dialog"
              aria-label="SOS emergency button. Opens confirmation dialog."
              style={
                activeAlert
                  ? { backgroundColor: "#B71C1C", animation: "pulse 1.5s infinite" }
                  : {}
              }
            >
              <span className="sos-button-text">
                {activeAlert ? "ACTIVE" : isTriggering ? "SENDING" : "SOS"}
              </span>
              <span className="sos-button-sub">
                {activeAlert ? "Alerting" : "Emergency"}
              </span>
            </button>
          </div>

          <p className="sos-demo-note" style={{ color: activeAlert ? "#C62828" : "#666" }}>
            {activeAlert
              ? "Emergency SOS alert is ACTIVE! Your emergency contacts have been notified."
              : contacts.length === 0
              ? "Warning: No emergency contacts saved yet. Please register your contacts."
              : `${contacts.length} emergency contact(s) ready to receive emergency broadcast.`}
          </p>
        </section>

        {/* Active alert status banner */}
        {activeAlert && (
          <section
            className="sos-status"
            role="status"
            aria-live="polite"
            aria-labelledby="sos-status-title"
            style={{ backgroundColor: "#FFEBEE", borderColor: "#EF9A9A" }}
          >
            <span className="sos-status-icon" style={{ color: "#C62828" }}>
              <CheckIcon />
            </span>
            <div className="sos-status-body">
              <h2
                id="sos-status-title"
                className="sos-status-title"
                style={{ color: "#B71C1C" }}
              >
                Emergency SOS Alert is Active!
              </h2>
              <p>
                Triggered at {new Date(activeAlert.triggered_at).toLocaleTimeString()}. Dispatched
                via <strong>{activeAlert.sms_provider || "SMS Gateway"}</strong>.
              </p>
              {activeAlert.location && (
                <p style={{ fontSize: "0.85rem", color: "#666" }}>
                  Dispatched coordinates: {activeAlert.location.latitude?.toFixed(6)},{" "}
                  {activeAlert.location.longitude?.toFixed(6)}{" "}
                  <a
                    href={`https://maps.google.com/?q=${activeAlert.location.latitude},${activeAlert.location.longitude}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{ color: "#D32F2F", textDecoration: "underline", marginLeft: "4px" }}
                  >
                    View on Google Maps
                  </a>
                </p>
              )}
            </div>
            <button
              type="button"
              className="sos-btn sos-btn-secondary"
              onClick={handleResolveSOS}
              disabled={isResolving}
              style={{
                backgroundColor: "#2E7D32",
                color: "#fff",
                borderColor: "#2E7D32",
                alignSelf: "center",
              }}
            >
              {isResolving ? "Resolving..." : "Mark as Safe"}
            </button>
          </section>
        )}

        {/* Per-contact delivery breakdown when alert is active */}
        {activeAlert && activeAlert.contacts_notified && activeAlert.contacts_notified.length > 0 && (
          <div className="sos-dispatch-card">
            <h3>Emergency Alert Delivery Breakdown</h3>
            <p className="sos-dispatch-summary">
              Alert status for each registered contact:
            </p>
            <ul className="sos-contact-status-list">
              {activeAlert.contacts_notified.map((c, idx) => {
                const st = (c.dispatch_status || "SENT").toUpperCase();
                const isDelivered = st === "DELIVERED";
                const isSent = st === "SENT";
                const isFailed = st === "FAILED";
                const isSending = st === "SENDING" || st === "PENDING";
                const itemClass = isFailed
                  ? "sos-contact-status-item--failed"
                  : isDelivered
                  ? "sos-contact-status-item--delivered"
                  : "sos-contact-status-item--sent";

                return (
                  <li key={c.contact_id || idx} className={`sos-contact-status-item ${itemClass}`}>
                    <div className="sos-contact-info">
                      <span className="sos-contact-name">{c.name}</span>
                      <span className="sos-contact-phone">
                        {c.phone} • {c.relationship}
                      </span>
                      {c.error_message && (
                        <span className="sos-contact-error">Notice: {c.error_message}</span>
                      )}
                    </div>
                    <span
                      className={`sos-status-badge sos-status-badge--${st.toLowerCase()}`}
                    >
                      {isDelivered && "✓ Delivered"}
                      {isSent && "✓ Sent"}
                      {isSending && "⏳ Sending..."}
                      {isFailed && "✕ Failed"}
                    </span>
                  </li>
                );
              })}
            </ul>

            {/* Retry button for failed messages without duplicate sends */}
            {hasFailedContacts && (
              <div className="sos-retry-bar">
                <span style={{ fontSize: "0.85rem", color: "#C62828", fontWeight: 600 }}>
                  ⚠️ One or more emergency contacts failed to receive the alert.
                </span>
                <button
                  type="button"
                  className="sos-btn-retry"
                  onClick={handleRetryFailed}
                  disabled={isRetrying}
                >
                  {isRetrying ? "Retrying failed alerts..." : "🔄 Retry Failed Messages Only"}
                </button>
              </div>
            )}
          </div>
        )}

        <div className="sos-grid" style={{ marginTop: "24px" }}>
          {/* Registered emergency contacts */}
          <section className="sos-card" aria-labelledby="sos-contacts-title">
            <div className="sos-card-head">
              <span className="sos-card-icon">
                <UsersIcon />
              </span>
              <h2 id="sos-contacts-title" className="sos-card-title">
                Saved Contacts ({contacts.length})
              </h2>
            </div>
            <p className="sos-card-text">
              These verified emergency contacts will automatically receive your emergency SMS alert
              when you trigger SOS.
            </p>

            {loading ? (
              <div className="sos-empty">Loading contacts...</div>
            ) : contacts.length === 0 ? (
              <div className="sos-empty">
                No emergency contacts saved yet.{" "}
                <Link to="/emergency-contacts" style={{ color: "#E91E63", fontWeight: 600 }}>
                  Add contacts now
                </Link>
              </div>
            ) : (
              <ul className="sos-contact-list">
                {contacts.map((contact) => (
                  <li key={contact.id} className="sos-contact">
                    <span className="sos-contact-name">{contact.name}</span>
                    <span className="sos-contact-meta">
                      {contact.relationship} • {contact.phone || contact.phone_number}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* Location details */}
          <section className="sos-card" aria-labelledby="sos-location-title">
            <div className="sos-card-head">
              <span className="sos-card-icon">
                <PinIcon />
              </span>
              <h2 id="sos-location-title" className="sos-card-title">
                Current Location
              </h2>
            </div>
            <p className="sos-card-text">
              Your device coordinates are attached to the emergency dispatch so responders can
              locate you. If permission is denied, alerts are still sent.
            </p>

            {locationStatus === "success" && coordinates ? (
              <div className="sos-coords-box">
                <p>
                  <strong>Latitude:</strong> {coordinates.latitude.toFixed(6)}
                </p>
                <p>
                  <strong>Longitude:</strong> {coordinates.longitude.toFixed(6)}
                </p>
                {coordinates.accuracy && (
                  <p className="sos-coords-accuracy">
                    Accurate within ±{Math.round(coordinates.accuracy)} meters
                  </p>
                )}
              </div>
            ) : locationStatus === "loading" ? (
              <div className="sos-empty">Acquiring GPS fix...</div>
            ) : (
              <div className="sos-empty">
                {locationError || "Location not acquired yet. Click below to test or allow access."}
              </div>
            )}

            <button
              type="button"
              className="sos-btn sos-btn-secondary"
              onClick={requestLocation}
              disabled={locationStatus === "loading"}
              style={{ marginTop: "1rem" }}
            >
              {locationStatus === "loading" ? "Locating..." : "Test Location Access"}
            </button>
          </section>

          {/* Alert message preview */}
          <section className="sos-card" aria-labelledby="sos-msg-title">
            <div className="sos-card-head">
              <span className="sos-card-icon">
                <MessageIcon />
              </span>
              <h2 id="sos-msg-title" className="sos-card-title">
                SMS Message Template
              </h2>
            </div>
            <p className="sos-card-text">
              This standardized message is dispatched via SMS gateway to your emergency contacts:
            </p>
            <div className="sos-message-box">
              <pre
                style={{
                  whiteSpace: "pre-wrap",
                  fontFamily: "inherit",
                  margin: 0,
                  fontSize: "0.85rem",
                  lineHeight: 1.5,
                }}
              >
                {MESSAGE_PREVIEW}
              </pre>
            </div>
          </section>
        </div>
      </main>

      {/* Confirmation Dialog with Cancel Option */}
      {showConfirm && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="confirm-title"
          className="sos-dialog-overlay"
          style={{
            position: "fixed",
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            backgroundColor: "rgba(0,0,0,0.6)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
            padding: "1rem",
          }}
        >
          <div
            className="sos-dialog"
            style={{
              backgroundColor: "#fff",
              padding: "2rem",
              borderRadius: "16px",
              maxWidth: "480px",
              width: "100%",
              boxShadow: "0 10px 30px rgba(0,0,0,0.3)",
              textAlign: "center",
            }}
          >
            <div style={{ fontSize: "2.5rem", marginBottom: "0.5rem" }}>🚨</div>
            <h2
              id="confirm-title"
              style={{ color: "#B71C1C", marginBottom: "0.75rem", fontSize: "1.4rem" }}
            >
              Confirm Emergency Alert
            </h2>
            <p
              style={{
                color: "#555",
                fontSize: "0.95rem",
                lineHeight: 1.5,
                marginBottom: "1rem",
              }}
            >
              Are you sure you want to trigger an Emergency SOS Alert? This will immediately send an
              emergency SMS alert to your <strong>{contacts.length}</strong> registered contact(s).
            </p>

            {/* Contact Recipients Summary */}
            <div
              style={{
                textAlign: "left",
                marginBottom: "1rem",
                backgroundColor: "#F9F6FB",
                padding: "0.75rem 1rem",
                borderRadius: "10px",
                border: "1px solid #E2D9E8",
                fontSize: "0.85rem",
              }}
            >
              <strong style={{ color: "#49364F", display: "block", marginBottom: "4px" }}>
                Recipients ({contacts.length}):
              </strong>
              <div style={{ color: "#666" }}>
                {contacts.map((c) => `${c.name} (${c.phone || c.phone_number})`).join(", ")}
              </div>
            </div>

            {/* GPS Location status */}
            <div
              style={{
                textAlign: "left",
                marginBottom: "1.25rem",
                backgroundColor: coordinates ? "#E8F5E9" : "#FFF3E0",
                padding: "0.75rem 1rem",
                borderRadius: "10px",
                border: coordinates ? "1px solid #C8E6C9" : "1px solid #FFE0B2",
                fontSize: "0.85rem",
              }}
            >
              {coordinates ? (
                <span style={{ color: "#2E7D32" }}>
                  <strong>✓ Live GPS Attached:</strong> {coordinates.latitude.toFixed(5)},{" "}
                  {coordinates.longitude.toFixed(5)}
                </span>
              ) : (
                <span style={{ color: "#E65100" }}>
                  <strong>⚠️ GPS Offline / Unavailable:</strong> Emergency SMS will still be sent
                  safely without location coordinates.
                </span>
              )}
            </div>

            {/* Action buttons: Cancel vs Trigger */}
            <div style={{ display: "flex", gap: "1rem", justifyContent: "center" }}>
              <button
                type="button"
                ref={cancelButtonRef}
                className="sos-btn"
                onClick={cancelConfirm}
                style={{
                  padding: "0.75rem 1.5rem",
                  backgroundColor: "#f5f5f5",
                  border: "1px solid #ccc",
                  borderRadius: "8px",
                  cursor: "pointer",
                  fontWeight: 600,
                }}
              >
                Cancel (Safe)
              </button>
              <button
                type="button"
                className="sos-btn"
                onClick={handleTriggerSOS}
                disabled={isTriggering}
                style={{
                  padding: "0.75rem 1.5rem",
                  backgroundColor: "#D32F2F",
                  color: "#fff",
                  border: "none",
                  borderRadius: "8px",
                  fontWeight: 700,
                  cursor: isTriggering ? "wait" : "pointer",
                }}
              >
                {isTriggering ? "Broadcasting..." : "Yes, Send Alert Now"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* No Contacts Modal */}
      {showNoContactsModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="sos-dialog-overlay"
          style={{
            position: "fixed",
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            backgroundColor: "rgba(0,0,0,0.6)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
            padding: "1rem",
          }}
        >
          <div
            className="sos-dialog"
            style={{
              backgroundColor: "#fff",
              padding: "2rem",
              borderRadius: "16px",
              maxWidth: "460px",
              width: "100%",
              boxShadow: "0 10px 30px rgba(0,0,0,0.3)",
              textAlign: "center",
            }}
          >
            <div style={{ fontSize: "2.5rem", marginBottom: "0.5rem" }}>⚠️</div>
            <h2 style={{ color: "#E65100", marginBottom: "0.75rem", fontSize: "1.35rem" }}>
              No Emergency Contacts Found
            </h2>
            <p
              style={{
                color: "#555",
                fontSize: "0.95rem",
                lineHeight: 1.5,
                marginBottom: "1.25rem",
              }}
            >
              You haven't saved any emergency contacts yet. Please register at least one trusted
              contact (family, friend, or guardian) so Sakhi Sahaya can dispatch emergency SMS
              alerts.
            </p>
            <div style={{ display: "flex", gap: "1rem", justifyContent: "center" }}>
              <button
                type="button"
                ref={cancelButtonRef}
                className="sos-btn"
                onClick={() => setShowNoContactsModal(false)}
                style={{
                  padding: "0.75rem 1.25rem",
                  backgroundColor: "#f5f5f5",
                  border: "1px solid #ccc",
                  borderRadius: "8px",
                  cursor: "pointer",
                }}
              >
                Close
              </button>
              <Link
                to="/emergency-contacts"
                className="sos-btn"
                style={{
                  padding: "0.75rem 1.25rem",
                  backgroundColor: "#E65100",
                  color: "#fff",
                  borderRadius: "8px",
                  textDecoration: "none",
                  fontWeight: 600,
                  display: "inline-block",
                }}
              >
                Add Contacts Now →
              </Link>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default SOS;
