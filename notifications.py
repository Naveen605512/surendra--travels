"""Email (SMTP / Resend) and WhatsApp (Cloud API + wa.me link) notification service."""

import json
import os
import smtplib
import urllib.parse
import urllib.request
from datetime import datetime
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

from db import get_pricing_config_map


def _clean_phone_digits(phone: str) -> str:
    return "".join(ch for ch in (phone or "") if ch.isdigit())


def build_wa_link(phone: str, message: str) -> str:
    digits = _clean_phone_digits(phone)
    if not digits:
        return ""
    return f"https://wa.me/{digits}?text={urllib.parse.quote(message)}"


def _send_email_provider(to_email: str, subject: str, body: str, from_email: str) -> tuple[str, str]:
    """Send email via Resend API or SMTP if configured; otherwise record as queued/simulated."""
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    if resend_key:
        try:
            req = urllib.request.Request(
                "https://api.resend.com/emails",
                data=json.dumps({
                    "from": os.environ.get("RESEND_FROM", from_email),
                    "to": [to_email],
                    "subject": subject,
                    "text": body,
                }).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {resend_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=4) as resp:
                if 200 <= resp.status < 300:
                    return "sent", "resend"
        except Exception as exc:
            return "failed", f"resend_error:{exc}"

    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    if smtp_host:
        try:
            smtp_port = int(os.environ.get("SMTP_PORT", "587"))
            smtp_user = os.environ.get("SMTP_USER", "").strip()
            smtp_pass = os.environ.get("SMTP_PASS", "").strip()
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = smtp_user or from_email
            msg["To"] = to_email
            msg.set_content(body)
            with smtplib.SMTP(smtp_host, smtp_port, timeout=4) as server:
                if os.environ.get("SMTP_TLS", "true").lower() == "true":
                    server.starttls()
                if smtp_user and smtp_pass:
                    server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            return "sent", "smtp"
        except Exception as exc:
            return "failed", f"smtp_error:{exc}"

    return "simulated", "local_outbox"


def _send_whatsapp_provider(to_phone: str, message: str) -> tuple[str, str]:
    """Send WhatsApp message via Meta WhatsApp Business Cloud API if configured."""
    wa_token = os.environ.get("WHATSAPP_TOKEN", "").strip()
    wa_phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    digits = _clean_phone_digits(to_phone)
    if wa_token and wa_phone_id and digits:
        try:
            url = f"https://graph.facebook.com/v20.0/{wa_phone_id}/messages"
            payload = {
                "messaging_product": "whatsapp",
                "to": digits,
                "type": "text",
                "text": {"preview_url": False, "body": message},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {wa_token}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=4) as resp:
                if 200 <= resp.status < 300:
                    return "sent", "whatsapp_cloud_api"
        except Exception as exc:
            return "failed", f"whatsapp_api_error:{exc}"

    return "simulated", "wa_me_fallback"


def _log_notification(
    conn,
    booking_id: str,
    channel: str,
    recipient_type: str,
    recipient: str,
    subject: str,
    body: str,
    status: str,
    provider: str,
    external_link: str = "",
) -> Dict[str, Any]:
    now = datetime.now().isoformat(timespec="seconds")
    conn.execute(
        """INSERT INTO notifications_log
           (booking_id, channel, recipient_type, recipient, subject, body, status, provider, external_link, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (booking_id, channel, recipient_type, recipient, subject, body, status, provider, external_link, now),
    )
    return {
        "booking_id": booking_id,
        "channel": channel,
        "recipient_type": recipient_type,
        "recipient": recipient,
        "subject": subject,
        "body": body,
        "status": status,
        "provider": provider,
        "external_link": external_link,
        "created_at": now,
    }


def format_customer_whatsapp_booking_message(booking: Dict[str, Any], currency: str = "₹") -> str:
    """Exact customer WhatsApp template with driver fare & toll/parking exclusion notice."""
    price_str = f"{currency}{round(float(booking['estimated_price'])):,}"
    drv_fare = round(float(booking.get("extra_charges") or 300))
    msg = (
        "Your car booking request has been received!\n\n"
        f"Booking ID: {booking['booking_id']}\n"
        f"Pickup: {booking['pickup_location']}\n"
        f"Destination: {booking['destination']}\n"
        f"Date: {booking['pickup_date']}\n"
        f"Time: {booking['pickup_time']}\n"
        f"Driver Fare: {currency}{drv_fare}\n"
        f"Estimated Price: {price_str}\n"
        "Note: Tollgates & Parking excluded (extra as per actuals).\n\n"
        "We will contact you shortly to confirm your booking."
    )
    return msg


def dispatch_booking_notifications(
    conn,
    booking: Dict[str, Any],
    driver: Optional[Dict[str, Any]] = None,
    event_type: str = "new_booking",
) -> List[Dict[str, Any]]:
    """Send customer + admin Email and WhatsApp notifications and persist audit logs."""
    cfg = get_pricing_config_map(conn)
    currency = cfg.get("currency_symbol", "₹")
    company_name = cfg.get("company_name", "Surendra Car Travels")
    admin_email = cfg.get("company_email", "surendra7997462@gmail.com")
    admin_whatsapp = cfg.get("company_whatsapp", "+919390366266")
    price_str = f"{currency}{round(float(booking['estimated_price'])):,}"

    results: List[Dict[str, Any]] = []

    # 1. Customer Email
    driver_section = ""
    if driver and booking.get("status") in ("Confirmed", "Completed"):
        driver_section = (
            "\nAssigned Driver Details:\n"
            f"- Driver Name: {driver['name']}\n"
            f"- Driver Phone: {driver['phone']}\n"
            f"- Car Model: {driver['car_model']}\n"
            f"- Car Registration: {driver['car_registration_number']}\n"
        )

    cust_subject = f"[{company_name}] Booking {booking['status']} — {booking['booking_id']}"
    if event_type == "new_booking":
        cust_intro = "Thank you for booking with us! Your car booking request has been received."
    elif event_type == "driver_assigned":
        cust_intro = "Great news! A chauffeur has been assigned to your confirmed trip."
    else:
        cust_intro = f"Your booking status has been updated to: {booking['status']}."

    cust_email_body = (
        f"Dear {booking['customer_name']},\n\n"
        f"{cust_intro}\n\n"
        f"Booking ID: {booking['booking_id']}\n"
        f"Status: {booking['status']}\n"
        f"Trip Type: Round-Trip ({round(float(booking.get('distance_km') or 0) * 2, 1)} km total)\n"
        f"Pickup Location: {booking['pickup_location']}\n"
        f"Destination: {booking['destination']}\n"
        f"Pickup Date & Time: {booking['pickup_date']} at {booking['pickup_time']}\n"
        f"Car Type: {booking['car_type']}\n"
        f"Exact Fare: {price_str}\n"
        f"{driver_section}\n"
        f"Support Phone / WhatsApp: {admin_whatsapp}\n"
        f"Warm regards,\n{company_name}"
    )
    if (booking.get("customer_email") or "").strip():
        e_status, e_prov = _send_email_provider(booking["customer_email"], cust_subject, cust_email_body, admin_email)
        results.append(_log_notification(conn, booking["booking_id"], "email", "customer", booking["customer_email"], cust_subject, cust_email_body, e_status, e_prov))

    # 2. Admin Email
    adm_subject = f"[{company_name} Admin] {event_type.replace('_', ' ').title()}: {booking['booking_id']}"
    adm_email_body = (
        f"Booking Alert ({booking['status']})\n\n"
        f"Booking ID: {booking['booking_id']}\n"
        f"Customer: {booking['customer_name']}\n"
        f"Phone: {booking['customer_phone']}\n"
        f"Trip: {booking['pickup_location']} -> {booking['destination']} (Round-Trip)\n"
        f"Date & Time: {booking['pickup_date']} {booking['pickup_time']}\n"
        f"Selected Car: {booking['car_type']} ({booking['passengers']} passengers)\n"
        f"Exact Fare: {price_str}\n"
        f"Status: {booking['status']}\n"
    )
    ae_status, ae_prov = _send_email_provider(admin_email, adm_subject, adm_email_body, admin_email)
    results.append(_log_notification(conn, booking["booking_id"], "email", "admin", admin_email, adm_subject, adm_email_body, ae_status, ae_prov))

    # 3. Customer WhatsApp
    if event_type == "driver_assigned" and driver:
        cust_wa_msg = (
            f"Your booking {booking['booking_id']} is CONFIRMED!\n\n"
            f"Pickup: {booking['pickup_location']}\n"
            f"Date & Time: {booking['pickup_date']} {booking['pickup_time']}\n"
            f"Driver: {driver['name']}\n"
            f"Driver Phone: {driver['phone']}\n"
            f"Car: {driver['car_model']} ({driver['car_registration_number']})\n"
            f"Estimated Price: {price_str}"
        )
    elif event_type == "status_update":
        cust_wa_msg = (
            f"Booking Update — {booking['booking_id']}\n"
            f"Status: {booking['status']}\n"
            f"Pickup: {booking['pickup_location']}\n"
            f"Destination: {booking['destination']}\n"
            f"Date: {booking['pickup_date']} {booking['pickup_time']}\n"
            f"Estimated Price: {price_str}"
        )
    else:
        cust_wa_msg = format_customer_whatsapp_booking_message(booking, currency)

    cw_status, cw_prov = _send_whatsapp_provider(booking["customer_phone"], cust_wa_msg)
    cw_link = build_wa_link(booking["customer_phone"], cust_wa_msg)
    results.append(_log_notification(conn, booking["booking_id"], "whatsapp", "customer", booking["customer_phone"], "WhatsApp Booking Message", cust_wa_msg, cw_status, cw_prov, cw_link))

    # 4. Admin WhatsApp
    adm_wa_msg = (
        f"New Booking Alert [{booking['booking_id']}]\n"
        f"Customer: {booking['customer_name']} ({booking['customer_phone']})\n"
        f"Route: {booking['pickup_location']} -> {booking['destination']}\n"
        f"Date/Time: {booking['pickup_date']} {booking['pickup_time']}\n"
        f"Car: {booking['car_type']} | Fare: {price_str}\n"
        f"Status: {booking['status']}"
    )
    aw_status, aw_prov = _send_whatsapp_provider(admin_whatsapp, adm_wa_msg)
    aw_link = build_wa_link(admin_whatsapp, adm_wa_msg)
    results.append(_log_notification(conn, booking["booking_id"], "whatsapp", "admin", admin_whatsapp, "Admin WhatsApp Alert", adm_wa_msg, aw_status, aw_prov, aw_link))

    conn.commit()
    return results


def send_password_reset_email(conn, email: str, name: str, otp_code: str, reset_token: str) -> Dict[str, Any]:
    cfg = get_pricing_config_map(conn)
    company_name = cfg.get("company_name", "Surendra Car Travels")
    admin_email = cfg.get("company_email", "surendra7997462@gmail.com")
    subject = f"[{company_name}] Password Reset OTP & Verification Link"
    body = (
        f"Hello {name},\n\n"
        f"We received a request to reset your {company_name} password.\n"
        f"Your 6-digit Verification OTP is: {otp_code}\n"
        f"Reset Token: {reset_token}\n\n"
        "This OTP expires in 15 minutes. If you did not request this, please ignore this email."
    )
    status, prov = _send_email_provider(email, subject, body, admin_email)
    entry = _log_notification(conn, "AUTH-RESET", "email", "customer", email, subject, body, status, prov)
    conn.commit()
    return entry
