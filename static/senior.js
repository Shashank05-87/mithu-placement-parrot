// The senior page: microphone, voice, turn-taking and live cards.
const SPEECH = 0.02, SILENCE_MS = 1800, WAIT_MS = 12000, MAX_MS = 90000;
let name = "", sid, ctx, stream, mic, recorder, ended = false, groqVoice = true, stopSpeaking = () => {};

// ---------- What the page shows ----------
function state(s, hint = "") {
  document.body.dataset.state = s;
  $("label").textContent = { idle: "", speaking: "Mithu is talking", listening: `Your turn, ${name}`, thinking: "Mithu is thinking" }[s];
  $("hint").textContent = hint;
}
const show = (...ids) => ["sent", "resume", "end"].forEach(b => $(b).hidden = !ids.includes(b));
const level = (key, v) => document.body.style.setProperty(key, Math.min(1, v).toFixed(2));
function pause(message) { state("idle", message); show("resume", "end"); }

function heard(text) {
  const who = document.createElement("b");
  who.textContent = name + ": ";
  $("heard").replaceChildren(who, text);
}

function volume(analyser) {
  const samples = new Float32Array(analyser.fftSize);
  analyser.getFloatTimeDomainData(samples);
  return Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
}

// ---------- Mithu's voice ----------
async function speak(text) {
  $("bubble").textContent = text;
  state("speaking", "Tap Mithu to interrupt"); show();
  let audio = null;
  if (groqVoice) {
    try {
      const r = await fetch(`/session/${sid}/voice`);
      if (r.status === 200) audio = await ctx.decodeAudioData(await r.arrayBuffer());
      else if (r.status !== 204) groqVoice = false;       // stay with one voice after a failure
    } catch { groqVoice = false; }
  }
  await (audio ? playAudio(audio) : browserVoice(text));
  level("--mouth", 0);
}

// Groq audio: the beak follows the real loudness.
function playAudio(buffer) {
  return new Promise(resolve => {
    const source = ctx.createBufferSource(), analyser = ctx.createAnalyser();
    source.buffer = buffer;
    source.connect(analyser).connect(ctx.destination);
    const timer = setInterval(() => level("--mouth", volume(analyser) * 7), 50);
    source.onended = () => { clearInterval(timer); resolve(); };
    stopSpeaking = () => source.stop();
    source.start();
  });
}

// Browser voice for Hindi or as a backup. It has no loudness data, so the beak moves by itself.
function browserVoice(text) {
  return new Promise(resolve => {
    const u = new SpeechSynthesisUtterance(text);
    u.lang = /[\u0900-\u097F]/.test(text) ? "hi-IN" : "en-IN";
    const score = v => (/natural|neural/i.test(v.name) ? 4 : 0) + (v.lang.replace("_", "-") === u.lang ? 2 : 0) + (/google/i.test(v.name) ? 1 : 0);
    const voices = speechSynthesis.getVoices().filter(v => v.lang.slice(0, 2) === u.lang.slice(0, 2));
    u.voice = voices.sort((a, b) => score(b) - score(a))[0] || null;
    const timer = setInterval(() => level("--mouth", Math.random()), 110);
    const finish = () => { clearInterval(timer); clearTimeout(limit); resolve(); };
    const limit = setTimeout(finish, 4000 + text.length * 120);   // some browsers never fire onend
    u.onend = u.onerror = finish;
    stopSpeaking = () => { speechSynthesis.cancel(); finish(); };
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  });
}

// ---------- The student's turn ----------
function chime() {
  [660, 880].forEach((hz, i) => {
    const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + i * 0.11;
    o.frequency.value = hz;
    g.gain.setValueAtTime(0.12, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.18);
    o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + 0.2);
  });
  return new Promise(r => setTimeout(r, 320));   // so the microphone does not record the chime
}

function listen() {
  return new Promise(resolve => {
    const chunks = [], began = Date.now();
    let spoke = false, lastLoud = 0;
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = e => chunks.push(e.data);
    recorder.onstop = () => {
      clearInterval(timer); level("--level", 0);
      resolve(spoke ? new Blob(chunks, { type: recorder.mimeType }) : null);
    };
    const timer = setInterval(() => {
      const v = volume(mic), now = Date.now();
      level("--level", v * 8);
      if (v > SPEECH) { spoke = true; lastLoud = now; }
      const gap = now - lastLoud;
      $("hint").textContent = !spoke ? "Go ahead, I'm listening" : gap > 700 ? "Finished? Sending in a moment" : "I can hear you";
      const quiet = spoke ? gap > SILENCE_MS : now - began > WAIT_MS;
      if ((quiet || now - began > MAX_MS) && recorder.state === "recording") recorder.stop();
    }, 80);
    recorder.start();
  });
}

