const $ = selector => document.querySelector(selector);
const input = $('#message-input');
const sidebar = $('#sidebar');
const voice = $('#voice');
const output = new VoiceOutput();
let chats = [], messages = [], currentId = null, busy = false, capture = null;
let groqVoice = false;

function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const use = document.createElementNS(svg.namespaceURI, 'use');
  svg.classList.add('icon');
  svg.setAttribute('aria-hidden', 'true');
  use.setAttribute('href', '#i-' + name);
  svg.append(use);
  return svg;
}
function labelButton(button, name, label) {
  button.replaceChildren(icon(name));
  button.setAttribute('aria-label', label);
  button.title = label;
}
function notice(text = '') {
  $('#notice').textContent = text;
  $('#notice').hidden = !text;
}
async function api(path, options = {}) {
  const response = await fetch(path, { ...options, headers: { 'Content-Type': 'application/json', 'X-SmartAssist': '1' } });
  let body;
  try { body = await response.json(); }
  catch { throw new Error('Unexpected server response. Please restart SmartAssist.'); }
  if (!response.ok) throw new Error(body.error || 'Something went wrong. Please try again.');
  return body;
}
function updateControls() {
  const draft = !!input.value.trim();
  const locked = busy || !!capture;
  const dictating = capture && !capture.assistant;
  $('#send-button').hidden = !draft || !!dictating;
  $('#send-button').disabled = locked || !draft;
  $('#voice-button').hidden = draft || !!dictating;
  $('#voice-button').disabled = locked;
  input.hidden = !!dictating;
  input.readOnly = locked;
  $('#dictation').hidden = !dictating;
  $('#chat-form').classList.toggle('recording', !!dictating);
  $('#mic').disabled = busy || (!!capture && (!dictating || !capture.started || capture.finishing));
  labelButton($('#mic'), dictating ? 'check' : 'mic', dictating ? 'Finish dictation' :
    groqVoice ? 'Dictate a message using Groq' : 'Dictate a message');
  for (const el of document.querySelectorAll('#new-chat, #menu-toggle, #drawer-new, #open-voice, .suggestion, .history-item, .read')) {
    el.disabled = locked;
  }
  $('#delete-chat').disabled = locked || !currentId;
  $('#export-chat').disabled = !messages.length;
}
function setDraft(text) {
  input.value = text;
  resizeDraft();
  updateControls();
}
function resizeDraft() {
  input.style.height = 'auto';
  input.style.height = input.scrollHeight + 'px';
  $('#chat-form').classList.toggle('multiline', input.scrollHeight > 50);
}
function displayTitle(title) {
  return title.length === 55 ? title.trimEnd() + '…' : title;
}
function renderHistory() {
  const query = $('#search').value.trim().toLowerCase();
  const list = $('#chat-list');
  list.replaceChildren();
  $('#chat-count').textContent = chats.length;
  const visible = chats.filter(chat => chat.title.toLowerCase().includes(query));
  if (!visible.length) {
    const empty = document.createElement('p');
    empty.className = 'history-empty';
    empty.textContent = query ? 'No matching chats.' : 'Your chats will appear here.';
    list.append(empty);
  }
  for (const chat of visible) {
    const button = document.createElement('button');
    button.className = 'history-item';
    if (chat.id === currentId) { button.classList.add('active'); button.setAttribute('aria-current', 'page'); }
    const title = document.createElement('span');
    title.textContent = displayTitle(chat.title);
    button.append(icon('bubble'), title);
    button.disabled = busy || !!capture;
    button.title = chat.title;
    button.onclick = () => openChat(chat.id);
    list.append(button);
  }
}
async function refreshHistory() { chats = (await api('/api/chats')).chats; renderHistory(); }

