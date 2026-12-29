(() => {
 const panel = document.querySelector('#device-alerts');
 if (!panel) return;
 const [toggle, test] = panel.querySelectorAll('button');
 const note = panel.querySelector('output');
 const pref = panel.querySelector('#detail-pref');
 const details = pref.querySelector('input');
 let reg, sub, state;
 const say = msg => note.textContent = msg;
 async function call(action) {
   const response = await fetch('/api/device/', {
     method:'POST', headers:{'Content-Type':'application/json','X-CSRFToken':document.querySelector('[name=csrfmiddlewaretoken]').value},
     body:JSON.stringify({action, subscription:sub || null})
   });
   if (!response.ok || response.redirected) throw Error(response.status === 429 ? 'Wait a minute before testing again.' : 'Could not update alerts. Refresh and try again.');
   state = await response.json();
   pref.hidden = !state.enabled;
   details.checked = !!state.details;
   toggle.hidden = false;
   test.hidden = !state.enabled;
   toggle.textContent = state.enabled ? 'Turn off' : 'Enable alerts';
   panel.classList.toggle('enabled',state.enabled);
   if (!state.enabled) {
     say('Enable alerts separately on each phone or browser.'); return;
   }
   const messages = ['On for this browser.'];
   if (state.received) messages.push('Test displayed.');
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
   details.disabled = toggle.disabled = test.disabled = true;
   fn().catch(e => say(e.message)).finally(()=>{ details.disabled = toggle.disabled = test.disabled = false; });
 }
 if (!('serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window)) {
   say('Use a supported browser. On iPhone, add this site to your Home Screen and open it there.'); return;
 }
 run(async () => {
   await navigator.serviceWorker.register('/care-worker.js');
   reg = await navigator.serviceWorker.ready;
   sub = await reg.pushManager.getSubscription();
   await call('status');
 });
 toggle.onclick = () => run(async () => {
   if (state.enabled) {
     await call('disable');
     await sub.unsubscribe(); sub = null; return;
   }
   if (await Notification.requestPermission() !== 'granted') {
     say('Allow notifications in site settings and try again.'); return;
   }
   if (sub) await sub.unsubscribe();
   sub = await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:state.key});
   await call('enable');
 });
 details.onchange = () => run(async () => {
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
 test.onclick = () => run(async () => {
   await call('test');
   say('Test scheduled in 25 seconds. Close this tab now, then reopen to check delivery.');
   setTimeout(()=>run(()=>call('status')),40000);
 });
})();
