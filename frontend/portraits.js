import {icon,esc,pill,card,detail,el} from './ui.js';

// These five illustrative trial requests are from the supplied 远帆 AI example.
// They never enter the CRM, the signal counts or the simulation API.
const trials = [
  ['莱茵仓储','多座仓库夜间作业',2,'下月','周五前'],
  ['北岸物流','扩建自动分拣中心',3,'下季度','下周前'],
  ['港湾配送','配送中心多班次作业',1,'本月','周四前'],
  ['新桥仓配','新仓引入清洁设备',2,'下周','明天前'],
  ['西港货运','更新货运站清洁设备',4,'下季度','周三前']
].map(([name,segment,quantity,period,deadline])=>({
  name,segment,quantity,group:period,facts:{场景:segment,试用数量:`${quantity} 台`,试用时间:period,报价期限:deadline}
}));

// One vote per respondent and topic, even if they mention it repeatedly.
const topics = [
  ['轻松清洗',/清洗|清洁|清理|洗碗|清扫|卫生|clean/i],
  ['实际容量',/容量|炸篮大小|炸篮尺寸|容积|份量|分量|capacity/i],
  ['已有烤箱',/已有.{0,12}烤箱|现有.{0,12}烤箱|own.{0,12}oven/i],
  ['台面空间',/台面|占地|摆放|占用空间|体积|countertop|footprint/i],
  ['预算敏感',/价格|定价|总价|预算|售价|美元|欧元|英镑|price|budget/i],
  ['功能重叠',/重复|冗余|重叠|redundan/i],
  ['材质耐用',/材质|耐用|涂层|使用寿命|durab|material/i],
  ['节省时间',/时间紧张|预热时间|省时|快速|time saving/i],
  ['关注宣传真实性',/宣传|claim/i],
  ['保修期限',/保修|质保|warranty/i],
  ['租房独居',/租房独居|租住|rent/i],
  ['双职工',/双职工/],
  ['三口之家',/三口之家/],
  ['小份餐食',/小份|少量餐/],
  ['经常做饭',/经常做饭/],
  ['售后维护',/售后|维修|维护|service|maintenance/i],
  ['安全培训',/安全|培训|操作难度|training|safety/i],
  ['作业效率',/效率|作业|续航|覆盖面积|充电|efficien|battery/i],
  ['交付时间',/供应|交付|交期|发货|delivery/i],
  ['使用成本',/成本|费用|cost/i],
  ['试用设备',/试用|试机|trial/i],
  ['仓储物流',/仓库|物流|仓储|仓配|warehouse/i]
];
const trialTopics = [
  ['设备试用',/试用/],['报价期限',/报价/],['仓储物流',/仓储|仓库|物流|仓配/],
  ['多台试用',/[2-9] 台/],['配送中心',/配送/],['下季度',/下季度/],
  ['清洁设备',/清洁设备/],['夜间作业',/夜间作业/],['自动分拣',/自动分拣/],
  ['多班次',/多班次/],['新仓启用',/新仓/],['设备更新',/更新/],['货运站',/货运站/],
  ['扩建',/扩建/],['多座仓库',/多座/]
];
const textValue=v=>String(v?.value??v??'');
const intent={YES:'愿意购买',MAYBE:'考虑中',NO:'不考虑'};
const response={buy:'愿意购买',inquire:'有意询价',pass:'暂不购买'};

function respondents(sample,market) {
  return sample.profiles.map(person=>{
    const interview=sample.interview?.find(x=>x.name===person.name);
    const concept=sample.concept_test?.find(x=>x.name===person.name)?.extracted;
    const pricing=sample.pricing_responses?.find(x=>x.name===person.name);
    const answers=Object.values(pricing?.responses||{});
    const best=Object.keys(response).find(key=>answers.includes(key));
    const group=intent[concept?.purchase_intent]||response[best]||'未表态';
    return {...person,market,concept,pricing,group,speech:interview?.public_speech||[]};
  });
}
function portraitModel(archive,jobs,company,markets) {
  const business=company.type==='B';
  const profiles=company.markets.flatMap(code=>{
    const fresh=jobs.find(j=>j.result?.market===code && j.result.profiles?.length)?.result;
    const sample=fresh || (archive.metadata?.market===code ? archive : null);
    return sample?.profiles?.length ? respondents(sample,markets[code].name) : [];
  });
  const demo=business && !profiles.length;
  const people=demo?trials:profiles;
  const locations=[...new Set(people.map(p=>p.market))].join('、');
  const source=demo?'远帆 AI · 5 家采购示例':`${locations} · ${people.length} 份模拟访谈`;
  const title=business?'全市场采购方画像':'全市场消费者画像';
  const words=(demo?trialTopics:topics).map(([label,pattern])=>{
    const matches=people.filter(p=>pattern.test([p.segment,...Object.values(p.facts||{}).map(textValue),
      ...(demo?[p.name,...Object.keys(p.facts)]:[])].join(' ')));
    return {label,matches};
  }).filter(w=>w.matches.length).sort((a,b)=>b.matches.length-a.matches.length).slice(0,17);
  return {title,source,words,people,demo,unit:business?'家':'人'};
}

