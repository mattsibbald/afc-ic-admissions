"""File reviewer pages: review workspace and my Yes / Maybe / No lists."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from sqlalchemy import select

from core.db import Cycle, Vote, session_scope
from views import common


def _cycle(s):
    c = s.get(Cycle, st.session_state.get("cycle_id"))
    if c is None:
        st.info("You have no active cycle.")
        st.stop()
    return c


def _my_votes(s, c, me):
    ids = [a.id for a in c.applicants]
    rows = s.scalars(select(Vote).where(Vote.user_id == me.id, Vote.applicant_id.in_(ids))).all() if ids else []
    return {v.applicant_id: v.vote for v in rows}


def page_review():
    me = st.session_state["user"]
    with session_scope() as s:
        c = _cycle(s)
        apps = list(c.applicants)
        if not apps:
            st.info("No applicants have been added to this cycle yet.")
            return
        mv = _my_votes(s, c, me)
        rows = []
        for a in apps:
            r = common.base_row(a, c)
            r["My score"] = common.weighted(c.rubric_domains, common.reviewer_ratings(s, a, me.id))
            r["My decision"] = common.VOTE_LABEL.get(mv.get(a.id), "—")
            rows.append(r)
        a = common.applicant_picker("rev", apps, pd.DataFrame(rows))
        left, right = st.columns([1.1, 1], gap="medium")
        with left:
            common.pdf_panel(s, a, False, me.email, "rev")
        with right:
            common.vote_widget(s, a, c, me, "rev")
            t1, t2, t3 = st.tabs(["Scores & flags", "Eligibility", "Comments"])
            with t1:
                common.ai_scores_panel(s, a, c, False, me.email, "rev")
                common.my_scores_panel(s, a, c, me, "rev")
                st.markdown("**Red flags and concerns**")
                common.flags_panel(s, a, False, me.email, "rev")
            with t2:
                common.eligibility_panel(s, a, c, False, me.email, "rev")
            with t3:
                st.caption("You see the program's comments and your own. Other reviewers' comments stay hidden "
                           "so reviews remain independent.")
                common.comments_panel(s, a, me, "reviewer", "rev")


def page_lists():
    me = st.session_state["user"]
    with session_scope() as s:
        c = _cycle(s)
        apps = list(c.applicants)
        mv = _my_votes(s, c, me)
        counts = {k: sum(1 for v in mv.values() if v == k) for k in ("yes", "maybe", "no")}
        none = len(apps) - len(mv)
        caps = {"yes": c.max_yes, "maybe": c.max_maybe}
        cols = st.columns(4)
        cols[0].metric("Yes", f"{counts['yes']} / {c.max_yes}")
        cols[1].metric("Maybe", f"{counts['maybe']} / {c.max_maybe}")
        cols[2].metric("No", counts["no"])
        cols[3].metric("Not yet decided", none)

        labels = {"yes": f"Yes ({counts['yes']}/{c.max_yes})", "maybe": f"Maybe ({counts['maybe']}/{c.max_maybe})",
                  "no": f"No ({counts['no']})", None: f"Not yet decided ({none})"}
        tabs = st.tabs(list(labels.values()))
        for tab, key in zip(tabs, labels):
            with tab:
                sub = [a for a in apps if mv.get(a.id) == key]
                if not sub:
                    st.caption("Empty.")
                    continue
                h = st.columns([4, 1.2, 1.2, 4, 1.4])
                for col, t in zip(h, ["Applicant", "AI score", "My score", "Decision", ""]):
                    col.markdown(f"<span class='muted'>{t}</span>", unsafe_allow_html=True)
                for a in sub:
                    r = common.base_row(a, c)
                    cols = st.columns([4, 1.2, 1.2, 4, 1.4], vertical_alignment="center")
                    fl = f" · ⚑ {r['Flags']}" if r["Flags"] else ""
                    cols[0].markdown(f"**{a.code}** · {a.name}<span class='muted'>{fl}</span>", unsafe_allow_html=True)
                    cols[1].markdown(f"{r['AI score']:g}" if r["AI score"] is not None else "—")
                    mine = common.weighted(c.rubric_domains, common.reviewer_ratings(s, a, me.id))
                    cols[2].markdown(f"{mine:g}" if mine is not None else "—")
                    new = cols[3].segmented_control("Decision", ["yes", "maybe", "no"], default=key,
                                                    format_func=common.VOTE_LABEL.get, label_visibility="collapsed",
                                                    key=f"lst_{a.id}_{key}")
                    if new != key:
                        err = common.set_vote(s, a, c, me, new)
                        if err:
                            st.error(err)
                        else:
                            st.rerun()
                    if cols[4].button("Open", key=f"open_{a.id}_{key}", width="stretch"):
                        st.session_state["rev_aid"] = a.id
                        st.switch_page(st.session_state["pages"]["rev_review"])
                st.caption("Click a decision to move an applicant between lists. Click the highlighted decision again to clear it.")


def _force(s, a, me, v):
    ex = s.scalar(select(Vote).where(Vote.applicant_id == a.id, Vote.user_id == me.id))
    if ex:
        ex.vote = v
    else:
        s.add(Vote(applicant_id=a.id, user_id=me.id, vote=v))
