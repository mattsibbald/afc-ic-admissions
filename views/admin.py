"""Program administrator / program director pages."""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st
from sqlalchemy import func, select

from core import ai, auth, defaults, docs, invite, style
from core.db import (Applicant, Comment, Cycle, CycleMember, InterviewQuestion, InterviewRank, InterviewScore, User,
                     Vote, audit, jdump, next_code, now, session_scope)
from views import common


def _cycle(s) -> Cycle | None:
    cid = st.session_state.get("cycle_id")
    return s.get(Cycle, cid) if cid else None


def _need_cycle(s):
    c = _cycle(s)
    if c is None:
        st.info("Create or choose an application cycle on the **Cycle & team** page first.")
        st.stop()
    return c


# =================================================================== cycle & team
def page_cycle_team():
    me = st.session_state["user"]
    with session_scope() as s:
        st.subheader("Application cycles")
        cycles = s.scalars(select(Cycle).order_by(Cycle.created_at.desc())).all()
        with st.expander("Create a new cycle", expanded=not cycles):
            with st.form("newcycle"):
                label = st.text_input("Cycle label", placeholder="e.g. July 2027 entry")
                c1, c2 = st.columns(2)
                my = c1.number_input("Maximum 'Yes' per reviewer", 1, 100, 10)
                mm = c2.number_input("Maximum 'Maybe' per reviewer", 0, 100, 5)
                src = st.selectbox("Copy criteria, rubric and interview questions from",
                                   ["AFC defaults (Dec 2026 admission process)", "Start empty"] + [c.label for c in cycles])
                if st.form_submit_button("Create cycle", type="primary") and label.strip():
                    if s.scalar(select(Cycle).where(Cycle.label == label.strip())):
                        st.error("A cycle with that label already exists.")
                    else:
                        c = Cycle(label=label.strip(), max_yes=my, max_maybe=mm, created_by=me.email)
                        s.add(c)
                        s.flush()
                        if src.startswith("AFC defaults"):
                            c.eligibility_criteria, c.rubric = jdump(defaults.CRITERIA), jdump(defaults.RUBRIC)
                            c.rubric_source = "AFC Admission Process (Dec 2026)"
                            for i, q in enumerate(defaults.QUESTIONS):
                                s.add(InterviewQuestion(cycle_id=c.id, position=i, **q))
                        elif src != "Start empty":
                            old = s.scalar(select(Cycle).where(Cycle.label == src))
                            c.eligibility_criteria, c.rubric, c.rubric_source = old.eligibility_criteria, old.rubric, old.rubric_source
                            for q in old.questions:
                                s.add(InterviewQuestion(cycle_id=c.id, position=q.position, title=q.title, text=q.text,
                                                        domain=q.domain, details=q.details, minutes=q.minutes))
                        audit(s, me.email, "create_cycle", c.label)
                        st.session_state["cycle_id"] = c.id
                        st.rerun()

        c = _cycle(s)
        if c is None:
            st.stop()
        st.markdown(f"#### Settings for **{c.label}**")
        with st.form("cycleset"):
            c1, c2, c3 = st.columns(3)
            lab = c1.text_input("Label", c.label)
            my = c2.number_input("Maximum 'Yes' per reviewer", 1, 100, c.max_yes)
            mm = c3.number_input("Maximum 'Maybe' per reviewer", 0, 100, c.max_maybe)
            arch = st.checkbox("Archived (hidden from committee members)", c.archived)
            if st.form_submit_button("Save settings"):
                c.label, c.max_yes, c.max_maybe, c.archived = lab.strip() or c.label, my, mm, arch
                audit(s, me.email, "cycle_settings", c.label)
                st.rerun()

        # ---------------- committee
        st.subheader("Committee members for this cycle")
        mems = s.scalars(select(CycleMember).where(CycleMember.cycle_id == c.id)).all()
        people = {}
        for m in mems:
            people.setdefault(m.user_id, {"user": m.user, "roles": []})["roles"].append(m.role)
        if people:
            for uid, p in people.items():
                u = p["user"]
                c1, c2, c3, c4 = st.columns([3, 3, 2, 2])
                c1.markdown(f"**{u.name}** ({u.initials})  \n<span class='muted'>{u.email}</span>", unsafe_allow_html=True)
                c2.markdown(" ".join(style.pill({"reviewer": "File reviewer", "interviewer": "Interviewer"}[r], "role")
                                     for r in sorted(p["roles"])), unsafe_allow_html=True)
                c3.caption(f"Invited {u.invited_at:%Y-%m-%d}" if u.invited_at else "Not yet invited")
                with c4.popover("Manage", width="stretch"):
                    roles = st.multiselect("Roles", ["reviewer", "interviewer"], default=p["roles"], key=f"r_{uid}",
                                           format_func=lambda x: {"reviewer": "File reviewer", "interviewer": "Interviewer"}[x])
                    if st.button("Save roles", key=f"rs_{uid}"):
                        for m in mems:
                            if m.user_id == uid and m.role not in roles:
                                s.delete(m)
                        for r in roles:
                            if r not in p["roles"]:
                                s.add(CycleMember(cycle_id=c.id, user_id=uid, role=r))
                        st.rerun()
                    _invite_ui(s, u, p["roles"], c, me, key=f"inv_{uid}")
        else:
            st.caption("No members yet.")

        with st.expander("Add a member", expanded=not people):
            with st.form("addmember", clear_on_submit=True):
                c1, c2, c3 = st.columns([3, 3, 1])
                name = c1.text_input("Name")
                email = c2.text_input("MedPortal email", placeholder="name@medportal.ca")
                ini = c3.text_input("Initials", max_chars=4)
                roles = st.multiselect("Roles", ["reviewer", "interviewer"], default=["reviewer"],
                                       format_func=lambda x: {"reviewer": "File reviewer", "interviewer": "Interviewer"}[x])
                if st.form_submit_button("Add member", type="primary"):
                    email = email.strip().lower()
                    if not re.match(r"[^@\s]+@[^@\s]+\.\w+$", email) or not roles:
                        st.error("Enter a valid email and at least one role.")
                    elif email.split("@")[-1] not in auth.allowed_domains():
                        st.error("Use the person's MedPortal (@medportal.ca) address; other accounts cannot sign in.")
                    else:
                        u = s.scalar(select(User).where(User.email == email))
                        if u is None:
                            u = User(email=email, name=name.strip(), initials=(ini or _initials(name)).upper())
                            s.add(u)
                            s.flush()
                        else:
                            u.name = name.strip() or u.name
                            u.initials = (ini or u.initials or _initials(name)).upper()
                            u.active = True
                        for r in roles:
                            if not s.scalar(select(CycleMember).where(CycleMember.cycle_id == c.id,
                                                                      CycleMember.user_id == u.id, CycleMember.role == r)):
                                s.add(CycleMember(cycle_id=c.id, user_id=u.id, role=r))
                        audit(s, me.email, "add_member", f"{email} {roles}")
                        st.rerun()

        if people and invite.smtp_configured():
            pending = [p for p in people.values() if not p["user"].invited_at]
            if pending and st.button(f"Email invitations to all not yet invited ({len(pending)})"):
                for p in pending:
                    subj, body = invite.invite_text(p["user"].name, p["roles"], c.label, me.label)
                    invite.send(p["user"].email, subj, body)
                    p["user"].invited_at = now()
                st.success("Invitations sent.")

        # ---------------- program leads
        st.subheader("Program administrators and directors")
        st.caption("These people can manage every cycle.")
        admins = s.scalars(select(User).where(User.admin_role != "", User.active)).all()
        for u in admins:
            c1, c2, c3 = st.columns([4, 3, 2])
            c1.markdown(f"**{u.name}** ({u.initials}) <span class='muted'>{u.email}</span>", unsafe_allow_html=True)
            c2.markdown(style.pill("Program director" if u.admin_role == "director" else "Program administrator", "role"),
                        unsafe_allow_html=True)
            if u.id != me.id and c3.button("Remove", key=f"ad_{u.id}"):
                u.admin_role = ""
                audit(s, me.email, "remove_admin", u.email)
                st.rerun()
        with st.expander("Add an administrator or director"):
            with st.form("addadmin", clear_on_submit=True):
                c1, c2, c3, c4 = st.columns([3, 3, 1, 2])
                name = c1.text_input("Name")
                email = c2.text_input("MedPortal email", placeholder="name@medportal.ca")
                ini = c3.text_input("Initials", max_chars=4)
                role = c4.selectbox("Role", ["administrator", "director"],
                                    format_func=lambda x: "Program administrator" if x == "administrator" else "Program director")
                if st.form_submit_button("Add") and "@" in email:
                    email = email.strip().lower()
                    if email.split("@")[-1] not in auth.allowed_domains():
                        st.error("Use a MedPortal (@medportal.ca) address.")
                        st.stop()
                    u = s.scalar(select(User).where(User.email == email)) or User(email=email)
                    u.name, u.initials, u.admin_role, u.active = name.strip() or u.name, (ini or _initials(name)).upper(), role, True
                    s.add(u)
                    audit(s, me.email, "add_admin", f"{email} {role}")
                    st.rerun()
        with st.expander("My profile"):
            with st.form("me"):
                n = st.text_input("Name", me.name)
                i = st.text_input("Initials", me.initials, max_chars=4)
                if st.form_submit_button("Save"):
                    u = s.get(User, me.id)
                    u.name, u.initials = n, i.upper()
                    st.session_state["user"] = u
                    st.rerun()


