// The junior page: a grid of companies, then one company's questions grouped by round.
let companies = [], questions = [], topic = "", current = "";

// "Practised" ticks are private to this browser.
let practised = new Set();
try { practised = new Set(JSON.parse(localStorage.getItem("practised") || "[]")); } catch { /* storage is blocked */ }
const keyOf = q => [current, q.round, q.question].join("|").toLowerCase();
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const el = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };

function fillBar(bar, counts) {
  bar.replaceChildren(...Object.entries(counts).map(([t, n]) => {
    const part = el("i");
    part.style.cssText = `flex:${n};background:${COLOURS[t] || COLOURS.Other}`;
    return part;
  }));
  return bar;
}
function message(text) { return el("p", { className: "empty", textContent: text }); }

function drawCompanies() {
  const typed = $("search").value.trim().toLowerCase();
  const found = companies.filter(c => c.company.toLowerCase().includes(typed));
  $("tiles").replaceChildren(...found.map(c => el("a", { className: "tile", href: "#" + encodeURIComponent(c.company) },
    el("h2", { textContent: c.company }),
    el("p", { textContent: `${plural(c.questions, "question")}, ${plural(c.rounds, "round")}` }),
    fillBar(el("div", { className: "bar" }), c.topics))));
  if (!found.length) $("tiles").append(message(companies.length
    ? "No one has told Mithu about that company yet." : "No interviews yet. Ask a senior to tell Mithu about theirs."));
}

function drawSummary() {
  const done = questions.filter(q => practised.has(keyOf(q))).length;
  $("summary").textContent = `${plural(questions.length, "question")} from seniors. You have practised ${done}.`;
}

function drawCompany() {
  const counts = {};
  for (const q of questions) counts[q.topic] = (counts[q.topic] || 0) + 1;
  if (!counts[topic]) topic = "";
  drawSummary();
  fillBar($("bar"), counts);
  $("chips").replaceChildren(...["", ...Object.keys(counts)].map(t => el("button", {
    textContent: t ? `${t} ${counts[t]}` : "All topics", ariaPressed: String(t === topic),
    onclick: () => { topic = t; drawCompany(); } })));

  const rounds = Map.groupBy ? Map.groupBy(shown(), q => q.round) : shown().reduce((m, q) => m.set(q.round, [...(m.get(q.round) || []), q]), new Map());
  const last = r => !r ? 2 : /\bhr\b/i.test(r) ? 1 : 0;       // HR usually comes last, unknown rounds after that
  const order = [...rounds.keys()].sort((a, b) => last(a) - last(b) || a.localeCompare(b, undefined, { numeric: true }));
  $("rounds").replaceChildren(...order.map(r => el("section", { className: "round" },
    el("h2", { textContent: r || "Round not mentioned" }),
    el("div", { className: "cards" }, ...rounds.get(r).map(questionCard)))));
}
const shown = () => questions.filter(q => !topic || q.topic === topic);

function questionCard(q) {
  const foot = [q.role, q.times > 1 && `asked ${q.times} times`, q.shared_by && `from ${q.shared_by}`].filter(Boolean).join(", ");
  const card = cardShell(q.topic, el("p", { textContent: q.question }), foot);
  const tick = el("button", { className: "tick" });
  const paint = () => {
    const on = practised.has(keyOf(q));
    card.classList.toggle("done", on);
    tick.textContent = on ? "Practised" : "Mark as practised";
    tick.ariaPressed = String(on);
  };
  tick.onclick = () => {
    practised.has(keyOf(q)) ? practised.delete(keyOf(q)) : practised.add(keyOf(q));
    try { localStorage.setItem("practised", JSON.stringify([...practised])); } catch { /* storage is blocked */ }
    paint(); drawSummary();
  };
  paint();
  card.append(tick);
  return card;
}

// The address decides what is shown, so a company page can be shared: /junior#Capgemini
async function route() {
  let name = "";
  try { name = decodeURIComponent(location.hash.slice(1)); } catch { /* a broken link shows all companies */ }
  current = name; topic = "";
  $("pick").hidden = $("tiles").hidden = !!name;
  $("chosen").hidden = $("rounds").hidden = !name;
  try {
    if (name) {
      const rows = await api("/companies/questions?name=" + encodeURIComponent(name));
      if (current !== name) return;       // the visitor has already moved on
      questions = rows;
      $("company").textContent = rows[0]?.company || name;
      drawCompany();
      if (!rows.length) $("rounds").replaceChildren(message("No one has told Mithu about this company yet."));
    } else {
      companies = await api("/companies");
      drawCompanies();
    }
  } catch (e) { $(name ? "rounds" : "tiles").replaceChildren(message("Could not load the questions. Check that the server is running.")); }
  scrollTo(0, 0);
}
$("search").oninput = drawCompanies;
addEventListener("hashchange", route);
route();
