from streamlit.testing.v1 import AppTest


def test_sample_and_upload(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app = AppTest.from_file("../app.py", default_timeout=20).run()
    assert not app.exception
    assert len(app.session_state["report"].conflicts) == 2
    app.segmented_control[0].set_value("Upload policies").run()
    assert not app.exception
    assert "report" not in app.session_state
    assert app.button[0].disabled
