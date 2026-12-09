"use strict";
// Plain DOM and textContent only (never HTML strings), so nothing the model writes can become markup.

const $ = (id) => document.getElementById(id);

async function call(path, body) {
  const opts = body === undefined
    ? { credentials: "same-origin" }
    : {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-S18": "1" },
        body: JSON.stringify(body),
      };
  const res = await fetch(path, opts);
  let data = {};
  try { data = await res.json(); } catch (e) { data = {}; }
  return { ok: res.ok, status: res.status, data };
}

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function show(signedIn, me) {
  $("login-view").hidden = signedIn;
  $("chat-view").hidden = !signedIn;
  $("who").hidden = !signedIn;
  if (signedIn) {
    $("who-text").textContent = `${me.first_name} · ${me.property} · ${me.tier}`;
    $("message").focus();
    refreshMemory();
  } else {
    $("log").replaceChildren();
    $("stay").focus();
  }
}

async function loadDemo() {
  const { ok, data } = await call("/api/demo-logins");
  if (!ok) return;
  const body = $("demo-table").querySelector("tbody");
  body.replaceChildren(...data.map((d) => {
    const tr = el("tr");
    [d.stay_ref, d.pin, d.property, d.tier, d.check_out].forEach((v) => tr.appendChild(el("td", v)));
    return tr;
  }));
}

async function refreshMemory() {
  const { ok, data } = await call("/api/memory");
  if (!ok) return;
  $("mem-ends").textContent = `Kept until check-out: ${data.expires_at.replace("T", " ")}. ${data.turns} messages.`;
  const facts = data.facts.length ? data.facts : ["Nothing yet."];
  $("facts").replaceChildren(...facts.map((f) => el("li", f)));
}

function addMessage(who, text) {
  const li = el("li", undefined, `msg ${who}`);
  li.appendChild(el("span", who === "guest" ? "You" : "Concierge", "who-label"));
  li.appendChild(el("p", text));
  $("log").appendChild(li);
  li.scrollIntoView({ block: "end" });
}

function showTrace(trace) {
  const items = [];
  trace.parts.forEach((p) => items.push(el("li", `sub-agent: ${p.agent}`, "part")));
  trace.calls.forEach((c) => {
    const allowed = c.decision === "allow";
    items.push(el("li", `${c.agent} → ${c.tool}: ${allowed ? "allowed" : "denied (" + c.decision + ")"}`,
      allowed ? "allow" : "deny"));
  });
  if (trace.injection_flagged) items.push(el("li", "message flagged as a possible prompt injection", "deny"));
  trace.remembered.forEach((f) => items.push(el("li", `remembered: ${f}`, "part")));
  items.push(el("li", `${trace.model_calls} model calls · ${trace.seconds}s`, "muted"));
  $("trace").replaceChildren(...items);
}

$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const { ok, data } = await call("/api/login", { stay_ref: $("stay").value, pin: $("pin").value });
  $("pin").value = "";
  $("login-error").hidden = ok;
  if (ok) show(true, data); else $("login-error").textContent = "Not signed in. Check the stay reference and PIN.";
});

$("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("message").value.trim();
  if (!text) return;
  $("message").value = "";
  addMessage("guest", text);
  const { ok, status, data } = await call("/api/chat", { message: text });
  if (status === 401) { addMessage("concierge", "Your session has ended. Please sign in again."); show(false); return; }
  addMessage("concierge", data.reply || "Sorry, something went wrong.");
  if (ok) { showTrace(data.trace); refreshMemory(); }
});

$("forget").addEventListener("click", async () => {
  await call("/api/forget", {});
  $("log").replaceChildren();
  refreshMemory();
});

$("logout").addEventListener("click", async () => {
  await call("/api/logout", {});
  show(false);
});

(async () => {
  loadDemo();
  const { ok, data } = await call("/api/me");
  show(ok && data.signed_in === true, data);
})();
