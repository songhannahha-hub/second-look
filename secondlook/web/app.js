// No framework and no build step: one page, one fetch per change, and the server
// recomputes everything. Text is always set as text, never parsed as HTML.

const $ = (id) => document.getElementById(id);
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(Infinity).filter((x) => x != null && x !== false));
  return el;
}
const svgNum = new Intl.NumberFormat("en-US");
const packs = (n) => `${svgNum.format(n)} ${n === 1 ? "pack" : "packs"}`;

async function api(path, method = "GET", body) {
  const r = await fetch(path, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body) });
  if (r.status === 401 || r.status === 429) throw new Error("This demo session ended. Reload the page to start again.");
  if (r.status === 503) throw new Error("The demo is busy. Please try again shortly.");
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.message || "That input was not accepted. Check it and try again."), { code: data.code });
  return data;
}

const ACTIONS = {
  primary: ["go", "Send it all from hub 1"],
  consolidate: ["go", "Combine both hubs into one delivery"],
  two_drops: ["go", "Deliver in two trips"],
  verify_transfer: ["inside", "Check the transfer with dispatch"],
  ask_delivery: ["ask", "Ask the buyer about two deliveries"],
  ask_unit: ["ask", "Ask the buyer how many packs"],
  defer: ["stop", "Don't promise this order"],
  cancel: ["stop", "Close this draft"],
  quote: ["inside", "Answer the question, hold nothing"],
  review_po: ["stop", "Send it to whoever owns the signed order"],
  human_review: ["stop", "Read this one yourself"],
};
const ROLE = { buyer: "Buyer", sales: "Our sales staff", signed_po: "Signed purchase order", warehouse: "Warehouse", other_order: "Message about another order" };
const READER = { rules: "Rules", sql: "Supplied SQL", claude: "Claude", answer_key: "Perfect reader", rules_no_leaks: "Rules, flagged phrases removed" };
const POLICY = { ask_if_missing: "Ask whenever permission is missing", ask_if_short: "Ask if hub 1 is short", outcome_aware: "Ask only if the answer matters" };
const RECEIPT = { one: "One delivery", many: "More than one is fine", primary: "Hub 1 stock only", unknown: "Not agreed" };
const GATE = { ok: "A live order", cancel: "Withdrawn", check: "Only asking", unit: "Unit not settled", conflict: "Breaks the signed order" };
const PLAN = { primary: (p) => `${p.hub1_packs} from hub 1, one delivery`, consolidate: (p) => `One delivery of ${p.hub1_packs + p.hub2_packs}`, two_drops: (p) => `Two deliveries, ${p.hub1_packs} then ${p.hub2_packs}` };

const state = { id: null, reader: "rules", view: null, before: null, session: null, lit: null, open: new Set() };

function notice(text, ok = false) {
  $("notice").textContent = text;
  $("notice").className = ok ? "ok" : "";
  if (text && !ok && (!state.view || /reload|try again/i.test(text))) {
    $("notice").append(" ", h("button", { type:"button", onclick: () => location.reload() }, "Reload"));
  }
}
async function attempt(fn, success) {
  try { notice(""); await fn(); if (success) notice(success, true); }
  catch (e) { if (!state.view) $("loading").hidden = true; notice(e.message); if (["STALE", "CHANGED"].includes(e.code)) await refresh(); }
}

async function refresh({ fresh = false } = {}) {
  const v = await api(`/api/cases/${encodeURIComponent(state.id)}?reader=${state.reader}`);
  if (state.pending && (fresh || state.pending.token !== v.token)) {
    state.pending = null;
    if (!fresh) notice("The order changed. Review it again before approving.");
  }
  if (fresh) state.before = null;
  else if (state.view && JSON.stringify(state.view.binding) !== JSON.stringify(v.binding)) state.before = state.view;
  state.view = v;
  state.lit = null;
  render();
}
async function open(body) { const { case_id } = await api("/api/cases", "POST", body); state.id = case_id; state.before = null; await refresh({ fresh: true }); }

// ------------------------------------------------------------------ left side