def _initials(name: str) -> str:
    return "".join(p[0] for p in name.split()[:3]).upper() if name.strip() else ""


def _invite_ui(s, u, roles, c, me, key):
    subj, body = invite.invite_text(u.name, roles, c.label, me.label)
    if invite.smtp_configured():
        if st.button("Send invitation email", key=key):
            try:
                invite.send(u.email, subj, body)
                u.invited_at = now()
                st.success("Sent")
            except Exception as e:
                st.error(f"Could not send: {e}")
    else:
        st.link_button("Open invitation in my email", invite.mailto(u.email, subj, body))
        if st.button("Mark as invited", key=key + "_m"):
            u.invited_at = now()
            st.rerun()
    if st.button("Remove from this cycle", key=key + "_rm"):
        for m in s.scalars(select(CycleMember).where(CycleMember.cycle_id == c.id, CycleMember.user_id == u.id)):
            s.delete(m)
        st.rerun()


# =================================================================== setup: eligibility + rubric
def _next_id(items, prefix):
    n = 0
    for it in items:
        try:
            n = max(n, int(str(it.get("id", "")).lstrip(prefix) or 0))
        except ValueError:
            pass
    return f"{prefix}{n + 1}"


def _stale_warning(c):
    if any(a.score_ai or a.elig_ai for a in c.applicants):
        st.session_state["flash"] = ("Criteria or rubric changed. Existing AI results used the previous version: "
                                     "refresh eligibility or rescore applicants.")