function renderContent(container, content) {
  // Only create text nodes and known elements, never render untrusted HTML.
  content.split(/\x60{3}/g).forEach((part, index) => {
    if (index % 2) {
      const pre = document.createElement('pre'), code = document.createElement('code');
      code.textContent = part.replace(/^[\w+-]*\n/, '').trimEnd();
      pre.append(code);
      container.append(pre);
    } else if (part.trim()) {
      const p = document.createElement('div');
      p.className = 'message-text';
      for (const token of part.trim().split(/(\*\*[^*\n]+\*\*|\x60[^\x60\n]+\x60)/g)) {
        const delimiter = token.startsWith('**') && token.endsWith('**') ? 2 :
          token.startsWith('\x60') && token.endsWith('\x60') ? 1 : 0;
        if (!delimiter) { p.append(token); continue; }
        const span = document.createElement(delimiter === 1 ? 'code' : 'strong');
        span.textContent = token.slice(delimiter, -delimiter);
        p.append(span);
      }
      container.append(p);
    }
  });
}
function messageActions(content) {
  const actions = document.createElement('div');
  actions.className = 'message-actions';
  const copy = document.createElement('button');
  copy.className = 'round';
  labelButton(copy, 'copy', 'Copy response');
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(content);
      labelButton(copy, 'check', 'Copied');
      setTimeout(() => labelButton(copy, 'copy', 'Copy response'), 1800);
    } catch { notice('Select the answer to copy it, or download the conversation.'); }
  };
  const read = document.createElement('button');
  read.className = 'round read';
  labelButton(read, 'speaker', 'Read aloud');
  read.onclick = () => {
    const playing = read.getAttribute('aria-pressed') === 'true';
    output.stop();
    if (playing) return;
    notice();
    labelButton(read, 'stop', 'Stop reading');
    read.setAttribute('aria-pressed', 'true');
    output.speak(content, error => {
      labelButton(read, 'speaker', 'Read aloud');
      read.setAttribute('aria-pressed', 'false');
      if (error) notice(error);
    });
  };
  actions.append(copy, read);
  return actions;
}
function addMessage(role, content, pending = false) {
  const article = document.createElement('article');
  article.className = 'message ' + role + (pending ? ' pending' : '');
  if (role === 'assistant') {
    const label = document.createElement('div');
    label.className = 'message-label';
    const logo = document.createElement('img');
    logo.alt = '';
    logo.src = '/static/mark.svg';
    label.append(logo, 'SmartAssist');
    article.append(label);
    renderContent(article, content);
    if (!pending) article.append(messageActions(content));
  } else {
    const text = document.createElement('div');
    text.className = 'message-text';
    text.textContent = content;
    article.append(text);
  }
  $('#messages').append(article);
  return article;
}
function renderMessages() {
  $('#welcome').hidden = !!messages.length;
  $('#thread').hidden = !messages.length;
  $('#messages').replaceChildren();
  messages.forEach(message => addMessage(message.role, message.content));
  updateControls();
}
function scrollToBottom() { const panel = $('#messages'); panel.scrollTop = panel.scrollHeight; }
async function openChat(id) {
  if (busy || capture) return;
  output.stop();
  busy = true;
  updateControls();
  try {
    notice();
    const data = await api('/api/chats/' + id);
    currentId = id;
    messages = data.messages;
    $('#chat-title').textContent = displayTitle(data.chat.title);
    setDraft('');
    renderMessages();
    renderHistory();
    scrollToBottom();
    sidebar.close();
  } catch (error) { sidebar.close(); notice(error.message); }
  finally { busy = false; updateControls(); }
}
function resetChat() {
  if (busy || capture) return;
  output.stop();
  currentId = null;
  messages = [];
  $('#chat-title').textContent = 'New chat';
  notice();
  setDraft('');
  renderMessages();
  renderHistory();
  sidebar.close();
  input.focus();
}

