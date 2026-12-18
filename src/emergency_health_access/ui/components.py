"""Reusable presentation components for the redesigned pages.

Each helper renders values it is given. None of them loads data or calls a backend.
"""
from html import escape

import streamlit as st


def _html(markup):
    # Markdown, not st.html, so the order of the pages' own st.html blocks is unchanged.
    st.markdown(markup, unsafe_allow_html=True)


def intro(text):
    """One-line page description shown under the page title."""
    _html(f'<div class="eha-intro">{escape(text)}</div>')


def badges(items):
    """Render (label, tone) pairs; tone is neutral, brand, success, warning, danger or info."""
    if items:
        _html("".join(f'<span class="eha-badge {tone}">{escape(str(label))}</span>'
                      for label, tone in items))


def highlight(eyebrow, title, body):
    _html(f'<div class="eha-highlight"><div class="eha-eyebrow">{escape(eyebrow)}</div>'
          f'<h3>{escape(title)}</h3><p>{escape(body)}</p></div>')


def card(title, body, *, step=None):
    marker = f'<div class="eha-step">{escape(str(step))}</div>' if step is not None else ""
    _html(f'<div class="eha-card">{marker}<h4>{escape(title)}</h4><p>{escape(body)}</p></div>')


def card_grid(cards, *, columns=3, numbered=False):
    """Lay out (title, body) cards in rows of ``columns``."""
    for start in range(0, len(cards), columns):
        for offset, (column, (title, body)) in enumerate(zip(st.columns(columns), cards[start:start + columns])):
            with column:
                card(title, body, step=start + offset + 1 if numbered else None)


def metrics(items, *, columns=None):
    """Render (label, value, help) tuples as metric cards."""
    if not items:
        return
    for column, (label, value, help_text) in zip(st.columns(columns or len(items)), items):
        column.metric(label, value, help=help_text)


def empty(title, body):
    _html(f'<div class="eha-empty"><strong>{escape(title)}</strong>{escape(body)}</div>')


def fmt(value, digits=3):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)