def _rows_from_editor(ed, prefix, fields):
    """Keep rows not ticked for deletion; give new rows a stable id."""
    kept = []
    for r in ed.to_dict("records"):
        if r.get("Delete"):
            continue
        r = {k: ("" if (v is None or (isinstance(v, float) and pd.isna(v))) else v) for k, v in r.items()}
        if not str(r.get(fields[0], "")).strip():
            continue
        kept.append(r)
    out = []
    for r in kept:
        item = {f: r.get(f, "") for f in fields}
        item["id"] = r.get("id") or _next_id(kept + out, prefix)
        out.append(item)
    return out


def page_setup():
    me = st.session_state["user"]
    with session_scope() as s:
        c = _need_cycle(s)
        sec = st.segmented_control("Section", ["Eligibility criteria", "File review rubric"], key="setup_sec",
                                   default="Eligibility criteria", label_visibility="collapsed") or "Eligibility criteria"
        ver = st.session_state.setdefault("setup_ver", 0)

        if sec == "Eligibility criteria":
            st.caption("Edit text in the table, add a row at the bottom, or tick **Delete** and save. The AI checks each "
                       "application against these criteria.")
            df = pd.DataFrame(c.criteria or [], columns=["id", "text"])
            df["Delete"] = False
            ed = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True, key=f"crit_ed_{ver}",
                                column_config={"id": None,
                                               "text": st.column_config.TextColumn("Criterion", width="large"),
                                               "Delete": st.column_config.CheckboxColumn("Delete", width="small")})
            n_del = int(ed["Delete"].fillna(False).sum())
            c1, c2, c3 = st.columns(3)
            if c1.button("Save criteria" + (f" (delete {n_del})" if n_del else ""), type="primary", width="stretch"):
                c.eligibility_criteria = jdump(_rows_from_editor(ed, "C", ["text"]))
                audit(s, me.email, "criteria", c.label)
                _stale_warning(c)
                st.session_state["setup_ver"] = ver + 1
                st.rerun()
            with c2.popover("Load AFC default criteria", width="stretch"):
                st.write("Replace the current criteria with the AFC defaults?")
                if st.button("Replace", key="crit_def", type="primary"):
                    c.eligibility_criteria = jdump(defaults.CRITERIA)
                    _stale_warning(c)
                    st.session_state["setup_ver"] = ver + 1
                    st.rerun()
            if c3.button("Run AI eligibility for all", width="stretch", disabled=not c.criteria):
                n = common.run_ai(s, list(c.applicants), c, "elig", me.email)
                st.success(f"Screened {n or 0} applicants.")

        else:
            st.caption(f"Source: {c.rubric_source or '—'}. Edit cells, add a row at the bottom, or tick **Delete** and save.")
            up = st.file_uploader("Upload a rubric (PDF, Word or text)", type=["pdf", "docx", "txt", "md"], key="rub_up")
            if up and st.button("Read rubric from file"):
                with st.spinner("Reading the rubric…"):
                    st.session_state["rub_draft"] = ai.parse_rubric(docs.read_any(up.name, up.getvalue()))
                    st.session_state["rub_src"] = up.name
            draft = st.session_state.get("rub_draft")
            if draft is not None:
                st.info(f"Showing {len(draft)} domains read from {st.session_state.get('rub_src')}. "
                        "Check them, then save to replace the current rubric.")
            src = draft if draft is not None else c.rubric_domains
            df = pd.DataFrame(src or [], columns=["id", "name", "weight", "a1", "a3", "a5", "evidence"])
            if draft is not None:
                df["id"] = None
            df["Delete"] = False
            ed = st.data_editor(df, num_rows="dynamic", width="stretch", hide_index=True,
                                key=f"rub_ed_{ver}_{draft is not None}",
                                column_config={"id": None,
                                               "name": st.column_config.TextColumn("Domain", width="medium"),
                                               "weight": st.column_config.NumberColumn("Weight", min_value=0, max_value=100),
                                               "a1": st.column_config.TextColumn("1 – Limited", width="large"),
                                               "a3": st.column_config.TextColumn("3 – Solid", width="large"),
                                               "a5": st.column_config.TextColumn("5 – Exceptional", width="large"),
                                               "evidence": "Evidence sources",
                                               "Delete": st.column_config.CheckboxColumn("Delete", width="small")})
            keep = ed[~ed["Delete"].fillna(False).astype(bool)]
            tw = pd.to_numeric(keep["weight"], errors="coerce").fillna(0).sum()
            (st.success if abs(tw - 100) < 0.01 else st.warning)(f"Weights total {tw:g} (should be 100).")
            n_del = int(ed["Delete"].fillna(False).sum())
            c1, c2, c3 = st.columns(3)
            if c1.button("Save rubric" + (f" (delete {n_del})" if n_del else ""), type="primary", width="stretch"):
                rows = _rows_from_editor(ed, "D", ["name", "weight", "a1", "a3", "a5", "evidence"])
                for r in rows:
                    r["weight"] = float(r["weight"] or 0)
                c.rubric = jdump(rows)
                if draft is not None:
                    c.rubric_source = st.session_state.get("rub_src", "")
                    st.session_state.pop("rub_draft", None)
                audit(s, me.email, "rubric", c.label)
                _stale_warning(c)
                st.session_state["setup_ver"] = ver + 1
                st.rerun()
            with c2.popover("Load AFC default rubric", width="stretch"):
                st.write("Replace the current rubric with the AFC default (7 domains)?")
                if st.button("Replace", key="rub_def", type="primary"):
                    c.rubric, c.rubric_source = jdump(defaults.RUBRIC), "AFC Admission Process (Dec 2026)"
                    st.session_state.pop("rub_draft", None)
                    _stale_warning(c)
                    st.session_state["setup_ver"] = ver + 1
                    st.rerun()
            if draft is not None and c3.button("Discard file contents", width="stretch"):
                st.session_state.pop("rub_draft", None)
                st.rerun()
            st.markdown("---")
            b1, b2 = st.columns(2)
            if b1.button("AI score all applicants", width="stretch", disabled=not c.rubric_domains):
                n = common.run_ai(s, list(c.applicants), c, "score", me.email)
                st.success(f"Scored {n or 0} applicants.")
            if b2.button("AI score only those not yet scored", width="stretch", disabled=not c.rubric_domains):
                n = common.run_ai(s, [a for a in c.applicants if not a.score_ai], c, "score", me.email)
                st.success(f"Scored {n or 0} applicants.")



