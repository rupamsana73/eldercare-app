/* Medigurdian front-end helpers — vanilla JS, no build step.
   Progressive enhancement only: every action also works without JavaScript. */
(function () {
  "use strict";

  // All dialogs start on Cancel. Only an explicit action button can submit.
  const modal = document.getElementById('mg-confirm');
  const icons = {
    done: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM8 12l3 3 5-6',
    pause: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM9 9v6m6-6v6',
    trash: 'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
    undo: 'M4 10h10a6 6 0 0 1 0 12h-2M9 5l-5 5 5 5',
    logout: 'M10 3H4v18h6m-1-9h12l-5-5m5 5-5 5',
    warn: 'M12 3 2 20h20L12 3Zm0 6v5m0 3h.01',
    person: 'M14 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM3 21a7 7 0 0 1 14 0m0-10h5'
  };
  const choices = {
    complete: ['Mark as completed?', 'Mark complete', 'done', 'green'],
    pause: ['Pause reminders?', 'Pause', 'pause', 'amber'],
    delete: ['Delete medicine?', 'Delete', 'trash', 'red'],
    document: ['Delete document?', 'Delete', 'trash', 'red'],
    reading: ['Delete reading?', 'Delete', 'trash', 'red'],
    contact: ['Remove contact?', 'Remove', 'person', 'red'],
    revoke: ['Revoke access?', 'Revoke access', 'person', 'red'],
    invite: ['Cancel invitation?', 'Withdraw', 'person', 'red'],
    logout: ['Sign out?', 'Sign out', 'logout', 'purple'],
    skipped: ['Skip this dose?', 'Mark skipped', 'pause', 'amber'],
    pending: ['Undo dose status?', 'Undo', 'undo', 'purple'],
    sos: ['Send an SOS alert?', 'Send SOS', 'warn', 'red'],
    generic: ['Confirm action', 'Continue', 'done', 'purple']
  };
  let pendingDialog = false;
  window.mgConfirm = async (message, kind, subject = '') => {
    if (pendingDialog) return false;
    if (!modal?.showModal) return window.confirm([subject, message].filter(Boolean).join(' — '));
    pendingDialog = true;
    const [title, label, icon, tone] = choices[kind] || choices.generic;
    const subjectBox = modal.querySelector('#mc-subject');
    modal.dataset.tone = tone;
    modal.querySelector('.mc-mark path').setAttribute('d', icons[icon]);
    modal.querySelector('#mc-title').textContent = title;
    modal.querySelector('#mc-message').textContent = message;
    modal.querySelector('#mc-accept').textContent = label;
    subjectBox.textContent = subject;
    subjectBox.hidden = !subject;
    modal.returnValue = '';
    const previous = document.activeElement;
    try {
      modal.showModal();
      modal.scrollTop = 0;
      return await new Promise(resolve => {
        modal.addEventListener('close', () => resolve(modal.returnValue === 'accept'), {once:true});
      });
    } finally {
      pendingDialog = false;
      if (previous?.isConnected) previous.focus({preventScroll:true});
    }
  };
  modal?.addEventListener('click', event => {
    if (event.target.closest('#mc-accept')) modal.close('accept');
    else if (event.target === modal || event.target.closest('[data-dismiss]')) modal.close('cancel');
  });
  window.addEventListener('pagehide', () => { if (modal?.open) modal.close('cancel'); });

  const csrfToken = () => {
    const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (input) return input.value;
    const match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
  };

  /* ------------------------------------------------------------ navigation */
  const toggle = document.querySelector("[data-nav-toggle]");
  if (toggle) {
    const menu = document.getElementById(toggle.getAttribute("aria-controls"));
    const close = () => {
      menu.classList.remove("is-open");
      toggle.setAttribute("aria-expanded", "false");
    };
    menu.addEventListener("click", e => { if (e.target.closest("a")) close(); });
    document.addEventListener("keydown", e => {
      if (e.key === "Escape" && menu.classList.contains("is-open")) {
        close();
        toggle.focus();
      }
    });
    document.addEventListener("click", e => {
      if (!menu.contains(e.target) && !toggle.contains(e.target)) close();
    });
    toggle.addEventListener("click", () => {
      const nav = document.getElementById(toggle.getAttribute("aria-controls"));
      const open = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  /* --------------------------------------------------------------- toasts */
  const region = document.createElement("div");
  region.id = "mg-toast-region";
  region.setAttribute("aria-live", "polite");
  document.body.appendChild(region);
  window.mgToast = function (message, type = "success") {
    const toast = document.createElement("div");
    toast.className = "mg-feedback";
    toast.dataset.tone = type;
    const icon = document.createElement("b");
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = type === "success" ? "✓" : type === "info" ? "i" : "!";
    const copy = document.createElement("span");
    copy.textContent = message;
    const close = document.createElement("button");
    close.type = "button";
    close.setAttribute("aria-label", "Dismiss notification");
    close.textContent = "×";
    toast.append(icon, copy, close);
    region.appendChild(toast);
    let timer;
    const pause = () => clearTimeout(timer);
    const dismiss = () => { pause(); toast.remove(); };
    const resume = () => {
      pause();
      if (!toast.matches(":hover, :focus-within")) timer = setTimeout(dismiss, 7000);
    };
    close.onclick = dismiss;
    toast.onmouseenter = toast.onfocusin = pause;
    toast.onmouseleave = toast.onfocusout = () => setTimeout(resume, 0);
    timer = setTimeout(dismiss, 7000);
  };
  document.querySelectorAll("#mg-flashes .mg-alert--success, #mg-flashes .mg-alert--info").forEach(el => {
    window.mgToast(el.textContent.trim(), el.classList.contains("mg-alert--success") ? "success" : "info");
    el.remove();
  });

  /* ----------------------------------------------------------- dose marking */
  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-dose-action]");
    if (!button) return;
    event.preventDefault();

    if (button.getAttribute("aria-busy") === "true") return;
    const row = button.closest("[data-dose-row]");
    const url = button.getAttribute("data-url");
    const action = button.getAttribute("data-dose-action");
    const label = button.getAttribute("data-label") || "dose";
    const confirmText = button.getAttribute("data-confirm");
    if (confirmText && !(await window.mgConfirm(confirmText, action))) return;
    if (!button.isConnected) return;

    const buttons = row ? row.querySelectorAll("[data-dose-action]") : [button];
    buttons.forEach((b) => b.setAttribute("aria-busy", "true"));

    let saved = false;
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: {
          "X-CSRFToken": csrfToken(),
          "X-Requested-With": "XMLHttpRequest",
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body: new URLSearchParams({ action: action }),
      });
      if (!response.headers.get("content-type")?.includes("application/json")) {
        throw new Error("Could not confirm the change. Refresh the schedule to check the current status.");
      }
      const data = await response.json();
      if (!response.ok || !data.success) {
        throw new Error(data.error || "That did not work. Please try again.");
      }

      if (row) {
        row.querySelectorAll("[data-dose-action]").forEach((b) => b.classList.remove("is-active"));
        const status = row.querySelector("[data-dose-status]");
        if (status) {
          status.textContent = data.status;
          status.className = "mg-pill mg-pill--" + ({
            Taken: "success", Missed: "danger", Skipped: "neutral", Pending: "info",
          }[data.status] || "neutral");
        }
      }

      if (typeof data.adherence === "number") {
        const counter = document.querySelector("[data-adherence-value]");
        if (counter) counter.textContent = data.adherence + "%";
        const bar = document.querySelector("[data-adherence-bar]");
        if (bar) {
          bar.style.width = data.adherence + "%";
          bar.parentElement.setAttribute("aria-valuenow", String(data.adherence));
        }
      }
      saved = true;
      window.mgToast(label.charAt(0).toUpperCase() + label.slice(1) + " saved.", "success");
      setTimeout(() => {
        if (document.body.dataset.reloadAfterDose === "true") window.location.reload();
      }, 600);
    } catch (error) {
      window.mgToast(error.message, "error");
    } finally {
      if (!saved || document.body.dataset.reloadAfterDose !== "true") buttons.forEach((b) => b.removeAttribute("aria-busy"));
    }
  });

  /* ------------------------------------------------------- notification poll */
  const badge = document.querySelector("[data-unread-badge]");
  if (badge) {
    let busy = false;
    let lastCount = Number(badge.textContent) || 0;
    const poll = async () => {
      if (busy) return;
      busy = true;
      try {
        const response = await fetch("/api/notifications/", {
          method: "POST", cache: "no-store",
          headers: { "X-Requested-With": "XMLHttpRequest", "X-CSRFToken": csrfToken() },
        });
        if (!response.ok) return;
        const data = await response.json();
        if (data.created || data.unread > lastCount) {
          if (document.querySelector('[data-page="notification_list"]')) {
            window.location.reload();
            return;
          }
          window.mgToast(data.created ? "Medicine reminder. Check Alerts for the scheduled time." : "You have a new alert.", "info");
        }
        lastCount = data.unread;
        if (data.unread > 0) {
          badge.textContent = data.unread;
          badge.hidden = false;
        } else {
          badge.hidden = true;
        }
      } catch (error) {
        /* Retry on the next poll. */
      } finally { busy = false; }
    };
    poll();
    setInterval(poll, 30000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
  }

  /* ---------------------------------------------------------- confirm forms */
  const approved = new WeakSet();
  document.addEventListener("submit", async (event) => {
    const form = event.target;
    const message = form.getAttribute("data-confirm");
    const trigger = event.submitter;
    if (message && !approved.delete(form)) {
      if (event.defaultPrevented) return;
      event.preventDefault();
      if (trigger?.getAttribute('aria-busy') === 'true') return;
      const ok = await window.mgConfirm(message, form.dataset.confirmKind, form.dataset.subject);
      if (!ok || !form.isConnected || (trigger && trigger.form !== form)) return;
      approved.add(form);
      try { form.requestSubmit(trigger || undefined); }
      finally { approved.delete(form); }
      return;
    }
    const submitButton = trigger || form.querySelector('button[type="submit"]');
    if (submitButton && form.dataset.disableOnSubmit !== "false") {
      submitButton.setAttribute("aria-busy", "true");
      submitButton.classList.add("is-disabled");
      setTimeout(() => {
        submitButton.removeAttribute("aria-busy");
        submitButton.classList.remove("is-disabled");
      }, 8000);
    }
  });

  /* ------------------------------------------------------- async form posts */
  window.mgPostJSON = async function (url, payload) {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "X-CSRFToken": csrfToken(),
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Request failed");
    return data;
  };

  /* ----------------------------------------------------------- soft refresh */
  document.querySelectorAll("[data-auto-refresh]").forEach((element) => {
    const seconds = parseInt(element.getAttribute("data-auto-refresh"), 10) || 120;
    setInterval(() => window.location.reload(), seconds * 1000);
  });
})();