// ---------- The conversation ----------
async function converse(reply) {
  let done = false;
  while (true) {
    if (reply) await speak(reply);
    if (done) return review();
    await chime();
    state("listening"); show("sent", "end");
    const audio = await listen();
    if (ended) return;
    if (!audio) return pause("I didn't hear anything.");
    state("thinking"); show();
    try {
      const form = new FormData();
      form.append("audio", audio, audio.type.includes("mp4") ? "turn.mp4" : "turn.webm");
      const out = await api(`/session/${sid}/turn`, { method: "POST", body: form });
      if (out.heard) heard(out.heard);
      showNotes(out);
      reply = out.reply; done = out.done;
    } catch (e) { return pause(e.message); }
  }
}

function showNotes(notes) {
  for (const k of ["company", "role", "round"]) $(k).value = notes[k];
  for (const c of notes.cards) {
    const old = $("card" + c.id);
    if (old && old.dataset.q === c.question) continue;
    const text = Object.assign(document.createElement("textarea"), { value: c.question, readOnly: true, ariaLabel: "Question" });
    const card = cardShell(c.topic, text, `Told by ${name}`);
    card.id = "card" + c.id; card.dataset.q = c.question; card.dataset.topic = c.topic;
    card.classList.add(old ? "changed" : "new");
    card.style.setProperty("--tilt", (c.id % 3 - 1) * 0.8 + "deg");
    old ? old.replaceWith(card) : $("cards").append(card);
  }
}

function review() {
  ended = true;
  if (recorder?.state === "recording") recorder.stop();
  stream.getTracks().forEach(t => t.stop());
  show(); state("idle");
  const cards = [...$("cards").children];
  if (!cards.length) {
    $("bubble").textContent = `No questions this time, ${name}. Come back after the next one!`;
    $("mine").hidden = true; $("empty").hidden = false; $("intro").hidden = false;
    return;
  }
  $("bubble").textContent = `That's everything I heard, ${name}. Fix anything I got wrong, then pin it.`;
  $("mineHint").textContent = "Edit the text, or remove a card you don't want to share.";
  $("mine").classList.add("reviewing"); $("review").hidden = false;
  document.querySelectorAll(".facts input, #cards textarea").forEach(i => i.readOnly = false);
  for (const card of cards) {
    const x = Object.assign(document.createElement("button"), { textContent: "×", ariaLabel: "Remove this card" });
    x.onclick = () => card.remove();
    card.firstChild.append(x);
  }
  $("mine").scrollIntoView({ behavior: "smooth" });
}

// ---------- Buttons ----------
$("intro").onsubmit = async e => {
  e.preventDefault();
  name = $("name").value.trim();
  if (!name) return;
  $("intro").hidden = true; ended = false;
  try {
    ctx ??= new AudioContext(); await ctx.resume();
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    mic = ctx.createAnalyser(); mic.fftSize = 2048;
    ctx.createMediaStreamSource(stream).connect(mic);
    const s = await api("/session", json({ name }));
    sid = s.id;
    $("cards").replaceChildren(); $("heard").textContent = "";
    for (const k of ["company", "role", "round"]) { $(k).value = ""; $(k).readOnly = true; }
    $("mine").classList.remove("reviewing"); $("review").hidden = true; $("mine").hidden = false;
    $("empty").hidden = $("pinned").hidden = true;
    $("mineTitle").textContent = `${name}'s interview`;
    $("mineHint").textContent = "Each question lands here as you mention it.";
    $("showName").checked = false; $("showNameText").textContent = `Show "${name}" on these cards`;
    converse(s.reply);
  } catch (err) {
    state("idle", err.name === "NotAllowedError" ? "Please allow the microphone and try again." : err.message);
    $("intro").hidden = false;
  }
};
$("perch").onclick = () => stopSpeaking();
$("sent").onclick = () => recorder?.state === "recording" && recorder.stop();
$("resume").onclick = () => { show(); converse(); };
$("end").onclick = review;
$("save").onclick = async () => {
  $("save").disabled = true;
  const questions = [...$("cards").children].map(c => ({ question: c.querySelector("textarea").value, topic: c.dataset.topic }));
  try {
    const out = await api(`/session/${sid}/save`, json({ company: $("company").value, role: $("role").value,
      round: $("round").value, show_name: $("showName").checked, questions }));
    $("bubble").textContent = `Pinned ${out.saved} ${out.saved === 1 ? "card" : "cards"}. Your juniors owe you a chai, ${name}!`;
    $("hint").textContent = "";
    $("pinnedTitle").textContent = `Thank you, ${name}`;
    $("seeCards").href = "/junior#" + encodeURIComponent($("company").value.trim());
    $("mine").hidden = true; $("pinned").hidden = false; $("intro").hidden = false;
  } catch (e) { $("hint").textContent = e.message; $("mineHint").textContent = e.message; }
  $("save").disabled = false;
};

window.speechSynthesis?.getVoices();   // starts loading the voice list
loadParrot($("perch"));
state("idle");
