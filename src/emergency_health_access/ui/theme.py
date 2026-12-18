"""Shared visual styling: CSS on top of .streamlit/config.toml.

Only presentation lives here. Pages keep their own data loading and backend calls.
"""
import streamlit as st

TOKENS = {
    "canvas": "#F6F8FB", "surface": "#FFFFFF", "subtle": "#EEF3F8", "sidebar": "#0F2A43",
    "text": "#14212E", "muted": "#526070", "border": "#DCE3EA",
    "brand": "#0E7C86", "brand_hover": "#0A636B", "brand_soft": "#E2F3F4",
    "success": "#1E8E5A", "warning": "#B7791F", "danger": "#C2410C", "info": "#2563EB",
}

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+Arabic:wght@400;600;700&display=swap');

.block-container {{ padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1320px; }}
h1 {{ font-weight: 700; letter-spacing: -0.01em; color: {text}; }}
h2, h3 {{ color: {text}; letter-spacing: -0.005em; }}

/* Sidebar */
section[data-testid="stSidebar"] h1 {{ font-size: 1.15rem; line-height: 1.3; color: #FFFFFF; }}
section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {{ color: #9FB4C7; }}
section[data-testid="stSidebar"] [role="radiogroup"] label {{
    padding: 0.32rem 0.55rem; border-radius: 0.5rem; margin-bottom: 0.1rem; width: 100%;
}}
section[data-testid="stSidebar"] [role="radiogroup"] label:hover {{ background: rgba(255,255,255,0.06); }}
section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {{
    background: rgba(95,208,216,0.16);
}}

/* Cards: bordered containers and metrics */
div[data-testid="stVerticalBlockBorderWrapper"] {{ background: {surface}; }}
div[data-testid="stMetric"] {{
    background: {surface}; border: 1px solid {border}; border-radius: 0.75rem;
    padding: 0.85rem 1rem; box-shadow: 0 1px 2px rgba(20,33,46,0.04);
}}
div[data-testid="stMetricLabel"] p {{ color: {muted}; font-size: 0.82rem; font-weight: 600; }}
div[data-testid="stMetricValue"] {{ font-size: 1.55rem; font-weight: 700; color: {text}; }}

/* Tables, charts and expanders sit on white */
div[data-testid="stDataFrame"], div[data-testid="stVegaLiteChart"] {{
    background: {surface}; border-radius: 0.6rem;
}}
details[data-testid="stExpander"] {{ background: {surface}; border-radius: 0.6rem; }}

/* Buttons */
.stButton button[kind="primary"], .stFormSubmitButton button[kind="primaryFormSubmit"] {{
    font-weight: 600;
}}

/* Components from ui/components.py */
.eha-intro {{ color: {muted}; font-size: 1rem; margin: -0.6rem 0 1.1rem 0; max-width: 62rem; }}
.eha-eyebrow {{
    text-transform: uppercase; letter-spacing: 0.08em; font-size: 0.72rem; font-weight: 700;
    color: {brand}; margin-bottom: 0.1rem;
}}
.eha-badge {{
    display: inline-block; padding: 0.12rem 0.55rem; border-radius: 999px; font-size: 0.76rem;
    font-weight: 600; margin: 0 0.3rem 0.3rem 0; border: 1px solid transparent; white-space: nowrap;
}}
.eha-badge.neutral {{ background: {subtle}; color: {muted}; border-color: {border}; }}
.eha-badge.brand {{ background: {brand_soft}; color: {brand_hover}; }}
.eha-badge.success {{ background: #E3F4EB; color: {success}; }}
.eha-badge.warning {{ background: #FBF0DC; color: {warning}; }}
.eha-badge.danger {{ background: #FCE9E0; color: {danger}; }}
.eha-badge.info {{ background: #E5EDFD; color: {info}; }}
.eha-card {{
    background: {surface}; border: 1px solid {border}; border-radius: 0.75rem;
    padding: 1rem 1.1rem; height: 100%; box-shadow: 0 1px 2px rgba(20,33,46,0.04);
}}
.eha-card h4 {{ margin: 0 0 0.35rem 0; font-size: 1rem; color: {text}; padding: 0; }}
.eha-card p {{ margin: 0; color: {muted}; font-size: 0.9rem; line-height: 1.45; }}
.eha-card .eha-step {{
    display: inline-flex; align-items: center; justify-content: center; width: 1.6rem; height: 1.6rem;
    border-radius: 50%; background: {brand_soft}; color: {brand_hover}; font-weight: 700;
    font-size: 0.85rem; margin-bottom: 0.5rem;
}}
.eha-highlight {{
    background: linear-gradient(135deg, {brand} 0%, #12606B 100%); color: #FFFFFF;
    border-radius: 0.9rem; padding: 1.2rem 1.4rem; margin-bottom: 1rem;
}}
.eha-highlight .eha-eyebrow {{ color: #BDEBEE; }}
.eha-highlight h3 {{ color: #FFFFFF; margin: 0.1rem 0 0.35rem 0; padding: 0; }}
.eha-highlight p {{ color: #E1F4F5; margin: 0; }}
.eha-empty {{
    border: 1px dashed {border}; border-radius: 0.75rem; padding: 1.4rem; text-align: center;
    color: {muted}; background: {surface};
}}
.eha-empty strong {{ color: {text}; display: block; margin-bottom: 0.25rem; }}
/* Arabic typed into any field runs right-to-left automatically. */
input, textarea {{ unicode-bidi: plaintext; }}
[lang="ar"] {{ font-family: 'Noto Sans Arabic', 'Source Sans Pro', sans-serif; }}
.eha-rtl {{ direction: rtl; text-align: right; font-family: 'Noto Sans Arabic', 'Source Sans Pro', sans-serif; }}
</style>
"""


def apply():
    """Inject the shared stylesheet once per script run."""
    st.html(_CSS.format(**TOKENS))
