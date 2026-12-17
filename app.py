"""AFC Interventional Cardiology Admissions — McMaster University.

Roles: program administrator / program director (manage cycles), file reviewer, interviewer.
"""
import streamlit as st
from sqlalchemy import select

st.set_page_config(page_title="AFC IC Admissions · McMaster", page_icon="🫀", layout="wide")

from core import ai, auth, style  # noqa: E402
from core.db import Cycle, CycleMember, session_scope  # noqa: E402
from views import admin, interviewer, reviewer  # noqa: E402

style.apply()

email = auth.current_email()
first = st.session_state.get("_signed_in_as") != email
st.session_state["user"] = auth.load_user(email, touch=first)  # reloaded every run so role changes apply at once
st.session_state["_signed_in_as"] = email
me = st.session_state["user"]
if me is None:
    style.banner(user_label=email)
    st.warning("You have not been added to the AFC Interventional Cardiology admissions platform. "
               "Please contact the program administrator.")
    st.stop()

# ------------------------------------------------------------------ roles and cycles
ROLE_NAMES = {"admin": "Program director" if me.admin_role == "director" else "Program administrator",
              "reviewer": "File reviewer", "interviewer": "Interviewer"}
with session_scope() as s:
    all_cycles = s.scalars(select(Cycle).order_by(Cycle.created_at.desc())).all()
    member = s.scalars(select(CycleMember).where(CycleMember.user_id == me.id)).all()
    by_role = {"admin": [(c.id, c.label) for c in all_cycles] if me.is_admin else []}
    for m in member:
        if not m.cycle.archived:
            by_role.setdefault(m.role, []).append((m.cycle.id, m.cycle.label))

roles = (["admin"] if me.is_admin else []) + [r for r in ("reviewer", "interviewer") if by_role.get(r)]
if not roles:
    style.banner(user_label=me.label)
    st.info("You are not assigned to an active admissions cycle.")
    st.stop()

with st.sidebar:
    st.markdown(f"**{me.label}**")
    role = st.radio("View as", roles, format_func=lambda r: ROLE_NAMES[r], key="role") if len(roles) > 1 else roles[0]
    cyc = by_role.get(role, [])
    if cyc:
        ids = [c[0] for c in cyc]
        if st.session_state.get("cycle_id") not in ids:
            st.session_state["cycle_id"] = ids[0]
        st.selectbox("Application cycle", ids, format_func=dict(cyc).get, key="cycle_id")
    else:
        st.session_state["cycle_id"] = None
    st.divider()
    st.caption(("AI: " + ai.model_name()) if ai.ai_mode() == "openai" else "AI: demo mode (no OpenAI key)")

cycle_label = dict(by_role.get(role, [])).get(st.session_state.get("cycle_id"), "")
style.banner(cycle_label, me.label, ROLE_NAMES[role])
if st.session_state.get("flash"):
    st.warning(st.session_state.pop("flash"))

# ------------------------------------------------------------------ pages
if role == "admin":
    pages = {
        "Cycle & team": st.Page(admin.page_cycle_team, title="Cycle & team", icon="🗓️", url_path="cycle"),
        "Eligibility & rubric": st.Page(admin.page_setup, title="Eligibility & rubric", icon="📋", url_path="setup"),
        "Applicants": st.Page(admin.page_applicants, title="Applicants", icon="📁", url_path="applicants"),
        "File review": st.Page(admin.page_review, title="File review", icon="🔎", url_path="review"),
        "Interview selection": st.Page(admin.page_selection, title="Interview selection", icon="✅", url_path="selection"),
        "Interview questions": st.Page(admin.page_questions, title="Interview questions", icon="❓", url_path="questions"),
        "Interview results": st.Page(admin.page_results, title="Interview results", icon="🏁", url_path="results"),
    }
elif role == "reviewer":
    pages = {"Review files": st.Page(reviewer.page_review, title="Review files", icon="🔎", url_path="files"),
             "My lists": st.Page(reviewer.page_lists, title="My Yes / Maybe / No lists", icon="✅", url_path="lists")}
    st.session_state["pages"] = {"rev_review": pages["Review files"]}
else:
    pages = {"Interviews": st.Page(interviewer.page_interviews, title="Interviews", icon="🎙️", url_path="interviews")}

st.navigation(list(pages.values())).run()
