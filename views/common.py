"""Shared building blocks: applicant list, PDF panel, eligibility, scores, flags, comments, AI runs."""
from __future__ import annotations

import html
import threading
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import streamlit as st
from sqlalchemy import select

from core import ai, docs, style
from core.db import (Applicant, ApplicantFile, Comment, InterviewRank, ReviewerScore, Vote, audit, jdump, now,
                     session_scope)

NUM_COLS = {"Domain": st.column_config.TextColumn("Domain", width="medium"),
            "Wt": st.column_config.NumberColumn("Wt", width="small", help="Weight"),
            "AI": st.column_config.NumberColumn("AI", width="small")}
VOTE_LABEL = {"yes": "Yes", "maybe": "Maybe", "no": "No"}
RANK_LABEL = {"high": "Rank high", "middle": "Rank middle", "low": "Rank low", "do_not_rank": "Do not rank"}


# ------------------------------------------------------------------ scoring helpers
def weighted(rubric: list[dict], ratings: dict) -> float | None:
    if not rubric or not ratings:
        return None
    tot, have = 0.0, False
    for d in rubric:
        r = ratings.get(d["id"])
        if r:
            tot += float(r) * float(d["weight"]) / 5
            have = True
    return round(tot, 1) if have else None


def ai_ratings(a: Applicant) -> dict:
    """AI ratings with administrator overrides applied."""
    r = {d["id"]: d["rating"] for d in a.score.get("domains", [])}
    r.update({k: int(v) for k, v in a.overrides.items() if v})
    return r


def reviewer_ratings(s, a: Applicant, user_id: int) -> dict:
    rows = s.scalars(select(ReviewerScore).where(ReviewerScore.applicant_id == a.id,
                                                 ReviewerScore.user_id == user_id)).all()
    return {r.domain_id: r.rating for r in rows}


def reviewer_means(s, a: Applicant) -> dict:
    rows = s.scalars(select(ReviewerScore).where(ReviewerScore.applicant_id == a.id)).all()
    by = {}
    for r in rows:
        by.setdefault(r.domain_id, []).append(r.rating)
    return {k: round(sum(v) / len(v), 1) for k, v in by.items()}, len({r.user_id for r in rows})


# ------------------------------------------------------------------ applicant list + navigation
def applicant_picker(key: str, applicants: list[Applicant], df: pd.DataFrame, height: int = 260,
                     actions=None) -> Applicant | None:
    """Selectable table plus previous/next. Returns the chosen applicant.
    actions: optional callable drawn in one slim row just above the table (e.g. run-AI-for-all buttons)."""
    if not applicants:
        st.info("No applicants in this list yet.")
        return None
    ids = [a.id for a in applicants]
    cur_key = f"{key}_aid"
    if st.session_state.get(cur_key) not in ids:
        st.session_state[cur_key] = ids[0]

    with st.expander(f"Applicants ({len(applicants)})", expanded=st.session_state.get(f"{key}_open", True)):
        if actions:
            actions()
        ev = st.dataframe(df, hide_index=True, on_select="rerun", selection_mode=["single-row", "single-cell"],
                          key=f"{key}_tbl", height=min(height, 38 + 35 * len(df)), width="stretch")
        sel = ev.selection if ev and ev.selection else {}
        rows = list(sel.get("rows") or [])  # ticked row, or the row of any clicked cell
        if not rows and sel.get("cells"):
            rows = [sel["cells"][0][0]]
        if rows and rows != st.session_state.get(f"{key}_last"):
            st.session_state[f"{key}_last"] = rows
            st.session_state[cur_key] = ids[rows[0]]

    idx = ids.index(st.session_state[cur_key])
    a = applicants[idx]
    c1, c2, c3 = st.columns([6, 1, 1])
    c1.markdown(f"### {html.escape(a.code)} · {html.escape(a.name)}")
    if c2.button("◀ Previous", key=f"{key}_prev", disabled=idx == 0, width="stretch"):
        st.session_state[cur_key] = ids[idx - 1]
        st.rerun()
    if c3.button("Next ▶", key=f"{key}_next", disabled=idx == len(ids) - 1, width="stretch"):
        st.session_state[cur_key] = ids[idx + 1]
        st.rerun()
    return a


# ------------------------------------------------------------------ PDF panel
_warmed: set[int] = set()
_warm_lock = threading.Lock()


def _file_bytes(fid: int) -> bytes:
    with session_scope() as s2:
        f = s2.get(ApplicantFile, fid)
        return f.data if f else b""


