(() => {
 const panel = document.querySelector('#device-alerts');
 if (!panel) return;
 const toggle = panel.querySelector('button');
 const note = panel.querySelector('output');
 const pref = panel.querySelector('#detail-pref');
 const details = pref.querySelector('input');
 const setup = document.getElementById('install-alerts');
 const [enable, later] = setup.querySelectorAll('button');
 const owner = setup.dataset.owner;
 const option = 'medigurdian.reminder.' + owner;
 const read = () => { try { return localStorage.getItem(option); } catch { return null; } };
 const remember = value => { try { localStorage.setItem(option, value); } catch {} };
 let reg, sub, state;
 let installed = matchMedia('(display-mode: standalone)').matches || navigator.standalone;
 function offer() {
   setup.hidden = !installed || !state || state.enabled || read() === 'off' ||
     read() === 'later' || Notification.permission === 'denied';
 }
 window.addEventListener('appinstalled', () => { installed = true; offer(); });
 later.onclick = () => { remember('later'); setup.hidden = true; };
 enable.onclick = () => toggle.click();
 const say = msg => note.textContent = msg;
 async function call(action) {
   const response = await fetch('/api/device/', {
     method:'POST', headers:{'Content-Type':'application/json','X-CSRFToken':document.querySelector('[name=csrfmiddlewaretoken]').value},
     body:JSON.stringify({action, subscription:sub || null, ...(action === 'enable' ? {details:details.checked} : {})})
   });
   if (!response.ok || response.redirected) throw Error(response.status === 429 ? 'Device limit reached. Turn off alerts on another device first.' : 'Could not update alerts. Refresh and try again.');
   state = await response.json();
   if (state.enabled) remember(state.details ? 'detailed' : 'private');
   if (action === 'disable') remember('off');
   offer();
   pref.hidden = false;
   if (state.enabled) details.checked = !!state.details;
   toggle.hidden = false;
   toggle.textContent = state.enabled ? 'Turn off' : 'Enable alerts';
   panel.classList.toggle('enabled',state.enabled);
   if (!state.enabled) {
     say(Notification.permission === 'denied' ? 'Allow notifications in your browser settings to receive alerts.' :
       sub ? 'Reconnect alerts for this account on this device.' : 'Enable alerts for scheduled doses on this device.'); return;
   }
   const messages = ['On for this browser.'];
   if (state.checked) {
     const when = new Date(state.checked);
     if (Date.now() - when > 15*60*1000) messages.push('Schedule check delayed. Check your doses manually.');
     else messages.push('Schedule checked ' + when.toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}) + '.');
   } else messages.push('Waiting for first schedule check.');
   if (state.sent) messages.push('Reminder sent to push service.');
   say(messages.join(' '));
   if (state.sent && reg.getNotifications) {
     const active = await reg.getNotifications().catch(()=>[]);
     if (active.some(n=>n.data?.id && document.getElementById('dose-'+n.data.id))) {
       messages[messages.length-1]='Reminder displayed on this device.';
       say(messages.join(' '));
     }
   }
 }
 function run(fn) {
   enable.disabled = details.disabled = toggle.disabled = true;
   fn().catch(e => {
     say(e.message);
     if (!setup.hidden) window.mgToast?.(e.message, 'error');
   }).finally(()=>{ enable.disabled = details.disabled = toggle.disabled = false; });
 }
 if (!('serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window)) {
   say('Use a supported browser. On iPhone, add this site to your Home Screen and open it there.'); return;
 }
 run(async () => {
   reg = await (window.mgWorkerReady || navigator.serviceWorker.register('/care-worker.js').then(() => navigator.serviceWorker.ready));
   sub = await reg.pushManager.getSubscription();
   await call('status');
   // Restore only a missing subscription for the same account after prior opt-in.
   const prior = read();
   if (!sub && !state.enabled && Notification.permission === 'granted' &&
       (prior === 'private' || prior === 'detailed')) {
     details.checked = prior === 'detailed';
     sub = await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:state.key});
     await call('enable');
   }
 });
 toggle.onclick = () => run(async () => {
   if (state.enabled) {
     await call('disable');
     await sub.unsubscribe(); sub = null; return;
   }
   if (await Notification.requestPermission() !== 'granted') {
     offer();
     say('Allow notifications in site settings and try again.');
     window.mgToast?.(note.textContent, 'info'); return;
   }
   if (sub) await sub.unsubscribe();
   sub = await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:state.key});
   await call('enable');
   window.mgToast?.('Medicine reminders enabled on this device.', 'success');
 });
 details.onchange = () => run(async () => {
   if (!state.enabled) return;
   try {
     await call(details.checked ? 'details-on' : 'details-off');
     if (!details.checked) {
       for (const n of await reg.getNotifications()) if (n.tag.startsWith('care-')) n.close();
     }
   } finally { details.checked = !!state.details; }
 });
 navigator.serviceWorker.addEventListener('message', event => {
   if (event.data?.type === 'dose-recorded' && document.getElementById('dose-'+event.data.id)) location.reload();
 });
})();
