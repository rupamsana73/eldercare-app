(() => {
  const source = document.getElementById('id_reminder_times');
  const probe = document.createElement('input');
  probe.type = 'time';
  if (!source || probe.type !== 'time') return;
  const form = source.form;
  const group = document.getElementById('dose-clock');
  const list = group.querySelector('.dc-list');
  const add = group.querySelector('.dc-add');
  const error = group.querySelector('.mg-error');
  const count = form.elements.namedItem('dose_per_day');
  const enabled = form.elements.namedItem('is_reminder_enabled');
  let manualCount = false;
  count?.addEventListener('input', () => { manualCount = true; });
  const initial = source.value.split(/[,;]/).map(v => v.trim()).filter(Boolean);
  if (initial.some(v => !/^([01]\d|2[0-3]):[0-5]\d$/.test(v))) return;

  function sync(updateCount = true) {
    const fields = [...list.querySelectorAll('input')];
    const times = fields.map(f => f.value).filter(Boolean);
    source.value = times.join(', ');
    if (updateCount && !manualCount && count && times.length && times.length <= 12) count.value = times.length;
    fields.forEach((field, index) => {
      const name = 'Reminder time ' + (index + 1);
      field.id = 'dose-time-' + index;
      field.setAttribute('aria-label', name);
      field.parentElement.querySelector('button').setAttribute('aria-label', 'Remove ' + name.toLowerCase());
      field.removeAttribute('aria-invalid');
    });
    add.disabled = fields.length >= 12;
    error.hidden = true;
    return fields;
  }

  function row(value) {
    const item = group.querySelector('template').content.firstElementChild.cloneNode(true);
    const field = item.querySelector('input');
    field.value = value;
    field.addEventListener('input', sync);
    field.addEventListener('click', () => {
      try { field.showPicker?.(); } catch { /* Native controls remain available. */ }
    });
    item.querySelector('button').onclick = () => {
      if (list.childElementCount === 1) field.value = '';
      else item.remove();
      const fields = sync();
      (fields.find(f => !f.value) || add).focus();
    };
    list.append(item);
    return field;
  }

  (initial.length ? initial : ['']).forEach(row);
  add.onclick = () => {
    const field = [...list.querySelectorAll('input')].find(f => !f.value) || row('');
    sync();
    field.focus();
    try { field.showPicker?.(); } catch {}
  };
  form.addEventListener('submit', event => {
    const fields = sync(false);
    const seen = new Set();
    for (const field of fields) {
      const value = field.value;
      if (!value && fields.length === 1 && enabled && !enabled.checked && !field.validity.badInput) continue;
      if (!value || seen.has(value)) {
        event.preventDefault();
        error.textContent = value ? 'This time is already listed. Choose a different time or remove it.' : 'Choose a time for this reminder or remove it.';
        error.hidden = false;
        field.setAttribute('aria-invalid', 'true');
        field.focus();
        return;
      }
      seen.add(value);
    }
  });
  source.type = 'hidden';
  source.style.display = 'none';
  source.nextElementSibling.hidden = true;
  source.previousElementSibling.htmlFor = 'dose-time-0';
  group.hidden = false;
  sync(false);
})();
