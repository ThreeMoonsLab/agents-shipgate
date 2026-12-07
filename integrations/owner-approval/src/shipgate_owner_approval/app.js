"use strict";
const identifier = location.hash.slice(1);
const el = id => document.getElementById(id);
const decode = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
const encode = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request refused");
  return result;
}
async function refresh() {
  const identity = await api("/identity");
  el("owner").textContent = "Owner " + identity.owner_login + " (GitHub ID " + identity.owner_id + ") for " + identity.repository + ". Policy " + identity.mode + ". Approval expires " + identity.approval_ttl_seconds + " seconds after confirmation.";
  if (!/^[0-9a-f]{64}$/.test(identifier)) return;
  const r = await api("/review/" + identifier);
  el("scope").textContent = JSON.stringify(r.scope, null, 2);
  el("diff").textContent = r.diff;
  el("source").href = "https://github.com/" + r.scope.repository + "/compare/" + r.scope.base_sha + "..." + r.scope.head_sha;
  el("status").textContent = r.state + (r.expires ? " — authorization expires " + new Date(r.expires * 1000).toISOString() : "") + (r.result ? "\n" + JSON.stringify(r.result) : "");
  el("approve").disabled = r.state !== "pending";
  el("revoke").disabled = !["pending", "approved"].includes(r.state);
}
async function ceremony(action) {
  const r = await api("/human/options", {
    request_id: identifier, action, enrollment_secret: action === "register" ? el("secret").value : ""
  });
  el("secret").value = "";
  const opts = r.options;
  opts.challenge = decode(opts.challenge);
  let credential;
  if (action === "register") {
    opts.user.id = decode(opts.user.id);
    for (const c of opts.excludeCredentials || []) c.id = decode(c.id);
    credential = await navigator.credentials.create({publicKey: opts});
  } else {
    for (const c of opts.allowCredentials || []) c.id = decode(c.id);
    credential = await navigator.credentials.get({publicKey: opts});
  }
  const response = {clientDataJSON: encode(credential.response.clientDataJSON)};
  if (action === "register") response.attestationObject = encode(credential.response.attestationObject);
  else {
    response.authenticatorData = encode(credential.response.authenticatorData);
    response.signature = encode(credential.response.signature);
    response.userHandle = credential.response.userHandle ? encode(credential.response.userHandle) : null;
  }
  const result = await api("/human/decision", {
    challenge_id: r.challenge_id, credential: {id: credential.id, rawId: encode(credential.rawId),
      type: "public-key", response, clientExtensionResults: credential.getClientExtensionResults()}
  });
  el("status").textContent = result.state;
  if (action !== "register") await refresh();
}
function safely(work) { return async () => { try { await work(); } catch (e) { el("status").textContent = e.message; } }; }
el("approve").onclick = safely(() => ceremony("approve"));
el("revoke").onclick = safely(() => ceremony("revoke"));
el("register").onclick = safely(() => ceremony("register"));
el("refresh").onclick = safely(refresh);
safely(refresh)();
