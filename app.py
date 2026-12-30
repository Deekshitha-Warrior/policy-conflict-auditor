import csv
import hashlib
import io
import os

import streamlit as st

from src.auditor import audit
from src.ingest import load, parse

st.set_page_config(page_title="Policy Conflict Auditor", layout="wide")
st.markdown(
    """<style>.block-container{max-width:1100px;padding-top:3rem}
h1{letter-spacing:-1.6px} h3{letter-spacing:-.6px}</style>""",
    unsafe_allow_html=True,
)
st.markdown(":green[**POLICY REVIEW   /   01**]")
st.title("Policy Conflict Auditor")
st.write(
    "Compare obligations across two documents and trace each finding to its source."
)
sample = st.toggle("Use sample policies · offline rules", value=True)
if sample:
    docs = load()
    docs = [d for d in docs if d[0].source.doc_name in ("demo-a.md", "demo-b.md")]
    key = "demo"
else:
    st.info(
        "Live audit sends extracted policy text to OpenAI for embedding and comparison. Use approved documents only."
    )
    files = [
        c.file_uploader(title, type=["md", "pdf"])
        for c, title in zip(
            st.columns(2), ["Policy A · baseline", "Policy B · comparison"]
        )
    ]
    key = hashlib.sha256(
        repr([(f.name, f.getvalue()) for f in files if f]).encode()
    ).hexdigest()
if st.session_state.get("key") != key:
    st.session_state.pop("report", None)
    st.session_state.key = key
if st.button("Run Audit", type="primary", disabled=not sample and not all(files)):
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
if "report" in st.session_state:
    r = st.session_state.report
    st.divider()
    a, b, c = st.columns([2, 1, 1])
    a.subheader(f"{len(r.conflicts)} findings")
    a.caption(f"{r.engine} · {r.comparisons} comparisons")
    b.download_button(
        "Download JSON", r.model_dump_json(indent=2), "audit.json", "application/json"
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    from src.schemas import ConflictItem

    writer.writerow(ConflictItem.model_fields)
    for item in r.conflicts:
        writer.writerow(
            [
                "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in map(str, item.model_dump().values())
            ]
        )
    c.download_button("Download CSV", buf.getvalue(), "audit.csv", "text/csv")
    level = st.pills(
        "Severity",
        ["All", "HIGH", "MEDIUM", "LOW"],
        default="All",
        label_visibility="collapsed",
    )
    for i in r.conflicts:
        if level not in (None, "All", i.severity):
            continue
        with st.container(border=True):
            st.markdown(f":red-badge[{i.severity}]  **{i.conflict_type.title()}**")
            for col, s, q in zip(
                st.columns(2), [i.source_a, i.source_b], [i.clause_a, i.clause_b]
            ):
                col.text(f"{s.doc_name}  /  {s.section_id}  /  p. {s.page}")
                col.caption(f"Version {s.version} · Effective {s.effective_date}")
                col.text(q)
            st.text(i.explanation + " " + i.recommended_resolution)
    st.caption(
        "Review findings with the policy owner. A clean result cannot prove consistency."
    )