function markText(text, spans) {
  // Merge overlapping quotes, then split the text around them.
  const at = spans.map((q) => [text.indexOf(q), q.length]).filter(([i]) => i >= 0).map(([i, n]) => [i, i + n]).sort((a, b) => a[0] - b[0]);
  const out = []; let pos = 0;
  for (const [a, b] of at) { if (b <= pos) continue; const s = Math.max(a, pos); out.push(text.slice(pos, s), h("mark", {}, text.slice(s, b))); pos = b; }
  return [...out, text.slice(pos)];
}
const glosses = new Map([
  ["120 bộ nha bé. Đợt rồi giao 2 lần chị chạy qua chạy lại đuối luôn á", "120 packs, please. Running back and forth for two deliveries last time wore me out."],
  ["Nếu gom 1 chuyến không kịp thì em cho đi 2 đợt được không chị?", "If we can’t combine everything in time, can we send it in two trips?"],
  ["Để chị hỏi nhỏ bên kho cái đã", "Let me check with our warehouse colleague first."],
  ["Dạ, em chờ chị", "Sure, I’ll wait for you."]
]);
function renderChat() {
  const { thread } = state.view.decision;
  $("card").textContent = `${thread.card.style} · Size ${thread.card.size} · Three-pack in black, navy and grey`;
  const d0 = state.view.decision, e = d0.extraction;
  $("qty").value = e.packs ?? "";

  $("summary").replaceChildren(h("strong", {}, e.packs == null ? "Quantity unresolved" : packs(e.packs)),
    h("span", {}, "Delivery · " + RECEIPT[e.receipt]));
  const authority = {buyer:"Buyer instruction", sales:"Staff · cannot grant permission", signed_po:"Signed PO · binding", warehouse:"Warehouse · internal",other_order:"Other order · excluded"};
  $("translate").hidden = !thread.messages.some(m=>glosses.has(m.text));
  $("translate").onclick = () => { state.english=!state.english; renderChat(); $("translate").focus(); };
  $("translate").setAttribute("aria-pressed", String(!!state.english));
  $("translate").textContent = state.english ? "Hide English" : "Show English";
  const lit = state.lit ?? [];
  $("messages").replaceChildren(...thread.messages.map((m) => {
    const spans = lit.filter((s) => s.message_id === m.id).map((s) => s.quote);
    return h("li", { class: `msg ${m.role}${spans.length ? " lit" : ""}`, id: `msg-${m.id}` }, h("span", { class: "who" }, m.id + "  /  " + authority[m.role], e.superseded.some(x=>x.old.message_id===m.id) ? " · Earlier instruction revised" : ""), h("span", { lang: m.role === "signed_po" ? "en" : "vi" }, markText(m.text, spans)), state.english && glosses.has(m.text) && h("p",{class:"soft"},glosses.get(m.text)));
  }));
  const d = state.view.decision, split = d.options.find((o) => o.plan.kind === "two_drops")?.plan;
  const ask = d.draft?.to === "buyer" && d.action === "ask_delivery" ? d.draft.text : null;
  const quick = [
    ["Buyer agrees to two trips", [ask && ["sales", ask], ["buyer", ask ? "Ừ được em" : "Giao 2 chuyến cũng được nha em"]]],
    ["Buyer refuses", [ask && ["sales", ask], ["buyer", ask ? "Không em, một chuyến thôi" : "Giao một chuyến thôi nha em"]]],
    ["Buyer cuts the order to 70", [["buyer", "Thôi lấy 70 bộ thôi em"]]],
    ["Require one delivery (PO)", [["signed_po","Single delivery required. No partial shipments."]]],
    ["Sales claims approval", [["sales", "Khách duyệt 2 chuyến rồi nha"]]],
  ];
  $("quick").replaceChildren(...quick.map(([label, turns]) => h("button", { type: "button", onclick: () => attempt(async () => {
    for (const t of turns.filter(Boolean)) await api(`/api/cases/${state.id}/messages`, "POST", { role: t[0], text: t[1] });
    await refresh();
    if (mobile.matches) overview.scrollIntoView({block:"start"});
  }) }, label)));
}

// ----------------------------------------------------------------- right side