# =================================================================== applicants
def page_applicants():
    me = st.session_state["user"]
    with session_scope() as s:
        c = _need_cycle(s)
        st.caption(f"Applicants are fixed to the cycle **{c.label}**.")
        t1, t2 = st.tabs(["Bulk upload (one PDF per applicant)", "Add one applicant"])
        with t1:
            ups = st.file_uploader("Application PDFs; the file name becomes the applicant's name "
                                   "(e.g. 'Jane Smith.pdf')", type=["pdf"], accept_multiple_files=True, key="bulk")
            if ups and st.button(f"Create {len(ups)} applicants", type="primary"):
                for u in ups:
                    name = re.sub(r"[_]+", " ", u.name.rsplit(".", 1)[0]).strip()
                    a = Applicant(cycle_id=c.id, code=next_code(s, c.id), name=name)
                    s.add(a)
                    s.flush()
                    common.add_file(s, a, u.name, u.getvalue(), me.email)
                    s.flush()
                st.rerun()
        with t2:
            with st.form("addapp", clear_on_submit=True):
                name = st.text_input("Applicant name")
                ups = st.file_uploader("Application PDFs", type=["pdf"], accept_multiple_files=True)
                if st.form_submit_button("Add applicant", type="primary") and name.strip():
                    a = Applicant(cycle_id=c.id, code=next_code(s, c.id), name=name.strip())
                    s.add(a)
                    s.flush()
                    for u in ups or []:
                        common.add_file(s, a, u.name, u.getvalue(), me.email)
                    st.rerun()

        apps = list(c.applicants)
        st.markdown(f"#### {len(apps)} applicants")
        if apps:
            df = pd.DataFrame([{**common.base_row(a, c), "Files": len(a.files)} for a in apps])
            st.dataframe(df, hide_index=True, width="stretch")
            c1, c2, c3 = st.columns(3)
            if c1.button("Run AI eligibility for all", width="stretch"):
                common.run_ai(s, apps, c, "elig", me.email)
                st.rerun()
            if c2.button("AI score all (scores, flags, concerns)", width="stretch"):
                common.run_ai(s, apps, c, "score", me.email)
                st.rerun()
            with c3.popover("Rename or delete an applicant", width="stretch"):
                pick = st.selectbox("Applicant", apps, format_func=lambda a: f"{a.code} · {a.name}")
                nn = st.text_input("Name", pick.name, key=f"rn_{pick.id}")
                if st.button("Save name"):
                    pick.name = nn.strip() or pick.name
                    st.rerun()
                if st.button("Delete applicant and all their files and scores", type="primary"):
                    audit(s, me.email, "delete_applicant", f"{pick.code} {pick.name}")
                    s.delete(pick)
                    st.rerun()


