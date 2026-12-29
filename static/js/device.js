(() => {
 const panel = document.querySelector('#device-alerts');
 if (!panel) return;
 const [toggle, test] = panel.querySelectorAll('button');
 const note = panel.querySelector('output');
 let reg, sub, state;
 const say = msg => note.textContent = msg;
 async function call(action) {
   const response = await fetch('/api/device/', {
     method:'POST', headers:{'Content-Type':'application/json','X-CSRFToken':document.querySelector('[name=csrfmiddlewaretoken]').value},
     body:JSON.stringify({action, subscription:sub || null})
   });
   if (!response.ok || response.redirected) throw Error(response.status === 429 ? 'Wait a minute before testing again.' : 'Could not update alerts. Refresh and try again.');
   state = await response.json();
   toggle.hidden = false;
   test.hidden = !state.enabled;
   toggle.textContent = state.enabled ? 'Turn off' : 'Enable alerts';
   panel.classList.toggle('enabled',state.enabled);
   say(state.enabled ? 'On for this browser.' + (state.received ? ' Test displayed.' : '') + (state.checked ? ' Schedule checked ' + new Date(state.checked).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'}) + '.' : '') : 'Get reminders even with the app tab closed.');
 }
 function run(fn) {
   toggle.disabled = test.disabled = true;
   fn().catch(e => say(e.message)).finally(()=>{ toggle.disabled = test.disabled = false; });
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
 test.onclick = () => run(async () => {
   await call('test');
   say('Test scheduled in 25 seconds. Close this tab now, then reopen to check delivery.');
   setTimeout(()=>run(()=>call('status')),40000);
 });
})();