def warm_pdfs(s, cycle_id: int):
    """Render every PDF in the cycle in the background, so clicking an applicant shows it at once."""
    ids = s.scalars(select(ApplicantFile.id).join(Applicant).where(Applicant.cycle_id == cycle_id)
                    .order_by(Applicant.id, ApplicantFile.id)).all()
    with _warm_lock:
        todo = [i for i in ids if i not in _warmed]
        _warmed.update(todo)
    if not todo:
        return

    def job():
        for fid in todo:
            try:
                docs.render_pages(fid, lambda fid=fid: _file_bytes(fid))
            except Exception:
                with _warm_lock:
                    _warmed.discard(fid)

    threading.Thread(target=job, daemon=True).start()


def pdf_panel(s, a: Applicant, can_edit: bool, actor: str, key: str, height: int = 900):
    warm_pdfs(s, a.cycle_id)
    files = a.files
    if not files:
        st.info("No application files uploaded.")
    else:
        names = [f"{f.filename} ({f.pages} p)" for f in files]
        choice = st.radio("File", range(len(files)), format_func=lambda i: names[i], horizontal=True,
                          key=f"{key}_file_{a.id}", label_visibility="collapsed") if len(files) > 1 else 0
        f = files[choice]
        with st.container(height=height, border=True):
            try:
                pages = docs.render_pages(f.id, lambda f=f: f.data)  # file bytes are only fetched on first view
                for i, png in enumerate(pages):
                    st.image(png, width="stretch")
                    st.caption(f"Page {i + 1} of {len(pages)}")
            except Exception as e:
                st.error(f"Could not display this PDF ({e}).")
        if can_edit:
            with st.popover("Delete this file"):
                st.write(f"Delete **{f.filename}**? This cannot be undone.")
                if st.button("Delete file", key=f"{key}_del_{f.id}", type="primary"):
                    audit(s, actor, "delete_file", f"{a.code} {f.filename}")
                    s.delete(f)
                    st.rerun()
    if can_edit:
        up = st.file_uploader("Add PDF files", type=["pdf"], accept_multiple_files=True, key=f"{key}_up_{a.id}")
        if up and st.button("Upload", key=f"{key}_upbtn_{a.id}"):
            for u in up:
                add_file(s, a, u.name, u.getvalue(), actor)
            st.rerun()


def add_file(s, a: Applicant, name: str, data: bytes, actor: str):
    text, pages = docs.pdf_text_and_pages(data)
    s.add(ApplicantFile(applicant_id=a.id, filename=name, data=data, text=text, pages=pages, uploaded_by=actor))
    audit(s, actor, "add_file", f"{a.code} {name}")


def full_text(a: Applicant) -> str:
    return "\n\n".join(f"=== FILE: {f.filename} ===\n{f.text}" for f in a.files)


# ------------------------------------------------------------------ AI runs
def run_ai(s, applicants: list[Applicant], cycle, task: str, actor: str):
    """task: 'elig' or 'score'. Runs calls in parallel, writes results."""
    if task == "elig" and not cycle.criteria:
        st.error("Add eligibility criteria for this cycle first.")
        return
    if task == "score" and not cycle.rubric_domains:
        st.error("Add a rubric for this cycle first.")
        return
    jobs = [(a.id, full_text(a), a.name) for a in applicants if a.files]
    if not jobs:
        st.warning("None of these applicants has an uploaded file yet.")
        return
    if ai.ai_mode() == "openai":
        ai._llm()  # create the client in the main thread
    crit, rub = cycle.criteria, cycle.rubric_domains

    def work(job):
        aid, text, name = job
        try:
            if task == "elig":
                return aid, ai.check_eligibility(text, name, crit), None
            return aid, ai.score_application(text, name, rub), None
        except Exception as e:
            return aid, None, str(e)

    bar = st.progress(0.0, text="Running AI…")
    results, errors = {}, []
    with ThreadPoolExecutor(max_workers=ai.parallel_calls()) as ex:
        for i, (aid, res, err) in enumerate(ex.map(work, jobs)):
            if err:
                errors.append(f"{aid}: {err}")
            else:
                results[aid] = res
            bar.progress((i + 1) / len(jobs), text=f"Running AI… {i + 1}/{len(jobs)}")
    by_id = {a.id: a for a in applicants}
    for aid, res in results.items():
        a = by_id[aid]
        if task == "elig":
            a.elig_ai, a.elig_ai_at = jdump(res), now()
        else:
            a.score_ai, a.score_ai_at = jdump(res), now()
    audit(s, actor, f"ai_{task}", f"{len(results)} applicants")
    bar.empty()
    if errors:
        st.error("Some AI calls failed:\n\n" + "\n\n".join(errors[:5]))
    return len(results)