async function send(fromVoice = false) {
  const content = input.value.trim();
  if (!content || busy || capture) return;
  output.stop();
  busy = true;
  notice();
  setDraft('');
  $('#welcome').hidden = true;
  $('#thread').hidden = false;
  addMessage('user', content);
  const pending = addMessage('assistant', 'Thinking…', true);
  scrollToBottom();
  try {
    if (!currentId) {
      const chat = await api('/api/chats', { method: 'POST' });
      currentId = chat.id;
    }
    const result = await api('/api/chats/' + currentId + '/messages', {
      method: 'POST', body: JSON.stringify({ message: content })
    });
    messages.push({ role: 'user', content }, { role: 'assistant', content: result.answer });
    $('#chat-title').textContent = displayTitle(result.title);
    pending.remove();
    const reply = addMessage('assistant', result.answer);
    const panel = $('#messages');
    panel.scrollTop = Math.max(0, panel.scrollTop + reply.getBoundingClientRect().top - panel.getBoundingClientRect().top - 70);
    if (fromVoice && voice.open) speakAnswer(result.answer);
  } catch (error) {
    setDraft(content);
    renderMessages();
    scrollToBottom();
    notice(error.message);
    if (fromVoice && voice.open) setVoice('error', 'Couldn’t send', error.message, 'Close', 'close');
  } finally {
    busy = false;
    updateControls();
    if (!voice.open && !fromVoice) input.focus();
    try { await refreshHistory(); } catch { notice('Could not refresh history. Reload the page to try again.'); }
  }
}

function setVoice(state, title, text, action, glyph) {
  voice.dataset.state = state;
  $('#voice-state').textContent = title;
  $('#voice-text').textContent = text;
  $('#voice-text').scrollTop = 0;
  const button = $('#voice-action');
  button.disabled = !action;
  button.replaceChildren(icon(glyph || 'wave'), action || 'Please wait…');
}
function openVoice() {
  if (busy || capture) return;
  if (input.value.trim()) { notice('Send or clear your draft first, or use the mic to add to it.'); input.focus(); return; }
  output.stop();
  notice();
  $('#voice-info').textContent = groqVoice
    ? 'Audio is sent to Groq for transcription. Each recording lasts up to 45 seconds.'
    : 'Voice input uses your browser’s speech service. Each recording lasts up to 45 seconds.';
  setVoice('ready', 'Ready to talk', 'Ask a question, then pause. I’ll send it and read the answer aloud.', 'Start talking', 'mic');
  voice.showModal();
}
function speakAnswer(answer) {
  setVoice('speaking', 'Speaking…', answer, 'Stop speaking', 'stop');
  output.speak(answer, error => {
    if (voice.open) setVoice('done', error ? 'Answer ready' : 'Anything else?',
      error ? error + '\n\n' + answer : answer, 'Ask another question', 'mic');
  });
}
function cancelCapture() {
  if (!capture) return;
  capture.cancel();
  capture = null;
  updateControls();
  resizeDraft();
}
function record(assistant) {
  if (capture || busy) return;
  output.stop();
  notice();
  $('#record-clock').textContent = '';
  $('#record-state').textContent = 'Opening mic…';
  if (assistant) setVoice('starting', 'Opening microphone…', 'Allow microphone access if prompted.', 'Cancel', 'close');
  capture = new VoiceInput(assistant, {
    listening() {
      if (assistant) setVoice('listening', 'Listening…', 'Pause or tap Finish to send your question.', 'Finish', 'check');
      else $('#record-state').textContent = 'Listening…';
      updateControls();
    },
    tick(seconds) {
      const time = '0:' + String(seconds).padStart(2, '0');
      if (assistant) $('#voice-state').textContent = 'Listening · ' + time;
      else $('#record-clock').textContent = time;
    },
    processing() {
      if (assistant) setVoice('transcribing', 'Transcribing…', 'Turning your speech into text.', 'Cancel', 'close');
      else $('#record-state').textContent = 'Transcribing…';
      updateControls();
    },
    done(text) {
      capture = null;
      const draft = [input.value.trimEnd(), text].filter(Boolean).join(' ');
      updateControls();
      if (draft.length > input.maxLength) {
        if (assistant) voice.close();
        notice('The recording would exceed 4,000 characters. Try a shorter message.');
        return;
      }
      setDraft(draft);
      if (assistant && voice.open) {
        setVoice('thinking', 'Thinking…', text);
        send(true);
      } else {
        input.focus();
        input.setSelectionRange(draft.length, draft.length);
      }
    },
    error(message) {
      capture = null;
      updateControls();
      if (assistant && voice.open) setVoice('retry', 'Can’t hear you', message, 'Try again', 'mic');
      else notice(message);
    }
  });
  updateControls();
  capture.start(groqVoice);
}
$('#open-voice').onclick = $('#voice-button').onclick = openVoice;
$('#close-voice').onclick = () => voice.close();
voice.onclose = () => { cancelCapture(); output.stop(); };
$('#voice-action').onclick = () => {
  switch (voice.dataset.state) {
    case 'starting': case 'transcribing': case 'error': voice.close(); break;
    case 'listening': capture?.finish(); break;
    case 'speaking': output.stop(); break;
    case 'ready': case 'retry': case 'done': record(true); break;
  }
};
$('#mic').onclick = () => capture ? capture.finish() : record(false);
$('#cancel-dictation').onclick = () => { cancelCapture(); input.focus(); };
function stopVoice() {
  cancelCapture();
  output.stop();
  if (voice.open) voice.close();
}
window.addEventListener('pagehide', stopVoice);
document.addEventListener('visibilitychange', () => { if (document.hidden) stopVoice(); });

