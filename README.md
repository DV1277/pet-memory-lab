<p align="center">
  <img src="docs/images/pip-room.png" alt="Pip the pixel cat sitting on a rug in its room" width="640">
</p>

<h1 align="center">Pet Memory Lab 🐾</h1>

<p align="center">
  <b>Meet Pip, a pixel pet that remembers you, and says so when it doesn't.</b><br>
  AI Collective at UCSD · Fall 2026 Project Showcase
</p>

<p align="center">
  <a href="#-quick-start">▶ Press start</a> ·
  <a href="#-how-it-works">How it works</a> ·
  <a href="#-demo-in-five-moves">Demo</a> ·
  <a href="#-the-team">Team</a> ·
  <a href="https://docs.google.com/presentation/d/1g46kjn7MeLuN8sJUd6O1dfVxNLC1uy7A/edit?usp=sharing">Slides</a>
</p>

---

## 🕹️ The problem

Companion apps forget, or worse, they guess.

- **They lose the thread.** You tell an app your dog's name today, and tomorrow it asks again.
- **They guess with confidence.** When nothing matches, most bots answer anyway and sound sure.
- **Trust breaks fast.** A companion that misremembers feels worse than one that never knew.

## 🐱 Our solution

Pip is a virtual pet with a real, editable memory about its owner. You can tell it something, ask it something or change something.

| <img src="docs/images/pip-listening.png" height="90" alt="Pip listening"> | <img src="docs/images/pip-speaking.png" height="90" alt="Pip speaking"> | <img src="docs/images/pip-happy.png" height="90" alt="Pip happy"> |
| --- | --- | --- |
| **TELL** `"My favorite drink is matcha."` | **ASK** `"What do I like to drink?"` | **CHANGE** `"It's boba now."` |
| Pip asks before saving, so nothing is stored by accident. | Pip finds the fact by meaning, not keywords, and answers in its own words. | Pip spots the old fact and offers **Change it** or **Keep both**. |

When no memory fits, Pip says **"I'm not sure."** It doesn't make an answer up.

<p align="center">
  <img src="docs/images/app.png" alt="Pet Memory Lab app: Pip's room on the left, the conversation on the right" width="720">
</p>

## 🔧 How it works

Memory storage and conversation run on your laptop. Voice input and expressive
voice replies use ElevenLabs; there is no cloud database.

```
 INPUT          HEAR             THINK                 RECALL               REPLY
 Talk or type → speech to text → save, ask or update? → search memories → Pip answers
 mic · text     ElevenLabs Scribe Gemma 3 4B (Ollama)   MiniLM + Chroma      Streamlit + pixel console
```

