// Shared controls adapted from the supplied Transea compliance dashboard.
import {esc} from '../ui.js';
const icons = {
  logo: '<path d="M3 17l8-12 3 6h7l-8 11-3-6H3Z"/><path d="M11 5l-1 11m4-5-1 11"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  route:
    '<circle cx="5" cy="5" r="2"/><circle cx="19" cy="19" r="2"/><path d="M7 5h9a4 4 0 010 8H8a3 3 0 000 6h9"/>',
  radar:
    '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="m12 12 7-7"/><circle cx="12" cy="12" r="1"/>',
  history: '<path d="M3 12a9 9 0 109-9 9 9 0 00-7 3L3 8m0-5v5h5m4-1v5l3 2"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 116 0c0 2-3 2-3 4"/><path d="M12 17h.01"/>',
  arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
  chevron: '<path d="m9 18 6-6-6-6"/>',
  external: '<path d="M13 5h6v6m0-6-9 9m7-1v5a1 1 0 01-1 1H6a1 1 0 01-1-1V8a1 1 0 011-1h5"/>',
  shield: '<path d="M12 3 4 6v6c0 5 6 8 8 9 2-1 8-4 8-9V6l-8-3Z"/><path d="m8 12 3 3 5-6"/>',
  alert:
    '<path d="M11 4a1.2 1.2 0 012 0l8 14a1.2 1.2 0 01-1 2H4a1.2 1.2 0 01-1-2l8-14Z"/><path d="M12 9v4m0 4h.01"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/>',
  wallet:
    '<rect x="3" y="5" width="18" height="15" rx="2"/><path d="M3 8l14-4m4 8h-5a2 2 0 000 4h5m-5-2h.01"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/>',
  user: '<circle cx="12" cy="7" r="3"/><path d="M5 20v-2a7 7 0 0114 0v2"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18"/>',
  file: '<path d="M5 3h9l5 5v13H5zM14 3v5h5M8 12h8m-8 4h8"/>',
  refresh: '<path d="M20 11a8 8 0 00-14-5L3 9m0-5v5h5m-4 4a8 8 0 0014 5l3-3m0 5v-5h-5"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  bell: '<path d="M5 17h14l-2-3V9a5 5 0 00-10 0v5l-2 3Zm5 3h4"/>',
  edit: '<path d="m13 6 5 5M4 20l4-1L20 7l-4-4L4 15z"/>',
  download: '<path d="M12 3v12m-4-4 4 4 4-4M4 16v5h16v-5"/>',
};

function icon(name) {
  return (
    '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">' + (icons[name] || icons.info) + '</svg>'
  );
}

Object.assign(icons, {
  down: '<path d="m6 9 6 6 6-6"/>',
  box: '<path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10M7 5l9 5"/>',
  test: '<path d="M9 3h6m-5 0v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8"/>',
  building: '<path d="M3 21h18M5 21V4l10-2v19m0-13 5 2v11M9 7h2m-2 4h2m-2 4h2"/>',
  layers: '<path d="m2 8 10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c-5 4-5 14 0 18 5-4 5-14 0-18"/>',
  search: '<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
  list: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 3h6v3H9zM9 11h6m-6 5h4"/>',
});
const money = (n) => '¥' + Number(n).toLocaleString('zh-CN');
const prices = (range) =>
  range?.length === 2 && range.every(Number.isFinite)
    ? range[0] === range[1]
      ? money(range[0])
      : range.map(money).join(' – ')
    : '待询价';
const time = (v) =>
  v
    ? new Date(v)
        .toLocaleString('zh-CN', {
          year: 'numeric',
          month: '2-digit',
          day: '2-digit',
          hour: '2-digit',
          minute: '2-digit',
          hour12: false,
        })
        .replaceAll('/', '.')
    : '未采集';
