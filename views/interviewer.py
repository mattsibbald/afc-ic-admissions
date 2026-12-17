"""Interviewer page: candidates selected for interview, question scoring and final rank."""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st
from sqlalchemy import select

from core.db import Cycle, InterviewRank, InterviewScore, session_scope
from views import common

RANKS = ["high", "middle", "low", "do_not_rank"]


def page_interviews():
    me = st.session_state["user"]
    with session_scope() as s:
        c = s.get(Cycle, st.session_state.get("cycle_id"))
        if c is None:
            st.info("You have no active cycle.")
            return
        apps = [a for a in c.applicants if a.selected_for_interview]
        if not apps:
            st.info("No applicants have been selected for interview yet.")
            return
        qs = list(c.questions)
        my_rank = {r.applicant_id: r.rank for r in s.scalars(
            select(InterviewRank).where(InterviewRank.user_id == me.id))}
        my_scores = s.scalars(select(InterviewScore).where(InterviewScore.user_id == me.id,
                                                           InterviewScore.rating.is_not(None))).all()
        done = {}
        for x in my_scores:
            done[x.applicant_id] = done.get(x.applicant_id, 0) + 1
        rows = [{**{k: v for k, v in common.base_row(a, c).items() if k in ("ID", "Applicant", "AI score", "Eligibility")},
                 "Questions scored": f"{done.get(a.id, 0)}/{len(qs)}",
                 "My rank": common.RANK_LABEL.get(my_rank.get(a.id), "—")} for a in apps]
        a = common.applicant_picker("int", apps, pd.DataFrame(rows))
        left, right = st.columns([1, 1.1], gap="medium")
        with left:
            common.pdf_panel(s, a, False, me.email, "int", height=950)
        with right:
            t1, t2, t3 = st.tabs(["Interview", "File review", "Comments"])
            with t1:
                _interview_form(s, a, qs, me, my_rank.get(a.id))
            with t2:
                common.ai_scores_panel(s, a, c, False, me.email, "int", show_reviewers=True)
                st.markdown("**Red flags and concerns**")
                common.flags_panel(s, a, False, me.email, "int")
                st.markdown("---")
                common.eligibility_panel(s, a, c, False, me.email, "int")
            with t3:
                common.comments_panel(s, a, me, "interviewer", "int", stage="interview")


def _interview_form(s, a, qs, me, cur_rank):
    if not qs:
        st.info("The program has not added interview questions yet.")
    existing = {x.question_id: x for x in s.scalars(select(InterviewScore).where(
        InterviewScore.applicant_id == a.id, InterviewScore.user_id == me.id))}
    with st.form(f"iv_{a.id}", border=False):
        vals = {}
        for i, q in enumerate(qs):
            ex = existing.get(q.id)
            with st.container(border=True):
                st.markdown(f"**{i + 1}. {html.escape(q.title or 'Question')}** "
                            f"<span class='muted'>· {q.minutes} min · {html.escape(q.domain or '')}</span>",
                            unsafe_allow_html=True)
                st.markdown(html.escape(q.text))
                if q.details:
                    with st.expander("Probes and what to look for"):
                        st.markdown(html.escape(q.details).replace("\n", "  \n"))
                r = st.radio("Score", [1, 2, 3, 4, 5], horizontal=True, key=f"ivr_{a.id}_{q.id}",
                             index=(ex.rating - 1) if ex and ex.rating else None,
                             captions=["Limited", "", "Solid", "", "Exceptional"])
                n = st.text_input("Notes", ex.note if ex else "", key=f"ivn_{a.id}_{q.id}")
                vals[q.id] = (r, n)
        st.markdown("**Final rank**")
        rk = st.radio("Final rank", RANKS, horizontal=True, label_visibility="collapsed",
                      index=RANKS.index(cur_rank) if cur_rank else None,
                      format_func=lambda x: common.RANK_LABEL[x], key=f"ivrank_{a.id}")
        if st.form_submit_button("Save interview", type="primary"):
            for qid, (r, n) in vals.items():
                ex = existing.get(qid)
                if ex:
                    ex.rating, ex.note = r, n
                elif r or n:
                    s.add(InterviewScore(applicant_id=a.id, user_id=me.id, question_id=qid, rating=r, note=n))
            ex = s.scalar(select(InterviewRank).where(InterviewRank.applicant_id == a.id, InterviewRank.user_id == me.id))
            if rk:
                if ex:
                    ex.rank = rk
                else:
                    s.add(InterviewRank(applicant_id=a.id, user_id=me.id, rank=rk))
            elif ex:
                s.delete(ex)
            st.toast("Interview saved")
            st.rerun()
