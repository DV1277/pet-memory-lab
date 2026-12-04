"""Exercise the real Streamlit conversation and models in a disposable database.

Run with .venv/bin/python scripts/check_demo.py while Ollama is serving gemma3:4b.
This does not modify the project's saved memories.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen


def main():
    with urlopen("http://127.0.0.1:11434/api/tags", timeout=10) as response:
        models = json.load(response)["models"]
    if not any(model["name"] == "gemma3:4b" for model in models):
        raise RuntimeError("Run ollama pull gemma3:4b first.")

    project = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="pet-demo-check-") as temporary:
        work = Path(temporary)
        for name in ("dashboard.py", "speech.py", "tts.py", "memory.py", "conversation.py", "thread_ui.py",
                     "matching.py", "memory_lab.py", "ui_events.py", "ui_theme.py"):
            shutil.copy2(project / name, work / name)
        shutil.copytree(project / "components", work / "components")
        sys.path.insert(0, str(work))
        from streamlit.testing.v1 import AppTest
        import memory

        app = AppTest.from_file(str(work / "dashboard.py"), default_timeout=180).run()
        assert not app.exception, [error.message for error in app.exception]

        def turn(text, expected_kind):
            started = time.monotonic()
            app.session_state.incoming = {"source": "text", "bubble": text}
            app.session_state.phase = "thinking"
            app.run()
            assert not app.exception, [error.message for error in app.exception]
            reply = app.session_state.messages[-1]
            print(json.dumps({"input": text, "kind": reply["kind"],
                              "reply": reply["text"],
                              "seconds": round(time.monotonic() - started, 2)}), flush=True)
            assert reply["kind"] == expected_kind, reply
            return reply

        turn("I walk my dog every morning.", "saved")
        saved_id = memory.list_facts()[0]["id"]
        reply = turn("When do I walk my dog?", "answer")
        assert "morning" in reply["text"].casefold(), reply
        turn("I walk my dog every evening now.", "crowd")
        change = next(button for button in app.button if button.label == "Change it")
        change.click().run()
        assert not app.exception, [error.message for error in app.exception]
        assert app.session_state.messages[-1]["kind"] == "changed"
        facts = memory.list_facts()
        assert len(facts) == 1 and facts[0]["id"] == saved_id, facts
        reply = turn("When do I walk my dog?", "answer")
        assert "evening" in reply["text"].casefold(), reply
        turn("How far do I walk my dog?", "unsure")
        turn("What is my passport number?", "unsure")

        history_before_navigation = [dict(message) for message in app.session_state.messages]
        facts_before_navigation = memory.list_facts()
        app.button(key="open-lab").click().run()
        assert not app.exception, [error.message for error in app.exception]
        assert "Saved memories" in [heading.value for heading in app.subheader]
        app.button(key="back-thread").click().run()
        assert not app.exception
        assert app.session_state.messages == history_before_navigation
        assert memory.list_facts() == facts_before_navigation
        # An idle rerun must not repeat a turn or modify persistent memory.
        app.run()
        assert not app.exception
        assert app.session_state.messages == history_before_navigation
        assert memory.list_facts() == facts_before_navigation

        # A separate process must read the same fact/ID from persistent Chroma.
        subprocess.run([sys.executable, "-c",
                        "import memory; facts = memory.list_facts(); "
                        "assert len(facts) == 1; "
                        f"assert facts[0]['id'] == {saved_id!r}; "
                        "assert 'evening' in facts[0]['fact']; "
                        "print('PASS: persistence after process restart')"],
                       cwd=work, env=os.environ.copy(), check=True)
        memory.add_fact("I love football")
        reply = turn("What sport do I play?", "answer")
        assert "football" in reply["text"].casefold(), reply
        assert "haven't saved whether" in reply["text"], reply
        memory.add_fact("I like The Weeknd's music.")
        memory.add_fact("My dog likes listening to music.")
        reply = turn("What music do I listen to?", "answer")
        assert "weeknd" in reply["text"].casefold(), reply
        assert "my dog likes" not in reply["text"].casefold(), reply
        turn("What is my passport number?", "unsure")
        print("PASS: real-model chat, update confirmation, rejected questions, navigation/history, idle rerun, and persistence.")


if __name__ == "__main__":
    main()
