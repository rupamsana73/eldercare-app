(() => {
  if (!('serviceWorker' in navigator)) return;
  const url = document.currentScript.dataset.voice;
  const control = document.getElementById('voice-pref');
  const key = 'medigurdian.voice';
  let enabled = true;
  try { enabled = localStorage.getItem(key) !== 'off'; } catch {}
  const clip = new Audio();
  clip.preload = 'none';
  clip.src = url;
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