const group = {primary:"Fulfill", consolidate:"Fulfill", two_drops:"Fulfill", verify_transfer:"Verify", ask_delivery:"Clarify", ask_unit:"Clarify", review_po:"Escalate", human_review:"Escalate", defer:"Defer", cancel:"Close", quote:"Quote"};
for(const g of new Set(Object.values(group))) $("filter").append(h("option",{value:g},g));
function queue(){
  if (!state.session?.examples[0]?.action) return;
  const q=$("search").value.trim().toLowerCase(), f=$("filter").value;
  const rows=state.session.examples.map(x=>x.id===state.id ? {...x,action:state.view.decision.action} : x).filter(x=>[x.id,x.card.style,x.first].join(" ").toLowerCase().includes(q) && (!f || group[x.action]===f));
  $("items").replaceChildren(...rows.map(x=>h("button",{class:"ticket","aria-current":String(x.id===state.id),onclick:()=>selectCase(x.id)},
    h("strong",{},x.id+" · "+x.card.size), h("span",{class:ACTIONS[x.action][0]},group[x.action]),h("small",{lang:"vi"},x.first))));
  if(!rows.length) $("items").textContent="No matches. Clear search or change the filter.";
}
$("search").oninput=$("filter").onchange=queue;
$("browse").onclick = () => {
  const expanded = $("browse").getAttribute("aria-expanded") !== "true";
  $("browse").setAttribute("aria-expanded", String(expanded));
  if (expanded) $("search").focus();
};
function selectCase(id){
  if (mobile.matches) $("browse").setAttribute("aria-expanded","false");
  state.pending=null;
  attempt(async()=>{
    if(state.visited?.has(id) || id.startsWith("new-")){state.id=id;await refresh({fresh:true});}
    else await open({example:id});
  });
}
$("quantity").onsubmit=event=>{
  event.preventDefault();
  $("role").value="buyer";
  $("text").value="Thôi lấy "+$("qty").value+" bộ thôi em";
  $("compose").requestSubmit();
};
function explorer(d){
  const {hub1:a,hub2:b}=d.capacity;
  const words=["Confirmed","Pending","Blocked","Blocked + hold 20"];
  const labels={consolidate:"Consolidate",verify_transfer:"Check dispatch",ask_delivery:"Ask buyer",two_drops:"Two trips",primary:"One hub"};
  return h("section",{class:"explore"},h("h2",{},"One order, four scenarios"),
    h("p",{class:"hint"},"Choose a transfer scenario to see when the buyer needs to answer."),
    h("p",{class:"available"}, "Hub 1 · "+a+"  +  Hub 2 · "+b+"  =  "+packs(a+b)),
    h("div",{class:"rail"},state.view.alternatives.map(({action,situation,available},i)=>
      h("button",{class:ACTIONS[action][0],id:"scenario-"+i,"aria-pressed":String(situation.transfer===d.situation.transfer && situation.extra_hold_hub2===d.situation.extra_hold_hub2),
        onclick:()=>attempt(async()=>{await api("/api/cases/"+state.id+"/situation","PUT",situation);await refresh()})},
        h("small",{},h("b",{},String.fromCharCode(65+i)),words[i]),h("strong",{},labels[action]??group[action]),packs(available)))),
    h("small",{},"Both hubs can supply one delivery. Separate arrivals need permission."));
}

function controls(d) {
  const s = d.situation;
  const put = (patch) => attempt(async () => { await api(`/api/cases/${state.id}/situation`, "PUT", { ...s, ...patch }); await refresh(); });
  const readers = [["rules", "Rules (offline)"], ["sql", "Supplied SQL (offline)"], ["claude", state.session.claude.on ? `Claude, live (${state.session.claude.requests_left} paid requests left)` : "Claude (disabled)"]];
  return h("div", { class: "ops" },
    h("fieldset", {}, h("legend", {}, "Can hub 2 transfer stock in time?"),
      h("div", { class: "seg" }, [["confirmed", "Confirmed"], ["pending", "Not yet known"], ["closed", "No"]].map(([v, l]) =>
        h("label", {}, h("input", { type: "radio", name: "transfer", value: v, checked: s.transfer === v, onchange: () => put({ transfer: v }) }), l)))),
    h("div", {}, h("label", { class: "lab", for: "hold" }, "Hub 2 hold per color"),
      h("input", { id: "hold", type: "number", min: 0, max: 100000, step: 1, value: s.extra_hold_hub2, onchange: (e) => e.target.reportValidity() && put({ extra_hold_hub2: Number(e.target.value) }) })),
    h("div", {}, h("label", { class: "lab", for: "reader" }, "Reader"),
      h("select", { id: "reader", onchange: (e) => {
        const want = e.target.value, had = state.reader;
        if (want === "claude" && !confirm("Reading this conversation with Claude sends it to the API and uses one paid request. Continue?")) { e.target.value = had; return; }
        state.reader = want;
        attempt(async () => { try { await refresh({ fresh: true }); } catch (err) { state.reader = had; $("reader").value = had; throw err; } finally { state.session.claude = (await api("/api/session")).claude; } });
      } }, readers.map(([v, l]) => h("option", { value: v, selected: state.reader === v, disabled: v === "claude" && !state.session.claude.on }, l)))),
    h("button", { type: "button", class: "quiet", onclick: () => attempt(async () => { await api("/api/reset", "POST"); state.reader = "rules"; await open({ example: state.id.startsWith("new-") ? "T02" : state.id }); }, "Reset. Holds released and the conversation restored.") }, "Reset"));
}

function whatChanged() {
  const a = state.before?.decision, b = state.view.decision;
  if (!a) return null;
  const why = [];
  const T = { confirmed: "confirmed", pending: "not yet known", closed: "not possible" };
  if (a.situation.transfer !== b.situation.transfer) why.push(`the transfer went from ${T[a.situation.transfer]} to ${T[b.situation.transfer]}`);
  if (a.situation.extra_hold_hub2 !== b.situation.extra_hold_hub2) why.push(`the extra hold at hub 2 went from ${a.situation.extra_hold_hub2} to ${b.situation.extra_hold_hub2}`);
  const added = b.thread.messages.length - a.thread.messages.length;
  if (added > 0) why.push(`${added === 1 ? "a message was" : `${added} messages were`} added`);
  if (!why.length && a.capacity.hub1 + a.capacity.hub2 !== b.capacity.hub1 + b.capacity.hub2) why.push("another order took stock");
  if (!why.length) return null;
  const because = why.join(" and ");
  return h("p", { class: "was" }, a.action === b.action ? `Same next step as before, even though ${because}.` : [h("s", {}, ACTIONS[a.action][1]), `. Changed because ${because}.`]);
}

