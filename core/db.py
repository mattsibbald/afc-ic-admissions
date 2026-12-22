"""Database models and session helpers.

Uses SQLAlchemy so the same code runs on SQLite (local testing) or PostgreSQL
(production). Set DATABASE_URL in Streamlit secrets; defaults to a local SQLite file.
"""
from __future__ import annotations

import datetime as dt
import json
from contextlib import contextmanager

import streamlit as st
from sqlalchemy import (Boolean, DateTime, ForeignKey, Integer, LargeBinary, String, Text,
                        UniqueConstraint, create_engine, select)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


def now():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class JSONText(Text):
    """Plain Text column; helpers below (de)serialise JSON."""


def jload(s, default):
    if not s:
        return default
    try:
        return json.loads(s)
    except Exception:
        return default


def jdump(v):
    return json.dumps(v, ensure_ascii=False)


# ---------------------------------------------------------------- people
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    initials: Mapped[str] = mapped_column(String(8), default="")
    # "" (committee only), "administrator" or "director"
    admin_role: Mapped[str] = mapped_column(String(20), default="")
    invited_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    last_login: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    @property
    def is_admin(self) -> bool:
        return self.admin_role in ("administrator", "director") and self.active

    @property
    def label(self) -> str:
        return self.name or self.email


# ---------------------------------------------------------------- cycles
class Cycle(Base):
    __tablename__ = "cycles"
    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(120), unique=True)
    max_yes: Mapped[int] = mapped_column(Integer, default=10)
    max_maybe: Mapped[int] = mapped_column(Integer, default=5)
    eligibility_criteria: Mapped[str] = mapped_column(Text, default="[]")   # [{id, text}]
    rubric: Mapped[str] = mapped_column(Text, default="[]")                 # [{id,name,weight,a1,a3,a5,evidence}]
    rubric_source: Mapped[str] = mapped_column(String(255), default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    created_by: Mapped[str] = mapped_column(String(255), default="")

    members = relationship("CycleMember", back_populates="cycle", cascade="all, delete-orphan")
    applicants = relationship("Applicant", back_populates="cycle", cascade="all, delete-orphan",
                              order_by="Applicant.code")
    questions = relationship("InterviewQuestion", back_populates="cycle", cascade="all, delete-orphan",
                             order_by="InterviewQuestion.position")

    @property
    def criteria(self) -> list[dict]:
        return jload(self.eligibility_criteria, [])

    @property
    def rubric_domains(self) -> list[dict]:
        return jload(self.rubric, [])


class CycleMember(Base):
    __tablename__ = "cycle_members"
    __table_args__ = (UniqueConstraint("cycle_id", "user_id", "role"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("cycles.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20))  # reviewer | interviewer
    cycle = relationship("Cycle", back_populates="members")
    user = relationship("User")


# ---------------------------------------------------------------- applicants
class Applicant(Base):
    __tablename__ = "applicants"
    __table_args__ = (UniqueConstraint("cycle_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("cycles.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(20))          # e.g. A-001
    name: Mapped[str] = mapped_column(String(200))
    selected_for_interview: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)

    # AI eligibility
    elig_ai: Mapped[str] = mapped_column(Text, default="")            # JSON
    elig_ai_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    elig_override: Mapped[str] = mapped_column(String(20), default="")  # "", eligible, not_eligible
    elig_override_note: Mapped[str] = mapped_column(Text, default="")
    elig_override_by: Mapped[str] = mapped_column(String(255), default="")

    # AI rubric scoring
    score_ai: Mapped[str] = mapped_column(Text, default="")           # JSON
    score_ai_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    score_overrides: Mapped[str] = mapped_column(Text, default="{}")  # {domain_id: rating}
    score_override_by: Mapped[str] = mapped_column(String(255), default="")
    flags_override: Mapped[str] = mapped_column(Text, default="")     # JSON list or "" (use AI)

    cycle = relationship("Cycle", back_populates="applicants")
    files = relationship("ApplicantFile", back_populates="applicant", cascade="all, delete-orphan",
                         order_by="ApplicantFile.uploaded_at")

    @property
    def elig(self) -> dict:
        return jload(self.elig_ai, {})

    @property
    def score(self) -> dict:
        return jload(self.score_ai, {})

    @property
    def overrides(self) -> dict:
        return jload(self.score_overrides, {})

    def eligibility_status(self) -> str:
        if self.elig_override:
            return self.elig_override
        return self.elig.get("overall", "") or ""

    def flags(self) -> list[dict]:
        if self.flags_override:
            return jload(self.flags_override, [])
        return self.score.get("flags", [])


class ApplicantFile(Base):
    __tablename__ = "applicant_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(255))
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)  # loaded only when a PDF is opened
    text: Mapped[str] = mapped_column(Text, default="")
    pages: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by: Mapped[str] = mapped_column(String(255), default="")
    uploaded_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    applicant = relationship("Applicant", back_populates="files")


# ---------------------------------------------------------------- committee input
class ReviewerScore(Base):
    __tablename__ = "reviewer_scores"
    __table_args__ = (UniqueConstraint("applicant_id", "user_id", "domain_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    domain_id: Mapped[str] = mapped_column(String(40))
    rating: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, onupdate=now)


class Vote(Base):
    __tablename__ = "votes"
    __table_args__ = (UniqueConstraint("applicant_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    vote: Mapped[str] = mapped_column(String(10))  # yes | maybe | no
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, onupdate=now)
    user = relationship("User")


class Comment(Base):
    __tablename__ = "comments"
    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id", ondelete="CASCADE"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    author_role: Mapped[str] = mapped_column(String(20))  # admin | reviewer | interviewer
    stage: Mapped[str] = mapped_column(String(20), default="file")  # file | interview
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class InterviewQuestion(Base):
    __tablename__ = "interview_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("cycles.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(String(200), default="")
    text: Mapped[str] = mapped_column(Text)
    domain: Mapped[str] = mapped_column(String(200), default="")
    details: Mapped[str] = mapped_column(Text, default="")  # probes, look-fors, anchors
    minutes: Mapped[int] = mapped_column(Integer, default=4)
    cycle = relationship("Cycle", back_populates="questions")


class InterviewScore(Base):
    __tablename__ = "interview_scores"
    __table_args__ = (UniqueConstraint("applicant_id", "user_id", "question_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("interview_questions.id", ondelete="CASCADE"))
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, onupdate=now)


class InterviewRank(Base):
    __tablename__ = "interview_ranks"
    __table_args__ = (UniqueConstraint("applicant_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    rank: Mapped[str] = mapped_column(String(20))  # high | middle | low | do_not_rank
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, onupdate=now)
    user = relationship("User")


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime, default=now)
    actor: Mapped[str] = mapped_column(String(255))
    action: Mapped[str] = mapped_column(String(80))
    detail: Mapped[str] = mapped_column(Text, default="")


# ---------------------------------------------------------------- engine
def _db_url() -> str:
    try:
        url = str(st.secrets.get("DATABASE_URL", "") or "").strip()
    except Exception:
        url = ""
    if not url:
        return "sqlite:///afc_admissions.db"
    # Accept the address exactly as Supabase/Neon give it: use the installed psycopg 3 driver.
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


@st.cache_resource
def get_engine(url: str | None = None):
    url = url or _db_url()
    kw = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kw["connect_args"] = {"check_same_thread": False}
    eng = create_engine(url, **kw)
    Base.metadata.create_all(eng)
    return eng


def Session():
    return sessionmaker(bind=get_engine(), expire_on_commit=False)()


@contextmanager
def session_scope():
    s = Session()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    except BaseException:  # st.rerun() / st.stop(): keep work done so far
        s.commit()
        raise
    finally:
        s.close()


def audit(s, actor: str, action: str, detail: str = ""):
    s.add(AuditLog(actor=actor, action=action, detail=detail[:2000]))


def next_code(s, cycle_id: int) -> str:
    codes = s.scalars(select(Applicant.code).where(Applicant.cycle_id == cycle_id)).all()
    n = 0
    for c in codes:
        try:
            n = max(n, int(c.split("-")[-1]))
        except ValueError:
            pass
    return f"A-{n + 1:03d}"
