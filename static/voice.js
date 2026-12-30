// Capture one question per tap. Only finished recordings leave the browser.
const recordingTypes = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus', 'audio/webm'];

function microphoneError(error) {
  if (error.name === 'NotAllowedError' || error.name === 'SecurityError') {
    return 'Microphone access is blocked. Allow the microphone for this site, or open SmartAssist in Chrome or Edge.';
  }
  if (error.name === 'NotFoundError') return 'No microphone found. Connect one and try again.';
  if (error.name === 'NotReadableError') return 'Your microphone is busy. Close other recording apps and try again.';
  return error.message || 'Voice input failed. Try again or type your question.';
}

class VoiceInput {
  constructor(assistant, events) {
    this.assistant = assistant;
    this.events = events;
    this.controller = new AbortController();
    this.active = true;
    this.started = 0;
  }

  async start(useGroq) {
    try {
      if (!useGroq) return this.useBrowserRecognition();
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        throw new Error('Microphone recording is unavailable here. Open the local chat in Chrome or Edge.');
      }
      const mimeType = recordingTypes.find(type => MediaRecorder.isTypeSupported(type));
      if (!mimeType) throw new Error('This browser has no compatible recording format. Try Chrome or Edge.');
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true }
      });
      if (!this.active) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      this.stream = stream;
      this.recorder = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 64000 });
      const chunks = [];
      this.recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      this.recorder.onerror = () => this.fail('Recording failed. Check your microphone and try again.');
      this.recorder.onstop = () => {
        this.releaseMic();
        if (this.active) this.transcribe(new Blob(chunks, { type: mimeType }));
      };
      this.recorder.start();
      this.listening();
      this.detectSilence();
    } catch (error) {
      this.fail(microphoneError(error));
    }
  }

  listening() {
    this.started = Date.now();
    this.events.listening();
    this.clock = setInterval(() => {
      const seconds = Math.floor((Date.now() - this.started) / 1000);
      this.events.tick(seconds);
      if (seconds >= 45) this.finish();
    }, 250);
  }

  // Voice chat ends the turn after a pause. Dictation waits for the checkmark.
  detectSilence() {
    try {
      this.audio = new AudioContext();
      const meter = this.audio.createAnalyser();
      meter.fftSize = 1024;
      this.audio.createMediaStreamSource(this.stream).connect(meter);
      const samples = new Float32Array(meter.fftSize);
      let lastSound = 0, heard = 0;
      this.monitor = setInterval(() => {
        if (this.audio.state !== 'running') return;
        meter.getFloatTimeDomainData(samples);
        const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
        const now = Date.now();
        if (rms > .015) { heard++; lastSound = now; }
        if (this.assistant && heard >= 4 && now - lastSound > 1450) this.finish();
        else if (!heard && now - this.started > 11000) this.fail('No speech detected. Try again closer to your microphone.');
      }, 80);
    } catch { /* The finish button and recording limit also work without Web Audio. */ }
  }

  // Demo mode and non-Groq configurations use the browser's own recognizer.
  useBrowserRecognition() {
    const Recognizer = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognizer) throw new Error('Speech recognition is unavailable. Use Groq voice input or try Chrome.');
    this.recognizer = new Recognizer();
    this.recognizer.lang = document.documentElement.lang || 'en';
    this.recognizer.onstart = () => { if (this.active) this.listening(); };
    this.recognizer.onresult = event => this.complete(event.results[0][0].transcript);
    this.recognizer.onerror = event => this.fail(event.error === 'not-allowed'
      ? microphoneError({ name: 'NotAllowedError' }) : 'Speech recognition failed. Check your microphone and connection.');
    this.recognizer.onend = () => this.fail('No speech detected. Try speaking again.');
    this.recognizer.start();
  }

  finish() {
    if (!this.active || this.finishing) return;
    this.finishing = true;
    this.events.processing();
    if (this.recorder?.state === 'recording') this.recorder.stop();
    this.recognizer?.stop();
    this.releaseMic();
  }

  releaseMic() {
    clearInterval(this.clock);
    clearInterval(this.monitor);
    this.stream?.getTracks().forEach(track => track.stop());
    if (this.audio && this.audio.state !== 'closed') this.audio.close().catch(() => {});
    this.audio = null;
  }

  cancel() {
    this.active = false;
    this.controller.abort();
    if (this.recorder?.state === 'recording') this.recorder.stop();
    this.recognizer?.abort();
    this.releaseMic();
  }

  complete(text) {
    if (!this.active) return;
    if (!text?.trim()) return this.fail('No speech detected. Try again.');
    this.cancel();
    this.events.done(text.trim());
  }

  fail(message) {
    if (!this.active) return;
    this.cancel();
    this.events.error(message);
  }

  async transcribe(blob) {
    if (Date.now() - this.started < 450 || !blob.size) return this.fail('Recording too short. Try again.');
    try {
      const response = await fetch('/api/transcribe', {
        method: 'POST', headers: { 'X-SmartAssist': '1' }, body: blob, signal: this.controller.signal
      });
      const data = await response.json();
      if (!response.ok) return this.fail(data.error || 'Transcription failed. Please try again.');
      this.complete(data.text);
    } catch { this.fail('Could not reach SmartAssist. Check that the local server is running.'); }
  }
}

// Short utterances keep extended answers playable on desktop and mobile browsers.
class VoiceOutput {
  stop() {
    if (!this.current) return;
    const { done } = this.current;
    this.current = null;
    clearTimeout(this.timer);
    window.speechSynthesis.cancel();
    done();
  }

  speak(text, done) {
    this.stop();
    if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
      done('Speech playback is unavailable here. Try Chrome or Edge with a system voice installed.');
      return;
    }
    const plain = text.replace(/\x60{3}[\s\S]*?\x60{3}/g, ' Code is shown in the chat. ')
      .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*#_\x60]/g, '').replace(/\s+/g, ' ').trim();
    const chunks = plain.match(/.{1,155}(?:[.!?。！？]\s+|\s+|$)|.{1,155}/gu) || [];
    const playback = { done };
    this.current = playback;
    const next = () => {
      if (this.current !== playback) return;
      clearTimeout(this.timer);
      if (!chunks.length) { this.current = null; done(); return; }
      const utterance = new SpeechSynthesisUtterance(chunks.shift());
      playback.utterance = utterance;
      const script = [[/[஀-௿]/, 'ta-IN'], [/[ऀ-ॿ]/, 'hi-IN'], [/[ఀ-౿]/, 'te-IN'],
                      [/[一-鿿]/, 'zh-CN'], [/[؀-ۿ]/, 'ar']];
      const locale = script.find(([pattern]) => pattern.test(plain))?.[1];
      if (locale) utterance.lang = locale;
      utterance.onend = next;
      const fail = () => {
        if (this.current !== playback) return;
        clearTimeout(this.timer);
        this.current = null;
        window.speechSynthesis.cancel();
        done('Playback failed. Try the speaker beside the answer, or open the chat in Chrome or Edge.');
      };
      utterance.onerror = fail;
      this.timer = setTimeout(fail, 35000);
      try { window.speechSynthesis.speak(utterance); } catch { fail(); }
    };
    next();
  }
}
