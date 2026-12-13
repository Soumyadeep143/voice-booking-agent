const $ = (id) => document.getElementById(id);
const terminal = (state) => state === 'booked' || state === 'ended';
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const canRecord = Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
const canSpeak = 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window;
const useLatest = () => { $('transcript').scrollTop = $('transcript').scrollHeight; };
window.addEventListener('resize', useLatest);
let call = null;
let busy = false;
let listening = false;
let stopRecording = null;
let localEnabled = false;
let micLimit;
let renderedCall;
let renderedTurns = 0;

$('tts').disabled = !canSpeak;
if (!canSpeak) $('tts').checked = false;
if (!SpeechRecognition) $('stt').options[0].disabled = true;

const labels = {choose_slot: 'Choose a slot', confirm_slot: 'Awaiting confirmation', booked: 'Booked', ended: 'Call ended'};

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const {detail} = await response.json().catch(() => ({}));
    const error = new Error(typeof detail === 'string' ? detail : `Request failed (${response.status}).`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

function notice(text, error = false) {
  $('notice').textContent = text;
  $('notice').classList.toggle('error', error);
}

function speak(text) {
  if (!canSpeak || !$('tts').checked) return;
  speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = 'en-IN';
  utterance.rate = 1;
  utterance.onerror = (event) => {
    if (!['canceled', 'interrupted'].includes(event.error)) {
      notice('Spoken playback is unavailable. The agent reply is in the transcript.', true);
    }
  };
  speechSynthesis.speak(utterance);
}

function syncControls() {
  const inactive = !call || terminal(call.state) || busy || listening;
  $('start').disabled = busy || listening || Boolean(call && !terminal(call.state));
  $('start').textContent = call ? 'New call' : 'Start call';
  for (const id of ['text', 'send', 'silence']) $(id).disabled = inactive;
  const canUseMic = $('stt').value === 'local' ? localEnabled && canRecord : Boolean(SpeechRecognition);
  $('mic').disabled = !stopRecording && (inactive || !canUseMic);
  $('mic').textContent = stopRecording ? 'Stop & transcribe' : listening ? 'Listening…' : 'Use mic';
  $('stt').disabled = busy || listening || (!localEnabled && !SpeechRecognition);
  for (const button of $('slots').querySelectorAll('button')) button.disabled = inactive;
}

function render() {
  if (!call) return syncControls();
  $('state').textContent = labels[call.state];
  $('call-id').textContent = `Call ${call.call_id.slice(0, 8)}`;
  const transcript = $('transcript');
  if (renderedCall !== call.call_id) {
    transcript.replaceChildren();
    renderedCall = call.call_id;
    renderedTurns = 0;
  }
  for (const turn of call.transcript.slice(renderedTurns)) {
    const bubble = document.createElement('div');
    bubble.className = `turn ${turn.speaker}`;
    const label = document.createElement('span');
    label.className = 'speaker';
    label.textContent = turn.speaker === 'agent' ? 'Studio Desk' : 'You';
    const body = document.createElement('p');
    body.textContent = turn.text;
    bubble.append(label, body);
    transcript.append(bubble);
  }
  if (renderedTurns !== call.transcript.length) useLatest();
  renderedTurns = call.transcript.length;
  $('slots').replaceChildren();
  for (const slot of call.available_slots) {
    const item = document.createElement('li');
    const button = document.createElement('button');
    const number = document.createElement('b');
    number.textContent = slot.number;
    button.type = 'button';
    button.className = call.selected_slot_id === slot.id ? 'selected' : '';
    button.append(number, document.createTextNode(slot.label));
    button.addEventListener('click', () => sendTurn(`option ${slot.number}`, 'text'));
    item.append(button);
    $('slots').append(item);
  }
  if (!call.available_slots.length) {
    const item = document.createElement('li');
    item.className = 'sub';
    item.textContent = 'No open slots remain.';
    $('slots').append(item);
  }
  $('confirmation').hidden = !call.booking;
  if (call.booking) {
    const title = document.createElement('strong');
    title.textContent = `Booking ${call.booking.id}`;
    $('confirmation').replaceChildren(title, document.createTextNode(call.booking.label));
  }
  const record = $('record');
  record.hidden = false;
  record.href = `/api/calls/${call.call_id}`;
  record.download = `studio-desk-${call.call_id}.json`;
  syncControls();
}

const readyMessage = 'Use mic or type a reply. Select an option, then say or type “yes” to confirm.';
$('start').addEventListener('click', async () => {
  if (busy || listening) return;
  busy = true;
  if (canSpeak) speechSynthesis.cancel();
  syncControls();
  try {
    call = await api('/api/calls', {method: 'POST'});
    render();
    notice(readyMessage);
    speak(call.transcript.at(-1).text);
  } catch (error) {
    notice(`Couldn't start the call. ${error.message}`, true);
  } finally {
    busy = false;
    syncControls();
  }
});

async function sendTurn(text, channel, event = 'utterance') {
  if (!call || terminal(call.state) || busy || listening) return;
  busy = true;
  syncControls();
  try {
    const revision = call.revision;
    call = await api(`/api/calls/${call.call_id}/turns`, {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({revision, event, text, channel}),
    });
    if (channel === 'text' && event === 'utterance' && $('text').value.trim() === text) $('text').value = '';
    render();
    notice(terminal(call.state) ? 'Call saved. Download the JSON to see the transcript and booking record.' : readyMessage);
    speak(call.transcript.at(-1).text);
  } catch (error) {
    // A failed response can arrive after a commit. Reconcile before accepting another turn.
    try {
      call = await api(`/api/calls/${call.call_id}`);
      render();
      notice('The turn did not return normally. The saved call was refreshed; check the transcript before retrying.', true);
    } catch {
      notice(`Couldn't send the turn or verify the saved call. ${error.message}`, true);
    }
  } finally {
    busy = false;
    syncControls();
  }
}

$('turn-form').addEventListener('submit', (event) => {
  event.preventDefault();
  const text = $('text').value.trim();
  if (text) sendTurn(text, 'text');
});
$('silence').addEventListener('click', () => sendTurn('', 'text', 'silence'));
$('tts').addEventListener('change', () => { if (canSpeak && !$('tts').checked) speechSynthesis.cancel(); });

function finishMic() {
  listening = false;
  stopRecording = null;
  clearTimeout(micLimit);
  syncControls();
}

function listenWithBrowser() {
  const recognition = new SpeechRecognition();
  recognition.lang = 'en-IN';
  recognition.interimResults = false;
  recognition.continuous = false;
  let result = null;
  let failure = null;
  let timedOut = false;
  recognition.onresult = (event) => { result = event.results[event.resultIndex][0].transcript.trim(); };
  recognition.onerror = (event) => { failure = event.error; };
  recognition.onstart = () => {
    notice('Listening for one reply…');
    micLimit = setTimeout(() => { timedOut = true; recognition.abort(); }, 10000);
  };
  recognition.onend = () => {
    finishMic();
    if (result) sendTurn(result.slice(0, 300), 'browser-speech');
    else if (failure === 'no-speech' || (timedOut && (!failure || failure === 'aborted'))) {
      sendTurn('', 'browser-speech', 'silence');
    } else {
      notice(failure ? `Browser recognition couldn't listen (${failure}). Try local Whisper or type your reply.` : 'No transcript returned. Try the mic again or type your reply.', true);
    }
  };
  try { recognition.start(); }
  catch (error) { finishMic(); notice(`Couldn't start browser recognition. ${error.message}`, true); }
}

async function listenWithWhisper() {
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio: true});
    const mimeType = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4']
      .find((mime) => MediaRecorder.isTypeSupported(mime));
    const recorder = new MediaRecorder(stream, mimeType ? {mimeType} : {});
    const chunks = [];
    let failed = false;
    recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
    recorder.onerror = () => {
      failed = true;
      stream.getTracks().forEach((track) => track.stop());
      finishMic();
      notice('The recording failed. You can still type your reply.', true);
    };
    recorder.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop());
      clearTimeout(micLimit);
      stopRecording = null;
      if (failed) return;
      syncControls();
      notice('Transcribing locally. The first run may need to download the Whisper model.');
      try {
        const blob = new Blob(chunks, {type: recorder.mimeType || chunks[0]?.type || 'audio/webm'});
        const result = await api('/api/transcribe', {method: 'POST', headers: {'X-Studio-Audio': '1'}, body: blob});
        finishMic();
        sendTurn(result.text, 'local-whisper', result.text ? 'utterance' : 'silence');
      } catch (error) {
        finishMic();
        notice(`${error.message} You can still type your reply.`, true);
      }
    };
    recorder.start();
    stopRecording = () => {
      stopRecording = null;
      if (recorder.state === 'recording') recorder.stop();
      syncControls();
    };
    micLimit = setTimeout(() => stopRecording?.(), 8000);
    notice('Recording. Select “Stop & transcribe” when done, or wait 8 seconds.');
    syncControls();
  } catch (error) {
    stream?.getTracks().forEach((track) => track.stop());
    finishMic();
    notice(`Couldn't start recording (${error.name}). You can still type your reply.`, true);
  }
}

$('mic').addEventListener('click', () => {
  if (stopRecording) return stopRecording();
  if (!call || busy || listening || terminal(call.state)) return;
  if (canSpeak) speechSynthesis.cancel();
  listening = true;
  notice('Waiting for microphone…');
  syncControls();
  if ($('stt').value === 'local') listenWithWhisper();
  else listenWithBrowser();
});

function audioHelp() {
  $('audio-help').textContent = $('stt').value === 'local'
    ? 'Each recording goes to the local server for transcription. Raw audio is not saved.'
    : SpeechRecognition ? 'Browser speech may use your browser vendor’s online service. Text is always available.'
      : 'Browser recognition is unavailable here. Use text or enable local Whisper on the server.';
  syncControls();
}
$('stt').addEventListener('change', audioHelp);
api('/api/config').then((config) => {
  localEnabled = config.local_whisper && canRecord;
  $('stt').options[1].disabled = !localEnabled;
  if (!SpeechRecognition && localEnabled) $('stt').value = 'local';
  audioHelp();
}).catch(() => audioHelp());
audioHelp();
