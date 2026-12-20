import {reviewSections,mountReview} from './review/board.js';
import {recommendations,showBasis,pricingCard,flag} from './pricing.js?v=1.1';
import {icon,esc,pill,el,detail,card,metrics,jump,initFrame} from './ui.js';
import {portraitModel,portraitCard,bindPortraits} from './portraits.js?v=1.1';

const view = el('view');
const state = { company: localStorage.getItem('company') || 'hearth', market: 'US', scene: 'solo', token: 0 };
const pages = {
  market: ['市场预演', '先看客群画像，选好试售价，再制定行动方案。'],
  action: ['行动方案', '选择营销场景或筛选潜在客户，准备出海单。'],
  crm: ['客户跟进', '将多轮对话整理成销售可复核的需求卡片。'],
  tracking: ['执行追踪', '查看责任人、流程卡点以及自动催办记录。'],
};
const fieldLabels = {routine:'使用习惯', pain_points:'痛点', desired_features:'关注特征', objections:'反对理由',
  missing_information:'待补信息', consideration:'考虑倾向', quantity:'数量', budget:'预算', deadline:'交期', destination:'目的地'};
const safeLink = (url) => {
  try {
    const u = new URL(url);
    return u.protocol === 'https:' && ['www.linkedin.com','www.instagram.com','ig.me'].includes(u.hostname) ? esc(u.href) : '#';
  } catch { return '#'; }
};
const company = () => state.catalog.companies.find(c => c.id === state.company);
let noticeTimer;
let pollTimer;
function notice(message) {
  const box = el('notification');
  box.textContent = message; box.hidden = false;
  clearTimeout(noticeTimer); noticeTimer = setTimeout(() => { box.hidden = true; }, 6000);
}
async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
  const res = await fetch(path, {method, ...(body === undefined ? {} : {
    headers: {'Content-Type':'application/json'}, body: JSON.stringify(body),
  })});
  const data = await res.json();
  if (!res.ok) {
    const msg = Array.isArray(data.detail) ? data.detail.map(item => item.msg).join('、') : data.detail;
    throw new Error(msg || '请求失败');
  }
  return data;
}
const path = (suffix) => `/api/${state.company}/${suffix}`;
const empty = text => `<p class="empty">${icon("file")}${esc(text)}</p>`;
function table(headers, body, absent) {
  return body.length ? `<div class="table"><table><thead><tr>${headers.map(h=>`<th scope="col">${esc(h)}</th>`).join('')}</tr>
  </thead><tbody>${body.join('')}</tbody></table></div>` : empty(absent);
}
const values = (form) => Object.fromEntries(new FormData(form));
const button = (id, caption, style='secondary') => `<button type="button" id="${id}" class="${style}">${caption}</button>`;
function bind(selector, type, fn) {
  view.querySelectorAll(selector).forEach(node => node.addEventListener(type, async event => {
    if (event.type === 'submit') event.preventDefault();
    const actor = node.tagName === 'FORM' ? node.querySelector('button[type=submit]') : node;
    if (actor instanceof HTMLButtonElement) actor.disabled = true;
    try { await fn(node, event); } catch (error) { notice(error.message); }
    finally { if (actor instanceof HTMLButtonElement) actor.disabled = false; }
  }));
}
function confirmation({ title, description, detail, approve='确认执行', decline='不了' }) {
  const dialog = el('approval');
  el('approval-title').textContent = title;
  el('approval-copy').textContent = description;
  el('approval-detail').textContent = detail;
  el('approve').textContent = approve;
  el('decline').textContent = decline;
  return new Promise(resolve => {
    el('approve').onclick = () => dialog.close('approve');
    el('decline').onclick = () => dialog.close('decline');
    dialog.returnValue = 'decline';
    dialog.addEventListener('close', () => resolve(dialog.returnValue), {once:true});
    dialog.showModal();
  });
}
function setCompany(id) {
  if(!state.catalog.companies.some(c=>c.id===id)||state.company===id) return;
  state.company=id;
  localStorage.setItem('company',id);
  state.editContact=null;
  state.portrait={};
  restoreMarket();
  window.scrollTo(0,0);
  return render();
}
function restoreMarket() {
  const selected=localStorage.getItem(`transea-${state.company}-price`);
  state.market=company().markets.includes(selected)?selected:company().markets[0];

}
function updateTop() {
  const c=company();
  if(el('company-menu') && el('account').dataset.company===c.id) return;
  el('account').dataset.company=c.id;
  el('account').innerHTML=`<button type="button" class="account" popovertarget="company-menu" title="企业信息" aria-label="企业信息，当前为${esc(c.name)}">
    <span class="avatar">${esc(c.name[0])}</span><span><b>${esc(c.name)}</b><small>${esc(c.product)} · B2${esc(c.type)}</small></span>${icon('down')}</button>
    <div id="company-menu" popover="auto"><h2>${icon('home')}企业信息</h2>
      ${state.catalog.companies.map(item=>`<button type="button" data-company="${item.id}" class="company-choice" aria-pressed="${item.id===c.id}">
        <span class="product-img ${item.type==='C'?'fryer':''}"></span>
        <span><b>${esc(item.name)} ${pill('B2'+item.type,'positive')}</b><small>${esc(item.product)} · ${esc(item.sku)}</small></span>
        ${icon(item.id===c.id?'check':'right')}</button>`).join('')}
      <div class="company-facts"><h3>${esc(c.product)} · 产品画像</h3><p>${esc(c.description)}</p>
      <div class="row">${c.facts.map(fact=>pill(fact)).join('')}</div></div>
    </div>`;
  el('company-menu').querySelectorAll('button').forEach(btn=>btn.onclick=()=>{
    el('company-menu').hidePopover();
    setCompany(btn.dataset.company);
  });
  el('sku').textContent=`${c.product} · ${c.sku}`;
}
async function checkHealth() {
  let ok=false;
  try { ok=(await api('/api/health')).status==='ok'; } catch { /* server unavailable */ }
  el('health').textContent=ok?'服务正常':'服务未连接';
  el('health').className=ok?'online':'offline';
}
let reviewSession;
function shell(page,body) {
  reviewSession?.abort();
  const name=pages[page][0];
  document.title=`${name} · Transea 出海工作台`;
  el('section').textContent=name;
  const steps={
    market:[['profiles','看客群画像'],['pricing','选价格组合'],['#action','制定方案']],
    action:company().type==='B'?[['lead-search','筛选潜客'],['outreach','预览话术'],['ordering','一句话下单']]:
      [['scenes','选营销场景'],['outreach','生成素材'],['ordering','一句话下单']],
    crm:[['conversation','录入沟通'],['priority','确认需求'],['nurture','跟进客户']],
    tracking:[['workflow','创建流程'],['node-list','检查耗时'],['alerts','查看催办']]
  };
  const guide=`<div class="steps" aria-label="操作步骤">${steps[page].map(([target,label],index)=>
    `<button type="button" data-step="${target}" ${!index?'aria-current="step"':''}><span>${index+1}</span>${label}</button>`).join('')}</div>`;
  view.innerHTML=`<div class="page-head"><h1>${name}</h1>
    ${guide}
    <button type="button" id="refresh" class="icon-btn" title="刷新" aria-label="刷新">${icon('refresh')}</button></div>${body}`;
  bind('#refresh','click',async()=>{await Promise.all([render(),checkHealth()]);});
  view.querySelectorAll('[data-jump]').forEach(btn=>btn.onclick=()=>jump(btn.dataset.jump));
  bind('[data-step]','click',node=>{
    const target=node.dataset.step;
    if(target.startsWith('#')) {location.hash=target;return;}
    selectStep(target);
    jump(target);
    if(target==='conversation') el('contact').elements.namedItem('name').focus({preventScroll:true});
    if(target==='ordering') el('order').elements.namedItem('sentence').focus({preventScroll:true});
  });
}
function selectStep(id) {
  view.querySelectorAll('[data-step]').forEach(btn=>{
    if(btn.dataset.step===id) btn.setAttribute('aria-current','step');
    else btn.removeAttribute('aria-current');
  });
}
async function approved(spec) {
  const targetCompany = state.company;
  const root = `/api/${targetCompany}/approvals`;
  const pending = await api(root, spec);
  const text = pending.campaign ? pending.campaign.headline + '\n' + pending.campaign.body :
    pending.order ? `${state.catalog.markets[pending.order.market].name} / ${pending.order.sku} / ${pending.order.quantity} 件` :
    `${pending.recipient}\n\n${pending.text}`;
  const decision = await confirmation({ title:{greet:'是否帮你直接发送到对话框？',followup:'确认跟进话术',image:'确认生成宣传图',video:'确认生成短视频',order:'确认出海单'}[spec.kind], description:'请核对以下内容，确认后继续。', detail:text,
    approve:{image:'好的，请帮我生成图片',video:'好的，请帮我生成短视频',greet:'好的，请帮我发送',
      followup:'确认发送',order:'确认创建出海单'}[spec.kind] });
  const result = await api(root+'/'+pending.id,{decision});
  if (result.status === 'generated') {
    const a = document.createElement('a'); a.href = root+'/'+result.id+'/media'; a.download = result.filename; a.click();
  }
  if (result.status === 'manual' && result.recipient) {
    window.open(safeLink(result.recipient),'_blank','noopener,noreferrer');
  }
  if (['failed','needs_review'].includes(result.status)) throw new Error(result.detail || '执行失败');
  notice(({declined:'已取消', generated:'素材已生成', created:'出海单已创建', sent:'发送成功',
    manual:'请在打开的会话中发送已确认话术'})[result.status] || '已记录授权');
  return result;
}
function facts(values) {
  return `<dl>${Object.entries(values || {}).filter(([,v])=>v).map(([key,v])=>
    `<dt>${esc(fieldLabels[key] || key)}</dt><dd>${esc(typeof v==='object'? v.value : v)}${v?.quote?` <small>「${esc(v.quote)}」</small>`:''}</dd>`).join('')}</dl>`;
}
async function market(token) {
  const [archive,jobs]=await Promise.all([api(path('research/archive')),api(path('research/jobs'))]);
  if(token!==state.token) return;
  const model=portraitModel(archive,jobs,company(),state.catalog.markets);
  const plans=recommendations(company(),state.catalog.markets,jobs);
  const selected=plans.find(p=>p.code===state.market);
  const {code:m,name,currency,trials,offers}=selected;
  const waiting=jobs.find(j=>j.status==='running');
  if(waiting) {
    function poll() {
      if(token!==state.token) return;
      if(document.querySelector('dialog[open]') || document.activeElement?.shadowRoot?.querySelector('dialog[open]')) {
        pollTimer=setTimeout(poll,4500);
      } else render();
    }
    pollTimer=setTimeout(poll,4500);
  }
  const status=jobs.find(j=>j.market===m)?.status;
  const statuses={complete:'模拟已完成',partial_failure:'部分模拟已完成',failed:'预演失败，请检查模型配置和日志',interrupted:'预演中断'};
  const resultLabel=waiting?state.catalog.markets[waiting.market].name+'预演中':statuses[status];
  const experiment=`<details id="experiment"><summary>模拟不同价格下的购买与询价意向 · ${name} ${currency}
    ${resultLabel?pill(resultLabel):''}</summary>
    <form class="form" id="simulation"><div class="prices">
    ${['first','second','third'].map((key,i)=>`<label>价格 ${String.fromCharCode(65+i)}${i===2?'（可选）':''}
      <input name="${key}" type="number" min=".01" max="1000000" step=".01" ${i===2?'':'required'}
      value="${trials[i]??''}"></label>`).join('')}</div>
    <div class="row between"><small>可修改 2 到 3 组单价，确认后调用已配置的模型。</small>
      <button type="submit" ${waiting?'disabled':''}>${icon('bot')}${waiting?'预演中':'运行预演'}</button></div></form>
    ${offers.length?table(['市场与产品','价格','购买','询价','拒绝','未知'],offers.map(o=>
      `<tr><td>${o.tags.map(t=>pill(t)).join('')}</td><td>${o.price}</td><td>${o.buy}</td><td>${o.inquire}</td><td>${o.pass}</td><td>${o.unknown}</td></tr>`)):''}</details>`;
  shell('market',`<div class="grid">${portraitCard(model)}${pricingCard(plans,selected,company(),experiment)}
    ${reviewSections(company(),selected)}</div>`);
  reviewSession=new AbortController();
  const reviewReady=mountReview({company:company(),market:selected,api,notice,confirmation,table,signal:reviewSession.signal});
  state.portrait??={};
  bindPortraits(model,facts,state.portrait);
  bind('[data-basis]','click',btn=>showBasis(plans.find(p=>p.code===btn.dataset.basis),company()));
  bind('[data-price]','click',async btn=>{
    if(state.market!==btn.dataset.price) {
      state.market=btn.dataset.price;

      localStorage.setItem(`transea-${state.company}-price`,state.market);
      await render();
      el('pricing')?.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
    }
    selectStep('pricing');
  });
  bind('#simulation','submit',async form=>{
    const prices=Object.values(values(form)).filter(Boolean).map(Number);
    if(new Set(prices).size!==prices.length) throw new Error('请输入不同的价格');
    const answer=await confirmation({title:'运行价格预演',description:'预演会调用已配置的模型。',detail:`${company().product} · ${name}\n${prices.join(' / ')} ${currency}`});
    if(answer==='approve'){await api(path('research/jobs'),{market:m, prices, approved:true});notice('已提交模拟任务');await render();}
  });
  await reviewReady;
}
async function action(token) {
  const [data,jobs]=await Promise.all([api(path('actions?market='+state.market)),api(path('research/jobs'))]);
  if(token!==state.token) return;
  const plan=recommendations(company(),state.catalog.markets,jobs).find(p=>p.code===state.market);
  const context=`<div class="plan-price"><span class="country">${flag(plan.code)}<b>${plan.name} · ${esc(company().product)}</b></span>
    <small>${esc(company().sku)} · 推荐试售价</small><strong>${plan.formatted} <small>/ 台</small></strong>
    <a href="#market/pricing">重选价格组合 ${icon('right')}</a></div>`;
  const order=card('一句话下单',`${context}<form id="order" class="form">
    <label>出海需求<input name="sentence" required placeholder="例如 向${plan.name}出货 500 台"></label>
    <small>填写目的地和数量，确认后创建出海单。试售价仅作参考。</small>
    <div><button type="submit">${icon("file")}预览出海单</button></div></form>`,'','ordering','order');
  if(company().type==='B'){
    shell('action',`<div class="grid action-grid">${card('潜在客户',`
      <div id="outreach" class="greeting">
        <div class="product-img" role="img" aria-label="仓库里的清洁设备"></div>
        <div><h3>${icon('bot')} AI 首次沟通话术</h3><p>${esc(data.greeting)}</p></div>
      </div>
      <p class="muted">${data.leads.length?'要帮你把这段话发到对话框吗？选一位顾客，确认后再发送。':'先检索潜客，再选择顾客预览并确认发送。'}</p>
      <div class="row sub between">${button('lead-search',icon('bot')+'检索匹配度最高的 5 位潜客','primary')}${pill(`${data.leads.length} 位顾客`)}</div>
      ${table(['顾客','来源平台','顾客概况','链接'],data.leads.map(l=>`<tr><td>${esc(l.name)}</td><td>${esc(l.platform)}</td>
        <td>${esc(l.summary)}<br><small>${esc(l.intent)}</small></td><td><a href="${safeLink(l.chat)}" target="_blank" rel="noopener noreferrer">打开聊天 ↗</a>
        <button type="button" data-greet="${esc(l.id)}" class="quiet">预览发送</button></td></tr>`),'检索后将在这里列出候选客户。')}`,'','plan','crm')}${order}</div>`);
    bind('#lead-search','click',async()=>{
      const ok=await confirmation({title:'检索潜在顾客',description:'检索公开资料并按匹配度排序。',detail:company().product+' / '+plan.name});
      if(ok==='approve'){await api(path('actions/search'),{market:state.market,approved:true});await render();}
    });
    bind('[data-greet]','click',node=>approved({kind:'greet',target:node.dataset.greet}));
  }else{
    const campaign=data.campaigns[state.scene];
    shell('action',`<div class="grid action-grid">${card('海外营销方案',`
      <div id="outreach" class="assistant-prompt">
        <h3>${icon('bot')}帮你把「${esc(campaign.name)}」方案做成宣传图或短视频吗？</h3>
        <div class="row">${button('make-image','生成宣传图','primary')}${button('make-video','生成短视频')}${button('skip-media','暂时不用','quiet')}</div>
      </div>
      <div class="tabs" id="scenes">${Object.entries(data.campaigns).map(([key,s])=>`<button class="scene" type="button" data-scene="${key}" aria-pressed="${key===state.scene}">${esc(s.name)}</button>`).join('')}</div>
      <div class="campaign"><h3>${esc(campaign.headline)}</h3><p>${esc(campaign.body)}</p></div>
      <p class="tip">${icon('bot')}${esc(campaign.angle)}</p><h3>短视频分镜</h3>
      <ol class="shots">${campaign.shots.map(s=>`<li>${esc(s)}</li>`).join('')}</ol>`,
      '','plan','action')}${order}</div>`);
    bind('[data-scene]','click',async node=>{state.scene=node.dataset.scene;await render();selectStep('outreach');});
    bind('#make-image','click',()=>approved({kind:'image',scene:state.scene}));
    bind('#make-video','click',()=>approved({kind:'video',scene:state.scene}));
    bind('#skip-media','click',()=>{selectStep('ordering');jump('ordering');el('order').elements.namedItem('sentence').focus({preventScroll:true});});
  }
  bind('#order','submit',async form=>{const result=await approved({kind:'order',sentence:values(form).sentence});
    if(result.status==='created') location.hash='tracking';});
}
async function crm(token) {
  const [contacts, plan]=await Promise.all([api(path('contacts')),api(path('actions?market='+state.market))]);
  if(token!==state.token) return;
  const selected=contacts.find(c=>c.id===state.editContact);
  const high=contacts.filter(c=>c.segment==='high');
  const other=contacts.filter(c=>c.segment!=='high');
  const label={recent:'近期已联系',light:'轻度流失',heavy:'重度流失'};
  const textLine = (turn) => (turn.role==='sales'?'销售：':'客户：')+turn.text.replaceAll('\n',' ');
  const summary=metrics([['conversation','crm','客户总数',contacts.length,'位'],['priority','person','高意向客户',high.length,'位'],
    ['nurture','chat','近期已联系',other.filter(c=>c.segment==='recent').length,'位'],['nurture','bell','待跟进',other.filter(c=>c.segment!=='recent').length,'位']]);
  const due=other.filter(c=>c.segment!=='recent');
  const ready=due.filter(c=>c.lead_id||c.profile_url);
  shell('crm',`<div class="assist-strip row between">
    <span>${due.length?`有 ${due.length} 位客户到了跟进时间，${ready.length} 位已关联联系渠道。`:'先录入客户对话，AI 可帮你整理需求、准备跟进话术。'}</span>
    ${button('auto-care',icon('bot')+'AI 帮你一键运维','primary')}
  </div>${summary}<div class="grid">${card('高意向客户',high.length? high.map(c=>`<article class="sub"><h3>${esc(c.name)}</h3>
      <p>${pill('销售接手','positive')} ${esc(c.handoff)}</p>${facts(c.requirements.fields)}
      <p class="muted">${esc(c.requirements.evidence)}</p><button class="quiet" data-edit="${c.id}">更新对话</button><button class="quiet" data-extract="${c.id}">${icon('bot')}AI 复核需求</button></article>`).join(''):empty('录入对话后，这里会显示购买意愿明确的客户。'),'','priority','person')}
    ${card('兴趣人群运营',`<p class="muted">轻度流失 7 天 · 重度流失 30 天</p>
    ${table(['联系人','阶段','操作'],other.map(c=>`<tr><td>${esc(c.name)}</td><td>${pill(label[c.segment],c.segment)}</td>
      <td><button class="quiet" data-edit="${c.id}">更新对话</button>
      ${c.segment!=='recent'? `<button class="quiet" data-follow="${c.id}">预览跟进消息</button>`:''}</td></tr>`),'还没有需要跟进的联系人。')}`,'','nurture','crm')}
    ${card(selected?'更新客户沟通':'录入客户沟通',`<form id="contact" class="form" data-id="${esc(selected?.id||'')}"><div class="row">
    <label>客户<input name="name" required value="${esc(selected?.name)}"></label>
    <label>销售负责人<input name="sales_owner" required value="${esc(selected?.sales_owner)}"></label>
    <label>最近联系日<input type="date" name="last_contact" required value="${esc(selected?.last_contact?.slice(0,10)||new Date().toISOString().slice(0,10))}"></label>
    <label>关联现有潜客<select name="lead_id"><option value="">未关联</option>${plan.leads.map(l=>`<option value="${esc(l.id)}" ${l.id===selected?.lead_id?'selected':''}>${esc(l.name)}</option>`).join('')}</select></label>
    <label>公开渠道资料链接<input type="url" name="profile_url" value="${esc(selected?.profile_url)}" placeholder="Instagram 或 LinkedIn"></label></div>
    <label>对话记录<textarea name="messages" required placeholder="每行一轮，例如 客户：我要购买 300 台，交期 2027-03-01">${esc(selected?.messages.map(textLine).join('\n'))}</textarea></label>
    <div><button type="submit">${icon('bot')}保存并提取需求</button>${selected?button('new-contact','新联系人','quiet'):''}</div></form>`,'full','conversation','chat')}</div>`);
  bind('[data-edit]','click',async node=>{state.editContact=node.dataset.edit; await render(); jump('conversation');});
  bind('#new-contact','click',()=>{state.editContact=null; return render();});
  async function follow(target) {
    const result=await approved({kind:'followup',target});
    if(result.status==='sent') await render();
  }
  bind('[data-follow]','click',node=>follow(node.dataset.follow));
  bind('#auto-care','click',async()=>{
    if(!ready.length) {
      const missing=due.length>0;
      notice(missing?'请先为待跟进客户关联潜客或填写公开渠道资料链接。':'当前没有达到 7 天或 30 天跟进间隔的客户。');
      jump(missing||contacts.length?'nurture':'conversation');
      return;
    }
    if(ready.length===1) return follow(ready[0].id);
    detail('选择客户，预览跟进话术',`<div class="people">${ready.map(c=>
      `<button class="person-row" data-care="${esc(c.id)}">${icon('bot')}${esc(c.name)}${pill(label[c.segment],c.segment)}${icon('right')}</button>`).join('')}</div>`);
    el('detail-content').querySelectorAll('[data-care]').forEach(btn=>btn.onclick=()=>{
      el('detail').close();
      follow(btn.dataset.care).catch(e=>notice(e.message));
    });
  });
  bind('[data-extract]','click',async node=>{
    const contact=high.find(c=>c.id===node.dataset.extract);
    const answer=await confirmation({title:'AI 复核需求',description:'将客户发言提交给已配置的模型。',detail:contact.name});
    if(answer==='approve'){await api(path('contacts/'+contact.id+'/extract'),{approved:true});await render();}
  });
  bind('#contact','submit',async form=>{
    const data=values(form);
    const messages=data.messages.split(/\r?\n/).filter(line=>line.trim()).map(line=>({
      role:/^\s*销售[:：]/.test(line)?'sales':'customer',text:line.replace(/^\s*(客户|销售)[:：]\s*/,''),
    }));
    await api(path('contacts'+(form.dataset.id?'/'+form.dataset.id:'')),{
      ...data,messages,lead_id:data.lead_id||null,profile_url:data.profile_url||null,last_contact:data.last_contact+'T00:00:00Z',
    },form.dataset.id?'PUT':'POST');
    state.editContact=null;form.reset();notice('已保存需求卡片');await render();
  });
}
async function tracking(token) {
  const [flow, inbox]=await Promise.all([api(path('workflow')),api(path('notifications'))]);
  if(token!==state.token) return;
  const labels={pending:'未开始',active:'进行中',done:'已完成',blocked:'卡点',waiting:'外部等待'};
  const summary=metrics([['workflow','layers','流程节点',flow.nodes.length,'个'],['workflow','tracking','进行中',flow.nodes.filter(n=>n.state==='active').length,'个'],
    ['workflow','pulse','卡点',flow.nodes.filter(n=>n.state==='blocked').length,'个'],['alerts','bell','未读催办',inbox.filter(n=>!n.read_at).length,'条']]);
  shell('tracking',`${summary}<div class="grid">
    ${card('流程节点', `<ol class="flow-steps">${['市场调研','合规复核','需求确认','采购与排产','交付确认'].map(s=>`<li>${s}</li>`).join('')}</ol>
      <form id="project" class="form"><div class="row">
      <label>项目名称<input name="title" required></label>
      <label>卡点倍率<input name="factor" type="number" min="1.1" step=".1" max="10" value="1.5" required></label>
      <label>催办间隔（小时）<input name="cooldown_hours" type="number" min="1" max="720" value="24" required></label>
      <button type="submit">创建流程</button></div>
      <details><summary>配置节点负责人</summary><div class="row">${Object.entries({discovery:'市场调研',compliance:'合规复核',sales:'需求确认',purchase:'采购与排产',delivery:'交付确认'})
        .map(([k,v])=>`<label>${v}<input name="${k}" placeholder="使用默认负责人"></label>`).join('')}</div></details></form>
      <div id="node-list">${table(['项目','动作节点','负责人','基准小时','已耗时','状态'],flow.nodes.map(n=>`<tr><td>${esc(n.title)}</td>
      <td>${esc(n.label)}</td><td>${esc(n.owner)}</td><td>${n.expected_hours}<br><small>${n.baseline_source==='history'?'历史均值':'预设'} · ${n.samples} 样本</small></td>
      <td>${n.elapsed_hours} 小时</td><td>${pill(labels[n.state],n.state)}
      ${['active','blocked'].includes(n.state)?`<button data-complete="${n.id}" class="quiet">完成节点</button>`:''}</td></tr>`),'创建项目后开始记录节点时长。')}</div>`,'full','workflow','tracking')}
    ${card('催办通知',`<label>按负责人筛选<input id="owner-filter" placeholder="输入负责人"></label><div id="inbox-items">
      ${inbox.length?inbox.map(n=>`<article class="sub" data-owner="${esc(n.owner)}"><h3>${esc(n.owner)}</h3><p>${esc(n.message)}</p>
      <small>${new Date(n.created*1000).toLocaleString()}</small>${n.read_at?' · 已读':`<button class="quiet" data-read="${n.id}">标记已读</button>`}</article>`).join(''):empty('当前没有催办通知。')}</div>`,'','alerts','bell')}
    ${card('供应链协同',`<p class="muted">查看供货缺口、受影响的订单和备选排程。</p>${button('supply','查看排程')}
<div id="supply-result"></div>`,'','supply-panel','box')}
  </div>`);
  bind('#project','submit',async form=>{const {title,factor,cooldown_hours,...owners}=values(form);
    await api(path('workflow'),{title,factor:Number(factor),cooldown_hours:Number(cooldown_hours),owners:Object.fromEntries(Object.entries(owners).filter(([,v])=>v.trim()))});form.reset();
    await render();});
  bind('[data-complete]','click',async node=>{await api(path('workflow/nodes/'+node.dataset.complete+'/complete'),{});await render();});
  bind('[data-read]','click',async node=>{await api(path('notifications/'+node.dataset.read+'/read'),{},'PUT');await render();});
  bind('#owner-filter','input',node=>view.querySelectorAll('[data-owner]').forEach(card=>{card.hidden=!card.dataset.owner.includes(node.value.trim());}));
  bind('#supply','click',async()=>{const result=await api('/api/supply/plan');const out=el('supply-result');
    out.innerHTML = `<p class="sub muted">${esc(result.engine)} · ${esc(result.dataSource)} · 缺口 ${esc(result.metrics.gap)}</p>
      ${table(['备选方案','受影响量','额外成本','结果'],result.scenarios.map(s=>`<tr><td>${esc(s.name)}</td>
        <td>${esc(s.qty)}</td><td>${esc(s.cost)}</td><td>${esc(s.status)} ${s.status==='可行'?
          `<button data-supply-decision="${esc(s.id)}" class="quiet">确认方案</button>`:''}</td></tr>`),'暂无方案')}`;
    bind('[data-supply-decision]','click',async node=>{
      const s=result.scenarios.find(s=>s.id===node.dataset.supplyDecision);
      const answer=await confirmation({title:'确认救单方案',description:'创建供应链行动单。',detail:s.name+' / '+s.qty+' / 额外成本 '+s.cost});
      if(answer==='approve'){
        const decision=await api('/api/supply/decisions',{snapshotId:result.snapshotId,scenarioId:s.id,approved:true});
        notice('已生成供应链行动单 '+decision.id);
      }
    });
  });
}
let formContext='',lastHash='';
async function render() {
  clearTimeout(pollTimer);
  const token=++state.token;
  const [route,anchor]=location.hash.slice(1).split('/');
  const page=Object.hasOwn(pages,route)?route:'market';
  document.querySelectorAll('nav a').forEach(a=>{
    const active=a.hash==='#'+page || a.hash===location.hash;
    if(active) a.setAttribute('aria-current',a.hash.includes('/')?'location':'page');
    else a.removeAttribute('aria-current');
  });
  try {
    const catalog=state.catalog || await api('/api/companies');
    if(token!==state.token) return;
    const initial=!state.catalog;
    state.catalog=catalog;
    if(!company()) state.company=state.catalog.companies[0].id;
    if(initial) restoreMarket();
    updateTop();
    const context=[page,state.company,state.market,state.editContact].join('/');
    const experimentOpen=el('experiment')?.open;
    const samePage=formContext===context;
    const drafts=context===formContext?Array.from(view.querySelectorAll('form'),form=>[form.id,values(form)]):[];
    const focus=document.activeElement;
    await {market,action,crm,tracking}[page](token,anchor);
    if(token!==state.token) return;
    formContext=context;
    if(experimentOpen && el('experiment')) el('experiment').open=true;
    // Keep drafts while polling an active simulation or switching scenes.
    for(const [id,fields] of drafts) {
      for(const [key,value] of Object.entries(fields)) {
        const input=el(id)?.elements.namedItem(key);
        if(!input) continue;
        input.value=value;
        if(focus?.name===key && focus.form?.id===id) input.focus({preventScroll:true});
      }
    }
    if(anchor && el('links-'+page)?.querySelector(`a[href="#${page}/${CSS.escape(anchor)}"]`)) {
      selectStep(anchor);
      if(!samePage || lastHash!==location.hash) jump(anchor);
    }
    lastHash=location.hash;
  } catch(error) {
    if(token===state.token){
      const failure=card('页面暂时无法加载',empty(error.message)+button('retry','重试'));
      if(state.catalog) shell(page,failure); else view.innerHTML=failure;
      bind('#retry','click',render);
    }
  }
}
initFrame(pages);
checkHealth();
window.addEventListener('online',checkHealth);
window.addEventListener('offline',checkHealth);
window.addEventListener('hashchange',()=>{
  if(!location.hash.includes('/')) window.scrollTo(0,0);
  if(lastHash.split('/')[0]==='#market' && location.hash.split('/')[0]==='#market' && el('compliance')) {
    const anchor=location.hash.split('/')[1];
    document.querySelectorAll('#links-market a').forEach(a=>{
      if(a.hash===location.hash) a.setAttribute('aria-current','location');
      else a.removeAttribute('aria-current');
    });
    if(['profiles','pricing','compliance','signals'].includes(anchor)) jump(anchor);
    selectStep(anchor==='pricing'?'pricing':'profiles');
    lastHash=location.hash;
    return;
  }
  render();
});
render();