# ------------------------------------------------------------------ eligibility panel
def eligibility_panel(s, a: Applicant, cycle, can_edit: bool, actor: str, key: str):
    status = a.eligibility_status()
    lab, kind = style.ELIG_LABEL.get(status, style.ELIG_LABEL[""])
    extra = " " + style.pill("Overridden", "role") if a.elig_override else ""
    st.markdown(f"**Eligibility:** {style.pill(lab, kind)}{extra}", unsafe_allow_html=True)
    e = a.elig
    crit = {c["id"]: c["text"] for c in cycle.criteria}
    if e:
        for c in e.get("criteria", []):
            l, k = style.CRIT_LABEL.get(c["status"], ("?", "unk"))
            st.markdown(f"{style.pill(l, k)} {html.escape(crit.get(c['id'], c['id']))}<br>"
                        f"<span class='muted'>{html.escape(c.get('evidence', ''))}</span>", unsafe_allow_html=True)
        st.caption(f"AI ({e.get('engine', '')}) · {a.elig_ai_at:%Y-%m-%d %H:%M} UTC · {e.get('summary', '')}"
                   if a.elig_ai_at else "")
    else:
        st.caption("Not yet screened.")
    if a.elig_override:
        st.caption(f"Override by {a.elig_override_by}: {a.elig_override_note}")
    if can_edit:
        c1, c2 = st.columns(2)
        if c1.button("Refresh AI eligibility", key=f"{key}_er_{a.id}", width="stretch"):
            run_ai(s, [a], cycle, "elig", actor)
            st.rerun()
        with c2.popover("Override", width="stretch"):
            opts = ["", "eligible", "not_eligible"]
            val = st.selectbox("Eligibility decision", opts, index=opts.index(a.elig_override or ""),
                               format_func=lambda x: {"": "Use AI result", "eligible": "Eligible",
                                                      "not_eligible": "Not eligible"}[x], key=f"{key}_eo_{a.id}")
            note = st.text_input("Reason", value=a.elig_override_note, key=f"{key}_en_{a.id}")
            if st.button("Save override", key=f"{key}_es_{a.id}", type="primary"):
                a.elig_override, a.elig_override_note, a.elig_override_by = val, note, actor
                audit(s, actor, "elig_override", f"{a.code} -> {val or 'AI'}: {note}")
                st.rerun()


# ------------------------------------------------------------------ flags panel
def flags_panel(s, a: Applicant, can_edit: bool, actor: str, key: str):
    flags = a.flags()
    if a.flags_override:
        st.markdown(style.pill("Edited by program", "role"), unsafe_allow_html=True)
    if not flags:
        st.caption("No red flags or concerns." if a.score_ai else "Not yet scored.")
    for f in flags:
        cls = "flag" if f.get("severity") == "red_flag" else "flag concern"
        lab = "Red flag" if f.get("severity") == "red_flag" else "Concern"
        ev = f"<br><span class='muted'>{html.escape(f.get('evidence', ''))}</span>" if f.get("evidence") else ""
        st.markdown(f"<div class='{cls}'><b>{lab}:</b> {html.escape(f.get('text', ''))}{ev}</div>",
                    unsafe_allow_html=True)
    if can_edit and (a.score_ai or a.flags_override):
        with st.popover("Edit red flags and concerns"):
            df = pd.DataFrame(flags or [], columns=["severity", "text", "evidence"])
            ed = st.data_editor(df, num_rows="dynamic", key=f"{key}_fe_{a.id}", width="stretch",
                                column_config={"severity": st.column_config.SelectboxColumn(
                                    "Type", options=["red_flag", "concern"], required=True),
                                    "text": st.column_config.TextColumn("Flag", width="large"),
                                    "evidence": "Evidence"})
            c1, c2 = st.columns(2)
            if c1.button("Save", key=f"{key}_fs_{a.id}", type="primary"):
                rows = [r for r in ed.fillna("").to_dict("records") if str(r["text"]).strip()]
                a.flags_override = jdump(rows)
                audit(s, actor, "flags_override", a.code)
                st.rerun()
            if c2.button("Revert to AI", key=f"{key}_fr_{a.id}"):
                a.flags_override = ""
                st.rerun()