| Piece | What we used |
| --- | --- |
| App and backend | Python |
| Interface | [Streamlit](https://docs.streamlit.io/), plus a custom component with hand-placed pixel art on an HTML canvas |
| Memory store | [Chroma](https://docs.trychroma.com/), saved on disk in `chroma_data/` |
| Keyword baseline | Simple word matching in `matching.py`, shown next to the embedding results in Memory lab |
| Tests | `unittest` and a Streamlit smoke test |

## 🧠 AI integration

Pip combines local memory/conversation models with hosted speech recognition:

| Model | Job |
| --- | --- |
| `all-MiniLM-L6-v2` | Retrieves semantically similar saved facts |
| Gemma 3 4B | Reads intent and selects a fact by subject and requested detail |
| ElevenLabs `scribe_v3` | Transcribes recorded speech using your ElevenLabs account |

**Retrieval.** Chat and Memory Lab share the same selection step. The retriever
fetches up to eight candidates; raw squared-L2 distance ranks similarity rather
than acting as a universal rejection threshold. Gemma checks the subject and
requested detail across those candidates, returning evidence copied from the
selected fact. Favorite/preference questions recognize category relationships
(such as a dessert being a sweet) and retain conditions such as “only on Fridays.”
The reply quotes the full saved wording. Wrong-subject, unrelated,
missing-detail, and conflicting answers should remain unanswered.

A related sport/activity preference can be recalled with a qualification: “I love
football” is useful for “What sport do I play?”, but does not establish that you
play it. The reply states that distinction. This changes retrieval and selection;
it does not train or fine-tune the embedding model's weights.

## 🎬 Demo in five moves

This takes about four minutes.

1. Tell Pip a fact by voice.
2. Ask for it back in other words.
3. Change the fact, then tap **Change it**.
4. Ask again and see the new answer.
5. Ask something Pip was never told, and it says "I'm not sure."

Memory lab, linked from the corner, shows the saved facts with their ids, the keyword and embedding results side by side, and a retrieval accuracy table.

## 👾 Boss fights we hit

| Challenge | What went wrong | How we fixed it |
| --- | --- | --- |
| Nearest ≠ right | Unrelated questions still pulled the closest fact | Subject/detail checks and grounded evidence |
| Owner vs. dog | "What's my name?" matched facts about the dog | Re-ranking and a subject check in Gemma |
| Update or duplicate? | New lines piled up next to old versions | Confirm before changing, with Change it or Keep both |
| Voice recognition | The small CPU transcription model missed speech | Hosted Scribe v3 with an editable draft |

## 🚀 Next level

- **Measure it:** a real accuracy benchmark on paraphrased and unrelated questions.
- **Faster replies:** smaller or cached model calls, to get replies under two seconds.
- **Pocket Pip:** a phone-first version you can talk to anywhere.
- **Memory map:** linked facts, for example Luna → white fur → hates baths.

---

## ▶ Quick start

You need Python 3 and [Ollama](https://ollama.com/download). On macOS, install Ollama with `brew install ollama`.

1. Clone the repo and install the packages:

   ```bash
   git clone https://github.com/DV1277/pet-memory-lab.git
   cd pet-memory-lab
   python3 -m venv .venv
   source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Start Ollama in a second terminal, then pull Gemma:

   ```bash
   ollama serve
   ollama pull gemma3:4b
   ```

3. Download the local retrieval model once:

   ```bash
   python -c 'import memory; print("Retrieval model ready")'
   ```

4. Run the app:

   ```bash
   streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501
   ```

Open http://127.0.0.1:8501. Once the models are cached, you can run `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 streamlit run dashboard.py` to skip network checks during a demo.

### 🎮 Controls

| Button | What it does |
| --- | --- |
| **Talk** | Records up to 30 s and transcribes through ElevenLabs Scribe v3 into an editable message. Needs internet and a key with Speech to Text access. |
| **Send** | Sends your typed or transcribed message |
| **Pet Pip** | Makes Pip react |
| **Read reply** | Speaks the latest answer aloud |
| **Voice replies** | Turns on automatic speech for future answers. It starts off. |
| **Stop audio** | Stops playback |

The microphone needs your permission, and text chat always works.

### Pip's ElevenLabs voice

Spoken replies use **Jessica — Playful, Bright, Warm** when an ElevenLabs key is configured.
Add these settings to the gitignored `.streamlit/secrets.toml` (or environment variables):

```toml
ELEVENLABS_API_KEY = "your-api-key"
ELEVENLABS_VOICE_ID = "cgSgspJ2msm6clMCkdW9"
ELEVENLABS_MODEL_ID = "eleven_flash_v2_5"
```

Click **Read reply** for the current answer, or enable **Voice replies** for future answers.
Requested reply text and microphone recordings submitted with Talk are sent to ElevenLabs. The API key remains server-side. Transcription uses `scribe_v3` with automatic language detection; review or edit the transcript before Send. Both speech directions use your account allowance.
The API key stays on the Python server. Generated clips are cached in memory to avoid repeat charges,
and **Stop audio** also cancels a pending playback. Text-to-speech authentication, network or quota failures
fall back to browser speech with a visible notice. Text remains available if playback is blocked.
ElevenLabs needs internet access and uses your account's credits; without a key, browser speech works as before.

### ✅ Verify

```bash
python -m unittest test_memory test_conversation test_ui_events test_tts test_speech -v
node scripts/check_tts_controls.cjs
python scripts/check_demo.py
```

The second command runs the full demo path through Streamlit with the real models: save, recall, update, recall again, reject an unrelated question and persist across processes. It uses a temporary database and needs Ollama running. These are smoke tests, not a measured accuracy claim.

You can also chat in the terminal with `python conversation.py`. Type `/quit` to exit.

## 🗂️ Project map

| File | Role |
| --- | --- |
| `dashboard.py` | Streamlit app: the conversation thread and Memory lab |
| `components/pet_console/` | Pip's pixel room, the Talk recorder and voice playback |
| `thread_ui.py`, `ui_events.py`, `ui_theme.py` | Chat flow, component event handling and styling |
| `conversation.py` | Gemma prompts: intent, answer support and replies |
| `memory.py` | Chroma storage, search and the trust-gate checks |
| `matching.py` | Keyword baseline |
| `speech.py` | Bounded ElevenLabs Scribe v3 transcription |
| `memory_lab.py` | Memory lab screen |
| `UI_PLAN.md` | Design reference and component event contract |

<details>
<summary><b>Memory backend API</b></summary>

```python
import memory

memory.add_fact("My favorite drink is matcha.")      # → {"id": ..., "fact": ...}
memory.list_facts()                                    # → [{"id": ..., "fact": ...}, ...]
memory.search_facts("What do I like to drink?")       # → nearest passing fact, or None
memory.update_fact(fact_id, "My favorite drink is boba.")  # keeps the same id, or returns None
```

Facts live in Chroma (`chroma_data/`) and are mirrored to `memories.csv`. Neither is committed. For voice or dashboard integration, call `handle_turn(message, pending)` from `conversation.py`. Start with `pending=None` and pass the returned `pending` into the next turn.

Older numeric ids can be migrated to UUIDs. Stop the app, back up `chroma_data/`, then run `python -c "import memory; print(memory.migrate_numeric_ids(memory.collection))"`.

</details>

## 🏆 The team

<img src="docs/images/pip-idle.png" height="70" align="right" alt="Pip">

| Player | Role |
| --- | --- |
| Dhairya Vashist | Lead · pet UI · voice |
| Carlos | Memory backend · AI |
| Kenny | Chat interface · demo |

**Thanks for playing!** Built for the AI Collective at UCSD, Fall 2026. Our first meeting decisions are in the [meeting recap](docs/Meeting-1-Recap.pdf).
