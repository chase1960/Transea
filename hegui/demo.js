/* Shared interface and standalone demonstration data. */
const nav = [
  { id: 'overview', name: '合规总览', file: 'index.html', icon: 'grid' },
  { id: 'roadmap', name: '行动路线图', file: 'roadmap.html', icon: 'route' },
  { id: 'risks', name: '风险监控', file: 'risks.html', icon: 'radar' },
];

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
const page = document.body.dataset.page;
const params = new URLSearchParams(location.search);
const preview = location.protocol === 'file:' || params.has('demo');
const esc = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const money = (n) => '¥' + Number(n).toLocaleString('zh-CN');
const prices = (range) => (range?.every(Number.isFinite) ? range.map(money).join(' – ') : '待询价');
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
function save(k, v) {
  try {
    localStorage.setItem('transea-' + k, JSON.stringify(v));
  } catch {
    toast('浏览器未允许本地存储');
  }
}
function pageUrl(file, id = params.get('assessment')) {
  const url = new URL(file, location.href);
  if (preview) url.searchParams.set('demo', '1');
  else if (id) url.searchParams.set('assessment', id);
  return url.href;
}
function btn(label, action, id = '', cls = '', ico = '') {
  return `<button type="button" class="btn ${cls}" data-action="${action}" data-id="${esc(id)}">${ico ? icon(ico) : ''}${label}</button>`;
}
const textBtn = (label, action, id = '', ico = 'chevron') =>
  btn(label + (ico ? icon(ico) : ''), action, id, 'text-btn');
const linkTo = (file, label, cls = 'text-btn', id) =>
  `<a class="btn ${cls}" href="${esc(pageUrl(file, id))}">${label}${icon('chevron')}</a>`;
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
  `<div class="heading"><h1>${title}</h1><div class="actions">${right}</div></div>`;
