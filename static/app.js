const languageSelect = document.getElementById('language');
const conversation = document.getElementById('conversation');
const micButton = document.getElementById('micButton');
const micLabel = document.getElementById('micLabel');
const voiceStatus = document.getElementById('voiceStatus');
const textInput = document.getElementById('textInput');
const sendButton = document.getElementById('sendButton');
const receipt = document.getElementById('receipt');
const steps = [...document.querySelectorAll('.steps li')];

let recognition = null;
let listening = false;
let busy = false;
let history = [];
let complaint = { category: '', location: '', description: '' };
let currentIntent = 'conversation';

const languageNames = { 'en-IN': 'English', 'hi-IN': 'Hindi', 'mr-IN': 'Marathi' };

function addMessage(text, who = 'assistant') {
  const row = document.createElement('div');
  row.className = `message ${who}`;
  const avatar = document.createElement('span');
  avatar.className = 'avatar';
  avatar.textContent = who === 'assistant' ? 'J' : 'You';
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  const p = document.createElement('p');
  p.textContent = text;
  bubble.appendChild(p);
  row.append(avatar, bubble);
  conversation.appendChild(row);
  conversation.scrollTop = conversation.scrollHeight;
}
function speak(text, lang = languageSelect.value) {
  if (!('speechSynthesis' in window)) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = lang;
  utterance.rate = 0.94;
  window.speechSynthesis.speak(utterance);
}
function setStep(index) {
  steps.forEach((step, i) => step.classList.toggle('active', i === index));
}
function addOfficialLinks(links) {
  if (!Array.isArray(links) || !links.length) return;
  const allowed = new Set([
    'https://grievances.maharashtra.gov.in/',
    'https://gr.maharashtra.gov.in/',
    'https://mahadbt.maharashtra.gov.in/home/index',
    'https://pgportal.gov.in/'
  ]);
  const row = document.createElement('div');
  row.className = 'message assistant';
  const avatar = document.createElement('span');
  avatar.className = 'avatar';
  avatar.textContent = 'J';
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  const heading = document.createElement('b');
  heading.textContent = 'Official starting points';
  bubble.appendChild(heading);
  links.forEach(link => {
    if (!link || !allowed.has(link.url)) return;
    const p = document.createElement('p');
    const a = document.createElement('a');
    a.href = link.url;
    a.target = '_blank';
    a.rel = 'noopener noreferrer';
    a.textContent = link.title || link.url;
    p.appendChild(a);
    bubble.appendChild(p);
  });
  if (bubble.children.length > 1) {
    row.append(avatar, bubble);
    conversation.appendChild(row);
  }
}
function renderReview() {
  const row = document.createElement('div');
  row.className = 'message assistant';
  const avatar = document.createElement('span');
  avatar.className = 'avatar';
  avatar.textContent = 'J';
  const bubble = document.createElement('div');
  bubble.className = 'bubble review-bubble';
  const title = document.createElement('b');
  title.textContent = 'Please review your complaint';
  bubble.appendChild(title);
  [['Issue', complaint.category], ['Location', complaint.location], ['Details', complaint.description]].forEach(([label, value]) => {
    const item = document.createElement('p');
    item.textContent = `${label}: ${value}`;
    bubble.appendChild(item);
  });
  const note = document.createElement('p');
  note.className = 'notice';
  note.textContent = 'This prototype can save a JanMitra demo record. It has not submitted anything to a government department.';
  bubble.appendChild(note);
  const actions = document.createElement('div');
  actions.className = 'review-actions';
  const confirm = document.createElement('button');
  confirm.textContent = 'Confirm & save demo';
  confirm.type = 'button';
  confirm.onclick = saveComplaint;
  const edit = document.createElement('button');
  edit.textContent = 'Start over';
  edit.type = 'button';
  edit.className = 'secondary-action';
  edit.onclick = resetFlow;
  actions.append(confirm, edit);
  bubble.appendChild(actions);
  row.append(avatar, bubble);
  conversation.appendChild(row);
  conversation.scrollTop = conversation.scrollHeight;
  setStep(2);
  speak('Please review the complaint. Confirm only if all details are correct.');
}
async function saveComplaint() {
  const buttons = document.querySelectorAll('.review-actions button');
  buttons.forEach(button => button.disabled = true);
  try {
    const response = await fetch('/api/complaints', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...complaint, language: languageSelect.value })
    });
    if (!response.ok) throw new Error('Could not save complaint');
    const data = await response.json();
    addMessage(`Saved in JanMitra demo. Your demo reference is ${data.reference_id}. This is not an official government complaint number.`);
    setStep(3);
    receipt.classList.remove('hidden');
    receipt.replaceChildren();
    const heading = document.createElement('h3');
    heading.textContent = 'Your demo complaint is saved';
    const ref = document.createElement('div');
    ref.className = 'reference';
    ref.textContent = data.reference_id;
    const notice = document.createElement('p');
    notice.className = 'notice';
    notice.textContent = data.notice;
    const again = document.createElement('button');
    again.type = 'button';
    again.className = 'recent-button';
    again.textContent = 'Start another conversation';
    again.onclick = resetFlow;
    receipt.append(heading, ref, notice, again);
    speak(`Your JanMitra demo complaint is saved. Reference number ${data.reference_id}.`);
  } catch {
    addMessage('I could not save this demo complaint. Please try again.');
    buttons.forEach(button => button.disabled = false);
  }
}
function resetFlow() {
  history = [];
  complaint = { category: '', location: '', description: '' };
  currentIntent = 'conversation';
  receipt.classList.add('hidden');
  conversation.replaceChildren();
  setStep(0);
  addMessage('Hello! I am JanMitra. You can talk to me naturally about civic complaints, government schemes or public services. What would you like help with?');
  speak('Hello! I am JanMitra. What would you like help with?');
}
function setBusy(value) {
  busy = value;
  sendButton.disabled = value;
  micButton.disabled = value;
  sendButton.textContent = value ? 'Thinking…' : 'Send';
}
async function processInput(raw) {
  const message = raw.trim();
  if (!message || busy) return;
  addMessage(message, 'user');
  history.push({ role: 'user', content: message });
  if (history.length > 16) history = history.slice(-16);
  setBusy(true);
  voiceStatus.textContent = 'JanMitra is thinking…';
  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message,
        language: languageSelect.value,
        history: history.slice(0, -1)
      })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || 'AI service unavailable');
    if (data.language && languageNames[data.language]) {
      languageSelect.value = data.language;
    }
    const reply = data.reply || 'Could you tell me a little more?';
    addMessage(reply);
    history.push({ role: 'assistant', content: reply });
    if (history.length > 16) history = history.slice(-16);
    speak(reply, data.language || languageSelect.value);
    currentIntent = data.intent || 'conversation';
    if (data.complaint) {
      complaint = {
        category: data.complaint.category || complaint.category,
        location: data.complaint.location || complaint.location,
        description: data.complaint.description || complaint.description
      };
    }
    addOfficialLinks(data.official_links);
    if (currentIntent === 'complaint') setStep(1);
    if (data.ready_for_review && complaint.category && complaint.location && complaint.description) {
      renderReview();
    }
    voiceStatus.textContent = data.ai_enabled
      ? 'AI assistant is ready. Speak naturally.'
      : 'Basic fallback is active. Add GEMINI_API_KEY to enable full AI conversation.';
  } catch (error) {
    const messageText = error.message.includes('Failed to fetch')
      ? 'I cannot reach the JanMitra server right now. Please check that the app is running.'
      : error.message;
    addMessage(messageText);
    voiceStatus.textContent = 'Could not get a response. Please try again.';
  } finally {
    setBusy(false);
    textInput.focus();
  }
}
function startRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    voiceStatus.textContent = 'Voice recognition is not available in this browser. Please use the text box or latest Chrome.';
    return;
  }
  if (listening && recognition) {
    recognition.stop();
    return;
  }
  recognition = new SpeechRecognition();
  recognition.lang = languageSelect.value;
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  recognition.onstart = () => {
    listening = true;
    micButton.classList.add('listening');
    micLabel.textContent = 'Listening… tap to stop';
    voiceStatus.textContent = `Listening in ${languageNames[languageSelect.value]}. Speak naturally.`;
  };
  recognition.onresult = event => {
    const transcript = event.results[0][0].transcript;
    voiceStatus.textContent = `Heard: “${transcript}”`;
    processInput(transcript);
  };
  recognition.onerror = event => {
    voiceStatus.textContent = event.error === 'not-allowed'
      ? 'Microphone permission denied. Allow microphone access in browser settings.'
      : `Voice input issue: ${event.error}. You can type instead.`;
  };
  recognition.onend = () => {
    listening = false;
    micButton.classList.remove('listening');
    micLabel.textContent = 'Tap to speak';
  };
  try { recognition.start(); }
  catch { voiceStatus.textContent = 'Microphone is busy. Please try again.'; }
}
micButton.addEventListener('click', startRecognition);
sendButton.addEventListener('click', () => {
  const value = textInput.value;
  if (value.trim()) {
    textInput.value = '';
    processInput(value);
  }
});
textInput.addEventListener('keydown', event => {
  if (event.key === 'Enter') sendButton.click();
});
languageSelect.addEventListener('change', () => {
  if (recognition && listening) recognition.stop();
  voiceStatus.textContent = `Language set to ${languageNames[languageSelect.value]}. Tap the microphone to speak.`;
});
document.getElementById('recentButton').addEventListener('click', loadRecent);
document.getElementById('closeRecent').addEventListener('click', () => {
  document.getElementById('recentSection').classList.add('hidden');
});
async function loadRecent() {
  const section = document.getElementById('recentSection');
  const list = document.getElementById('recentList');
  list.textContent = 'Loading…';
  section.classList.remove('hidden');
  try {
    const response = await fetch('/api/complaints');
    const data = await response.json();
    list.replaceChildren();
    if (!data.complaints.length) {
      list.textContent = 'No demo complaints saved yet.';
      return;
    }
    data.complaints.forEach(item => {
      const row = document.createElement('div');
      row.className = 'record';
      const left = document.createElement('div');
      const title = document.createElement('b');
      title.textContent = `${item.category} — ${item.location}`;
      const small = document.createElement('small');
      small.textContent = item.description;
      left.append(title, small);
      const code = document.createElement('code');
      code.textContent = item.reference_id;
      row.append(left, code);
      list.appendChild(row);
    });
  } catch {
    list.textContent = 'Could not load records.';
  }
}
if (!(window.SpeechRecognition || window.webkitSpeechRecognition)) {
  voiceStatus.textContent = 'Speech recognition may not be supported. Try the latest Google Chrome; text input is available.';
}
resetFlow();