const date = (v) => String(v || '').slice(0, 10);
const day = (v) => (v ? Number(v.slice(5, 7)) + '月' + Number(v.slice(8, 10)) + '日' : '待安排');
const impactColor = { 重大: 'red', 高: 'red', 中: 'amber', 低: 'blue' };
const levelColor = { 已确认不符合: 'red', 初步满足: 'green', 信息不足: 'amber', 尚未完成: 'blue' };
const load = (k, f) => {
  try {
    return JSON.parse(localStorage.getItem('transea-' + k)) ?? f;
  } catch {
    return f;
  }
};
function pageUrl(file) {
  return file.startsWith('risks')?'#updates':'#roadmap';
}
function btn(label, action, id = '', cls = '', ico = '') {
  return `<button type="button" class="btn ${cls}" data-action="${action}" data-id="${esc(id)}">${ico ? icon(ico) : ''}${label}</button>`;
}
const textBtn = (label, action, id = '', ico = 'chevron') =>
  btn(label + (ico ? icon(ico) : ''), action, id, 'text-btn');
const linkTo = (file, label, cls = 'text-btn', id) =>
  id ? btn(label, "open-record", id, cls, "history") : `<a class="btn ${cls}" href="${pageUrl(file)}">${label}${icon('chevron')}</a>`;
const pill = (label, color = 'gray') => `<span class="pill ${color}">${label}</span>`;
const block = (title, body) => `<section class="detail"><h3>${title}</h3><div>${body}</div></section>`;
const sourceLink = (url, label = '打开官方原文') =>
  /^https:\/\//i.test(url)
    ? `<a class="btn text-btn" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${label}${icon('external')}</a>`
    : '';
const empty = (s) => `<p class="empty">${s}</p>`;
const section = (title, action = '') => `<div class="section-title"><h2>${title}</h2>${action}</div>`;
const panel = (title, body, action = '', cls = '') =>
  `<section class="panel ${cls}">${section(title, action)}${body}</section>`;
const heading = (title, right = '') =>
  `<div class="heading"><h3>${title}</h3><div class="actions">${right}</div></div>`;