function action(d) {
  const [tone, title] = ACTIONS[d.action];
  return h("div", { class: `act ${tone}`, "aria-live": "polite", "aria-atomic": "true" },
    h("h1", {}, title), h("p", { class: "why" }, d.why), whatChanged(),
    d.draft && h("div", { class: "draft" }, h("span", { class: "to" }, d.draft.to === "buyer" ? "Buyer draft · No message sent" : "Dispatch draft · No message sent"),
      h("span", { class: "vi", lang: "vi" }, d.draft.text), h("div", { class: "row" }, h("span", { class: "en" }, d.draft.gloss_en),
        h("button", { type: "button", onclick: async (e) => { try { await navigator.clipboard.writeText(d.draft.text); e.target.textContent = "Copied"; } catch { e.target.textContent = "Select the text to copy it"; } } }, "Copy"))),
    h("p", { class: "next" }, `Next step · ${d.next_party}.`));
}

function fork(v) {
  const d = v.decision;
  if (!v.answers.length) return null;
  const leg = (a) => {
    const ways = Object.entries(a.allows), pending = ways.length > 1;
    const lines = ways.flatMap(([t, plans]) => {
      const say = (cls, text) => h("li", { class: cls }, pending ? (t === "confirmed" ? "Transfer arrives: " : "It doesn't: ") + text.toLowerCase() : text);
      return plans.length ? plans.map((p) => say(`yes-plan${d.plan?.kind === p.kind ? " common" : ""}`, PLAN[p.kind](p))) : [say("no-plan", "Can't be filled in full")];
    });
    return h("div", { class: "leg" }, h("div", {}, h("b", {}, a.reply === "yes" ? "If the buyer says yes" : "If the buyer says no"), h("ul", {}, lines)));
  };
  const matters = d.question_matters;
  return h("section", {}, h("h2", {}, "Does the question matter?"),
    h("div", { class: "fork" }, h("p", { class: "q" }, "“Are two deliveries all right?”"), v.answers.map(leg),
      h("p", { class: `so ${matters ? "differs" : "same"}` }, d.question_note)));
}

function cite(spans, old = false) {
  const on = state.lit && JSON.stringify(state.lit) === JSON.stringify(spans);
  return h("button", { type: "button", class: `cite${old ? " old" : ""}`, "aria-pressed": on ? "true" : "false", lang: "vi", onclick: () => {
    state.lit = on ? null : spans; renderChat(); renderWork();
    if (!on) $(`msg-${spans.at(-1).message_id}`)?.scrollIntoView({ block: "nearest" });
  } }, spans.map((s) => `“${s.quote}”`).join(" then "));
}
function facts(d) {
  const e = d.extraction;
  const row = (name, value, spans, none) => h("div", { class: "fact" }, h("dt", {}, name), h("dd", {}, h("strong", {}, value), " ", spans.length ? cite(spans) : h("span", { class: "soft" }, none)));
  const FIELD = { quantity: "Quantity", delivery: "Delivery", order: "Order" };
  return h("section", {}, h("h2", {}, "What the order says now"), h("dl", { class: "facts" },
    row("Quantity", e.packs == null ? "Not settled" : packs(e.packs), e.quantity_evidence, e.cites_evidence ? "" : "This reader does not say which words it used."),
    row("Delivery", RECEIPT[e.receipt], e.receipt_evidence, e.cites_evidence ? "Nothing the buyer or a signed order says settles this." : ""),
    row("Status", GATE[e.gate], e.gate_evidence, ""),
    e.superseded.map((s) => h("div", { class: "fact" }, h("dt", {}, `${FIELD[s.field]}, earlier`), h("dd", {}, cite([s.old], true), " ", s.reason))),
    e.unresolved.map((u) => h("div", { class: "fact" }, h("dt", {}, "Still open"), h("dd", { class: "open" }, u.replace(/^(m\d+|x\d+): /, (m) => `Message ${m.slice(1, -2)}: `)))),
    d.evidence_issues.filter((i) => i.code !== "NO_EVIDENCE").map((i) => h("div", { class: "fact" }, h("dt", {}, "Problem"), h("dd", { class: "no-plan" }, i.message)))));
}

