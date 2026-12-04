// Run with node scripts/check_tts_controls.cjs. No browser or provider calls.
const fs = require('fs');
const vm = require('vm');
const assert = require('node:assert/strict');
const elements = new Map(), handlers = {}, sent = [], audio = [], spoken = [], store = new Map();
function element(id) {
  if (!elements.has(id)) elements.set(id, {
    value: '', textContent: '', checked: false, style: {}, dataset: {},
    events: {}, addEventListener(name, fn) { this.events[name] = fn; },
    setAttribute() {}, getBoundingClientRect() { return {height: 400}; }, focus() {}
  });
  return elements.get(id);
}
class Audio {
  constructor(src) { this.src = src; audio.push(this); }
  play() { if (this.onplaying) this.onplaying(); return Promise.resolve(); }
  pause() { this.paused = true; }
}
const window = {
  parent: {postMessage(data) { sent.push(data); }},
  addEventListener(name, fn) { handlers[name] = fn; },
  setTimeout() { return 1; }, clearTimeout() {}, setInterval() { return 1; }, clearInterval() {},
  PipScene: {setState() {}},
  speechSynthesis: {cancel() {}, getVoices() { return []; }, speak(u) { spoken.push(u); }},
};
const context = {window, navigator: {}, document: {
  getElementById: element, querySelectorAll() { return []; }, fonts: {ready: Promise.resolve()}
}, sessionStorage: {setItem(k,v) {store.set(k,v);}, getItem(k) {return store.get(k);}},
SpeechSynthesisUtterance: function(text) { this.text = text; }, Audio, console};
window.SpeechSynthesisUtterance = context.SpeechSynthesisUtterance;
vm.runInNewContext(fs.readFileSync('components/pet_console/console.js', 'utf8'), context);
function render(extra={}, disabled=false) {
  handlers.message({source: window.parent, data: {type:'streamlit:render', disabled, args: {
    session_id:'test-session', phase:'idle', elevenlabs_enabled:true,
    reply:{id:1, text:'Hi, I am Pip!', kind:'answer'}, ...extra
  }}});
}
function click(id) { element(id).events.click(); }
function lastRequest() { return sent.filter(x=>x.type==='streamlit:setComponentValue').at(-1).value; }
render();
assert.equal(audio.length,0, 'initial render must not play');
click('read-reply');
const first = lastRequest();
assert.equal(first.type,'speak');
assert.equal(first.reply_id,1);
assert.equal(element('stop-audio').disabled,false,'cancel available while loading');
render({}, true); // Host disables the component during the Python request.
render({speech_audio:{id:first.event_id,reply_id:1,audio:'YWJj'}});
assert.equal(audio.length,1);
assert.equal(element('state-text').textContent,'Speaking');
render({speech_audio:{id:first.event_id,reply_id:1,audio:'YWJj'}});
assert.equal(audio.length,1,'rerun must not replay');
click('stop-audio');
assert.equal(audio[0].paused,true);
click('read-reply');
assert.equal(audio.length,2,'manual replay uses cached audio');
assert.equal(sent.filter(x=>x.type==='streamlit:setComponentValue').length,1,'cache avoids provider request');
render({reply:{id:2,text:'Another reply',kind:'answer'}});
click('read-reply');
const second=lastRequest();
click('stop-audio');
render({reply:{id:2,text:'Another reply',kind:'answer'},speech_audio:{id:second.event_id,reply_id:2,audio:'YWJj'}});
assert.equal(audio.length,2,'stopped stale request must not play');
click('read-reply');
const third=lastRequest();
render({reply:{id:2,text:'Another reply',kind:'answer'},speech_audio:{id:third.event_id,reply_id:2,error:'Provider unavailable'}});
assert.equal(spoken.length,1,'provider failure uses browser fallback');
assert.equal(spoken[0].text,'Another reply');
element('voice-enabled').checked=true;
element('voice-enabled').events.change();
const requestsBeforeAuto = sent.filter(x=>x.type==='streamlit:setComponentValue').length;
render({reply:{id:3,text:'Auto reply',kind:'answer'}}, true);
assert.equal(sent.filter(x=>x.type==='streamlit:setComponentValue').length,requestsBeforeAuto,'wait until host finishes');
render({reply:{id:3,text:'Auto reply',kind:'answer'}});
const automatic=lastRequest();
assert.equal(automatic.reply_id,3,'opt-in automatic reply requests speech');
render({reply:{id:3,text:'Auto reply',kind:'answer'},speech_audio:{id:automatic.event_id,reply_id:3,audio:'YWJj'}});
assert.equal(audio.length,3);
console.log('PASS initial silence, request validation, playback, no replay, cancellation, caching, stale response, fallback and opt-in automatic speech');
