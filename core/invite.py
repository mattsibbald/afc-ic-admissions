"""Invitations: send by email when SMTP is configured, otherwise give ready-to-send text."""
from __future__ import annotations

import smtplib
import urllib.parse
from email.message import EmailMessage

import streamlit as st


def _secret(key, default=None):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


def app_url() -> str:
    return _secret("APP_URL", "")


def invite_text(name: str, roles: list[str], cycle_label: str, sender: str) -> tuple[str, str]:
    role_txt = " and ".join({"reviewer": "file reviewer", "interviewer": "interviewer"}.get(r, r) for r in roles)
    subject = f"Invitation: AFC Interventional Cardiology admissions – {cycle_label}"
    body = (f"Dear {name or 'colleague'},\n\n"
            f"You have been added as a {role_txt} for the {cycle_label} cycle of the McMaster AFC Interventional "
            f"Cardiology admissions process.\n\n"
            f"Sign in with your MedPortal (@medportal.ca) account here: {app_url() or '[app link]'}\n\n"
            f"Applicant files are confidential. Please do not download, share or discuss them outside the committee.\n\n"
            f"Thank you,\n{sender}")
    return subject, body


def smtp_configured() -> bool:
    try:
        return "smtp" in st.secrets
    except Exception:
        return False


def send(to: str, subject: str, body: str) -> None:
    cfg = st.secrets["smtp"]
    msg = EmailMessage()
    msg["From"] = cfg.get("from", cfg["user"])
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(cfg.get("host", "smtp.office365.com"), int(cfg.get("port", 587)), timeout=20) as s:
        s.starttls()
        s.login(cfg["user"], cfg["password"])
        s.send_message(msg)


def mailto(to: str, subject: str, body: str) -> str:
    return f"mailto:{to}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