# ------------------------------------------------------------------ scores panel
def ai_scores_panel(s, a: Applicant, cycle, can_edit: bool, actor: str, key: str, show_reviewers: bool = False):
    rub = cycle.rubric_domains
    if not rub:
        st.info("No rubric set for this cycle.")
        return
    sc = a.score
    ai_by = {d["id"]: d for d in sc.get("domains", [])}
    ov = a.overrides
    means, n_rev = reviewer_means(s, a) if show_reviewers else ({}, 0)
    rows = []
    for d in rub:
        x = ai_by.get(d["id"], {})
        row = {"Domain": d["name"], "Wt": d["weight"], "AI": x.get("rating"),
               "Final": int(ov[d["id"]]) if ov.get(d["id"]) else x.get("rating")}
        if show_reviewers:
            row[f"Reviewers (n={n_rev})"] = means.get(d["id"])
        rows.append(row)
    df = pd.DataFrame(rows)
    total = weighted(rub, ai_ratings(a))
    st.markdown(f"**AI file score:** {total if total is not None else '—'} / 100"
                + ("  ·  " + style.pill("Overrides applied", "role") if ov else ""), unsafe_allow_html=True)
    if can_edit and sc:
        ed = st.data_editor(df, hide_index=True, key=f"{key}_sc_{a.id}", width="stretch", disabled=["Domain", "Wt", "AI"],
                            column_config={**NUM_COLS, "Final": st.column_config.NumberColumn(
                                "Override", min_value=1, max_value=5, step=1, width="small")})
        if st.button("Save score overrides", key=f"{key}_scs_{a.id}"):
            new = {}
            for d, (_, r) in zip(rub, ed.iterrows()):
                aiv = ai_by.get(d["id"], {}).get("rating")
                if pd.notna(r["Final"]) and int(r["Final"]) != aiv:
                    new[d["id"]] = int(r["Final"])
            a.score_overrides, a.score_override_by = jdump(new), actor
            audit(s, actor, "score_override", f"{a.code} {new}")
            st.rerun()
    else:
        st.dataframe(df, hide_index=True, width="stretch", column_config=NUM_COLS)
    if sc:
        with st.expander("AI rationale and evidence"):
            for d in rub:
                x = ai_by.get(d["id"])
                if not x:
                    continue
                warn = " ⚠ limited evidence in file" if x.get("insufficient_evidence") else ""
                st.markdown(f"**{html.escape(d['name'])} — {x['rating']}/5**{warn}  \n{html.escape(x.get('rationale', ''))}"
                            + (f"  \n<span class='muted'>“{html.escape(x.get('evidence', ''))}”</span>"
                               if x.get("evidence") else ""), unsafe_allow_html=True)
            st.caption(f"{sc.get('summary', '')}  ·  AI ({sc.get('engine', '')}) "
                       f"{a.score_ai_at:%Y-%m-%d %H:%M} UTC" if a.score_ai_at else "")
    if can_edit:
        if st.button("Refresh AI scores and flags", key=f"{key}_sr_{a.id}"):
            run_ai(s, [a], cycle, "score", actor)
            st.rerun()


def my_scores_panel(s, a: Applicant, cycle, user, key: str):
    rub = cycle.rubric_domains
    if not rub:
        return
    mine = reviewer_ratings(s, a, user.id)
    ai_r = ai_ratings(a)
    st.markdown("**My scores** <span class='muted'>(only you can change these; AI score shown for reference)</span>",
                unsafe_allow_html=True)
    df = pd.DataFrame([{"Domain": d["name"], "Wt": d["weight"], "AI": ai_r.get(d["id"]),
                        "Mine": mine.get(d["id"])} for d in rub])
    ed = st.data_editor(df, hide_index=True, key=f"{key}_my_{a.id}", width="stretch", disabled=["Domain", "Wt", "AI"],
                        column_config={**NUM_COLS, "Mine": st.column_config.NumberColumn(
                            "Mine (1–5)", min_value=1, max_value=5, step=1, width="small")})
    c1, c2 = st.columns([1, 1])
    if c1.button("Save my scores", key=f"{key}_mys_{a.id}", type="primary", width="stretch"):
        for d, (_, r) in zip(rub, ed.iterrows()):
            ex = s.scalar(select(ReviewerScore).where(ReviewerScore.applicant_id == a.id,
                                                      ReviewerScore.user_id == user.id,
                                                      ReviewerScore.domain_id == d["id"]))
            if pd.isna(r["Mine"]):
                if ex:
                    s.delete(ex)
            elif ex:
                ex.rating = int(r["Mine"])
            else:
                s.add(ReviewerScore(applicant_id=a.id, user_id=user.id, domain_id=d["id"], rating=int(r["Mine"])))
        st.toast("Scores saved")
        st.rerun()
    if c2.button("Copy AI scores to mine", key=f"{key}_myc_{a.id}", width="stretch"):
        for d in rub:
            if ai_r.get(d["id"]) and d["id"] not in mine:
                s.add(ReviewerScore(applicant_id=a.id, user_id=user.id, domain_id=d["id"], rating=int(ai_r[d["id"]])))
        st.rerun()
    t = weighted(rub, mine)
    st.caption(f"My weighted score: {t if t is not None else '—'} / 100")


