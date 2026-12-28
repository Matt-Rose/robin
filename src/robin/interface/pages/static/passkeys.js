// Face ID and Touch ID, for the adults' pages. The only script there is, and it only
// carries things between the browser and /…/ask and /…/answer: the checking is done there.
//   <button data-passkey="/sign-in" data-next="/">      signs in, or proves who it is
//   <button data-passkey="/me/passkeys" data-new …>     adds one for this device
//   <button data-passkey="/welcome" data-new data-invited …>     the same, for somebody
//       who has scanned the code. The invitation is what comes after the # in the address
// Much of this follows another project of the owner's.
"use strict";

(() => {
  const bytes = (text) => {
    const plain = atob(text.replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(plain, (c) => c.charCodeAt(0)).buffer;
  };
  const text = (buffer) =>
    btoa(String.fromCharCode(...new Uint8Array(buffer)))
      .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const ids = (list) => (list || []).map((x) => ({ ...x, id: bytes(x.id) }));

  const post = async (url, body) => {
    const answer = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    if (answer.redirected) { window.location.assign(answer.url); throw new Error("moved"); }
    const data = await answer.json();
    if (!answer.ok) throw Object.assign(new Error("no"), { problem: data.problem });
    return data;
  };

  const ask = async (options, isNew) => {
    const given = { ...options, challenge: bytes(options.challenge) };
    if (isNew) {
      given.user = { ...options.user, id: bytes(options.user.id) };
      given.excludeCredentials = ids(options.excludeCredentials);
    } else {
      given.allowCredentials = ids(options.allowCredentials);
    }
    const how = { publicKey: given };
    const made = await (isNew ? navigator.credentials.create(how) : navigator.credentials.get(how));
    const response = { clientDataJSON: text(made.response.clientDataJSON) };
    if (isNew) {
      response.attestationObject = text(made.response.attestationObject);
    } else {
      response.authenticatorData = text(made.response.authenticatorData);
      response.signature = text(made.response.signature);
      if (made.response.userHandle) response.userHandle = text(made.response.userHandle);
    }
    return { id: made.id, rawId: text(made.rawId), type: made.type, response, clientExtensionResults: {} };
  };

  document.addEventListener("DOMContentLoaded", () => {
    for (const button of document.querySelectorAll("[data-passkey]")) {
      const where = button.dataset.passkey;
      const isNew = "new" in button.dataset;
      const invited = "invited" in button.dataset;
      const status = document.querySelector("[data-status]");
      const invitation = window.location.hash.slice(1);
      const start = () => {
        const options = post(`${where}/ask`, invited ? { invitation } : {});
        options.catch(() => {});
        return options;
      };
      // Asked for before the tap: Safari may refuse one that comes too long after it.
      let options = start();
      button.addEventListener("click", async () => {
        status.textContent = "";
        try {
          const answer = await ask(await options, isNew);
          await post(`${where}/answer`, invited ? { invitation, answer } : answer);
          window.location.replace(button.dataset.next);
        } catch (e) {
          status.textContent = e.name === "NotAllowedError" ? ""  // they closed it
            : e.name === "InvalidStateError" ? "This device has a passkey already. Sign in with it."
            : e.problem || "That didn't work. Try again.";
          options = start();
        }
      });
    }
  });
})();
