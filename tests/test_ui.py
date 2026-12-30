from streamlit.testing.v1 import AppTest


def test_sample_and_upload(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = AppTest.from_file("../app.py", default_timeout=20).run()
    assert not app.exception
    assert len(app.session_state["report"].conflicts) == 2
    app.segmented_control[0].set_value("Upload policies").run()
    assert not app.exception
    assert "report" not in app.session_state
    assert app.info
    assert not app.get("file_uploader")


def test_private_upload(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "mock")
    monkeypatch.setenv("AUDIT_ACCESS_CODE", "only-for-unit-tests")
    app = AppTest.from_file("../app.py", default_timeout=20).run()
    app.segmented_control[0].set_value("Upload policies").run()
    app.text_input[0].set_value("incorrect").run()
    assert app.error and not app.get("file_uploader")
    app.text_input[0].set_value("only-for-unit-tests").run()
    assert not app.exception and len(app.get("file_uploader")) == 2
    assert app.button[0].disabled
    from unittest.mock import MagicMock

    from src.schemas import Decision

    client = MagicMock()
    client.__enter__.return_value = client
    client.embeddings.create.return_value.data = [MagicMock(embedding=[1.0, 0.0])]
    client.beta.chat.completions.parse.return_value.choices[
        0
    ].message.parsed = Decision(status="NO_CONFLICT", conflicts=[])
    monkeypatch.setattr("openai.OpenAI", lambda **kwargs: client)
    app.get("file_uploader")[0].set_value(("a.md", b"Lock doors.", "text/markdown"))
    app.get("file_uploader")[1].set_value(("b.md", b"Keep receipts.", "text/markdown"))
    app.run()
    assert not app.button[0].disabled
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert app.session_state["report"].comparisons == 1
    client.beta.chat.completions.parse.assert_called_once()