# ------------------------------------------------------------------ votes
def vote_counts(s, cycle, user_id: int) -> dict:
    ids = [a.id for a in cycle.applicants]
    rows = s.scalars(select(Vote).where(Vote.user_id == user_id, Vote.applicant_id.in_(ids))).all() if ids else []
    c = {"yes": 0, "maybe": 0, "no": 0}
    for v in rows:
        c[v.vote] = c.get(v.vote, 0) + 1
    return c


def set_vote(s, a: Applicant, cycle, user, vote: str | None) -> str | None:
    """Returns an error message if the cap would be exceeded."""
    ex = s.scalar(select(Vote).where(Vote.applicant_id == a.id, Vote.user_id == user.id))
    if vote in ("yes", "maybe") and (not ex or ex.vote != vote):
        cap = cycle.max_yes if vote == "yes" else cycle.max_maybe
        if vote_counts(s, cycle, user.id)[vote] >= cap:
            return f"You already have {cap} '{VOTE_LABEL[vote]}' selections, the maximum for this cycle. Change one first."
    if vote is None:
        if ex:
            s.delete(ex)
    elif ex:
        ex.vote = vote
    else:
        s.add(Vote(applicant_id=a.id, user_id=user.id, vote=vote))
    return None


def vote_widget(s, a: Applicant, cycle, user, key: str):
    ex = s.scalar(select(Vote).where(Vote.applicant_id == a.id, Vote.user_id == user.id))
    cur = ex.vote if ex else None
    c = vote_counts(s, cycle, user.id)
    st.markdown(f"**Interview?** <span class='muted'>Yes {c['yes']}/{cycle.max_yes} · Maybe {c['maybe']}/{cycle.max_maybe}"
                f" · No {c['no']}</span>", unsafe_allow_html=True)
    opts = [None, "yes", "maybe", "no"]
    choice = st.segmented_control("Interview?", opts[1:], default=cur, key=f"{key}_v_{a.id}_{cur}",
                                  format_func=lambda x: VOTE_LABEL[x], label_visibility="collapsed")
    if choice != cur:
        err = set_vote(s, a, cycle, user, choice)
        if err:
            st.error(err)
        else:
            st.rerun()


# ------------------------------------------------------------------ comments
def comments_panel(s, a: Applicant, viewer, viewer_role: str, key: str, stage: str = "file"):
    """viewer_role: admin (sees all), reviewer (AI, program and own), interviewer (all)."""
    rows = s.scalars(select(Comment).where(Comment.applicant_id == a.id).order_by(Comment.created_at)).all()
    if viewer_role == "reviewer":
        rows = [c for c in rows if c.author_role == "admin" or c.user_id == viewer.id]
    who_lab = {"admin": "Program", "reviewer": "File reviewer", "interviewer": "Interviewer"}
    if not rows:
        st.caption("No comments yet.")
    for c in rows:
        name = c.user.label if c.user else "—"
        st.markdown(f"<div class='cmt'><div class='who'>{html.escape(name)} · {who_lab.get(c.author_role, '')}"
                    f" · {c.created_at:%Y-%m-%d %H:%M}</div>{html.escape(c.text)}</div>", unsafe_allow_html=True)
        if c.user_id == viewer.id:
            if st.button("Delete", key=f"{key}_cd_{c.id}"):
                s.delete(c)
                st.rerun()
    with st.form(f"{key}_cf_{a.id}", clear_on_submit=True, border=False):
        txt = st.text_area("Add a comment", height=80)
        if st.form_submit_button("Post comment") and txt.strip():
            s.add(Comment(applicant_id=a.id, user_id=viewer.id, author_role=viewer_role, stage=stage, text=txt.strip()))
            st.rerun()


# ------------------------------------------------------------------ table rows
def base_row(a: Applicant, cycle) -> dict:
    lab = style.ELIG_LABEL.get(a.eligibility_status(), style.ELIG_LABEL[""])[0]
    fl = a.flags()
    return {"ID": a.code, "Applicant": a.name, "Eligibility": lab,
            "AI score": weighted(cycle.rubric_domains, ai_ratings(a)),
            "Flags": sum(f.get("severity") == "red_flag" for f in fl),
            "Concerns": sum(f.get("severity") == "concern" for f in fl)}


def ranks_for(s, a: Applicant) -> list[InterviewRank]:
    return s.scalars(select(InterviewRank).where(InterviewRank.applicant_id == a.id)).all()
