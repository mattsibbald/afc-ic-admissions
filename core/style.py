"""McMaster styling: Heritage Maroon and Gold, Poppins, maroon banner with a short gold dash."""
import html

import streamlit as st

MAROON = "#7A003C"
GOLD = "#FDBF57"
GREY = "#5E6A71"

CSS = f"""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700&display=swap');
  html, body, .stApp, .stMarkdown, p, li, label, h1, h2, h3, h4, h5, h6, input, textarea, button, td, th {{
      font-family: 'Poppins', 'Helvetica Neue', Arial, sans-serif !important; }}
  .block-container {{ padding: 1rem 1.6rem 2rem; max-width: 100%; }}
  header[data-testid="stHeader"] {{ height: 2rem; background: transparent; }}
  div[data-testid="stVerticalBlock"] {{ gap: .55rem; }}
  h3 {{ padding: .2rem 0 .1rem !important; }}
  h4, h5 {{ padding: .15rem 0 0 !important; }}
  div[data-testid="stExpander"] details summary {{ padding-top: .35rem; padding-bottom: .35rem; }}
  h2, h3 {{ color: {MAROON}; font-weight: 600; }}

  .mac-banner {{ position: relative; display: flex; align-items: center; justify-content: space-between; gap: 1.5rem;
                 background: {MAROON}; color: #fff; padding: .7rem 1.3rem; margin-bottom: .7rem;
                 border-radius: 2px; overflow: hidden; }}
  .mac-banner::after {{ content: ""; position: absolute; right: -60px; top: -60px; width: 150px; height: 150px;
                        border-radius: 50%; border: 22px solid rgba(253,191,87,.10); }}
  .mac-banner .eyebrow {{ font-size: .7rem; letter-spacing: .12em; text-transform: uppercase; color: {GOLD}; font-weight: 600; }}
  .mac-banner h1 {{ color: #fff; font-size: 1.25rem; line-height: 1.2; margin: .15rem 0 .3rem; padding: 0; font-weight: 600; }}
  .mac-banner .dash {{ width: 46px; height: 4px; background: {GOLD}; border-radius: 2px; }}
  .mac-account {{ position: relative; z-index: 1; text-align: right; font-size: .8rem; color: rgba(255,255,255,.85); }}
  .mac-account a {{ color: {GOLD}; text-decoration: none; font-weight: 500; }}

  .pill {{ display: inline-block; padding: .08rem .55rem; border-radius: 999px; font-size: .74rem; font-weight: 600; }}
  .pill.ok {{ background: #E3F1E6; color: #1E6B34; }}
  .pill.no {{ background: #FBE3E6; color: #9B1B30; }}
  .pill.unk {{ background: #FFF3D6; color: #7A5600; }}
  .pill.role {{ background: #F3E6EC; color: {MAROON}; }}
  .flag {{ border-left: 4px solid #C8102E; background: #FDF1F3; padding: .45rem .7rem; margin: .3rem 0; border-radius: 2px; font-size: .86rem; }}
  .flag.concern {{ border-left-color: {GOLD}; background: #FFF8E8; }}
  .cmt {{ border-left: 3px solid #D9D9D9; padding: .3rem .7rem; margin: .35rem 0; font-size: .86rem; }}
  .cmt .who {{ font-size: .74rem; color: {GREY}; }}
  .muted {{ color: {GREY}; font-size: .82rem; }}
  .stButton>button[kind="primary"] {{ background: {MAROON}; border-color: {MAROON}; }}
  .stButton>button[kind="primary"]:hover {{ background: #5c002d; border-color: #5c002d; }}
  div[data-testid="stTabs"] button[aria-selected="true"] p {{ color: {MAROON}; font-weight: 600; }}
</style>
"""


def apply():
    st.markdown(CSS, unsafe_allow_html=True)


def banner(subtitle: str = "", user_label: str = "", role_label: str = "", logout: bool = True):
    acct = ""
    if user_label:
        out = ' &nbsp;·&nbsp; <a href="/auth/logout" target="_self">Sign out</a>' if logout else ""
        acct = (f'<div class="mac-account">{html.escape(user_label)}<br>'
                f'<span style="color:{GOLD}">{html.escape(role_label)}</span>{out}</div>')
    st.markdown(
        f'<div class="mac-banner"><div style="position:relative;z-index:1">'
        f'<div class="eyebrow">McMaster University · Division of Cardiology</div>'
        f'<h1>AFC Interventional Cardiology Admissions</h1><div class="dash"></div>'
        f'{f"<div style=margin-top:.3rem;font-size:.82rem;color:rgba(255,255,255,.85)>{html.escape(subtitle)}</div>" if subtitle else ""}'
        f'</div>{acct}</div>', unsafe_allow_html=True)


def pill(text: str, kind: str = "unk") -> str:
    return f'<span class="pill {kind}">{html.escape(text)}</span>'


ELIG_LABEL = {"eligible": ("Eligible", "ok"), "not_eligible": ("Not eligible", "no"),
              "unclear": ("Unclear", "unk"), "": ("Not screened", "unk")}
CRIT_LABEL = {"met": ("Met", "ok"), "not_met": ("Not met", "no"), "unclear": ("Unclear", "unk")}
