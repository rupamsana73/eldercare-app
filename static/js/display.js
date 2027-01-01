(() => {
  'use strict';
  const root=document.documentElement, panel=document.getElementById('mg-display');
  const form=panel.querySelector('form'), fields=form.elements;
  const labels=JSON.parse(document.getElementById('display-labels').textContent);
  const tr=text=>Object.prototype.hasOwnProperty.call(labels,text)?labels[text]:text;
  const lang=root.lang;
  let saved={theme:root.dataset.theme,large:root.dataset.senior==='on'}, dirty=false;
  const preview=()=>window.applyDisplay(fields.theme.value,fields.senior.checked);
  const reset=()=>window.applyDisplay(saved.theme,saved.large);
  document.querySelectorAll('[data-display-open]').forEach(button=>button.addEventListener('click',()=>{
    fields.theme.value=saved.theme;
    fields.language.value=lang;
    fields.senior.checked=saved.large;
    panel.showModal();
  }));
  panel.addEventListener('close',reset);
  panel.querySelectorAll('button[type=button]').forEach(b=>b.onclick=()=>panel.close());
  form.addEventListener('change', preview);
  document.addEventListener('input',ev=>{
    if(!panel.contains(ev.target)&&ev.target.form)dirty=true;
  });
  form.addEventListener('submit',ev=>{
    ev.preventDefault();
    const next=fields.language.value;
    if(next!==lang&&dirty){
      const warning=lang==='bn'?'ভাষা বদলালে সেভ না করা তথ্য হারাতে পারে। চালিয়ে যাবেন?':
        lang==='hi'?'भाषा बदलने से बिना सहेजे बदलाव खो सकते हैं। जारी रखें?':'Change language and reload? Unsaved edits may be lost.';
      if(!window.confirm(warning))return;
    }
    saved={theme:fields.theme.value,large:fields.senior.checked};
    try {
      localStorage.setItem('mg_theme',saved.theme);
      localStorage.setItem('mg_senior',saved.large?'1':'0');
    } catch {}
    const save=(k,v)=>{document.cookie=k+'='+v+'; Path=/; Max-Age=31536000; SameSite=Lax'+(location.protocol==='https:'?'; Secure':'');};
    save('mg_lang',next);save('mg_tone',root.dataset.tone);save('mg_large',saved.large?'1':'0');
    panel.close();
    reset();
    if(next!==lang) {
      // Never resubmit a form on language change.
      location.replace(location.pathname+location.search+location.hash);
    }
  });
  window.addEventListener('pageshow',event=>{
    if(!event.persisted)return;
    const cookie=document.cookie.match(/(?:^|; *)mg_lang=(bn|hi|en)(?:;|$)/);
    if(cookie&&cookie[1]!==lang){location.replace(location.href);return;}
    try{saved={theme:localStorage.getItem('mg_theme')||'light',large:localStorage.getItem('mg_senior')==='1'};reset();}catch{}
  });

  if(lang==='en')return;
  // Only fixed control text. Never translate names, chat, notes or submitted values.
  const selector='option,label,legend,button,.rx-status,.mg-pill,[data-dose-status],#android-settings,#guardian-updates,.mg-error,.errorlist li,.mg-help,.rc-tabs span,.mg-field small,.mf-days span,.mg-nav-link .nav-label';
  function translate(el){
    if(el.closest('#mg-display,textarea,[contenteditable],.hc-msg')||el.matches('option:not([value])'))return;
    for(const node of el.childNodes){
      if(node.nodeType!==3)continue;
      const original=node.nodeValue, key=original.trim().replace(/:$/,'');
      const translated=tr(key);
      if(key!==translated)node.nodeValue=original.replace(key,translated);
    }
  }
  function update(scope){
    if(scope.matches(selector))translate(scope);
    scope.querySelectorAll(selector).forEach(translate);
    if(scope.matches('input[placeholder],textarea[placeholder]'))scope.placeholder=tr(scope.placeholder);
  }
  update(document.body);
  document.querySelectorAll('input[placeholder],textarea[placeholder]').forEach(el=>el.placeholder=tr(el.placeholder));
  new MutationObserver(records=>{
    for(const record of records){
      if(record.target.matches?.(selector))translate(record.target);
      for(const node of record.addedNodes)if(node.nodeType===1)update(node);
    }
  }).observe(document.body,{childList:true,subtree:true});
})();
