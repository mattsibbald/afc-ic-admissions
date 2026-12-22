"""MedPortal sign-in (Google, via Streamlit's built-in OIDC login) and role lookup."""
from __future__ import annotations

import streamlit as st
from sqlalchemy import select

from core import style
from core.db import User, now, session_scope


def _secret(key, default=None):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


def _auth_configured() -> bool:
    try:
        return "auth" in st.secrets
    except Exception:
        return False


def allowed_domains() -> list[str]:
    return [d.lower() for d in _secret("ALLOWED_DOMAINS", ["medportal.ca"])]


def _email_from_token() -> str:
    u = st.user
    for k in ("email", "preferred_username", "upn"):
        v = u.get(k) if hasattr(u, "get") else None
        if v and "@" in v:
            return v.lower()
    return ""


def current_email() -> str | None:
    """Return the signed-in email, or render the sign-in screen and stop."""
    if _secret("DEV_LOGIN", False):
        if st.session_state.get("dev_email"):
            return st.session_state["dev_email"]
        style.banner("Local testing sign-in")
        st.warning("Developer sign-in is on (DEV_LOGIN). Turn it off before real use.")
        with st.form("dev"):
            e = st.text_input("Email")
            if st.form_submit_button("Sign in", type="primary") and e:
                st.session_state["dev_email"] = e.strip().lower()
                st.rerun()
        st.stop()

    if not _auth_configured():
        style.banner()
        st.error("Sign-in is not configured. Add the [auth] section for MedPortal (Google) sign-in to the app secrets.")
        try:
            found = sorted(st.secrets.keys())
        except Exception as e:  # unreadable secrets, e.g. a TOML syntax error
            found = [f"(secrets could not be read: {type(e).__name__})"]
        st.caption("Setting names the app can see (values hidden): " + (", ".join(found) or "none"))
        st.stop()
    missing = [k for k in ("redirect_uri", "cookie_secret") if not st.secrets["auth"].get(k)]
    prov = _secret("AUTH_PROVIDER", "google")
    sub = st.secrets["auth"].get(prov, {})
    missing += [f"{prov}.{k}" for k in ("client_id", "client_secret", "server_metadata_url") if not sub.get(k)]
    if missing:
        style.banner()
        st.error("The [auth] settings are incomplete. Missing: " + ", ".join(missing))
        st.stop()

    if not st.user.is_logged_in:
        style.banner("Sign in with your MedPortal account to continue")
        st.write("This platform is limited to members of the AFC Interventional Cardiology selection process.")
        if st.button("Sign in with MedPortal", type="primary"):
            st.login(_secret("AUTH_PROVIDER", "google"))
        st.stop()

    email = _email_from_token()
    dom = email.split("@")[-1] if email else ""
    if not email or not any(dom == d or dom.endswith("." + d) for d in allowed_domains()):
        style.banner()
        st.error(f"{email or 'This account'} is not a MedPortal account. Please sign in with your @medportal.ca account.")
        st.markdown('<a href="/auth/logout" target="_self">Sign out</a>', unsafe_allow_html=True)
        st.stop()
    return email


def load_user(email: str, touch: bool = False) -> User | None:
    raw = _secret("BOOTSTRAP_ADMINS", [])
    if isinstance(raw, str):  # allow a single email or a comma-separated string
        raw = raw.split(",")
    boot = [str(e).strip().lower() for e in raw if str(e).strip()]
    with session_scope() as s:
        u = s.scalar(select(User).where(User.email == email))
        if u is None and email in boot:
            u = User(email=email, name=email.split("@")[0], initials=email[:2].upper(), admin_role="director")
            s.add(u)
        if u is not None:
            if not u.active:
                return None
            if touch:
                u.last_login = now()
            s.flush()
            s.expunge(u)
        return u