# =================================================================== file review workspace
def page_review():
    me = st.session_state["user"]
    with session_scope() as s:
        c = _need_cycle(s)
        apps = list(c.applicants)
        if not apps:
            st.info("Upload applicants on the Applicants page.")
            return
        if ai.ai_mode() == "demo":
            st.caption("⚠ AI is in demo mode (no OpenAI key): ratings are placeholders.")
        df = pd.DataFrame([common.base_row(a, c) for a in apps])
        flash = st.session_state.pop("adm_bulk_msg", None)
        if flash:
            st.success(flash)

        def bulk_actions():
            sp, b1, b2 = st.columns([5, 1.3, 1.3], vertical_alignment="center")
            sp.caption("Run AI for every applicant in this cycle:")
            if b1.button("Eligibility", key="adm_all_elig", icon=":material/refresh:", type="tertiary",
                         disabled=not c.criteria, help="Re-check eligibility for all applicants. Overrides are kept."):
                n = common.run_ai(s, apps, c, "elig", me.email)
                if n:
                    st.session_state["adm_bulk_msg"] = f"Eligibility checked for {n} applicants."
                    st.rerun()
            if b2.button("AI score", key="adm_all_score", icon=":material/refresh:", type="tertiary",
                         disabled=not c.rubric_domains,
                         help="Re-score all applicants, with red flags and concerns. Overrides are kept."):
                n = common.run_ai(s, apps, c, "score", me.email)
                if n:
                    st.session_state["adm_bulk_msg"] = f"Scored {n} applicants."
                    st.rerun()

        a = common.applicant_picker("adm", apps, df, actions=bulk_actions)
        left, right = st.columns([1.1, 1], gap="medium")
        with left:
            common.pdf_panel(s, a, True, me.email, "adm")
        with right:
            t1, t2, t3 = st.tabs(["Eligibility", "Scores & flags", "Comments"])
            with t1:
                common.eligibility_panel(s, a, c, True, me.email, "adm")
            with t2:
                common.ai_scores_panel(s, a, c, True, me.email, "adm", show_reviewers=True)
                st.markdown("**Red flags and concerns**")
                common.flags_panel(s, a, True, me.email, "adm")
            with t3:
                common.comments_panel(s, a, me, "admin", "adm")


