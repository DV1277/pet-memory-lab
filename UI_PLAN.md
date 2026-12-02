# Pet Memory Lab — retro pet UI overhaul

Date: December 1, 2026. Status: plan established; implementation follows the phases below.

## Direction

A small, flat pixel-art pet room where a visitor can talk or type, see their pet react, and teach it something to remember. Preserve Streamlit, Kenny's user-right/pet-left conversation, confirmation choices, and secondary Memory lab. Carlos's retrieval and conversation remain the source of real answers and saved facts.

The first viewport should communicate **a pet you can talk to**, with one clearly labeled message field and Talk/Send controls. A visitor should not need to understand embeddings to begin.

## Reference evidence

[Headcount:One Paper reference](https://app.paper.design/file/01M579A4RA58NP21Q5HRB94MVA) inspected in Brave on December 1: Foundations, Town, and HUD Screens boards. Direct HTTP fetch returns only the app shell; browser inspection exposed the actual canvas and annotations.

Carry over:

- Pixel art for the world; parchment and ink for information.
- Ink `#1D1A2B`, secondary ink `#3A3550`, paper `#F6EFE1`, inset paper `#EADFC8`.
- Pixelify Sans for short titles and signs; IBM Plex Sans for readable controls and conversation; IBM Plex Mono for diagnostic details.
- A 4px spacing unit; tight related controls and generous space between regions.
- A dominant visual world with a slim HUD, clear bottom input, and secondary inspection tools.
- States communicated with words and a visible symbol/pose, rather than color alone.

Adapt rather than duplicate: one flat pet room instead of a town, no multi-agent org chart, payroll, inventory, fake game statistics, or task timeline. Kenny's familiar green carries into the room; muted terracotta remains the user-message accent. Talking Tom is an interaction reference; the pet is an original 2D character, not a copy of Tom.

## Layout and visual system

Desktop: centered app shell, maximum roughly 1120px, compact title/navigation row, then a dominant pet console. Within the console the room and current response lead, with readable recent conversation and the composer grouped beside/below them. At narrow widths the pet stage becomes shorter and the conversation and input stack. Avoid page-wide empty space and avoid making a long chat push the message field far below the pet.

The main screen includes:

1. Product title, actual saved-memory count, and Memory lab navigation.
2. A flat room with one original pixel cat (working name **Pip**, implementation assumption, easy to rename), window, plant, rug, and subtle room details. No 3D or perspective-heavy scene.
3. A short honest status: Ready, Listening, Check your message, Thinking, Speaking, Unsure, or Connection problem.
4. Conversation with Kenny's left/right alignment, visible speaker labels, and the existing change/keep/retry actions.
5. A labeled text field, Talk/Stop listening, Send, Read reply/Stop audio, and an opt-in voice-replies control.
6. One lightweight pet interaction: Pet Pip gives a brief visual reaction without calling the model or changing memories.

Use Pixelify Sans at integer pixel sizes, 24/32 for titles and 16 for small signs. Use IBM Plex Sans at 16px for controls and body. Self-host font files and licenses so the showcase does not depend on a font CDN. Keep UI panels restrained: 1px ink lines, 8–10px radius; the scene and sprite have crisp pixel edges. Maintain readable AA contrast and visible keyboard focus.

## Avatar behavior

Build a small original sprite with deliberate pixel-grid geometry and palette; render with nearest-neighbor scaling. The character must have a recognizable silhouette, ears, tail, face, and ground contact. Use distinct eye/mouth/ear poses, not only a colored status dot.

| State | Trigger | Pet feedback |
| --- | --- | --- |
| Idle | Ready for input | Occasional blink; otherwise calm |
| Listening | Recognition actually started | Attentive ears and listening indicator |
| Draft ready | Transcript received | Idle pose; editable transcript visible |
| Thinking | Python processing a submitted turn | Thinking pose and clear status |
| Speaking | Speech synthesis start event | Simple mouth-frame changes until speech ends |
| Happy | Pet interaction or confirmed save/update | Brief happy pose |
| Unsure | Backend rejects supporting evidence | Questioning expression and exact uncertainty text |
| Error | Backend/audio/recognition error | Calm error state with a recovery action |

Motion serves feedback and state indication. Pixel stepping is intentional; no smooth 3D deformation. Button feedback is 120ms, UI changes around 180ms. Respect reduced-motion: retain static expressions/status and remove bobbing and celebratory movement. Do not animate text while it is being read.

## Interaction flows

**Text:** type → Send → immediate user bubble/thinking state → real backend response → pet reply and relevant confirmation actions. Prevent double submits while busy; preserve draft until acknowledged.

**Voice input:** user explicitly starts Talk → browser requests microphone access → transcript goes into the same editable text field → user corrects it → Send. Never silently save raw recognition results. Unsupported/denied microphone leaves text fully usable. Stop audio before listening; stop recognition before sending or speaking.

**Voice output:** use browser speech synthesis for this first version, avoiding new paid providers. Default automatic speech off; explicit Read reply is available. An opt-in voice control can enable later replies. Provide Stop audio. Animate speaking only from actual synthesis events. Do not replay on Streamlit rerun or after returning from Memory lab. Clearly handle unavailable speech/voices without losing the text reply. Browser support and voice quality must be checked on the showcase device.

**Memory changes:** keep existing Change it / Keep both / Ask again semantics. Ordinary pet clicks, audio toggles, and animation state changes never call memory functions. Confirmation details remain grounded in saved state. Preserve existing stale-confirmation protection.

**First use:** short welcome and suggested *drafts*, not seeded facts or fabricated history. Clicking a suggestion fills the field; Send remains deliberate.

**Memory lab:** retain actual add/update, saved IDs, keyword/embedding comparison, distance/support explanations, and the accuracy-file reader. Restyle with the same paper/ink tokens. Missing accuracy data remains an honest empty state. Back returns to the same conversation.

## Implementation architecture and contract

Keep the app in Streamlit. One persistent custom component owns the room, sprite, speech input/output, and composer so browser-local audio states synchronize without cross-iframe messaging. Python owns message history, routing, memory operations, confirmation actions, and the lab. Keep the backend Python modules intact during the overhaul.

Component files: `components/pet_console/index.html`, `style.css`, `console.js`, `pet.js`, and local assets/fonts. Streamlit integration: `dashboard.py`, `ui_theme.py`, `ui_events.py`, `.streamlit/config.toml`. Existing backend: `thread_ui.py`, `conversation.py`, `memory.py`, `matching.py`.

Python → component (protocol 1):

```json
{
  "protocol": 1,
  "session_id": "stable-per-session",
  "phase": "idle",
  "disabled": false,
  "memory_count": 4,
  "pet_name": "Pip",
  "reply": {"id": 12, "text": "Every evening.", "kind": "answer"},
  "ack_event_id": "last-accepted-id"
}
```

Component → Python:

```json
{
  "protocol": 1,
  "event_id": "unique-client-id",
  "type": "submit",
  "source": "text",
  "text": "When do I walk my dog?"
}
```

Only a valid submit invokes the backend. Use a bounded handled-ID list, acknowledge before processing, reject malformed/stale/duplicate events and submissions while busy. Local listening, speech, petting, and draft edits do not rerun Python. Speech playback is keyed by session ID and reply ID. Render user/model content as text, never injected HTML.

Keep the current v1 component bridge for this scoped build; migrating component frameworks is unnecessary. Relevant references: [Streamlit component data flow](https://docs.streamlit.io/develop/concepts/custom-components/components-v1/intro), [MDN speech synthesis](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis), [MDN speech recognition](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition).

## Phased execution and ownership

### Phase 1 — foundation and contract

Parent writes this plan and records verified reference tokens. Freeze event contract before parallel edits. Scene agent owns component visual files, integration agent owns Python shell/events/theme; each stays within its files. Preserve existing uncommitted edits and personal recall.

Exit: plan exists, reference evidence is recorded, exact files and interfaces are assigned.

### Phase 2 — pet room and connected text

Scene agent builds room, sprite states, local pet interaction, accessible controls, and responsive CSS. Integration agent connects the component to Kenny's flow, preserves confirmation buttons/history and Memory lab, and handles event deduplication and visible errors. Parent acquires local fonts and integrates shared assets.

Exit: main screen has an original pet and working text chat; save/recall/update still pass; no backend behavior rewritten for styling.

### Phase 3 — speech and state synchronization

Component agent adds recognition with editable transcript, user-triggered speech synthesis, opt-in automatic replies, cancellation and no-replay guards. Parent checks backend phase precedence and navigation cleanup.

Exit: microphone failures retain text; speaking/listening cannot overlap; changing screens cancels audio; reruns never resend text or replay replies. Any unavailable browser capability is disclosed, not simulated as verified.

### Phase 4 — validation and showcase handoff

QA agent reviews event validation, state handling, keyboard access, escaping, and regressions. Parent runs unit tests, real-model temporary-database smoke check, and browser inspection at desktop/mobile sizes where available. Review screenshots in one batch, fix material findings together, and confirm once. Update this document with evidence and remaining limits.

Exit: existing tests plus event regressions pass; real save → recall → update → recall → unknown-question → persistence flow passes; local app remains running; UI and audio limitations are reported precisely.

## Scope boundaries

No framework migration, new cloud LLM, paid speech API, model retuning, invented evaluation score, multi-pet inventory, accounts, hunger/economy simulation, or repository push in this change. Browser microphone behavior is not established by Python tests. Preserve saved memories and the local-only nature of the current demo.

## Execution record

- Reference inspection: complete; actual Foundations/Town/HUD screens observed.
- Phase 1: complete; implementation contract recorded above.
- Phase 2: complete; original cat/room, text submission, native chat and Memory lab integrated by the scene and integration agents.
- Phase 3: implementation and independent code review complete; editable transcripts, opt-in playback, cancellation and replay guards. QA found and the scene agent fixed a race that could overwrite typing during recognition. Live microphone capture and audible playback have not been verified.
- Phase 4: automated and visual checks complete on December 1, 2026, with the audio limitation above.
  - 36 tests passed (`test_memory`, `test_conversation`, `test_ui_events`).
  - Real Gemma smoke passed save, recall, confirmed update, unsupported questions, navigation/history, idle reruns, and persistence in a temporary database. Warm turns took about 1–4 seconds; first turn took 11 seconds.
  - Native Brave inspection verified desktop rendering, component submit → thinking → backend answer, and a 400px responsive preview. A real existing-memory question returned “Boba.” without adding a fact.
  - JavaScript syntax and `git diff --check` passed.
  - Design detector flagged room-footer wrapper padding; reviewed as a false positive because its status and button children supply their own insets. Screenshot showed adequate spacing.
  - Streamlit remains at http://127.0.0.1:8501 and Ollama at http://127.0.0.1:11434. No repository push performed.