const tile = (name, color = 'blue') => `<span class="tile ${color}">${icon(name)}</span>`;
function download(name, body) {
  const url = URL.createObjectURL(new Blob(['\ufeff' + body], { type: 'text/plain;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const regions = new Intl.DisplayNames(['zh-CN'], { type: 'region' });
const marketName = (code) => (code && /^[A-Z]{2}$/.test(code) ? regions.of(code) : '未选择市场');
function pendingPlans(state) {
  return state?.stale ? [] : state?.pending || [];
}
const fieldNames = {
  origin: '原产国代码',
  hs_code: 'HS 候选编码',
  sales_channel: '销售渠道',
  voltage: '额定电压 (V)',
  power: '额定功率 (W)',
  capacity_l: '容量 (L)',
  materials: '材料',
  material_composition: '材料或成分说明',
  function: '主要用途',
  structure: '产品结构',
  electric: '是否使用电力',
  supply: '供电类型',
  wireless: '无线功能',
  food_contact: '是否接触食品',
  contact_material: '食品接触材料',
  packaged: '是否带包装',
  eu_operator: '欧盟经营主体',
  packaging_registered: '是否已完成包装注册',
  weee_registered: '是否已完成电子电气回收注册',
};
function factInput(key, initial = '') {
  const value = Array.isArray(initial) ? initial.join('、') : String(initial ?? '');
  const binary = [
    'wireless',
    'electric',
    'packaged',
    'food_contact',
    'weee_registered',
    'packaging_registered',
  ];
  if (binary.includes(key) || key === 'supply') {
    const opts =
      key === 'supply'
        ? [
            ['AC', '交流电 AC'],
            ['DC', '直流电 DC'],
          ]
        : [
            ['true', '是'],
            ['false', '否'],
          ];
    return `<select name="${key}"><option value="">待确认</option>${opts.map(([v, t]) => `<option value="${v}" ${v === value ? 'selected' : ''}>${t}</option>`).join('')}</select>`;
  }
  const limits = { voltage: 100000, power: 1000000, capacity_l: 10000 };
  const extra = limits[key]
    ? `type="number" min="0.000001" max="${limits[key]}" step="any"`
    : key === 'origin'
      ? 'pattern="[a-zA-Z]{2}" maxlength="2" placeholder="两位国家代码，如 CN"'
      : key === 'hs_code'
        ? 'pattern="[0-9]{6}" inputmode="numeric" maxlength="6" placeholder="6 位数字"'
        : `maxlength="500" placeholder="${key === 'materials' ? '多种材料用顿号分隔' : '选填'}"`;
  return `<input name="${key}" value="${esc(value)}" ${extra}>`;
}
function formFacts(form) {
  const facts = {};
  for (const [k, v] of new FormData(form)) {
    const raw = v.trim();
    if (!raw) continue;
    if (k.startsWith('test.')) (facts.test_results ??= {})[k.slice(5)] = raw;
    else if (k === 'materials')
      facts[k] = raw
        .split(/[,，、]/)
        .map((v) => v.trim())
        .filter(Boolean);
    else if (k === 'origin') facts[k] = raw.toUpperCase();
    else if (form.elements.namedItem(k).type === 'number') facts[k] = Number(raw);
    else if (form.elements.namedItem(k).tagName === 'SELECT' && ['true', 'false'].includes(raw))
      facts[k] = raw === 'true';
    else facts[k] = raw;
  }
  return facts;
}
function projectFields(p = {}) {
  return `<label>项目名称<input name="project_name" required pattern=".*\\S.*" maxlength="120" placeholder="如 厨房新品出口" value="${esc(p.project_name || p.product_name)}"></label>
 <label>目标市场<select name="destination" required><option value="${esc(p.destination)}">${esc(marketName(p.destination))}</option></select></label>
 <label>产品类别<input name="product_category" required pattern=".*\\S.*" maxlength="120" placeholder="如 空气炸锅、棉质衬衫" value="${esc(p.product_category || p.product_name)}"></label>`;
}
function controls(root,watch,notice) {
  const actions={};
  function save(k,v) {
    try {localStorage.setItem('transea-'+k,JSON.stringify(v));}
    catch {toast('浏览器未允许本地存储');}
  }
  const overlay=document.createElement('div');
  overlay.innerHTML=`<dialog id="overlay" aria-labelledby="drawer-title"><div class="drawer-head"><h2 id="drawer-title"></h2><button data-action="close" class="round" aria-label="关闭">${icon('close')}</button></div>
<div id="drawer-body"></div><div id="drawer-footer"></div><div id="feedback" role="status"></div></dialog>`;
  root.append(overlay);
  const dialog=root.querySelector('dialog');
  const drawer=root.querySelector('#drawer-body');
  function toast(message) {
    if(dialog.open) root.querySelector('#feedback').textContent=message;
    else notice(message);
  }
  function openDrawer(title,content,footer=btn('完成','close','','primary')) {
    root.querySelector('#drawer-title').textContent=title;
    drawer.innerHTML=content;
    root.querySelector('#drawer-footer').innerHTML=footer;
    root.querySelector('#feedback').textContent='';
    if(!dialog.open) dialog.showModal();
    drawer.scrollTop=0;
    dialog.querySelector('.round').focus({preventScroll:true});
  }
  function closeDrawer(){dialog.close();}
  dialog.addEventListener('click',e=>{
    if(e.target===dialog && e.clientX<dialog.getBoundingClientRect().left) closeDrawer();
  });
  actions.close=closeDrawer;
  for(const area of [root,watch]) {
    area.addEventListener('click',async e=>{
      const anchor=e.target.closest('a[href^="#"]');
      if(anchor) {
        e.preventDefault();
        closeDrawer();
        const id=anchor.getAttribute('href').slice(1);
        const target=root.getElementById(id)||watch.getElementById(id);
        target?.scrollIntoView({block:'start',behavior:'smooth'});
        return;
      }
      const el=e.target.closest('[data-action]');
      if(!el) return;
      const {action,id}=el.dataset;
      if(!Object.hasOwn(actions,action)) return;
      try {
        const pending=actions[action](id,el);
        if(pending?.then) {
          el.disabled=true;
          el.classList.add('waiting');
          await pending;
        }
      } catch(err) {if(err.name!=='AbortError') toast(err.message);}
      finally {el.disabled=false;el.classList.remove('waiting');}
    });
  }
  return {actions,dialog,drawer,save,toast,openDrawer,closeDrawer};
}
export {icon,esc,prices,time,date,day,impactColor,levelColor,load,pageUrl,btn,textBtn,linkTo,pill,block,
  sourceLink,empty,section,panel,heading,tile,download,marketName,pendingPlans,fieldNames,factInput,formFacts,projectFields,controls};
