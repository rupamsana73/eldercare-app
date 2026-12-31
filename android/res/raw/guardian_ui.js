(() => {
  if (!document.head || document.getElementById('guardian-ui')) return;
  const style = document.createElement('style');
  style.id = 'guardian-ui';
  style.textContent = `
  #care-launch,#install-alerts,#device-alerts{display:none!important}
  :root{--mg-bg:#f4f5fc;--mg-primary:#161b3c;--mg-muted:#58617c;--mg-border:#e5e7f3;--mg-radius:21px;--mg-shadow:0 6px 22px -12px #20285826}
  .mg-shell .mg-brand-mark{background:linear-gradient(140deg,#806aff,#5042db 48%,#211976);border-radius:12px;width:36px;height:36px;box-shadow:0 4px 9px #3822a62b}
  .mg-brand-mark svg{width:100%;height:100%}
  .mg-shell .mg-brand-text{letter-spacing:-.045em;font-size:1.1rem}
  .mg-shell .mg-btn--primary,.mg-shell .mg-btn--secondary{background:linear-gradient(120deg,#594bee,#3f34bf);border-radius:14px;box-shadow:0 6px 15px -7px #382dbe85}
  .mg-shell :is(button,a):active{filter:brightness(.94)}
  .mg-shell :is(input,select,textarea):focus-visible{outline:3px solid #6051ee38;border-color:#6256d9}
  #guardian-updates{display:flex!important;gap:10px;justify-content:center;align-items:center;min-height:48px;border-radius:14px;text-decoration:none;font-size:.92rem}
  #guardian-updates span{background:#e9e8ff;color:#3d339c;padding:3px 9px;border-radius:20px;font-size:.8rem}
  #notice-center .notice-bar{flex-wrap:wrap}
  #notice-center{scrollbar-width:thin}
  .member .mg-dose-actions button[aria-busy=true]{pointer-events:none;opacity:.75}
  .member .mg-dose-actions button:disabled{cursor:wait}
  .mg-shell :is(.dock a,button,.mg-btn,.mg-nav-link,#android-settings,#guardian-updates){touch-action:manipulation}
  @media(prefers-reduced-motion:no-preference){
    @keyframes guardianEnter{from{opacity:.25;translate:0 8px}to{opacity:1;translate:0 0}}
    @keyframes guardianSheet{from{opacity:0;translate:0 14px;scale:.985}to{opacity:1;translate:0 0;scale:1}}
    @keyframes guardianShade{from{opacity:0}to{opacity:1}}
    @keyframes guardianStatus{0%{scale:.96}55%{scale:1.035}100%{scale:1}}
    .mg-shell :is(.dock a,.mg-btn,.mg-menu-toggle,.notify-trigger,.mg-nav-link,#android-settings,#guardian-updates){
      transition:scale 145ms ease-out,background-color 175ms ease,color 175ms ease,box-shadow 180ms ease,filter 120ms ease
    }
    .mg-shell :is(.dock a,.mg-btn,.mg-menu-toggle,.notify-trigger,.mg-nav-link,#android-settings,#guardian-updates):active{scale:.96;transition-duration:70ms}
    .mg-shell .mg-nav-links.is-open{animation:guardianEnter 180ms ease-out}
    .mg-shell dialog[open]{animation:guardianSheet 220ms cubic-bezier(.2,.8,.2,1)}
    .mg-shell dialog[open]::backdrop{animation:guardianShade 175ms ease-out}
    .mg-shell .mg-feedback{animation:guardianSheet 210ms ease-out}
    #care-placeholder:not([hidden]){animation:guardianShade 150ms ease-out}
    .mg-shell .mg-dose-actions [data-dose-status].guardian-changed{animation:guardianStatus 290ms ease-out}
    @supports (view-transition-name:root){
      .mg-shell .dock{view-transition-name:guardian-dock}
      .mg-shell .mg-nav{view-transition-name:guardian-header}
      ::view-transition-group(guardian-dock),::view-transition-group(guardian-header){animation-duration:140ms}
      ::view-transition-old(root){animation-duration:120ms}
      ::view-transition-new(root){animation:guardianEnter 220ms cubic-bezier(.2,.75,.3,1)}
    }
    @supports not (view-transition-name:root){
      #main-content{animation:guardianEnter 210ms ease-out}
    }
  }
  @media(prefers-reduced-motion:reduce){
    .mg-shell :is(.mg-btn,.dock a,.mg-menu-toggle,.notify-trigger,dialog,.mg-nav-links,#care-placeholder){animation:none!important;transition:none!important}
  }
  @media(max-width:760px){
    .mg-shell .mg-nav-inner{padding-block:9px;min-height:62px}
    .mg-shell .mg-menu-toggle{width:44px;height:44px;min-height:44px;padding:0;display:grid;place-items:center;background:#f4f4fc;border:0;border-radius:14px}
    .mg-menu-toggle span[aria-hidden]{font-size:0;display:block;width:20px;height:14px;background:linear-gradient(#282762 0 0) center/100% 2px no-repeat;border-block:2px solid #282762}
    .member .mg-main{padding-top:18px}
    .member .mg-main>.daily-intro{margin:0 0 18px;gap:9px}
    .member .daily-intro h1{font-size:clamp(1.35rem,6.3vw,1.85rem);line-height:1.2;letter-spacing:-.045em;overflow-wrap:anywhere}
    .member .daily-intro .dayline{letter-spacing:.01em;text-transform:none;font-weight:500;font-size:.8rem;margin:0 0 4px;color:#5a617b}
    .member .notify-trigger{width:46px;height:46px;border-radius:50%;background:white;border:1px solid #e2e5f3;box-shadow:var(--mg-shadow);justify-content:center;padding:0}
    .member .pulse-summary{background:radial-gradient(ellipse at 106% 115%,#8972fb,transparent 60%),linear-gradient(115deg,#24216a,#4338c6 72%,#5744dc);border-radius:24px;gap:15px;padding:22px 16px;margin-bottom:22px;box-shadow:0 12px 24px -13px #3125a493}
    .member .pulse-summary:after{inset:-30% -34% -130% 42%;background:repeating-radial-gradient(ellipse at center,transparent 0 13px,#ffffff21 14px,transparent 15px 24px)}
    .member .orbit{width:clamp(68px,20vw,96px);padding:6px;background:conic-gradient(#83ffe1 var(--arc),#ffffff30 0)}
    .member .orbit b{background:#302a93;font-size:1.12rem}
    .member .progress-copy small{font-size:.65rem;color:#d6dbff}
    .member .progress-copy h2{font-size:clamp(1rem,4.9vw,1.5rem);letter-spacing:-.025em}
    .member .progress-copy>span{font-size:.78rem;line-height:1.5;display:block}
    .member .overview-grid>.mg-card[aria-labelledby="today-heading"]{padding:0;background:none;border:0;box-shadow:none}
    .member .overview-grid .mg-card-header:has(#today-heading){display:flex;flex-flow:row wrap;align-items:center;justify-content:space-between;margin-bottom:12px;gap:4px}
    #today-heading{font-size:1.12rem;letter-spacing:-.035em;margin:0}
    #today-heading+a{font-weight:650;text-decoration:none;font-size:.84rem;color:#4639c4;min-height:44px;display:inline-flex;align-items:center}
    .member .mg-timeline [data-dose-row]{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:start;gap:12px;padding:16px;margin:0 0 12px;border:1px solid #e4e6f4;border-radius:20px;background:#fff;box-shadow:var(--mg-shadow)}
    .member .mg-timeline .mg-time{padding:7px 9px;color:#4234bc;background:#eeedff;font-size:.93rem;line-height:1.3;border-radius:10px}
    .member .mg-timeline .mg-dose-name{font-size:1rem;overflow-wrap:anywhere;line-height:1.35}
    .member .mg-timeline .mg-dose-meta{font-size:.83rem;line-height:1.45;margin-top:4px;overflow-wrap:anywhere}
    .member .mg-timeline .mg-dose-actions{grid-column:1/-1;display:flex;flex-flow:row wrap;align-items:center;border-top:1px solid #eef0f6;padding-top:10px}
    .member .mg-dose-actions [data-dose-status]{margin-right:auto;font-size:.79rem}
    .member .mg-dose-actions button.mg-btn{min-height:44px;width:auto;flex:0 0 auto;padding:8px 14px;font-size:.88rem}
    .member .mg-dose-actions [data-dose-action="pending"]{color:#5044bf}
    .member .dock{border-radius:24px 24px 0 0;border:1px solid #e3e5f1;box-shadow:0 -6px 26px #1818520d;background:#fff}
    .member .dock a[aria-current]{font-weight:750;color:#4437c0}
    .member .dock a[aria-current] svg{background:#eceaff;border-radius:16px;box-shadow:0 0 0 4px #eceaff}
    .member .dock a:nth-child(3) svg{background:linear-gradient(135deg,#7564ff,#392cc2);border:4px solid white;border-radius:50%;margin-top:-22px;box-shadow:0 5px 14px #382dc438}
    .member .dock a{gap:6px}
    .member .mg-main{padding-bottom:106px}
    @media(max-width:360px){
      .member .mg-timeline [data-dose-row]{padding:12px;gap:9px}
      .member .mg-dose-actions button.mg-btn{padding-inline:10px}
      .member .pulse-summary{padding:18px 12px;gap:12px}
      .member .progress-copy>span{word-spacing:-1px}
    }
    #notice-center{padding-inline:16px;border-radius:24px}
    #notice-center::backdrop{background:#14163766;backdrop-filter:blur(5px)}
  }
  `;
  document.head.appendChild(style);
  const timeline=document.querySelector('.overview-grid .mg-timeline');
  if(timeline){
    const changes=new MutationObserver(records=>{
      for(const record of records){
        const node=record.target.nodeType===1?record.target:record.target.parentElement;
        const status=node?.closest('[data-dose-status]');
        if(status)status.classList.add('guardian-changed');
      }
    });
    changes.observe(timeline,{subtree:true,characterData:true,childList:true});
    timeline.addEventListener('animationend',e=>{
      if(e.animationName==='guardianStatus')e.target.classList.remove('guardian-changed');
    });
  }
  const mark=document.querySelector('.mg-brand-mark');
  if(mark) mark.innerHTML='<svg aria-hidden="true" viewBox="0 0 108 108" fill="none" stroke-linejoin="round" stroke-linecap="round"><path d="M54 24 Q65 30 79 32 V50 C79 67 68 78 54 85 C40 78 29 67 29 50 V32 Q43 30 54 24Z" stroke="white" stroke-width="6"/><path d="M25 54 H42 L49 40 L58 66 L65 51 H81" stroke="#84ffe1" stroke-width="6"/></svg>';
})();