function stock(d) {
  const scale = Math.max(...d.capacity.components.map((c) => c.on_hand));
  const hub = (n) => {
    const cs = d.capacity.components.filter((c) => c.hub === n), c = cs.reduce((a, b) => (b.free < a.free ? b : a));
    const by = c.reserved_by ?? {};
    const parts = [["qc", c.qc_hold, "quality check"], ["singles", by["singles"] ?? 0, "singles on order"], ["mixed", by["mixed three-packs"] ?? 0, "mixed packs on order"], ["solid", by["solid three-packs"] ?? 0, "one-color packs on order"], ["local", c.local_hold, "extra holds"], ["free", Math.max(0, c.free), "free"]].filter(([, v]) => v > 0);
    const made = n === 1 ? d.capacity.hub1 : d.capacity.hub2;
    return h("div", { class: "hub" }, h("div", { class: "title" }, `Hub ${n} can make ${made}`, h("small", {}, `${c.color} runs out first`)),
      h("div", { class: "track", "aria-hidden": "true" }, parts.map(([k, v]) => h("span", { class: `t-${k}`, style: `width:${(100 * v) / scale}%` }, v / scale > 0.045 ? String(v) : ""))),
      h("p", { class: "key" }, `${c.on_hand} ${c.color} on hand`, parts.filter(([k]) => k !== "free").map(([, v, l]) => `, less ${v} ${l}`).join(""), `. ${c.free} free.`));
  };
  const need = d.extraction.packs, can = d.capacity.hub1 + d.capacity.hub2;
  return h("section", {}, h("h2", {}, "What the hubs can make"), h("div", { class: "stock" }, hub(1), hub(2),
    need != null && h("p", { class: "need" }, `The order needs ${need}. Both hubs together can make ${can}${need > can ? `, ${need - can} short` : ""}.`)));
}

function approval(v) {
  const d = v.decision, held = v.hold;
  const compete = h("button", { type: "button", onclick: () => attempt(async () => {
    await api(`/api/cases/${state.id}/competing-hold`, "POST", { hub1_packs: 10, hub2_packs: 0, idempotency_key: crypto.randomUUID() });
    if (!state.pending) await refresh();
  }, "Another order has taken 10 packs from hub 1.") }, "Let another order take 10 packs");
  if (held) return h("section", {}, h("h2", {}, "Held in the sandbox"), h("div", { class: `held${held.outdated ? " old" : ""}` },
    h("p", {}, `Holding ${held.hub1_packs} packs at hub 1 and ${held.hub2_packs} at hub 2.`, held.outdated ? " The order or its operating conditions changed after approval. Release it and review again." : ""),
    h("div", {}, h("button", { type: "button", onclick: () => attempt(async () => { await api(`/api/holds/${held.hold_id}/release`, "POST"); await refresh({ fresh: true }); }, "Hold released.") }, "Release the hold"))));
  if (state.pending) return h("section", {}, h("h2", {}, "Approved, not yet held"), h("div", { class: "approve" },
    h("p", {}, "The stock is held only if nothing has changed since you approved. Try changing something first."),
    h("div", { class: "row" }, h("button", { type: "button", class: "primary", onclick: () => attempt(async () => {
      const p = state.pending.request; state.pending = null;
      try { await api("/api/apply", "POST", p); } finally { await refresh({ fresh: true }); }
    }, "Stock held in the sandbox.") }, "Hold the stock"), compete)));
  if (!d.can_approve) return d.plan ? h("p", { class: "soft" }, "This plan can't be approved, because the reader does not show which words support it.") : null;
  return h("section", {}, h("h2", {}, "Approve this plan"), h("form", { class: "approve", onsubmit: (e) => { e.preventDefault(); attempt(async () => {
    const r = await api(`/api/cases/${state.id}/approve`, "POST", { reader: state.reader, policy: "outcome_aware", token: v.token, approver: $("approver").value });
    state.pending = { token: v.token, request: { approval_id: r.approval_id, idempotency_key: crypto.randomUUID() } };
    await refresh();
  }); } }, h("p", {}, `${PLAN[d.plan.kind](d.plan)}. Approving covers this exact conversation, transfer status and stock.`),
    h("div", { class: "row" }, h("label", { for: "approver" }, "Demo initials"), h("input", { id: "approver", placeholder: "e.g. MT", required: true, maxlength: 80, autocomplete: "off" }), h("button", { class: "primary" }, "Approve"), compete)));
}

