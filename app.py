import csv
import hashlib
import io
import os
import re
import secrets
from html import escape
from pathlib import Path

import streamlit as st

from src.auditor import audit
from src.ingest import parse
from src.schemas import ConflictItem

st.set_page_config(page_title="PolicyLens | Conflict auditor", layout="wide")
st.html(Path("style.css"))
sample_label = "Sample audit"
st.html("""
<div class="mast"><strong>PolicyLens</strong><span>Policy review</span><a href="https://github.com/Deekshitha-Warrior/policy-conflict-auditor" target="_blank" rel="noopener">GitHub ↗</a></div>
<section class="hero">
<div class="intro"><div class="eyebrow">DOCUMENT COMPARISON</div>
<h1>Policy conflict auditor</h1>
<div class="deck">Find conflicting rules and deadlines. Compare the original clauses side by side.</div></div>
<div class="scene" aria-hidden="true"><div class="stack"><div class="sheet base"></div><div class="sheet middle"></div><div class="sheet top"><i></i><i></i><i></i><i></i><i></i></div></div><div class="lens"><i></i></div></div>
</section>""")
title, mode = st.columns([1.75, 1], vertical_alignment="center")
title.html('<div class="sourceTitle">Policy documents</div>')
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
    token = os.getenv("AUDIT_ACCESS_CODE", "")
    if not os.getenv("OPENAI_API_KEY") or len(token.strip()) < 16:
        st.session_state.pop("report", None)
        st.session_state.pop("key", None)
        st.info(
            "Private uploads are currently unavailable. Select Sample audit to explore a complete comparison."
        )
        st.stop()
    code = st.text_input(
        "Private audit access code",
        type="password",
        help="Use the access code from the service owner. Never enter an OpenAI API key here.",
    )
    if not secrets.compare_digest(code.encode(), token.encode()):
        st.session_state.pop("report", None)
        st.session_state.pop("key", None)
        if code:
            st.error("Access code not recognized.")
        st.stop()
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
if not sample and all(files):
    try:
        docs = [parse(f.name, f.getvalue()) for f in files]
    except Exception:  # noqa: BLE001 - never display private document content
        st.error(
            "Could not extract text. Check both files and run OCR on scanned pages."
        )
        st.stop()
    if (
        docs[0][0].source.doc_name == docs[1][0].source.doc_name
        and docs[0][0].source.version == docs[1][0].source.version
    ):
        st.error("Use distinct file names or versions.")
        st.stop()
    left, right = map(len, docs)
    pairs = min(left, 3) * right
    st.caption(
        f"Baseline · {left} chunks   /   Comparison · {right} chunks   /   Up to {pairs} AI comparisons plus embeddings"
    )
    if pairs > 60 or left > 100:
        st.warning(
            "This audit exceeds the limit of 100 baseline chunks or 60 comparisons. Select shorter policy sections."
        )
        st.stop()
note, run = st.columns([3, 1], vertical_alignment="center")
note.caption(
    "Sample audit uses offline rules. No OpenAI requests are made."
    if sample
    else "Use two distinct policies. OpenAI usage is billed to the service owner."
)
if run.button(
    "Run Audit",
    icon=":material/play_arrow:",
    type="primary",
    width="stretch",
    disabled=not sample and not all(files),
):
    st.session_state.pop("report", None)
    try:
        with st.spinner("Comparing clauses and checking citations…"):
            if sample:
                st.session_state.report = audit(*docs)
            else:
                from openai import AuthenticationError, OpenAI, RateLimitError

                try:
                    with OpenAI(timeout=45, max_retries=1) as client:
                        st.session_state.report = audit(*docs, client=client)
                except AuthenticationError:
                    st.error(
                        "OpenAI rejected the service credential. Check the Render environment."
                    )
                except RateLimitError:
                    st.error(
                        "OpenAI usage limit reached. Check API quota and billing before retrying."
                    )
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