function cloud(words) {
  // Keep the high-frequency topics in the middle. Rows wrap on narrow screens.
  const rows=[[10,6,11],[8,3,5,12],[2,0,1],[13,4,7,9],[14,15,16]];
  return rows.map(indices=>indices.filter(i=>words[i])).filter(row=>row.length).map(row=>
    `<div>${row.map(i=>{
      const w=words[i];
      const weight=w.matches.length/words[0].matches.length;
      const size=12+Math.round(weight*17)+(i===0?5:0);
      return `<button data-word="${i}" type="button" class="word color-${i%6}" style="--size:${size}" aria-pressed="${i===0}"
        aria-label="${esc(w.label)}，${w.matches.length} 份样本">${esc(w.label)}</button>`;
    }).join('')}</div>`).join('');
}
function avatar(person,i,demo) {
  return `<span class="avatar shade-${i%3}" aria-hidden="true">${demo?icon('company'):esc(person.name?.slice(0,1))}</span>`;
}
function peopleRows(model,entries,compact=false) {
  return `<div class="people ${compact?'compact':''}">${entries.map(p=>{
    const i=model.people.indexOf(p);
    return `<button class="person-row" type="button" data-person="${i}">${avatar(p,i,model.demo)}
      <span class="who"><b>${esc(p.name)}</b><small>${esc([p.market,p.segment].filter(Boolean).join(' · '))}</small></span>
      ${compact?'':pill(p.group,p.group==='不考虑'||p.group==='暂不购买'?'neutral':'positive')}${icon('right')}</button>`;
  }).join('')}</div>`;
}
function matchList(model,word) {
  return `<div class="match-head"><h3>${esc(word.label)}</h3>${pill(`${word.matches.length} / ${model.people.length} ${model.unit}提及`,'positive')}</div>
    ${peopleRows(model,word.matches,true)}`;
}
function portraitCard(model) {
  const {title,source,words,people}=model;
  if(!people.length) return card(title,'<p class="empty">暂无访谈，请选择价格组合并运行预演。</p>','full','profiles','bot');
  return card(title,`${words.length?`<div class="cloud-grid" id="charts">
      <div class="cloud" role="group" aria-label="画像标签云，点击查看对应样本">${cloud(words)}</div>
      <div id="matches" aria-live="polite">${matchList(model,words[0])}</div>
    </div>`:''}<div id="records" ${words.length?'hidden':''}>${peopleRows(model,people)}</div>`,
    'full portraits','profiles','bot',`<span class="source">${esc(source)}</span>${words.length?`
      <div class="switcher" role="group" aria-label="画像视图">
      <button type="button" data-mode="charts" aria-pressed="true">标签云</button>
      <button type="button" data-mode="records" aria-pressed="false">样本明细</button></div>`:''}`);
}
function bindPortraits(model,facts,selection) {
  const {people,demo}=model;
  if(!people.length) return;
  const panel=el('profiles');
  function showPerson(i) {
    const p=people[i];
    const {concept,pricing}=p;
    detail(demo?'试用需求示例':'访谈详情',`<div class="identity">${avatar(p,i,demo)}
      <span><b>${esc(p.name)}</b><small>${esc(p.segment)}</small></span>${pill(p.group,['不考虑','暂不购买','未表态'].includes(p.group)?'neutral':'positive')}</div>
      <small>${esc(demo?model.source:p.market+" · 模拟访谈")}</small>${facts(p.facts)}
      ${concept?`<h3>同价文案测试</h3><p>${esc(concept.justification)}</p><p>${esc(concept.missing_information)}</p>`:''}
      ${pricing?.rationale?`<h3>报价反馈</h3><p>${esc(pricing.rationale)}</p>`:''}
      ${p.speech?.length?`<details><summary>查看模拟访谈原文</summary>${p.speech.map(t=>`<p>${esc(t)}</p>`).join('')}</details>`:''}
      <div class="row end person-controls"><button class="secondary" data-person="${(i+people.length-1)%people.length}">上一位</button>
      <button data-person="${(i+1)%people.length}">下一位</button></div>`);
  }
  function setMode(mode) {
    selection.mode=mode;
    el('charts').hidden=mode!=='charts';
    el('records').hidden=mode!=='records';
    panel.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.mode===mode)));
  }
  function setWord(index) {
    const word=model.words[index];
    selection.label=word.label;
    panel.querySelectorAll('[data-word]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.word)===index)));
    el('matches').innerHTML=matchList(model,word);
  }
  // Topic order can change when a price simulation completes.
  const selected=model.words.findIndex(w=>w.label===selection.label);
  if(selected>0) setWord(selected);
  if(selection.mode==='records' && model.words.length) setMode('records');
  panel.onclick=e=>{
    const target=e.target.closest('[data-person],[data-word],[data-mode]');
    if(!target) return;
    const {mode,person,word}=target.dataset;
    if(mode) setMode(mode);
    if(person!=null) showPerson(Number(person));
    if(word!=null) setWord(Number(word));
  };
  el('detail-content').onclick=e=>{
    const btn=e.target.closest('[data-person]');
    if(btn) showPerson(Number(btn.dataset.person));
  };
}
export { portraitModel, portraitCard, bindPortraits };