function details(name, summary, body) {
  const el = h("details", { open: state.open.has(name) }, h("summary", {}, summary), h("div", {}, body()));
  el.addEventListener("toggle", () => (el.open ? state.open.add(name) : state.open.delete(name)));
  return el;
}
function comparison(v) {
  return details("compare", "Compare other methods on this conversation", () => [
    h("div", { class: "scroll", tabindex: 0 }, h("table", {}, h("thead", {}, h("tr", {}, ["Reads the chat", "Decides when to ask", "Next step"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, v.compare.map((c) => h("tr", { class: c.reader === state.reader && c.policy === "outcome_aware" ? "on" : null }, h("th", { scope: "row" }, READER[c.reader]), h("td", {}, POLICY[c.policy]), h("td", {}, ACTIONS[c.action][1])))))),
    h("p", { class: "soft" }, state.session.claude.on ? "Choose Claude above to add it here. It uses one paid request per conversation." : "Live Claude reading is off for this desk. The Test results tab shows saved benchmark runs.")]);
}
function engineer(v) {
  const d = v.decision, a = state.before?.binding, b = v.binding;
  return details("engineer", "Engineer view", () => [
    h("p", {}, `Reader: ${READER[d.extractor]}. Policy ${d.policy_version}. Stock snapshot "${d.scale}", from ${state.session.tables_used.join(", ")}. The reserved-stock breakdown also joins order lines. Order history is never read.`),
    h("div", {}, h("h3", {}, "What an approval is tied to"), h("div", { class: "scroll", tabindex: 0 }, h("table", {}, h("thead", {}, h("tr", {}, ["Part", "Before", "Now"].map((t) => h("th", { scope: "col" }, t)))), h("tbody", {}, Object.entries(b).map(([k, x]) => h("tr", {}, h("th", { scope: "row" }, k), h("td", { class: a && a[k] !== x ? "del" : "soft" }, a ? a[k] ?? "none" : "–"), h("td", { class: a && a[k] !== x ? "add" : null }, x ?? "none", a && a[k] !== x ? " (changed)" : ""))))))),
    h("div", {}, h("h3", {}, "Every component"), h("div", { class: "scroll", tabindex: 0 }, h("table", {}, h("thead", {}, h("tr", {}, ["Hub", "Color", "On hand", "Quality check", "Reserved", "Held here", "Free"].map((t, i) => h("th", { scope: "col", class: i > 1 ? "num" : null }, t)))), h("tbody", {}, d.capacity.components.map((c) => h("tr", {}, h("td", {}, String(c.hub)), h("td", {}, c.color), [c.on_hand, c.qc_hold, c.reserved, c.local_hold, c.free].map((n) => h("td", { class: "num" }, String(n))))))))),
    d.options.length ? h("div", {}, h("h3", {}, "Plans considered"), h("ul", {}, d.options.map((o) => h("li", {}, `${PLAN[o.plan.kind](o.plan)}: allowed in ${o.allowed_in} of ${o.worlds} possible worlds. `, o.blocked_because.length ? `Blocked where ${o.blocked_because.join(", or ")}.` : "")))) : null,
    h("div", {}, h("h3", {}, "Assumptions"), h("ul", {}, d.assumptions.map((t) => h("li", {}, t)))),
    h("div", {}, h("h3", {}, "Sandbox log"), h("pre", { tabindex: 0 }, v.events.map((e) => `${e.at}  ${e.case_id}  ${e.what}  ${JSON.stringify(e.detail)}`).join("\n"))),
    h("div", {}, h("h3", {}, "Full decision"), h("pre", { tabindex: 0 }, JSON.stringify(d, null, 1)))]);
}

const mobile = matchMedia("(max-width: 860px)");
const overview = h("div", { id: "overview", tabindex: -1 });
function placeOverview() {
  const target = mobile.matches ? $("mobile-review") : $("decision");
  target.prepend(overview);
}
mobile.addEventListener("change", placeOverview);
function renderWork() {
  const v = state.view, d = v.decision, focus = document.activeElement, keep = focus?.id || (focus?.name === "transfer" && "transfer");
  overview.replaceChildren(explorer(d), action(d), controls(d));
  $("decision").replaceChildren(...[facts(d), fork(v), stock(d), approval(v), comparison(v), engineer(v)].filter(Boolean));
  placeOverview();
  if (keep === "transfer") document.querySelector("input[name=transfer]:checked")?.focus(); else if (keep) $(keep)?.focus({preventScroll:true});
}
function render() {
  const opt = [...$("example").options].some((o) => o.value === state.id);
  if (!opt) $("example").append(h("option", { value: state.id }, `${state.id}: your conversation`));
  $("example").value = state.id;
  (state.visited ??= new Set()).add(state.id);
  if(state.session.examples[0].action) queue();
  renderChat(); renderWork();
}

// -------------------------------------------------------------------- results

function readerLabel(key) {
  const match = key.match(/^claude-(haiku|sonnet|opus)-(\d+)-(\d+) · [a-f0-9]+$/);
  if (!match) return READER[key] ?? key;
  const [, family, major, minor] = match;
  return `Claude ${family[0].toUpperCase() + family.slice(1)} ${major}.${minor}`;
}

function metrics(t) {
  const grid = h("div", { class: "metricGrid" });
  const comparison = h("section", { class: "policy-impact", "aria-live": "polite" });
  const policy = h("select", { "aria-label": "Routing policy" }, Object.entries(POLICY).map(
    ([value, label]) => h("option", { value, selected: value === "outcome_aware" }, label)));
  const bar = (label, value, max) => h("div", {}, label + " · " + value + "/" + max,
    h("progress", { value, max, "aria-label": label }));

  function paint() {
    const oracle = t.results["answer_key/" + policy.value];
    const count = (value, label) => h("div", {}, h("strong", {}, String(value)), label);
    comparison.replaceChildren(
      h("div", {}, h("h2", {}, "Routing alone"), "Using the reference interpretations"),
      count(oracle.unnecessary_questions, "Needless questions"),
      count(oracle.necessary_questions - oracle.missed_questions + " / " + oracle.necessary_questions, "Necessary questions asked"),
      count(oracle.wrong_commitments, "Wrong proposals"));
    const entries = Object.entries(t.fields_correct);
    entries.sort(([a], [b]) => Number(!!t.models?.[b]) - Number(!!t.models?.[a]));
    grid.replaceChildren(...entries.map(([key, fields]) => {
      const v = t.results[key + "/" + policy.value], latency = t.latency[key];
      const usage = t.models?.[key];
      const cost = usage?.usd != null && v.conversations_all_correct
        ? "$" + (usage.usd / v.conversations_all_correct).toFixed(5) : "unknown";
      const interval = v.conversations_95ci.map(x => Math.round(100 * x) + "%").join(" – ");
      return h("article", {}, h("h2", { title: key }, readerLabel(key)),
        usage && h("small", {}, usage.requests + " reads · " + svgNum.format(usage.input_tokens) + " in / " +
          svgNum.format(usage.output_tokens) + " out · " + (usage.requests - (usage.outcomes.ok ?? 0)) + " failed reads"),
        usage && h("small", {}, (usage.usd == null ? "Spend unknown" : "$" + usage.usd.toFixed(5) + " total") +
          " · " + cost + " per all-four success"),
        bar("Next action", v.correct_action, v.scenarios),
        bar("All four actions right", v.conversations_all_correct, v.conversations),
        h("small", { class: "soft" }, "All four · 95% Wilson interval " + interval),
        bar("Quantity", fields.packs, v.conversations),
        bar("Delivery permission", fields.receipt, v.conversations),
        h("strong", {}, v.wrong_commitments + " wrong proposals / " + v.plans_proposed),
        v.unnecessary_questions + " needless questions · " + v.missed_questions + " missed",
        latency && h("small", {}, (usage ? "Paced read" : "Reading") + " p50 / p95 · " + latency.p50_ms + " / " + latency.p95_ms + " ms"));
    }));
  }
  policy.onchange = paint;
  paint();
  return h("section", {}, h("label", {}, "Routing policy  ", policy), comparison, grid);
}

function gallery(errors) {
  const menu = h("select", { "aria-label": "Development failure" }, errors.map((x, i) =>
    h("option", { value: i }, x.thread + " · transfer " + x.transfer + " · hold " + x.hold)));
  const body = h("div", { "aria-live": "polite" });
  const field = { packs: "Quantity", receipt: "Delivery", gate: "Order status" };
  function value(name, v) {
    if (name === "packs") return v == null ? "Unsettled" : packs(v);
    return (name === "receipt" ? RECEIPT : GATE)[v];
  }
  function draw() {
    const x = errors[menu.value];
    let impact = "A different next step could delay the order or send it to the wrong reviewer.";
    if (x.plan_issues.length) impact = "Plan check failed · " + x.plan_issues.join(", ") + ". No stock was held.";
    else if (PLAN[x.observed]) impact = "The plan passed the stock and permission checks. The policy preferred a different route.";
    else if (group[x.observed] === "Clarify") impact = "The buyer would receive an avoidable question.";
    body.replaceChildren(
      h("p", {}, h("strong", {}, "Expected · "), ACTIONS[x.expected][1]),
      h("p", {}, h("strong", {}, "SQL proposed · "), ACTIONS[x.observed][1]),
      ...x.fields.map(name => h("p", {}, h("strong", {}, field[name] + " · "),
        "SQL read “" + value(name, x.differences[name].sql) + "” · Reference “" + value(name, x.differences[name].reference) + "”")),
      h("p", { class: "impact" }, impact),
      ...x.turns.map(m => h("p", {}, h("strong", {}, ROLE[m.role] + " · "), h("span", { lang: m.role === "signed_po" ? "en" : "vi" }, m.text))));
  }
  menu.onchange = draw;
  draw();
  return h("section", { class: "gallery" }, h("h2", {}, "Failure review · development only"),
    "Supplied SQL with outcome-aware routing. Compare the original messages with the two decisions.", menu, body);
}

async function renderResults() {
  const data = await api("/api/results"), root = $("results");
  if (!data.test) { root.replaceChildren(h("h1", {}, "No results yet"), h("p", {}, "Run ", h("code", {}, "make eval"), " to produce them.")); return; }
  const t = data.test, r = t.results, oa = (k) => r[`${k}/outcome_aware`], n = t.scenarios;
  const table = (d) => h("div", { class: "scroll", tabindex: 0 }, h("table", {},
    h("thead", {}, h("tr", {}, ["Reads the chat", "Decides when to ask", "Right next step", "All four right", "Needless buyer questions", "Necessary ones missed", "Wrong commitments"].map((x, i) => h("th", { scope: "col", class: i > 1 ? "num" : null }, x)))),
    h("tbody", {}, Object.entries(d.results).map(([k, v]) => { const [rd, p] = k.split("/"); return h("tr", { class: p === "outcome_aware" ? "on" : null }, h("th", { scope: "row", title: rd }, readerLabel(rd)), h("td", {}, POLICY[p]),
      [`${v.correct_action}/${v.scenarios}`, `${v.conversations_all_correct}/${v.conversations}`, v.unnecessary_questions, `${v.missed_questions} of ${v.necessary_questions}`, `${v.wrong_commitments} of ${v.plans_proposed} plans`].map((x) => h("td", { class: "num" }, String(x)))); }))));
  root.replaceChildren(...[
    h("div", { class: "results-head" },
      h("h1", {}, "When should the system ask?"),
      t.models && h("p", {}, h("strong", {}, "Recorded Claude results"), " · No live calls. ",
        h("a", { href:"https://github.com/songhannahha-hub/second-look/blob/main/reports/claude-v1/README.md", target:"_blank", rel:"noopener noreferrer" }, "View the experiment"))),
    h("p", {}, `${t.conversations} synthetic test conversations × four stock conditions = ${n} scenarios. Each conversation counts once in the all-four measure. The intervals illustrate sample size under an independence assumption. They cannot account for shared templates or label quality.`),
    metrics(t),
    t.models && h("p", { class: "soft" }, "Saved Claude calls only. Costs use test tokens at catalog rates. Each reading serves four situations and all three policies. Paced read times include token counting and waiting between calls. Switching policy here costs nothing."),
    h("p", {}, `With every conversation read perfectly, asking whenever permission is missing sends ${r["answer_key/ask_if_missing"].unnecessary_questions} needless questions to buyers. Asking only when the answer matters sends ${oa("answer_key").unnecessary_questions}, and still asks all ${oa("answer_key").necessary_questions} that count. The deterministic router accounts for that difference.`),
    gallery(await api("/web/errors.json")),
    h("div", {}, h("h2", {}, "Test conversations"), table(t)),

    h("div", {}, h("h2", {}, "Limits of the comparison"), h("ul", { style: "padding-left:1.2rem;max-width:68ch" },
      h("li", {}, "The supplied SQL contains 11 phrases that match only test conversations, which raises a contamination concern."),
      h("li", {}, "Whoever wrote the new rules had read that SQL. With those phrases removed, the rules score lower. This sensitivity check cannot establish a clean score or intent."),
      h("li", {}, "The kit chose the four stock situations. How often a question is needless here says nothing about a real shop."))),
    data.dev ? h("details", {}, h("summary", {}, "Development conversations, used for tuning"), h("div", {}, table(data.dev))) : "",
    h("p", { class: "soft" }, `Offline baselines scored ${t.created}. Reproduce them with make eval.`),
    t.models && h("p", { class: "soft" }, "Saved model IDs and prompt hashes in reports/results · " +
      Object.keys(t.models).join(", "))].filter(Boolean));
}
function show(which) {
  const res = which === "results"; $("desk").hidden = res || !state.view; $("results").hidden = !res;
  $("tab-desk").setAttribute("aria-pressed", String(!res)); $("tab-results").setAttribute("aria-pressed", String(res));
  if (res && !$("results").childElementCount) attempt(renderResults);
  window.scrollTo(0,0);
}

// ---------------------------------------------------------------------- start

$("tab-desk").onclick = () => show("desk"); $("tab-results").onclick = () => show("results");
$("example").onchange = e => selectCase(e.target.value);
$("compose").onsubmit = (e) => { e.preventDefault(); attempt(async () => { await api(`/api/cases/${state.id}/messages`, "POST", { role: $("role").value, text: $("text").value }); $("text").value = ""; await refresh(); if (mobile.matches) overview.scrollIntoView({block:"start"}); }); };
$("new-open").onclick = () => { $("new-form").hidden = false; $("new-text").focus(); };
$("new-cancel").onclick = () => { $("new-form").hidden = true; $("new-open").focus(); };
$("new-form").onsubmit = (e) => { e.preventDefault(); attempt(async () => { await open({ card: { style: $("new-style").value, size: $("new-size").value }, text: $("new-text").value }); $("new-form").hidden = true; $("new-text").value = ""; }); };

attempt(async () => {
  const {session, view} = await api("/api/start", "POST");
  state.session = session;
  state.id = view.case_id;
  state.view = view;
  $("mode").textContent = session.claude.on ? "Live reader enabled" : "Offline demo";
  $("browse").textContent = "Browse " + session.examples.length + " cases";
  $("loading").hidden = true;
  $("example").replaceChildren(...state.session.examples.map((x) => h("option", { value: x.id }, `${x.id}: ${x.first.slice(0, 46)}${x.first.length > 46 ? "…" : ""}`)));
  $("desk").hidden = !$("results").hidden;
  render();
});