# =================================================================== interview selection
def page_selection():
    me = st.session_state["user"]
    with session_scope() as s:
        c = _need_cycle(s)
        apps = list(c.applicants)
        if not apps:
            st.info("No applicants yet.")
            return
        votes = s.scalars(select(Vote).where(Vote.applicant_id.in_([a.id for a in apps]))).all()
        reviewers = [m.user for m in c.members if m.role == "reviewer"]
        reviewers += [v.user for v in votes if v.user_id not in {u.id for u in reviewers}]
        reviewers = list({u.id: u for u in reviewers}.values())
        vmap = {(v.applicant_id, v.user_id): v.vote for v in votes}
        short = {"yes": "Y", "maybe": "M", "no": "N"}
        rows = []
        for a in apps:
            r = common.base_row(a, c)
            vs = [vmap.get((a.id, u.id)) for u in reviewers]
            r.update({"Yes": vs.count("yes"), "Maybe": vs.count("maybe"), "No": vs.count("no")})
            for u in reviewers:
                r[u.initials or u.email[:3]] = short.get(vmap.get((a.id, u.id)), "–")
            r["Interview"] = a.selected_for_interview
            r["_id"] = a.id
            rows.append(r)
        df = pd.DataFrame(rows).sort_values(["Yes", "Maybe", "AI score"], ascending=False, na_position="last")
        n_sel = int(df["Interview"].sum())
        voted = {u.id: sum(1 for a in apps if (a.id, u.id) in vmap) for u in reviewers}
        st.markdown(f"**{n_sel} selected for interview.** Reviewer progress: " +
                    ", ".join(f"{u.initials or u.email}: {voted[u.id]}/{len(apps)}" for u in reviewers))
        ed = st.data_editor(df.drop(columns=["_id"]), hide_index=True, width="stretch", key="sel_ed",
                            disabled=[col for col in df.columns if col not in ("Interview",)],
                            column_config={"Interview": st.column_config.CheckboxColumn("Select for interview")},
                            height=min(700, 40 + 35 * len(df)))
        if st.button("Save interview selection", type="primary"):
            by = {a.id: a for a in apps}
            for aid, val in zip(df["_id"], ed["Interview"]):
                if by[aid].selected_for_interview != bool(val):
                    by[aid].selected_for_interview = bool(val)
                    audit(s, me.email, "select" if val else "deselect", by[aid].code)
            st.rerun()
        st.caption("Y = Yes, M = Maybe, N = No, – = not yet voted. Columns are reviewers' initials.")


