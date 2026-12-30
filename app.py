import csv
import hashlib
import io
import os
import re
from html import escape
from pathlib import Path

import streamlit as st

from src.auditor import audit
from src.ingest import parse
from src.schemas import ConflictItem

st.set_page_config(page_title="PolicyLens | Conflict auditor", layout="wide")
st.html(Path("style.css"))
sample_label = "Sample audit"
st.html(
    """<div class="mast"><strong>PolicyLens</strong><span>Review workspace</span><small>Policy governance</small></div>"""
)
title, mode = st.columns([1.75, 1], vertical_alignment="center")
title.html(
    '<div class="headline">Policy conflict auditor</div><div class="sub">Compare policy clauses, verify citations and review recommended changes.</div>'
)
sample = (
    mode.segmented_control(
        "Document source",
        [sample_label, "Upload policies"],
        default=sample_label,
        label_visibility="collapsed",
        width="stretch",
        selection_mode="single",
        required=True,
    )
    == sample_label
)
ready = bool(os.getenv("OPENAI_API_KEY"))
if sample:
    docs = [
        parse(name, Path("data", name).read_bytes())
        for name in ("demo-a.md", "demo-b.md")
    ]
    key = "demo"
    st.html(
        '<div class="docs">'
        + "".join(
            f'<div class="file"><b>{letter}</b><div><strong>{d[0].source.doc_name}</strong> <span>{role}</span><br><small>Version {d[0].source.version} &nbsp; · &nbsp; Effective {d[0].source.effective_date} &nbsp; · &nbsp; {len(d)} clauses</small></div></div>'
            for letter, role, d in zip("AB", ["Baseline", "Comparison"], docs)
        )
        + "</div>"
    )
else:
    if not ready:
        st.warning(
            "Live audits are unavailable. Set OPENAI_API_KEY in the service environment to enable analysis."
        )
    st.caption(
        "PDF or Markdown · 10 MB per file. Running an audit sends extracted text to OpenAI. Use approved policies only."
    )
    files = [
        c.file_uploader(title, type=["md", "pdf"])
        for c, title in zip(
            st.columns(2), ["Policy A · Baseline", "Policy B · Comparison"]
        )
    ]
    key = hashlib.sha256(
        repr([(f.name, f.getvalue()) for f in files if f]).encode()
    ).hexdigest()
if st.session_state.get("key") != key:
    st.session_state.pop("report", None)
    st.session_state.pop("severity", None)
    st.session_state.key = key
    if sample:
        st.session_state.report = audit(*docs)
note, run = st.columns([3, 1], vertical_alignment="center")
note.caption(
    "Sample audit uses offline rules. No OpenAI requests are made."
    if sample
    else "Choose two policies with distinct filenames or versions."
)
if run.button(
    "Run Audit",
    icon=":material/play_arrow:",
    type="primary",
    width="stretch",
    disabled=not sample and (not ready or not all(files)),
):
    st.session_state.pop("report", None)
    try:
        client = None
        if not sample:
            from openai import OpenAI

            if not os.getenv("OPENAI_API_KEY"):
                st.error("Configure OPENAI_API_KEY in the hosting environment.")
                st.stop()
            docs = [parse(f.name, f.getvalue()) for f in files]
            if (
                docs[0][0].source.doc_name == docs[1][0].source.doc_name
                and docs[0][0].source.version == docs[1][0].source.version
            ):
                st.error("Use distinct file names or versions.")
                st.stop()
            client = OpenAI()
        with st.spinner("Comparing clauses and checking citations…"):
            st.session_state.report = audit(*docs, client=client)
    except Exception:  # noqa: BLE001 - avoid exposing provider or document details
        st.error(
            "Audit incomplete. Check document text, API access and citation validity."
        )


def highlight(text):
    return re.sub(
        r"\b(?:must not|must|\d{4}-\d\d-\d\d)\b",
        r"<mark>\g<0></mark>",
        escape(text),
        flags=re.IGNORECASE,
    )


if "report" in st.session_state:
    r = st.session_state.report
    n = len(r.conflicts)
    st.html(
        f'<div class="summary"><strong>Audit findings <em>{n}</em></strong><span>{r.comparisons} clause pairs reviewed</span></div>'
    )
    a, b, c = st.columns([4, 1, 1], vertical_alignment="center")
    levels = ["All", "High", "Medium", "Low"]
    labels = {
        l: f"{l}  {sum(l == 'All' or i.severity == l.upper() for i in r.conflicts)}"
        for l in levels
    }
    level = a.pills(
        "Severity",
        levels,
        default="All",
        format_func=labels.get,
        key="severity",
        label_visibility="collapsed",
        required=True,
    )
    b.download_button(
        "JSON",
        r.model_dump_json(indent=2),
        "audit.json",
        "application/json",
        icon=":material/download:",
        width="stretch",
        help="Download all findings",
    )
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(ConflictItem.model_fields)
    for item in r.conflicts:
        writer.writerow(
            [
                "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in map(str, item.model_dump().values())
            ]
        )
    c.download_button(
        "CSV",
        buf.getvalue(),
        "audit.csv",
        "text/csv",
        icon=":material/download:",
        width="stretch",
        help="Download all findings",
    )
    titles = {
        "DIRECT": "Direct contradiction",
        "TEMPORAL": "Conflicting dates or deadlines",
        "SCOPE": "Scope mismatch",
        "AMBIGUITY": "Ambiguous requirements",
    }
    count = 0
    for number, i in enumerate(r.conflicts, 1):
        if level != "All" and level.upper() != i.severity:
            continue
        count += 1
        quotes = "".join(
            f'<div class="quote"><div><b>{letter}</b> {escape(s.doc_name)} &nbsp; / &nbsp; {escape(s.section_id)} &nbsp; · &nbsp; p. {s.page}</div><p>{highlight(q)}</p></div>'
            for letter, s, q in zip(
                "AB", [i.source_a, i.source_b], [i.clause_a, i.clause_b]
            )
        )
        st.html(f"""<article class="finding"><div class="topic"><small>#{number:02}</small>{titles[i.conflict_type]}<span class="{i.severity}">● &nbsp;{i.severity.title()} severity</span></div>
        <div class="reason">{escape(i.explanation)}</div><div class="quotes">{quotes}</div>
        <div class="fix"><strong>Recommended action</strong> {escape(i.recommended_resolution)}</div></article>""")
    if not count:
        st.info(
            "No findings match this severity. Select All to see the full report."
            if n
            else "No conflicts detected in the retrieved pairs."
        )
    st.caption(
        "Highlights mark obligation terms and ISO dates. Exports include all findings. Confirm recommendations with the policy owner."
    )
