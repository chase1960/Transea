import {icon,esc,pill,card,detail} from './ui.js';

// Public category listings consulted 2026-12-19 UTC. These are reference
// products, not the merchant's own SKU or a live feed.
const sources = [
  'https://www.target.com/p/-/A-94911482',
  'https://www.walmart.com/browse/home/instant-pot-air-fryers/4044_90548_90546_4824_9960466_7895267',
  'https://www.mediamarkt.de/de/product/_decome-1350w-5l-glas-xxl-digital-touch-ohne-ol-heissluftfritteuse-1350-watt-schwarz-172498571.html',
  'https://www.poco.de/p/severin-heissluftfritteuse-fr-2452-schwarz-kunststoff-b-h-l-ca-35x32-5x35cm-ca-5l-601098200',
  'https://www.mediamarkt.de/de/product/_tefal-ey245310-fritteuse-139502294.html',
  'https://www.argos.co.uk/product/1486623/',
  'https://www.argos.co.uk/product/9739781',
  'https://www.argos.co.uk/product/3288568',
  'https://www.southeasternequipment.net/equiptype-rider-sweepers?p=2',
  'https://matthes-technik.de/produkt/kaercher-aufsitz-scheuersaugmaschine-km-90-60-r-bp-pack/',
  'https://konzano.de/kaercher-aufsitz-scheuersaugmaschine-km-90-60-r-bp-pack',
  'https://technijet.com/product/vacuum-sweeper-km-90-60-r-bp-pack/',
  'https://www.craigmoreonline.co.uk/products/karcher-km-90-60-r-bp-pack-sweeper'
];
const listings={
  hearth:{
    US:[['Willow Kitchen 5 qt',71.99,0],['Instant Vortex Chef 5 qt',79,1],['Instant Vortex Plus 5 qt',79.99,1]],
    DE:[['DECOME 5 L 1350 W',39.99,2],['SEVERIN FR 2452 5 L',49.99,3],['Tefal Easy Fry Max EY245310 5 L',80.49,4]],
    GB:[['Cookworks 5 L',60,5],['Tefal Ingenio Max 5 L',79.99,6],['Tefal EY245B40 5 L',59,7]]
  },
  sweep:{
    US:[['Tennant S680',17842,8],['Tennant S880',24963,8],['Timberline Sweeper-L',15692,8]],
    DE:[['Kärcher KM 90/60 R Bp Pack',12842,9],['Kärcher KM 90/60 R Bp Pack',12004.70,10]],
    GB:[['Kärcher KM 90/60 R Bp Pack',13150.44,11],['Kärcher KM 90/60 R Bp Pack',14534,12]]
  }
};
const flags={
  US:`<rect width="30" height="20" fill="white"/><path stroke="#ce354b" stroke-width="1.55" d="M0 .77h30M0 3.85h30M0 6.92h30M0 10h30M0 13.08h30M0 16.15h30M0 19.23h30"/>
      <rect width="13" height="10.77" fill="#334983"/><path stroke="white" stroke-dasharray="1 1.5" d="M1 2h11M2 4h10M1 6h11M2 8h10"/>`,
  DE:`<path fill="#212729" d="M0 0h30v7H0z"/><path fill="#e33c38" d="M0 6.67h30v7H0z"/><path fill="#ffcf47" d="M0 13.33h30V20H0z"/>`,
  GB:`<rect width="30" height="20" fill="#244786"/><path stroke="white" stroke-width="4" d="m0 0 30 20M30 0 0 20"/>
      <path stroke="#da3649" stroke-width="1.4" d="m0 0 30 20M30 0 0 20"/><path stroke="white" stroke-width="7" d="M0 10h30M15 0v20"/>
      <path stroke="#da3649" stroke-width="4" d="M0 10h30M15 0v20"/>`
};
const flag=code=>`<svg class="flag" aria-hidden="true" viewBox="0 0 30 20">${flags[code]}</svg>`;
const money=(price,currency)=>new Intl.NumberFormat('en-US',{style:'currency',currency}).format(price);

