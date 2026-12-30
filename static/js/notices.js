(() => {
  const dialog = document.querySelector('#notice-center');
  const bell = document.querySelector('.notify-trigger');
  if (!dialog || !bell) return;
  const badge = bell.querySelector('b');
  const navBadge = document.querySelector('[data-unread-badge]');
  const list = dialog.querySelector('#notice-feed');
  const count = dialog.querySelector('#notice-count');
  const template = dialog.querySelector('#notice-template');
  function update(n) {
    badge.hidden = !n;
    badge.textContent = n > 99 ? '99+' : String(n);
    bell.setAttribute('aria-label', n ? 'Notifications, ' + n + ' unread' : 'Notifications');
  }
  async function refresh() {
    try {
      const res = await fetch('/api/notifications/', {cache:'no-store'});
      if (!res.ok) throw Error();
      const data = await res.json();
      update(data.unread);
      count.textContent = data.unread + ' unread';
      if (!data.items.length) {
        list.textContent = 'You’re all caught up.';
        return;
      }
      const rows = data.items.map(item => {
        const form = template.content.firstElementChild.cloneNode(true);
        form.action = form.action.replace('/987654/', '/' + Number(item.id) + '/');
        form.querySelector('strong').textContent = item.title;
        form.querySelector('span').textContent = item.dose ?
          [item.dose.name, item.dose.amount, item.dose.time].join(' · ') : item.message;
        if (item.dose) {
          const action = document.createElement('button');
          action.type = 'button';
          action.className = 'bell-taken';
          action.textContent = 'Taken';
          action.setAttribute('aria-label', 'Taken · ' + item.dose.name + ' at ' + item.dose.time);
          action.onclick = async () => {
            action.disabled = true;
            action.setAttribute('aria-busy','true');
            const body = new FormData(form);
            body.set('version',item.dose.version);
            try {
              const res = await fetch(form.dataset.taken.replace('/987654/', '/' + Number(item.id) + '/'), {
                method:'POST',body,redirect:'error'
              });
              if (res.status === 409) { await refresh(); return; }
              if (!res.ok || !(await res.json()).success) throw Error();
              location.reload();
            } catch {
              action.disabled = false;
              action.removeAttribute('aria-busy');
              action.textContent = 'Retry';
              count.textContent = 'Check your schedule before retrying.';
            }
          };
          form.append(action);
        }
        form.querySelector('small').textContent = item.created + ' · Mark read and open';
        return form;
      });
      list.replaceChildren(...rows);
    } catch {
      list.textContent = 'Could not load notifications. Try View all alerts.';
    }
  }
  function openPanel() {
    if (!dialog.open) dialog.showModal();
    const loading = document.createElement('div');
    loading.className = 'mg-checking';
    loading.setAttribute('role', 'status');
    loading.textContent = 'Checking alerts…';
    list.replaceChildren(loading);
    refresh();
  }
  bell.onclick = openPanel;
  dialog.querySelector('#notice-close').onclick = () => dialog.close();
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom) dialog.close();
  });
  dialog.addEventListener('close', () => {
    if (location.hash === '#device-alerts') history.replaceState(null,'',location.pathname+location.search);
    bell.focus({preventScroll:true});
  });
  if (navBadge) {
    const sync = () => {
      const n = navBadge.hidden ? 0 : Number(navBadge.textContent);
      if (dialog.open && String(n) !== badge.textContent) refresh();
      update(n);
    };
    new MutationObserver(sync).observe(navBadge,{childList:true,attributes:true,attributeFilter:['hidden']});
    sync();
  }
  function followLink() { if (location.hash === '#device-alerts') openPanel(); }
  window.addEventListener('hashchange', followLink);
  followLink();
})();
