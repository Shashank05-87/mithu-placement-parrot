// Shared by every page.
const $ = id => document.getElementById(id);
const COLOURS = { DSA: "#2b5fc4", DBMS: "#8a3fa8", OS: "#b3420f", Networks: "#0b7285", OOP: "#5b48c2", "AI/ML": "#b02a5b",
  Projects: "#0f6b46", Aptitude: "#8a5a00", Communication: "#a13670", HR: "#a02c2c", Other: "#4c5a63" };

async function api(path, options) {
  const r = await fetch(path, options);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Please check the details and try again.");
  return body;
}
const json = body => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function cardShell(topicName, body, foot) {
  const card = document.createElement("article"), head = document.createElement("header"), footer = document.createElement("footer");
  card.className = "card";
  card.style.setProperty("--c", COLOURS[topicName] || COLOURS.Other);
  head.append(Object.assign(document.createElement("span"), { textContent: topicName }));
  footer.textContent = foot;
  card.append(head, body, footer);
  return card;
}

async function loadParrot(place) {
  place.innerHTML = await (await fetch("/static/parrot.svg")).text();   // our own file; inline so CSS can animate it
}
