import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {portraitModel,portraitCard} from '../frontend/portraits.js';
import {recommendations,pricingCard} from '../frontend/pricing.js';
import {reviewSections} from '../frontend/review/board.js';
import {previewProject,previewRisk} from '../frontend/review/preview.js';

const fixture=name=>JSON.parse(readFileSync(new URL('../data/'+name,import.meta.url),'utf8'));
const archive=fixture('tinytroupe-public-sample.json');
archive.profiles=archive.interview.map(p=>({...p,facts:p.extracted}));
const markets=Object.fromEntries(fixture('air_fryer.json').markets.map(m=>[m.id,m]));
const hearth={id:'hearth',type:'C',sku:'AF-50-DEMO',markets:Object.keys(markets)};
const sweep={...hearth,id:'sweep',type:'B',sku:'SW-PRO-DEMO'};

test('compliance, roadmap and monitoring render inline in market preview',()=>{
  const html=reviewSections({...hearth,product:'空气炸锅'},{code:'US',name:'美国'});
  assert.match(html,/<section id="compliance".*政策合规风险检测.*id="project-board".*<section id="signals".*市场情绪监控.*id="sentiment".*id="risk-board"/s);
  assert.doesNotMatch(html,/href=|<iframe/);
});

test('sample tasks, quote and risk details stay scoped to the company and market',()=>{
  const fryer={...hearth,product:'空气炸锅'};
  const us=previewProject(fryer,'US',[{title:'检查标签',level:'medium',correction:'补充标签'}]);
  const de=previewProject(fryer,'DE',[]);
  const other=previewProject({...sweep,product:'扫地机'},'US',[]);
  assert.equal(new Set([us.id,de.id,other.id]).size,3);
  assert.equal(us.plan.tasks.length,9);
  assert.ok(us.plan.critical_path.every(id=>us.plan.tasks.some(t=>t.id===id)));
  us.completed_tasks.push('material');
  assert.deepEqual(de.completed_tasks,[]);
  assert.deepEqual(other.completed_tasks,[]);
  assert.equal(us.cards[0].title,'检查标签');
  assert.ok(de.cards.every(c=>c.title!=='检查标签'));
  assert.match(de.plan.paths[0].quote_template,/空气炸锅.*DE/);
  assert.match(other.plan.paths[0].quote_template,/扫地机.*US/);
  assert.match(previewRisk(other,'美国').report.items[0].reason,/美国.*扫地机/);
});

test('one respondent counts once per topic and tags link to their own sample',()=>{
  const model=portraitModel(archive,[],hearth,markets);
  const topic=name=>model.words.find(w=>w.label===name);
  assert.equal(model.people.length,3);
  assert.equal(topic('轻松清洗').matches.length,3);
  assert.deepEqual(topic('台面空间').matches.map(p=>p.name),['Alex','Jordan']);
  assert.match(portraitCard(model),/美国 · 3 份模拟访谈/);
});

test('each market contributes its latest available profiles without counting the archive twice',()=>{
  const job=(market,name)=>({result:{market,profiles:[{name,facts:{routine:'清洗'}}]}});
  const model=portraitModel(archive,[job('US','A'),job('US','old'),job('GB','B')],hearth,markets);
  assert.deepEqual(model.people.map(p=>p.name),['A','B']);
  assert.deepEqual(model.people.map(p=>p.market),['美国','英国']);
  assert.equal(portraitModel({},[],sweep,markets).demo,true);
  const buyer=portraitModel({},[job('DE','C')],sweep,markets);
  assert.equal(buyer.demo,false);
  assert.equal(buyer.people.length,1);
});

test('local prices use category medians and remain distinct in the experiment form',()=>{
  const plans=recommendations(hearth,markets,[]);
  assert.deepEqual(plans.map(p=>p.formatted),['$79.00','€49.99','£60.00']);
  assert.equal(recommendations(sweep,markets,[])[1].price,12423.35);
  for(const p of plans) assert.equal(new Set(p.trials).size,3);
  assert.match(pricingCard(plans,plans[1],hearth,''),/德国 €49.99 · 制定行动方案/);
});

test('match market, SKU and currency, rank by the relevant intent, ignore all-pass results',()=>{
  const offers=[{price:85,buy:3,inquire:0},{price:76,buy:1,inquire:4},{price:78,buy:3,inquire:0}]
    .map(o=>({...o,currency:'USD'}));
  const jobs=(sku,list)=>[{result:{market:'US',sku,offers:list}}];
  const prices=(company,list)=>recommendations(company,markets,list).map(p=>p.price);
  assert.deepEqual(prices(hearth,jobs(hearth.sku,offers)),[78,49.99,60]);
  assert.equal(prices(sweep,jobs(sweep.sku,offers))[0],76);
  assert.equal(prices(hearth,jobs(sweep.sku,offers))[0],79);
  const invalid=[{price:66,buy:0,inquire:0,currency:'USD'},{price:45,buy:4,inquire:0,currency:'GBP'}];
  assert.equal(prices(hearth,jobs(hearth.sku,invalid))[0],79);
});
