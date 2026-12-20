const paths={
  market:'M3 3v18h18M7 16l5-6 4 3 5-7m-5 0h5v5',
  action:'M21 12a9 9 0 1 1-9-9m5 9a5 5 0 1 1-5-5m0 5 9-9m-4 0v4h4',
  crm:'M3 20v-2a4 4 0 0 1 4-4h5a4 4 0 0 1 4 4v2M9.5 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8M16 3.5a4 4 0 0 1 0 7.3M18 14a4 4 0 0 1 3 4v2',
  tracking:'M3 3h7v6H3zM14 15h7v6h-7zM6.5 9v5a4 4 0 0 0 4 4H14m-1-12h1a4 4 0 0 1 4 4v2m-2-2 2 2 2-2',
  company:'M3 21h18M5 21V3h10v18m0-13h4v13M8 7h1m3 0h.1M8 11h1m3 0h.1M8 15h1m3 0h.1M10 21v-3',
  price:'M21 13 13 21a2 2 0 0 1-3 0l-8-8V3h10l9 8a1.5 1.5 0 0 1 0 2ZM7 7a1 1 0 1 0 .01 0',
  shield:'M12 2 3 6v5q0 7 9 11 9-4 9-11V6ZM8 12l3 3 5-6',
  pulse:'M2 12h5l3-9 4 18 3-9h5',
  order:'M5 3h14v18l-3-2-4 2-4-2-3 2ZM9 8h6m-6 4h4',
  bell:'M18 9a6 6 0 0 0-12 0c0 6-3 6-3 8h18c0-2-3-2-3-8M10 20q2 2 4 0',
  chat:'M3 6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3H9l-6 4zM7 8h10M7 13h6',
  box:'M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
  chart:'M3 3v18h18M8 16v-3m5 3V6m5 10V9',
  pie:'M10 3a9 9 0 1 0 11 11H10ZM14 2v8h8a9 9 0 0 0-8-8Z',
  book:'M12 6Q6 3 2 5v14q5-2 10 1 5-3 10-1V5q-4-2-10 1v14',
  moon:'M21 14A9 9 0 0 1 10 3q-1 12 11 11Z',
  sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1M12 7a5 5 0 1 0 0 10 5 5 0 1 0 0-10',
  menu:'M3 6h18M3 12h18M3 18h18', right:'m9 6 6 6-6 6', left:'m15 6-6 6 6 6', down:'m6 9 6 6 6-6',
  close:'M6 6l12 12M6 18 18 6', refresh:'M20 4v6h-6m6 0a8 8 0 1 0-.5 6',
  play:'M6 4v16l14-8z', plus:'M12 4v16M4 12h16', check:'m4 12 5 5L20 6',
  globe:'M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20M2 12h20M12 2q-8 10 0 20 8-10 0-20',
  home:'M3 10 12 3l9 7v10H3ZM9 20v-7h6v7',
  file:'M5 3h10l4 4v14H5ZM14 3v5h5M9 12h6M9 16h4',
  layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  person:'M12 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8M4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2'
};
const robot=`<svg class="bot" viewBox="0 0 36 36" aria-hidden="true">
  <path d="M18 11V5" stroke="#108764" stroke-width="2.4"/>
  <circle cx="18" cy="4" r="3" fill="#ffb542"/>
  <rect x="1" y="15" width="34" height="11" rx="4" fill="#1bbb8b"/>
  <rect x="4" y="8" width="28" height="23" rx="10" fill="#70e6bc" stroke="#129a76" stroke-width="1.3"/>
  <rect x="7" y="12" width="22" height="15" rx="7" fill="#114c46"/>
  <path d="M13 18v2m10-2v2" stroke="#e4fff1" stroke-width="2.8" stroke-linecap="round"/>
  <path d="M16 22q2 2.6 4 0" stroke="#9affce" stroke-width="1.7" stroke-linecap="round" fill="none"/>
  <path d="M9 12q2-2 6-2" stroke="#edfff4" stroke-linecap="round" stroke-width="1.5" fill="none"/>
</svg>`;
const icon = key => key==='bot'?robot:`<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>`;
const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
const pill = (label, type='') => `<span class="pill ${esc(type)}">${esc(label)}</span>`;
const el = id => document.getElementById(id);
function detail(title, html) {
  el('detail-title').textContent = title;
  el('detail-content').innerHTML = html;
  if (!el('detail').open) el('detail').showModal();
  el('detail-content').scrollTop = 0;
}
function card(title, body, extra='', id='', glyph='', tools='') {
  return `<section ${id?`id="${id}"`:''} class="card ${extra}">
    <div class="card-head"><h2>${glyph?icon(glyph):''}${esc(title)}</h2>${tools}</div>${body}</section>`;
}
function metrics(items) {
  return `<div class="summary" style="--cols:${items.length}">${items.map(([target,glyph,name,value,unit])=>
    `<button type="button" data-jump="${target}" class="stat">
      <span class="stat-icon ${glyph}">${icon(glyph)}</span><span class="stat-text">${esc(name)}
      <strong>${esc(value)}<small>${esc(unit)}</small></strong></span>${icon('right')}</button>`).join('')}</div>`;
}
function jump(id) {
  const section=el(id);
  if(!section) return;
  section.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth'});
  section.classList.remove('highlight');
  requestAnimationFrame(()=>section.classList.add('highlight'));
}
const subnav = {
  market:[['profiles','画像词云','crm'],['pricing','价格组合','price'],['compliance','政策合规','shield'],['signals','市场情绪','pulse']],
  action:[['plan','方案管理','layers'],['ordering','一句话下单','order']],
  crm:[['priority','高意向客户','person'],['nurture','兴趣人群运营','crm'],['conversation','客户沟通','chat']],
  tracking:[['workflow','流程节点','tracking'],['alerts','催办通知','bell'],['supply-panel','供应链协同','box']]
};
function initFrame(pages) {
  const body=document.body;
  const mobile=matchMedia('(max-width: 760px)');
  el('nav').innerHTML=Object.entries(pages).map(([key,[name]])=>`<div class="nav-group">
    <div class="nav-item"><a href="#${key}" title="${name}">${icon(key)}<span>${name}</span></a>
    ${subnav[key]?`<button type="button" class="expander" aria-label="${name}子菜单" aria-expanded="false" aria-controls="links-${key}">${icon('down')}</button>`:''}</div>
    ${subnav[key]?`<div id="links-${key}" class="subnav" hidden>${subnav[key].map(([id,label,glyph])=>
      `<a href="#${key}/${id}">${icon(glyph)}${label}</a>`).join('')}</div>`:''}</div>`).join('');
  el('nav').querySelectorAll('.expander').forEach(btn=>btn.onclick=()=>{
    const list=el(btn.getAttribute('aria-controls'));
    list.hidden=!list.hidden;
    btn.setAttribute('aria-expanded',String(!list.hidden));
  });
  function showMobile(open) {
    body.classList.toggle('menu-open',open);
    el('menu').setAttribute('aria-expanded',String(open));
  }
  function fold(collapsed) {
    body.classList.toggle('collapsed',collapsed);
    const label=collapsed?'展开菜单':'收起菜单';
    el('collapse').innerHTML=icon(collapsed?'right':'left');
    el('fold').innerHTML=el('collapse').innerHTML+`<span>${label}</span>`;
    for (const id of ['collapse','fold']) {
      el(id).title=label;
      el(id).setAttribute('aria-label',label);
      el(id).setAttribute('aria-expanded',String(!collapsed));
    }
  }
  const mode=localStorage.getItem('transea-nav');
  fold(mode ? mode==='mini' : innerWidth<940 && !mobile.matches);
  mobile.addEventListener('change',()=>showMobile(false));
  document.querySelector('.skip').onclick=event=>{
    event.preventDefault();
    el('view').focus();
  };
  el('collapse').onclick=el('fold').onclick=()=>{
    if(mobile.matches) return showMobile(false);
    fold(!body.classList.contains('collapsed'));
    localStorage.setItem('transea-nav',body.classList.contains('collapsed')?'mini':'wide');
  };
  el('menu').innerHTML=icon('menu');
  el('menu').onclick=()=>showMobile(true);
  document.querySelector('.scrim').onclick=()=>showMobile(false);
  el('sidebar').addEventListener('click',event=>{
    const a=event.target.closest('a');
    if(!a) return;
    showMobile(false);
    if(a.hash===location.hash) {
      const id=a.hash.split('/')[1];
      if(id) jump(id); else window.scrollTo(0,0);
    }
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape')showMobile(false);});
  document.querySelectorAll('dialog .close').forEach(btn=>{
    btn.innerHTML=icon('close');
    btn.onclick=()=>btn.closest('dialog').close('decline');
  });
  function theme(dark) {
    document.documentElement.dataset.theme=dark?'dark':'light';
    const name=dark?'切换浅色模式':'切换深色模式';
    el('theme').innerHTML=icon(dark?'sun':'moon');
    el('theme').title=name;
    el('theme').setAttribute('aria-label',name);
  }
  theme(localStorage.getItem('transea-theme')==='dark');
  el('theme').onclick=()=>{
    theme(document.documentElement.dataset.theme!=='dark');
    localStorage.setItem('transea-theme',document.documentElement.dataset.theme);
  };
  el('approval-title').insertAdjacentHTML('beforebegin',robot);
  el('guide').innerHTML=icon('book');
  el('guide').onclick=()=>detail('使用指南',`<div class="guide-list">${Object.entries(pages).map(([key,[title,desc]])=>
    `<a href="#${key}">${icon(key)}<span><b>${title}</b><small>${desc}</small></span>${icon('right')}</a>`).join('')}</div>
    <p class="tip">点击右上角头像可查看企业资料或切换产品。运行新的模型预演、在线检索和发送消息需要配置相应的外部服务。</p>`);
  el('detail-content').addEventListener('click',e=>{if(e.target.closest('a[href^="#"]')) el('detail').close();});
}
export { icon, esc, pill, el, detail, card, metrics, jump, initFrame };
