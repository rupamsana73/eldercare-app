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
      const preview = document.getElementById('voice-preview');
      if (preview?.paused) preview.src = local;
      const status = document.getElementById('voice-cache');
      if (status) status.textContent = 'Voice saved on this device';
    } catch { /* The network URL still works if local storage is unavailable. */ }
  }
  ready.then(useCachedVoice).catch(() => {});
  navigator.serviceWorker.addEventListener('message', e => {
    if (e.data?.type === 'voice-cached') useCachedVoice();
  });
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
    if (event.data?.type !== 'medicine-voice' || !enabled ||
        document.visibilityState !== 'visible' || Date.now() - last < 10000) return;
    last = Date.now();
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
    document.getElementById('mg-toast-region')?.appendChild(banner);
    setTimeout(() => banner.remove(), 20000);
    clip.currentTime = 0;
    try { await clip.play(); }
    catch {
      window.mgToast?.('Medicine reminder due. Check your schedule. Voice playback was blocked.', 'info');
    }
  });
})();