$('#chat-form').onsubmit = event => { event.preventDefault(); send(); };
input.oninput = () => { resizeDraft(); updateControls(); };
input.onkeydown = event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $('#chat-form').requestSubmit();
  }
};
$('#new-chat').onclick = $('#drawer-new').onclick = resetChat;
$('#menu-toggle').onclick = () => { sidebar.showModal(); $('#search').focus(); };
$('#close-sidebar').onclick = () => sidebar.close();
sidebar.onclick = event => {
  const rect = sidebar.getBoundingClientRect();
  if (event.target === sidebar && (event.clientX > rect.right || event.clientX < rect.left ||
      event.clientY < rect.top || event.clientY > rect.bottom)) sidebar.close();
};
$('#search').oninput = renderHistory;
document.querySelectorAll('.suggestion').forEach(button => {
  button.onclick = () => { setDraft(button.dataset.prompt); send(); };
});
$('#delete-chat').onclick = async () => {
  if (!currentId || busy || capture || !confirm('Delete this chat and its messages permanently?')) return;
  try {
    await api('/api/chats/' + currentId, { method: 'DELETE' });
    resetChat();
    await refreshHistory();
  } catch (error) { notice(error.message); }
};
$('#export-chat').onclick = () => {
  if (!messages.length) return;
  const text = '# ' + $('#chat-title').textContent + '\n\n' +
    messages.map(m => '## ' + (m.role === 'user' ? 'You' : 'SmartAssist') + '\n\n' + m.content).join('\n\n');
  const url = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = 'smartassist-conversation.md';
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const dark = theme === 'dark';
  labelButton($('#theme-toggle'), dark ? 'sun' : 'moon', dark ? 'Light mode' : 'Dark mode');
}
try { applyTheme(localStorage.getItem('smartassist-theme') || 'dark'); }
catch { applyTheme('dark'); }
$('#theme-toggle').onclick = () => {
  const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  applyTheme(theme);
  try { localStorage.setItem('smartassist-theme', theme); } catch {}
};
document.addEventListener('keydown', event => {
  if (event.altKey && event.key.toLowerCase() === 'n' && !voice.open) { event.preventDefault(); resetChat(); }
  if (event.key === 'Escape' && !voice.open && !sidebar.open) { stopVoice(); notice(); }
});
async function init() {
  updateControls();
  const badge = $('#mode-pill');
  try {
    const status = await api('/api/status');
    groqVoice = status.mode === 'live' && status.provider === 'groq';
    badge.dataset.mode = status.mode;
    badge.textContent = status.mode === 'demo' ? 'Demo mode' :
      (status.model === 'openai/gpt-oss-20b' ? 'GPT-OSS 20B' : groqVoice ? 'Groq' : 'OpenAI');
    badge.title = status.mode === 'demo' ? 'Scripted examples only' : 'Configured model · ' + status.model;
    if (status.mode === 'demo') $('#footer-hint').textContent = 'Demo mode uses scripted replies. Connect a key for general questions.';
    updateControls();
    await refreshHistory();
  } catch (error) { badge.textContent = 'Offline'; notice(error.message); }
}
init();
