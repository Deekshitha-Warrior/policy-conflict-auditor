import json
from pathlib import Path
from unittest.mock import Mock

import pymupdf
import pytest

from src.auditor import audit, demo
from src.ingest import parse
from src.schemas import Decision


def pair(a, b):
    return [
        parse(name + ".md", f"## {name}\n{text}".encode())
        for name, text in zip("AB", [a, b])
    ]


def test_metrics():
    gold = set()
    predicted = set()
    for n, (a, b, label) in enumerate(
        json.loads(Path(__file__).with_name("eval_cases.json").read_text())
    ):
        left, right = pair(a, b)
        if label:
            gold.add((n, label))
        for i in audit(left, right).conflicts:
            predicted.add((n, i.conflict_type))
            assert i.source_a == left[0].source and i.source_b == right[0].source
            assert i.clause_a and i.clause_a in a and i.clause_b and i.clause_b in b
    tp = len(gold & predicted)
    assert tp / len(predicted) == 1
    assert tp / len(gold) == 1


@pytest.mark.parametrize("bad", ["source", "quote", None])
def test_vector_pipeline(bad):
    left, right = pair("Staff must sign.", "Staff must not sign.")
    c = Mock()
    c.embeddings.create.return_value.data = [Mock(embedding=[1.0, 0.0])]
    item = demo(left[0], right[0])[0]
    if bad == "source":
        item.source_a = item.source_a.model_copy(update={"section_id": "fake"})
    elif bad:
        item.clause_b = "fake"
    c.beta.chat.completions.parse.return_value.choices = [
        Mock(message=Mock(parsed=Decision(status="CONFLICT", conflicts=[item])))
    ]
    if bad:
        with pytest.raises(ValueError, match="Unverified"):
            audit(left, right, c)
    else:
        assert audit(left, right, c).conflicts == [item]


def test_pdf():
    with pymupdf.open() as d:
        d.new_page().insert_text(
            (60, 60),
            "Version: 4\nEffective date: 2026-01-01\nSection 1 Access\nLock doors.",
        )
        d.new_page().insert_text((60, 60), "Keep keys safe.")
        src = parse("a.pdf", d.tobytes())[-1].source
        assert (src.version, src.effective_date, src.section_id, src.page) == (
            "4",
            "2026-01-01",
            "Section 1 Access",
            2,
        )
