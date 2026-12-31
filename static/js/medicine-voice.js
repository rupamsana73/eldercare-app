(() => {
  if (!('serviceWorker' in navigator)) return;
  const url = document.currentScript.dataset.voice;
  const ready = navigator.serviceWorker.register('/care-worker.js', {updateViaCache:'none'})
    .then(() => navigator.serviceWorker.ready);
  window.mgWorkerReady = ready;
  const warm = () => ready.then(reg => reg.active?.postMessage({type:'cache-voice'})).catch(() => {});
  warm();
  window.addEventListener('online', warm);
  window.addEventListener('appinstalled', warm);
  if (!url) return;
  const control = document.getElementById('voice-pref');
  const key = 'medigurdian.voice';
  let enabled = true;
  try { enabled = localStorage.getItem(key) !== 'off'; } catch {}
  const preview = document.getElementById('voice-try');
  const feedback = document.getElementById('voice-result');
  const pattern = [1000, 150, 1000, 150, 1000, 150, 1000, 150, 1000];
  const setup = document.getElementById('android-setup');
  const result = document.getElementById('android-result');
  if (setup) setup.onclick = async () => {
    if (!('Notification' in window) || Notification.permission !== 'granted') {
      result.textContent = 'Enable alerts on this device first.';
      return;
    }
    setup.disabled = true;
    try {
      const reg = await ready;
      await reg.showNotification('Mediguardian · Sound settings', {
        body:'Setup only. Long-press here, then open Settings to choose Sound and Vibration.',
        icon:'/app-icon/192.png', tag:'medigurdian-sound-setup', silent:true
      });
      result.textContent = 'Swipe down and hold the silent setup notification. No dose was created.';
    } catch {
      result.textContent = 'Could not show setup. Long-press your next Mediguardian notification instead.';
    } finally { setup.disabled = false; }
  };
  function vibrate() {
    try { return navigator.vibrate?.(pattern) === true; } catch { return false; }
  }
  // Keep the same player for the user gesture and timed alerts.
  const clip = new Audio();
  clip.preload = 'none';
  clip.src = url;
  // Use a local blob so Android's media range requests do not need a network round trip.
  async function useCachedVoice() {
    try {
      const response = await (await caches.open('medigurdian-voice')).match('/static/audio/medicine.wav');
      if (!response) return;
      const local = URL.createObjectURL(await response.blob());
      if (clip.paused) clip.src = local;

      const status = document.getElementById('voice-cache');
      if (status) status.textContent = 'Voice saved on this device';
    } catch { /* The network URL still works if local storage is unavailable. */ }
  }
  ready.then(useCachedVoice).catch(() => {});
  navigator.serviceWorker.addEventListener('message', e => {
    if (e.data?.type === 'voice-cached') useCachedVoice();
  });
  async function playVoice() {
    clip.currentTime = 0;
    try { await clip.play(); }
    catch (error) {
      if (error.name === 'NotAllowedError' || error.name === 'AbortError') throw error;
      clip.src = url;
      await clip.play();
    }
  }
  if (preview) preview.onclick = async () => {
    const buzzing = vibrate();
    feedback.textContent = 'Starting preview…';
    try {
      await playVoice();
      feedback.textContent = buzzing ? 'Playing voice · 5 seconds of vibration requested.' :
        'Playing voice. Vibration unavailable. Check your phone settings.';
    } catch {
      feedback.textContent = 'Could not play voice. Check site sound permission and media volume.';
    }
  };
  if (control) {
    control.checked = enabled;
    control.onchange = () => {
      enabled = control.checked;
      if (!enabled) clip.pause();
      try { localStorage.setItem(key, enabled ? 'on' : 'off'); } catch {}
    };
  }
  window.addEventListener('storage', e => {
    if (e.key !== key) return;
    enabled = e.newValue !== 'off';
    if (control) control.checked = enabled;
    if (!enabled) clip.pause();
  });
  let last = 0;
  navigator.serviceWorker.addEventListener('message', async event => {
    if (event.data?.type === 'dose-recorded') {
      document.getElementById('voice-dose-' + Number(event.data.id))?.remove();
      return;
    }
    if (!['medicine-voice','medicine-vibrate'].includes(event.data?.type) ||
        document.visibilityState !== 'visible' || Date.now() - last < 10000) return;
    last = Date.now();
    vibrate();
    if (!enabled || event.data.type === 'medicine-vibrate') return;
    const banner = document.createElement('div');
    banner.id = 'voice-dose-' + Number(event.data.id);
    banner.className = 'mg-feedback';
    banner.setAttribute('role','status');
    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = '×';
    close.setAttribute('aria-label','Dismiss reminder');
    close.onclick = () => { clip.pause(); banner.remove(); };
    const link = document.createElement('a');
    link.href = '/dashboard/#dose-' + Number(event.data.id);
    link.textContent = 'Time to take your medicine';
    banner.append(link, close);
    const modal = document.querySelector('dialog[open]');
    if (modal) modal.prepend(banner);
    else document.getElementById('mg-toast-region')?.appendChild(banner);
    setTimeout(() => banner.remove(), 20000);
    try { await playVoice(); }
    catch {
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.textContent = 'Play voice';
      retry.style.cssText = 'font-size:15px;color:#4846c7;font-weight:600';
      retry.onclick = async () => {
        try { await playVoice(); retry.remove(); }
        catch { retry.textContent = 'Check sound'; }
      };
      banner.insertBefore(retry, close);
    }
  });
})();