const tile = (name, color = 'blue') => `<span class="tile ${color}">${icon(name)}</span>`;
function download(name, body) {
  const url = URL.createObjectURL(new Blob(['\ufeff' + body], { type: 'text/plain;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function request(path, method = 'GET', body) {
  if (preview) throw new Error('请连接后端后使用此操作');
  const res = await fetch(path, {
    method,
    cache: 'no-store',
    ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
  });
  if (!res.headers.get('content-type')?.includes('application/json'))
    throw new Error('请从 Transea 后端打开项目');
  const data = await res.json();
  if (!res.ok)
    throw new Error(
      Array.isArray(data.detail) ? data.detail.map((e) => e.msg).join('，') : data.detail || '请求失败',
    );
  return data;
}
const logo = `<svg width="35" height="35" viewBox="0 0 40 40" aria-hidden="true"><defs><linearGradient id="sail" x2=".75" y2="1"><stop stop-color="#60c9ff"/><stop offset=".94" stop-color="#0060db"/></linearGradient></defs><path fill="url(#sail)" d="M1 29 22 3c1-1 2-1 2 1l-5 20c-7 0-12 2-18 5Z"/><path fill="#007aff" d="M22 24 26 9l10 17c-5-2-9-2-14-2Z"/><path fill="#0658c8" d="M2 33c14-10 24-3 37-5-9 9-22 10-37 5Z"/></svg>`;
document.querySelector('#app').innerHTML = `
<header class="top"><div class="wrap bar">
  <a class="brand" id="home">${logo}Transea</a>
  <nav aria-label="项目导航"></nav><div class="tools"></div>
</div></header>
<main id="main" class="wrap"><p class="empty" role="status">正在读取项目…</p></main>
<footer class="wrap">Transea　·　合规预检与行动建议仅供参考，最终适用性请结合现行法规和专业意见确认。</footer>
<dialog id="overlay" aria-labelledby="drawer-title"><div class="drawer-head"><h2 id="drawer-title"></h2><button data-action="close" class="round" aria-label="关闭">${icon('close')}</button></div>
<div id="drawer-body"></div><div id="drawer-footer"></div><div id="feedback" role="status"></div></dialog>
<div id="toast" role="status"></div>`;
const main = document.querySelector('#main'),
  dialog = document.querySelector('dialog');
const drawer = document.querySelector('#drawer-body');
let timer;
function toast(message) {
  const el = document.querySelector(dialog.open ? '#feedback' : '#toast');
  clearTimeout(timer);
  el.textContent = message;
  timer = setTimeout(() => (el.textContent = ''), 4400);
}
function openDrawer(title, content, footer = btn('完成', 'close', '', 'primary')) {
  document.querySelector('#drawer-title').textContent = title;
  drawer.innerHTML = content;
  document.querySelector('#drawer-footer').innerHTML = footer;
  document.querySelector('#feedback').textContent = '';
  if (!dialog.open) dialog.showModal();
  drawer.scrollTop = 0;
  dialog.querySelector('.round').focus({ preventScroll: true });
}
function closeDrawer() {
  dialog.close();
}
dialog.addEventListener('click', (e) => {
  if (e.target === dialog && e.clientX < dialog.getBoundingClientRect().left) closeDrawer();
});
let project, projects, base, reports;
const regions = new Intl.DisplayNames(['zh-CN'], { type: 'region' });
const marketName = code => code && /^[A-Z]{2}$/.test(code) ? regions.of(code) : '未选择市场';
const marketCodes = 'AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW'.split(' ');
const commonMarkets = ['DE','US','GB','FR','IT','ES','JP','KR','CA','AU','SG','EU'];
function marketOptions(current = '') {
 const option = code => `<option value="${code}" ${code === current ? 'selected' : ''}>${esc(marketName(code))} (${code})</option>`;
 return `<option value="">选择目标市场</option><optgroup label="常用市场">${commonMarkets.map(option).join('')}</optgroup><optgroup label="其他市场">${marketCodes.filter(code=>!commonMarkets.includes(code)).sort((a,b)=> marketName(a).localeCompare(marketName(b),'zh-CN')).map(option).join('')}</optgroup>`;
}
function pendingPlans(state=reports) {
 return state?.stale ? [] : state?.pending || [];
}
function shell() {
  const name = esc(project?.product.product_name || '');
  const count = pendingPlans().length;
  document.querySelector('#home').href = pageUrl('index.html');
  document.querySelector('nav').innerHTML = nav
    .map(
      (n) =>
        `<a class="nav-link" ${n.id === page ? 'aria-current="page"' : ''} href="${esc(pageUrl(n.file))}">${n.name}</a>`,
    )
    .join('');
  document.querySelector('.tools').innerHTML =
    (preview ? '<a href="http://127.0.0.1:8000/index.html" class="demo-link">演示 · 连接后端</a>' : '') +
    (project
      ? `<button class="bell" data-action="alerts" aria-label="${count} 份方案待确认">${icon('bell')}${count ? '<i></i>' : ''}</button>
  <button class="switch" data-action="projects">${icon('box')}<span>${name}</span>${icon('down')}</button>`
      : '');
}
function selectProject() {
  openDrawer(
    '切换项目',
    projects
      .map(
        (p) =>
          `<a class="row" href="${esc(pageUrl(location.pathname.split('/').pop() || 'index.html', p.id))}">${tile('box')}<div class="grow"><strong>${esc(p.name)} · ${esc(marketName(p.destination))}</strong><small>${p.product_category ? esc(p.product_category)+'　' : ''}${time(p.created)}${p.information_status==='信息不全'?'　信息不全':''}</small></div>${p.id === project.id ? icon('check') : icon('chevron')}</a>`,
      )
      .join(''),
    preview
      ? '<a class="btn primary" href="http://127.0.0.1:8000/index.html">连接本地服务</a>'
      : btn('新建评估', 'create', '', 'primary'),
  );
}
const fieldNames = {
  origin:'原产国代码', hs_code:'HS 候选编码', sales_channel:'销售渠道', voltage:'额定电压 (V)', power:'额定功率 (W)', capacity_l:'容量 (L)', materials:'材料', material_composition:'材料或成分说明', function:'主要用途', structure:'产品结构', electric:'是否使用电力', supply:'供电类型', wireless:'无线功能', food_contact:'是否接触食品', contact_material:'食品接触材料', packaged:'是否带包装', eu_operator:'欧盟经营主体', packaging_registered:'是否已完成包装注册', weee_registered:'是否已完成电子电气回收注册'
};
function factInput(key,initial=''){
 const value = Array.isArray(initial) ? initial.join('、') : String(initial ?? '');
 const binary=['wireless','electric','packaged','food_contact','weee_registered','packaging_registered'];
 if(binary.includes(key)||key==='supply'){
   const opts=key==='supply' ? [['AC','交流电 AC'],['DC','直流电 DC']] : [['true','是'],['false','否']];
   return `<select name="${key}"><option value="">待确认</option>${opts.map(([v,t])=>`<option value="${v}" ${v===value?'selected':''}>${t}</option>`).join('')}</select>`;
 }
 const limits={voltage:100000,power:1000000,capacity_l:10000};
 const extra=limits[key]?`type="number" min="0.000001" max="${limits[key]}" step="any"`
  : key==='origin'?'pattern="[a-zA-Z]{2}" maxlength="2" placeholder="两位国家代码，如 CN"'
  : key==='hs_code'?'pattern="[0-9]{6}" inputmode="numeric" maxlength="6" placeholder="6 位数字"'
  : `maxlength="500" placeholder="${key==='materials'?'多种材料用顿号分隔':'选填'}"`;
 return `<input name="${key}" value="${esc(value)}" ${extra}>`;
}
function formFacts(form) {
 const facts={};
 for(const [k,v] of new FormData(form)){
   const raw=v.trim();
   if(!raw) continue;
   if(k.startsWith('test.')) (facts.test_results??={})[k.slice(5)]=raw;
   else if(k==='materials') facts[k]=raw.split(/[,，、]/).map(v=>v.trim()).filter(Boolean);
   else if(k==='origin') facts[k]=raw.toUpperCase();
   else if(form.elements.namedItem(k).type==='number') facts[k]=Number(raw);
   else if(form.elements.namedItem(k).tagName==='SELECT' && ['true','false'].includes(raw)) facts[k]=raw==='true';
   else facts[k]=raw;
 }
 return facts;
}
function projectFields(p={}) {
 return `<label>项目名称<input name="project_name" required pattern=".*\\S.*" maxlength="120" placeholder="如 厨房新品出口" value="${esc(p.project_name || p.product_name)}"></label>
 <label>目标市场<select name="destination" required>${marketOptions(p.destination)}</select></label>
 <label>产品类别<input name="product_category" required pattern=".*\\S.*" maxlength="120" placeholder="如 空气炸锅、棉质衬衫" value="${esc(p.product_category||p.product_name)}"></label>`;
}
function createProject(){
 openDrawer('新建评估',
  `<p>先填写三项基本信息。AI 会根据产品类别列出可补充的资料。</p>
   <form id="create-form" class="form">${projectFields()}<p class="scope-note muted"></p><div id="suggestions" aria-live="polite"></div></form>`,
  btn('取消','close')+btn('直接创建','submit-project')+btn('检查资料','check-profile','','primary'));
 const form=drawer.querySelector('form');
 const reset=()=>{
   const code=form.elements.destination.value;
   document.querySelector('#drawer-title').textContent=code?'新建'+marketName(code)+'市场评估':'新建评估';
   form.querySelector('.scope-note').textContent=code && code!=='DE'?'该市场支持项目管理和风险监控。官方条文核验与行动方案生成暂仅支持德国。':code?'创建时将联网核验条文并生成评估，可能需要几分钟。':'';
   form.querySelector('#suggestions').replaceChildren();
   form.dataset.checked='';
   dialog.querySelector('[data-action=check-profile]').hidden=false;
   const submit=dialog.querySelector('[data-action=submit-project]');
   submit.classList.remove('primary');
   submit.textContent='直接创建';
 };
 form.oninput=e=>{if(!e.target.closest('#suggestions')) reset()};
 form.onsubmit=e=>{e.preventDefault();dialog.querySelector(form.dataset.checked?'[data-action=submit-project]':'[data-action=check-profile]').click()};
}
async function submitProject(id,button){
 const form=drawer.querySelector('#create-form');
 if(!form.reportValidity()||form.dataset.busy)return;
 const facts=formFacts(form);
 if(!facts.project_name||!facts.product_category) throw Error('请填写项目名称和产品类别');
 const check=button.dataset.action==='check-profile';
 const original=button.textContent;
 form.dataset.busy='1';
 const controls=[...form.elements,...dialog.querySelectorAll('#drawer-footer button')];
 controls.forEach(el=>el.disabled=true);
 button.textContent=check?'正在检查…':'正在创建…';
 try{
   if(!check){
     const created=await request('/assessments','POST',facts);
     location.href=pageUrl('index.html',created.id);
     return;
   }
   const result=await request('/assessments/preview','POST',facts);
   if(!form.isConnected)return;
   const qs=result.information.questions.filter(q=>Object.hasOwn(fieldNames,q.field));
   const area=form.querySelector('#suggestions');
   area.innerHTML=`<p class="${qs.length||result.strategy.error?'notice':'muted'}">${qs.length?`信息不全，还有 ${qs.length} 项可补充。暂时留空也能创建项目。`:esc(result.strategy.error||'当前没有需要补充的资料。')}</p>`+
     qs.map(q=>`<fieldset><legend>${esc(q.question)}</legend><small>${esc(q.why)}</small>${factInput(q.field)}</fieldset>`).join('');
   form.dataset.checked='1';
   button.hidden=true;
   const submit=dialog.querySelector('[data-action=submit-project]');
   submit.classList.add('primary');
   submit.textContent='创建评估';
   area.scrollIntoView({block:'nearest'});
 }finally{
   form.dataset.busy='';
   button.textContent=original;
   controls.forEach(el=>el.disabled=false);
 }
}
const actions = {
  close: closeDrawer,
  projects: selectProject,
  create: createProject,
  'submit-project': submitProject,
  'check-profile': submitProject,
  alerts: () => {
    const alerts=pendingPlans();
    openDrawer('方案提醒',
      alerts.map(i=>`<a class="row" href="${esc(pageUrl('risks.html#updates'))}" data-action="jump-updates">${tile('history')}<span class="grow"><strong>${esc(i.title)}</strong><small>基于 v${i.draft.base_version} 的方案调整待确认</small></span>${icon('chevron')}</a>`).join('')
        || empty(esc(reports.error || (reports.stale?'当前报告待更新，请重新分析。':'暂无待确认的方案'))),
      `<a class="btn primary" data-action="jump-updates" href="${esc(pageUrl('risks.html#updates'))}">查看方案更新${icon('chevron')}</a>`);
  },
  'jump-updates':()=>{
    closeDrawer();
    if(page==='risks')document.querySelector('#updates')?.scrollIntoView();
  },
};
document.addEventListener('click', async (e) => {
  const el = e.target.closest('[data-action]');
  if (!el) return;
  const { action, id } = el.dataset;
  if (!Object.hasOwn(actions, action)) return;
  try {
    const pending = actions[action](id, el);
    if (pending?.then) {
      el.disabled = true;
      el.classList.add('waiting');
      await pending;
    }
  } catch (err) {
    toast(err.message);
  } finally {
    el.disabled = false;
    el.classList.remove('waiting');
  }
});
function previewRisk() {
  const items = ['欧盟经营主体信息核查', '电子电气回收注册动态', '包装标签要求跟踪'].map((title, i) => ({
    title,
    source_id: 'S' + i,
    relevant: true,
    reason: '德国市场家电产品的演示风险信号。',
    impact: '可能影响注册准备及上市时间。',
    advice: '向责任人核实最新资料。',
    next_check: '跟踪主管机关正式文件。',
    level: i ? '低' : '中',
    task_ids: [],
    evidence: {
      title,
      source: i ? 'APPLiA' : 'WTO ePing',
      published: project.created,
      evidence: { sample: '演示内容，未联网核查。' },
    },
  }));
  return {
    decisions: {},
    current_version: 1,
    report: { items, created: project.created, plan_version: 1 },
    sources: {},
  };
}
async function start() {
  shell();
  try {
    if (preview) {
      await new Promise((ok, fail) => {
        const script = document.createElement('script');
        script.src = 'sample.js';
        script.onload = ok;
        script.onerror = () => fail(Error('演示文件加载失败'));
        document.head.append(script);
      });
      project = window.sampleProject;
      project.completed_tasks = load('demo-tasks', []);
      projects = [{ id: project.id, name: project.product.product_name, created: project.created, destination: project.product.destination }];
      reports = previewRisk();
    } else {
      projects = await request('/assessments');
      const id = params.get('assessment') || projects[0]?.id;
      if (!id) {
        main.innerHTML =
          heading('合规总览') +
          panel(
            '创建第一个评估',
            '<p>填写项目名称、目标市场和产品类别，开始评估。</p>' + btn('新建评估', 'create', '', 'primary'),
          );
        return;
      }
      params.set('assessment', id);
      history.replaceState(null, '', '?' + params.toString()+location.hash);
      base = '/assessments/' + encodeURIComponent(id);
      [project, reports] = await Promise.all([
        request(base),
        request(base + '/risk-center').catch((err) => ({ error: err.message })),
      ]);
    }
    shell();
    if (page === 'risks') await loadRiskCenter();
    else await loadProject();
  } catch (err) {
    main.innerHTML =
      heading('暂时无法打开项目') +
      panel(
        '项目加载失败',
        `<p>${esc(err.message)}</p><div class="actions"><a class="btn primary" href="http://127.0.0.1:8000/index.html">打开本地服务</a><a class="btn" href="?demo=1">查看演示</a></div>`,
      );
  }
}
window.addEventListener('pageshow', (e) => {
  if (e.persisted) location.reload();
});
document.addEventListener('DOMContentLoaded', start);