# =================================================================== interview questions
def page_questions():
    me = st.session_state["user"]
    with session_scope() as s:
        c = _need_cycle(s)
        up = st.file_uploader("Upload interview questions (PDF, Word or text)", type=["pdf", "docx", "txt", "md"])
        if up and st.button("Read questions from file", type="primary"):
            with st.spinner("Reading questions…"):
                st.session_state["q_draft"] = ai.parse_questions(docs.read_any(up.name, up.getvalue()))
        draft = st.session_state.get("q_draft")
        if draft is not None:
            st.info(f"Found {len(draft)} questions. Review, then add them.")
            st.dataframe(pd.DataFrame(draft), hide_index=True, width="stretch")
            c1, c2, c3 = st.columns(3)
            if c1.button("Replace current questions", type="primary"):
                for q in list(c.questions):
                    s.delete(q)
                s.flush()
                _add_qs(s, c, draft, 0)
                st.session_state.pop("q_draft")
                st.rerun()
            if c2.button("Add after current questions"):
                _add_qs(s, c, draft, len(c.questions))
                st.session_state.pop("q_draft")
                st.rerun()
            if c3.button("Discard"):
                st.session_state.pop("q_draft")
                st.rerun()

        qs = list(c.questions)
        total = sum(q.minutes or 0 for q in qs)
        st.markdown(f"#### {len(qs)} questions · {total} minutes of questions")
        for i, q in enumerate(qs):
            c0, c1, c2, c3, c4 = st.columns([8, .6, .6, .6, .6])
            with c0.expander(f"{i + 1}. {q.title or q.text[:60]}  ·  {q.minutes} min  ·  {q.domain or 'no domain'}"):
                with st.form(f"q_{q.id}"):
                    t = st.text_input("Short title", q.title)
                    tx = st.text_area("Question", q.text, height=80)
                    cc1, cc2 = st.columns([3, 1])
                    opts = [""] + [d["name"] for d in c.rubric_domains]
                    if q.domain and q.domain not in opts:
                        opts.append(q.domain)
                    dm = cc1.selectbox("Domain", opts, index=opts.index(q.domain or ""))
                    mn = cc2.number_input("Minutes", 0, 30, q.minutes or 0)
                    dt = st.text_area("Details (probes, what to look for)", q.details, height=100)
                    if st.form_submit_button("Save"):
                        q.title, q.text, q.domain, q.minutes, q.details = t, tx, dm, mn, dt
                        st.rerun()
            if c1.button("↑", key=f"qu_{q.id}", disabled=i == 0):
                _renumber(qs, i, i - 1)
                st.rerun()
            if c2.button("↓", key=f"qd_{q.id}", disabled=i == len(qs) - 1):
                _renumber(qs, i, i + 1)
                st.rerun()
            if c3.button("🗑", key=f"qx_{q.id}"):
                s.delete(q)
                st.rerun()
        with st.expander("Add a question"):
            with st.form("newq", clear_on_submit=True):
                t = st.text_input("Short title")
                tx = st.text_area("Question")
                cc1, cc2 = st.columns([3, 1])
                dm = cc1.selectbox("Domain", [""] + [d["name"] for d in c.rubric_domains])
                mn = cc2.number_input("Minutes", 0, 30, 4)
                dt = st.text_area("Details (probes, what to look for)")
                if st.form_submit_button("Add question", type="primary") and tx.strip():
                    _add_qs(s, c, [{"title": t, "text": tx, "domain": dm, "minutes": mn, "details": dt}], len(qs))
                    st.rerun()
        if not qs and st.button("Load AFC default interview questions"):
            _add_qs(s, c, defaults.QUESTIONS, 0)
            st.rerun()


