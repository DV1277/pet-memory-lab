(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const input = $('message'), form = $('message-form'), talk = $('talk');
  const send = $('send'), read = $('read-reply'), stop = $('stop-audio');
  const voice = $('voice-enabled'), notice = $('notice');
  const state = {
    session: '', phase: 'idle', disabled: false, reply: null, pending: null,
    listening: false, speaking: false, startingMic: false, source: 'text',
    recognition: null, recognitionVersion: 0, audioVersion: 0,
    happyUntil: 0, draftReady: false, audioActivated: false, initialized: false,
    lastReplyKey: '', petName: 'Pip', pendingTimer: null,
    recorder: null, recordTimer: null, transcribing: '',
    elevenlabs: false, audio: null, pendingAudio: null, speechTimer: null, audioLoading: false,
    autoSpeakKey: ''
  };
  const audioCache = new Map();
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  const hasSpeech = !!(window.speechSynthesis && window.SpeechSynthesisUtterance);
  const post = (type, data = {}) => window.parent.postMessage(
    { isStreamlitMessage: true, type, ...data }, '*');
  const busy = () => state.disabled || state.phase === 'thinking' || !!state.pending || !!state.transcribing;
  function store(key, value) { try { sessionStorage.setItem(key, value); } catch (_) {} }
  function stored(key) { try { return sessionStorage.getItem(key); } catch (_) { return null; } }
  function replyKey(reply) { return reply && reply.id != null ? `${state.session}:${reply.id}` : ''; }
  function height() { post('streamlit:setFrameHeight', { height: Math.ceil($('console').getBoundingClientRect().height + 4) }); }
  function announce(message = '') {
    notice.textContent = message;
    notice.hidden = !message;
    height();
  }
  function refresh() {
    const working = busy();
    input.disabled = working;
    send.disabled = working || !input.value.trim();
    talk.disabled = working;
    read.disabled = working || state.audioLoading || !(hasSpeech || state.elevenlabs) || !state.reply || !state.reply.text;
    stop.disabled = !(state.speaking || state.audioLoading);
    voice.disabled = !(hasSpeech || state.elevenlabs);
    $('pet-button').disabled = working;
    talk.setAttribute('aria-pressed', String(state.listening || state.startingMic));
    $('talk-label').textContent = state.listening || state.startingMic ? 'Stop listening' : 'Talk';
    $('input-mode').textContent = working ? 'Waiting for Pip…' : state.draftReady ? 'Review, edit, then Send' : 'Type or use your voice';
    let pose = 'idle', label = 'Ready to chat';
    if (state.transcribing) { pose = 'thinking'; label = 'Transcribing…'; }
    else if (working) { pose = 'thinking'; label = 'Thinking…'; }
    else if (state.phase === 'error') { pose = 'error'; label = 'Connection problem'; }
    else if (state.audioLoading) { pose = 'thinking'; label = 'Preparing Pip’s voice…'; }
    else if (state.speaking) { pose = 'speaking'; label = 'Speaking'; }
    else if (state.listening) { pose = 'listening'; label = 'Listening…'; }
    else if (state.startingMic) { pose = 'listening'; label = 'Opening microphone…'; }
    else if (Date.now() < state.happyUntil) { pose = 'happy'; label = 'That made my day'; }
    else if (state.draftReady) { label = 'Check your message'; }
    else if (state.reply && state.reply.kind === 'unsure') { pose = 'unsure'; label = 'Not sure yet'; }
    else if (state.reply && ['lookup_failed', 'save_failed'].includes(state.reply.kind)) { pose = 'error'; label = 'Try that again'; }
    $('state-text').textContent = label;
    $('state-mark').style.backgroundColor = pose === 'error' ? '#9b4e40' : pose === 'thinking' ? '#806627' : '#3b6b49';
    $('state-mark').style.boxShadow = 'none';
    window.PipScene.setState(pose);
  }
  function stopRecognition() {
    state.recognitionVersion++;
    const recognition = state.recognition;
    state.recognition = null;
    state.listening = false;
    state.startingMic = false;
    releaseRecorder();
    if (recognition) {
      recognition.onresult = recognition.onerror = recognition.onstart = recognition.onend = null;
      try { recognition.abort(); } catch (_) {}
    }
    refresh();
  }
  function stopSpeech() {
    state.audioVersion++;
    state.speaking = false;
    state.audioLoading = false;
    state.pendingAudio = null;
    state.autoSpeakKey = '';
    window.clearTimeout(state.speechTimer);
    if (state.audio) {
      state.audio.onplaying = state.audio.onended = state.audio.onerror = null;
      state.audio.pause(); state.audio.src = ''; state.audio = null;
    }
    if (hasSpeech) window.speechSynthesis.cancel();
    refresh();
  }
  function speakReply() {
    if (!(hasSpeech || state.elevenlabs)) { announce('Spoken replies are unavailable in this browser. You can still read every reply.'); return; }
    if (busy() || !state.reply || !state.reply.text) return;
    stopRecognition();
    stopSpeech();
    announce('');
    state.audioActivated = true;
    const version = state.audioVersion;
    const key = replyKey(state.reply);
    store(`pip-spoken:${state.session}`, key);
    if (state.elevenlabs) {
      const cached = audioCache.get(key);
      if (cached) { playCloudAudio(cached, version); return; }
      const eventId = `speak-${Date.now()}-${Math.random().toString(36).slice(2)}`;
      state.pendingAudio = { id: eventId, key, version };
      state.audioLoading = true; refresh();
      state.speechTimer = window.setTimeout(() => {
        if (version !== state.audioVersion || !state.pendingAudio) return;
        state.pendingAudio = null; state.audioLoading = false;
        announce('ElevenLabs took too long. Using the browser voice.');
        browserSpeech(version);
      }, 22000);
      post('streamlit:setComponentValue', { value: {
        protocol: 1, event_id: eventId, type: 'speak', reply_id: state.reply.id
      }});
      return;
    }
    browserSpeech(version);
  }
  function browserSpeech(version) {
    if (!hasSpeech || version !== state.audioVersion) { refresh(); return; }
    const utterance = new SpeechSynthesisUtterance(state.reply.text);
    utterance.lang = 'en-US';
    utterance.rate = 0.96;
    const voices = window.speechSynthesis.getVoices();
    const english = voices.find(item => item.lang === 'en-US' && item.localService) || voices.find(item => item.lang.startsWith('en'));
    if (english) utterance.voice = english;
    utterance.onstart = () => { if (version !== state.audioVersion) return; state.speaking = true; refresh(); };
    utterance.onend = () => { if (version !== state.audioVersion) return; state.speaking = false; refresh(); };
    utterance.onerror = event => {
      if (version !== state.audioVersion) return;
      state.speaking = false;
      if (!['canceled', 'interrupted'].includes(event.error)) announce('Audio could not start. Try Read reply, or read the conversation.');
      refresh();
    };
    window.speechSynthesis.speak(utterance);
  }
  function playCloudAudio(base64, version) {
    if (version !== state.audioVersion) return;
    const audio = new Audio(`data:audio/mpeg;base64,${base64}`);
    state.audio = audio; state.audioLoading = true;
    audio.onplaying = () => {
      if (version !== state.audioVersion) return;
      state.audioLoading = false; state.speaking = true; refresh();
    };
    audio.onended = () => {
      if (version !== state.audioVersion) return;
      state.speaking = false; state.audioLoading = false; state.audio = null; refresh();
    };
    audio.onerror = () => {
      if (version !== state.audioVersion) return;
      state.speaking = false; state.audioLoading = false; state.audio = null;
      announce('The audio could not play. Try Read reply again, or read the text.'); refresh();
    };
    audio.play().catch(() => {
      if (version !== state.audioVersion) return;
      state.speaking = false; state.audioLoading = false; state.audio = null;
      announce('Press Read reply to allow audio playback.'); refresh();
    });
    refresh();
  }
  // The browser records; Python sends bounded audio to ElevenLabs Scribe.
  // Credentials stay on the server. Transcripts remain editable before Send.
  const canRecord = !!(window.MediaRecorder && navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  const MAX_RECORD_MS = 30000;
  function releaseRecorder() {
    const rec = state.recorder;
    state.recorder = null;
    window.clearTimeout(state.recordTimer);
    if (rec) {
      rec.ondataavailable = rec.onstop = null;
      try { if (rec.state !== 'inactive') rec.stop(); } catch (_) {}
      rec.stream.getTracks().forEach(track => track.stop());
    }
  }
  function sendRecording(chunks, type) {
    const blob = new Blob(chunks, { type: type || 'audio/webm' });
    if (!blob.size) { announce('I didn’t hear anything. Try Talk again, or type.'); refresh(); return; }
    const reader = new FileReader();
    reader.onload = () => {
      const audio = String(reader.result).split(',')[1] || '';
      const eventId = window.crypto && crypto.randomUUID ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
      state.transcribing = eventId;
      announce('Transcribing with ElevenLabs Scribe…');
      window.clearTimeout(state.transcribeTimer);
      state.transcribeTimer = window.setTimeout(() => {
        if (state.transcribing !== eventId) return;
        state.transcribing = '';
        announce('Transcription is taking too long. Try Talk again, or type your message.');
        refresh();
      }, 60000);
      refresh();
      post('streamlit:setComponentValue', { value: { protocol: 1, event_id: eventId, type: 'transcribe', audio } });
    };
    reader.readAsDataURL(blob);
  }
  async function startRecording() {
    stopSpeech(); stopRecognition(); announce('');
    state.startingMic = true; refresh();
    const version = state.recognitionVersion;
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch (error) {
      if (version !== state.recognitionVersion) return;
      state.startingMic = false;
      announce(error && error.name === 'NotFoundError'
        ? 'No microphone was found. Connect one, or type your message.'
        : 'Microphone permission was not granted. You can type, or allow microphone access in your browser and try again.');
      refresh(); return;
    }
    if (version !== state.recognitionVersion) { stream.getTracks().forEach(track => track.stop()); return; }
    const type = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find(t => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t));
    const rec = new MediaRecorder(stream, type ? { mimeType: type, audioBitsPerSecond: 32000 } : undefined);
    const chunks = [];
    state.recorder = rec;
    rec.ondataavailable = event => { if (event.data && event.data.size) chunks.push(event.data); };
    rec.onstop = () => {
      const recorded = rec.mimeType;
      stream.getTracks().forEach(track => track.stop());
      if (state.recorder === rec) state.recorder = null;
      window.clearTimeout(state.recordTimer);
      state.listening = false; state.startingMic = false;
      if (version !== state.recognitionVersion || busy()) { refresh(); return; }
      sendRecording(chunks, recorded);
    };
    rec.start();
    state.startingMic = false; state.listening = true;
    announce('Listening… press Stop listening when done. Audio is transcribed by ElevenLabs.');
    state.recordTimer = window.setTimeout(() => { if (state.recorder === rec && rec.state === 'recording') rec.stop(); }, MAX_RECORD_MS);
    refresh();
  }
  function finishRecording() {
    const rec = state.recorder;
    if (rec && rec.state === 'recording') { rec.stop(); return true; }
    return false;
  }
  function startRecognition() {
    if (busy()) return;
    if (canRecord) {
      if (state.listening || state.startingMic) { if (!finishRecording()) stopRecognition(); return; }
      startRecording(); return;
    }
    if (state.listening || state.startingMic) { stopRecognition(); announce('Listening stopped. Your message is still here.'); return; }
    if (!Speech) { announce('Voice input is unavailable in this browser. Type a message instead.'); return; }
    stopSpeech();
    stopRecognition();
    announce('');
    state.startingMic = true;
    const version = state.recognitionVersion;
    const recognition = new Speech();
    state.recognition = recognition;
    recognition.lang = 'en-US'; recognition.interimResults = false; recognition.continuous = false;
    recognition.onstart = () => { if (version !== state.recognitionVersion) return; state.startingMic = false; state.listening = true; refresh(); };
    recognition.onresult = event => {
      if (version !== state.recognitionVersion || busy()) return;
      const words = Array.from(event.results || []).map(result => result[0] ? result[0].transcript : '').join(' ').trim();
      state.listening = false; state.startingMic = false;
      if (!words) { announce('I didn’t catch that. Try Talk again, or type.'); refresh(); return; }
      // Append to the existing draft rather than destroying typed text.
      input.value = [input.value.trim(), words].filter(Boolean).join(' ').slice(0, 4000);
      state.source = 'speech'; state.draftReady = true;
      announce('Check what I heard, make any changes, then Send.');
      input.focus(); refresh();
    };
    recognition.onerror = event => {
      if (version !== state.recognitionVersion) return;
      state.listening = false; state.startingMic = false;
      const messages = {
        'not-allowed': 'Microphone permission was not granted. You can type, or allow microphone access in your browser and try again.',
        'service-not-allowed': 'Speech recognition is unavailable here. You can still type your message.',
        'audio-capture': 'No microphone was found. Connect one, or type your message.',
        'no-speech': 'I didn’t hear anything. Try Talk again, or type.',
        'network': 'Voice recognition could not connect. Try again, or type your message.'
      };
      if (event.error !== 'aborted') announce(messages[event.error] || 'Voice input stopped. Your draft is safe; try again or type.');
      refresh();
    };
    recognition.onend = () => { if (version !== state.recognitionVersion) return; state.listening = false; state.startingMic = false; refresh(); };
    refresh();
    try { recognition.start(); } catch (_) { stopRecognition(); announce('The microphone could not start. Try again, or type your message.'); }
  }
  function submit(event) {
    event.preventDefault();
    const text = input.value.trim();
    if (busy() || !text) return;
    stopRecognition(); stopSpeech(); announce('');
    const eventId = window.crypto && crypto.randomUUID ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
    state.pending = { event_id: eventId, text: input.value };
    refresh();
    post('streamlit:setComponentValue', { value: {
      protocol: 1, event_id: eventId, type: 'submit', source: state.source, text
    }});
    // Never automatically resend an unacknowledged submission.
    window.clearTimeout(state.pendingTimer);
    state.pendingTimer = window.setTimeout(() => {
      if (state.pending && state.pending.event_id === eventId) {
        announce('The app has not confirmed this message yet. Your draft is preserved. Refresh the page if the connection does not recover.');
      }
    }, 20000);
  }
  form.addEventListener('submit', submit);
  input.addEventListener('input', () => { state.source = 'text'; refresh(); });
  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); form.requestSubmit(); }
  });
  talk.addEventListener('click', startRecognition);
  read.addEventListener('click', speakReply);
  stop.addEventListener('click', stopSpeech);
  voice.addEventListener('change', () => {
    state.audioActivated = voice.checked;
    if (!voice.checked) stopSpeech();
    announce(voice.checked ? 'Future replies will be spoken. Read reply plays the current one.' : 'Voice replies are off. Text stays available.');
  });
  $('pet-button').addEventListener('click', () => {
    if (busy()) return;
    state.happyUntil = Date.now() + 1600;
    refresh(); window.setTimeout(refresh, 1650);
  });
  document.querySelectorAll('[data-draft]').forEach(button => button.addEventListener('click', () => {
    if (busy()) return;
    input.value = button.dataset.draft; state.source = 'text'; state.draftReady = false;
    input.focus(); refresh();
  }));
  function render(args, hostDisabled) {
    const nextSession = String(args.session_id || '');
    const first = !state.initialized || nextSession !== state.session;
    if (first) {
      stopRecognition(); stopSpeech();
      state.session = nextSession;
      state.initialized = true;
      state.lastReplyKey = stored(`pip-seen:${state.session}`) || '';
      state.pending = null; state.transcribing = '';
      state.audioActivated = false; voice.checked = false;
    }
    state.phase = String(args.phase || 'idle');
    state.disabled = !!(hostDisabled || args.disabled);
    state.elevenlabs = !!args.elevenlabs_enabled;
    state.petName = String(args.pet_name || 'Pip');
    $('room-name').textContent = `${state.petName}'s place`;
    $('pet-button').textContent = `Pet ${state.petName}`;
    input.placeholder = `Tell ${state.petName} something about you…`;
    if (state.pending && args.ack_event_id === state.pending.event_id) {
      if (input.value === state.pending.text) input.value = '';
      state.pending = null; state.draftReady = false;
      window.clearTimeout(state.pendingTimer);
      announce('');
    }
    const transcript = args.transcript;
    if (state.transcribing && transcript && transcript.id === state.transcribing) {
      state.transcribing = '';
      window.clearTimeout(state.transcribeTimer);
      const words = typeof transcript.text === 'string' ? transcript.text.trim() : '';
      if (transcript.error || !words) {
        announce(transcript.error || 'I didn’t catch that. Try Talk again, or type.');
      } else {
        // Append to the existing draft rather than destroying typed text.
        input.value = [input.value.trim(), words].filter(Boolean).join(' ').slice(0, 4000);
        state.source = 'speech'; state.draftReady = true;
        announce('Check what I heard, make any changes, then Send.');
        input.focus();
      }
    }
    const reply = args.reply;
    state.reply = reply && typeof reply.text === 'string' ? reply : null;
    const key = replyKey(state.reply);
    const speech = args.speech_audio;
    if (state.pendingAudio && speech && speech.id === state.pendingAudio.id && !busy()) {
      const pending = state.pendingAudio;
      state.pendingAudio = null; state.audioLoading = false;
      window.clearTimeout(state.speechTimer);
      if (pending.version === state.audioVersion && pending.key === key && speech.reply_id === state.reply.id) {
        if (typeof speech.audio === 'string' && speech.audio && speech.audio.length <= 2700000) {
          audioCache.set(key, speech.audio);
          if (audioCache.size > 12) audioCache.delete(audioCache.keys().next().value);
          playCloudAudio(speech.audio, pending.version);
        } else {
          announce(`${speech.error || 'ElevenLabs could not generate audio.'} ${hasSpeech ? 'Using the browser voice.' : 'You can still read the reply.'}`);
          browserSpeech(pending.version);
        }
      }
    }
    if (key && key !== state.lastReplyKey) {
      state.lastReplyKey = key; store(`pip-seen:${state.session}`, key);
      if (!first && state.reply && ['saved', 'changed', 'kept_both'].includes(state.reply.kind)) {
        state.happyUntil = Date.now() + 1600; window.setTimeout(refresh, 1650);
      }
      if (!first && voice.checked && state.audioActivated && stored(`pip-spoken:${state.session}`) !== key) state.autoSpeakKey = key;
    }
    if (state.autoSpeakKey && state.autoSpeakKey === key && !busy()) {
      state.autoSpeakKey = '';
      if (voice.checked && state.audioActivated && stored(`pip-spoken:${state.session}`) !== key) speakReply();
    }
    if (state.disabled || state.phase === 'thinking') {
      stopRecognition();
      // Streamlit temporarily disables components while fulfilling a speech
      // request. Keep that request alive; a real conversation turn cancels it.
      if ((!state.pendingAudio && !state.autoSpeakKey) || args.disabled || state.phase === 'thinking') stopSpeech();
    }
    $('suggestions').hidden = !!state.reply;
    refresh(); height();
  }
  window.addEventListener('message', event => {
    if (event.source !== window.parent) return;
    const data = event.data || {};
    if (data.type !== 'streamlit:render') return;
    window.clearInterval(readyTimer);
    render(data.args || {}, data.disabled);
  });
  const readyTimer = window.setInterval(() => {
    post('streamlit:componentReady', { apiVersion: 1 }); height();
  }, 150);
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(height).observe($('console'));
  document.fonts.ready.then(height);
  window.addEventListener('pagehide', () => {
    stopRecognition(); stopSpeech(); window.clearInterval(readyTimer); window.clearTimeout(state.pendingTimer);
  });
  refresh(); height();
})();
