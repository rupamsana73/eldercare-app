// Only cache the public voice clip. Never cache account pages or reminder data.
const voicePath = '/static/audio/medicine.wav';
const voiceCache = 'medigurdian-voice';
let pendingVoice;
function cacheVoice(refresh = false) {
  if (!pendingVoice) pendingVoice = (async () => {
    const cache = await caches.open(voiceCache);
    if (!refresh && await cache.match(voicePath)) return;
    const response = await fetch(voicePath, {cache:'reload', credentials:'omit', signal:AbortSignal.timeout(8000)});
    if (response.status !== 200 || !response.headers.get('content-type')?.startsWith('audio/')) return;
    await cache.put(voicePath, response);
    const windows = await self.clients.matchAll({type:'window', includeUncontrolled:true});
    for (const win of windows) win.postMessage({type:'voice-cached'});
  })().catch(() => {}).finally(() => { pendingVoice = null; });
  return pendingVoice;
}
self.addEventListener('install', event => event.waitUntil(Promise.all([self.skipWaiting(), cacheVoice(true)])));
self.addEventListener('message', event => {
  if (event.data?.type === 'cache-voice') event.waitUntil(cacheVoice());
});
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));

async function preview(ticket) {
  if (!ticket) return null;
  try {
    const response = await fetch('/api/push-preview/', {
      method:'POST', body:ticket, credentials:'same-origin', cache:'no-store', redirect:'error'
    });
    return response.ok ? await response.json() : null;
  } catch { return null; }
}

self.addEventListener('push', event => event.waitUntil((async () => {
  const payload = event.data?.json() || {};
  if (payload.care) {
    const messages = {family:'A dose is still unconfirmed. Check your care circle.',
      visit:'You have an upcoming appointment.', refill:'Check your medicine supply.'};
    return self.registration.showNotification('Mediguardian', {
      body: messages[payload.care] || 'Open your alerts.',
      tag: 'smart-'+payload.id, data:{care:true}, icon:'/app-icon/192.png'
    });
  }
  const test = payload.test;
  const id = Number(payload.dose) || 0;
  const details = await preview(payload.ticket);
  const options = {
    body: details ? details.name + ' · ' + details.amount + ' · Scheduled for ' + details.time :
      test ? 'Test only. No dose is due from this alert.' : 'Open your schedule to check your reminders.',
    tag: test ? 'care-test' : 'care-' + id,
    icon: '/app-icon/192.png', timestamp: Date.now(),
    data: {id, ticket:details ? payload.ticket : null}
  };
  const title = details ? 'Time to take your medicine' : test ? 'Mediguardian · Test alert' : 'Mediguardian · Reminder';
  if (!test && id) {
    options.requireInteraction = true;
    options.silent = false;
    options.vibrate = [1000, 150, 1000, 150, 1000, 150, 1000, 150, 1000];
  }
  if (details) options.actions = [{action:'taken',title:'Taken'}];
  if (test && payload.preview) {
    options.body = 'Example medicine · 1 unit · Test only. No dose will be recorded.';
    options.actions = [{action:'demo',title:'Taken (test)'}];
    options.data.demo = true;
  }
  try { await self.registration.showNotification(title, options); }
  catch {
    // Some browsers reject actions but still support vibration.
    const fallback = {...options};
    delete fallback.actions;
    try { await self.registration.showNotification(title, fallback); }
    catch {
      delete options.vibrate;
      delete options.requireInteraction;
      try { await self.registration.showNotification(title, options); }
      catch {
        await self.registration.showNotification(title, {body:options.body, tag:options.tag, data:options.data});
      }
    }
  }
  if (id && !test) {
    const windows = await self.clients.matchAll({type:'window', includeUncontrolled:true});
    const visible = windows.filter(win => win.visibilityState === 'visible');
    const target = visible.find(win => win.focused) || visible[0];
    if (target) target.postMessage({type:details ? 'medicine-voice' : 'medicine-vibrate', id});
  }
  if (test) await fetch('/api/push-receipt/', {method:'POST',body:test,credentials:'omit'});
})()));

self.addEventListener('notificationclick', event => {
  const {id,ticket,demo} = event.notification.data || {};
  event.notification.close();
  event.waitUntil((async () => {
    if (event.notification.data?.care) return clients.openWindow('/notifications/');
    if (demo && event.action === 'demo') {
      return self.registration.showNotification('Test complete', {silent:true,body:'No dose was recorded.',tag:'care-test'});
    }
    if (event.action === 'taken' && ticket) {
      const details = await preview(ticket);
      if (details) {
        const result = await fetch('/api/push-taken/', {
          method:'POST', body:ticket, credentials:'same-origin', redirect:'error',
          headers:{'X-CSRFToken':details.csrf}
        }).catch(()=>null);
        if (result?.status === 204) {
          const windows = await clients.matchAll({type:'window',includeUncontrolled:true});
          for (const win of windows) win.postMessage({type:'dose-recorded',id});
          return self.registration.showNotification('Marked as taken', {
            silent:true, body:'Open your dashboard to review or undo.',tag:'care-'+id,data:{id}
          });
        }
      }
      return self.registration.showNotification('Check your schedule', {
        silent:true, body:'Could not confirm this update. Open the dashboard to check the dose.',tag:'care-'+id,data:{id}
      });
    }
    return clients.openWindow('/dashboard/' + (Number(id) ? '#dose-'+Number(id) : '#device-alerts'));
  })());
});