def _renumber(qs, i, j):
    qs[i], qs[j] = qs[j], qs[i]
    for k, q in enumerate(qs):
        q.position = k


def _add_qs(s, c, items, start):
    for k, q in enumerate(items):
        s.add(InterviewQuestion(cycle_id=c.id, position=start + k, title=q.get("title", "")[:200],
                                text=q.get("text", ""), domain=q.get("domain", ""), details=q.get("details", ""),
                                minutes=int(q.get("minutes") or 4)))


# =================================================================== interview results
def page_results():
    with session_scope() as s:
        c = _need_cycle(s)
        apps = [a for a in c.applicants if a.selected_for_interview]
        if not apps:
            st.info("No applicants selected for interview yet.")
            return
        interviewers = [m.user for m in c.members if m.role == "interviewer"]
        ranked = s.scalars(select(InterviewRank).where(InterviewRank.applicant_id.in_([a.id for a in apps]))).all()
        interviewers = list({u.id: u for u in interviewers + [r.user for r in ranked]}.values())
        qs = list(c.questions)
        short = {"high": "H", "middle": "M", "low": "L", "do_not_rank": "DNR"}
        rows = []
        for a in apps:
            r = common.base_row(a, c)
            ranks = {x.user_id: x.rank for x in common.ranks_for(s, a)}
            sc = s.scalars(select(InterviewScore).where(InterviewScore.applicant_id == a.id,
                                                        InterviewScore.rating.is_not(None))).all()
            r["Interview mean (1–5)"] = round(sum(x.rating for x in sc) / len(sc), 2) if sc else None
            for k in short:
                r[common.RANK_LABEL[k]] = list(ranks.values()).count(k)
            for u in interviewers:
                r[u.initials or u.email[:3]] = short.get(ranks.get(u.id), "–")
            rows.append(r)
        df = pd.DataFrame(rows).sort_values(["Rank high", "Interview mean (1–5)"], ascending=False, na_position="last")
        st.dataframe(df.drop(columns=["Flags", "Concerns"]), hide_index=True, width="stretch")
        st.caption("H = rank high, M = rank middle, L = rank low, DNR = do not rank. Columns are interviewers' initials.")

        with st.expander("Mean score by question"):
            qrows = []
            for a in apps:
                row = {"ID": a.code, "Applicant": a.name}
                for q in qs:
                    v = s.scalars(select(InterviewScore.rating).where(InterviewScore.applicant_id == a.id,
                                                                      InterviewScore.question_id == q.id,
                                                                      InterviewScore.rating.is_not(None))).all()
                    row[q.title or f"Q{q.position + 1}"] = round(sum(v) / len(v), 1) if v else None
                qrows.append(row)
            st.dataframe(pd.DataFrame(qrows), hide_index=True, width="stretch")
        st.download_button("Download results (CSV)", df.to_csv(index=False).encode(), f"{c.label} interview results.csv")