function recommendations(company,markets,jobs) {
  return company.markets.map(code=>{
    const {name,currency}=markets[code];
    const samples=listings[company.id][code].slice().sort((a,b)=>a[1]-b[1]);
    const mid=Math.floor(samples.length/2);
    const median=Math.round((samples[mid][1]+samples[samples.length-1-mid][1])*50)/100;
    const offers=jobs.find(j=>j.result?.market===code && j.result.sku===company.sku && j.result.offers?.length)?.result.offers||[];
    const [first,second]=company.type==='B'?['inquire','buy']:['buy','inquire'];
    const best=offers.filter(o=>o.currency===currency && (o.buy||o.inquire)).sort((a,b)=>
      b[first]-a[first] || b[second]-a[second] || Math.abs(a.price-median)-Math.abs(b.price-median))[0];
    const price=best?.price??median;
    const min=samples[0][1],max=samples.at(-1)[1];
    const trials=[...new Set([min,price,max,median])].slice(0,3).sort((a,b)=>a-b);
    return {name,code,currency,samples,price,min,max,median,offers,best,trials,formatted:money(price,currency)};
  });
}

function showBasis(plan,company) {
  const {name,currency,formatted,samples,median,best,code,offers}=plan;
  const method=company.type==='B'?'优先比较询价人数，再看购买人数':'优先比较购买人数，再看询价人数';
  detail(name+' · 推荐价依据',`<div class="identity">${flag(code)}<h3>${esc(company.product)} · ${formatted}</h3>${pill(company.sku)}</div>
    <p>${best?`本轮模拟有 ${best.buy} 人愿意购买，${best.inquire} 人询价。${method}，人数相同时取更接近样本中位数的报价。`:
      `${offers.length?'上次预演没有购买或询价意向':'还没有当地价格预演结果'}，先取 ${samples.length} 个同类商品报价的中位数 ${money(median,currency)} 作为试售价。`}</p>
    <div class="sub"><h3>同类商品公开报价</h3><small>2026-12-19 UTC 整理 · 非实时报价</small>
      ${samples.map(([label,amount,id])=>`<a class="quote-link" href="${sources[id]}" target="_blank" rel="noopener noreferrer">
        <span>${esc(label)}<small>${esc(new URL(sources[id]).hostname.replace(/^www\./,''))} ↗</small></span><b>${money(amount,currency)}</b></a>`).join('')}</div>
    <p class="muted">${company.type==='B'?'参考同类驾驶式清扫车，配置和服务范围可能不同。':'参考容量约 5 L 的空气炸锅，规格和促销条件可能不同。'}${company.type==='B'&&code==='DE'?'德国样本采用未税价。':''}样本仅供试价，未按税费、运费或企业成本调整。</p>`);
}
function pricingCard(plans,selected,company,experiment) {
  return card('价格组合方案',`<div class="price-board">${plans.map(plan=>{
    const {code,name,currency,formatted,samples,price,min,max,best}=plan;
    const low=Math.min(min,price),high=Math.max(max,price);
    const location=100*(price-low)/(high-low||1);
    return `<article class="price-tile">
      <button type="button" class="choose-price" data-price="${code}" aria-pressed="${code===selected.code}">
        <span class="country">${flag(code)}<b>${esc(name)}</b><small>${currency}</small><i>${icon('check')}</i></span>
        <span class="amount">${formatted}<small> / 台</small></span>
        <span class="band" style="--pos:${location}%"></span>
        <span class="bounds"><span>${money(low,currency)}</span><span>${money(high,currency)}</span></span>
      </button>
      <div class="tile-note"><small>${best?`购买 ${best.buy} · 询价 ${best.inquire}`:`${samples.length} 个同类报价`}</small>
      <button class="quiet" data-basis="${code}">查看依据${icon('right')}</button></div></article>`;
  }).join('')}</div>
  <div class="price-actions row between">
    <span class="row">${icon('bot')}<b>${selected.best?'AI 预演推荐价':'推荐试售价'}</b><small>${selected.best?'依据模拟购买与询价结果':'取自同类商品公开报价的中位数'}</small></span>
    <a href="#action" class="next">${selected.name} ${selected.formatted} · 制定行动方案 ${icon('right')}</a>
  </div>${experiment}`,'full','pricing','bot',
    `<div class="row product-tag">${pill(company.product,'positive')}${pill('SKU · '+company.sku)}</div>`);
}
export {recommendations,showBasis,pricingCard,flag};
