(() => {
  const picker = document.querySelector('.care-switch');
  if (!picker) return;
  const trigger = picker.querySelector('summary');
  const search = picker.querySelector('input');
  const list = picker.querySelector('.cs-results');
  const people = [...list.querySelectorAll('.circle-person')];
  const active = list.querySelector('[aria-current]');
  if (active) {
    trigger.querySelector('.cs-current').textContent = active.querySelector('span:nth-child(2)').textContent;
    trigger.setAttribute('aria-label', 'Switch profile, currently ' + trigger.textContent.trim());
  }
  search.hidden = people.length < 2;
  function filter() {
    const query = search.value.trim().toLowerCase();
    let matches = 0;
    for (const person of people) {
      person.hidden = !person.textContent.toLowerCase().includes(query);
      if (!person.hidden) matches++;
    }
    picker.querySelector('[role=status]').hidden = matches > 0;
    list.scrollTop = 0;
  }
  search.addEventListener('input', filter);
  picker.addEventListener('toggle', () => {
    if (!picker.open) {
      search.value = '';
      filter();
    } else if (active) {
      list.scrollTop = active.getBoundingClientRect().top - list.getBoundingClientRect().top + list.scrollTop - 6;
    }
  });
  picker.addEventListener('keydown', event => {
    if (event.key === 'Escape' && picker.open) {
      event.preventDefault();
      picker.open = false;
      trigger.focus();
    }
    if (event.key === 'ArrowDown' && event.target === search) {
      event.preventDefault();
      people.find(p => !p.hidden)?.focus();
    }
  });
  for (const type of ['click', 'focusin']) {
    document.addEventListener(type, event => {
      if (picker.open && !picker.contains(event.target)) picker.open = false;
    });
  }
  window.addEventListener('pageshow', () => { picker.open = false; });
})();
