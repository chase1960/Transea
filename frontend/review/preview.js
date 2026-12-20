// Offline demonstration only. No live project records.
const example = {
  "id": "preview",
  "parent_id": null,
  "created": "2026-12-19T12:12:45+00:00",
  "product": {
    "launch_period_days": 90,
    "planning_date": "2026-12-19"
  },
  "cards": [],
  "questions": [],
  "conclusion": "离线演示，未联网评估",
  "generation": {
    "mode": "preview"
  },
  "supplementary_checks": {
    "items": []
  },
  "data_mode": "离线界面示例，无真实法规判断。",
  "disclaimer": "上市前合规预检与行动建议，最终归类和条款适用性须经专业复核。",
  "version": 1,
  "plan": {
    "tasks": [
      {
        "id": "material",
        "title": "确认材料与成分",
        "owner": "采购",
        "priority": "P0",
        "days": 3,
        "min_cny": 0,
        "max_cny": 0,
        "depends_on": [],
        "rule_ids": [],
        "legal_deadline": null,
        "suggested_start": "2027-02-13",
        "suggested_finish": "2027-02-16",
        "schedule_shortfall_days": 0
      },
      {
        "id": "design",
        "title": "核实设计并预留整改",
        "owner": "研发",
        "priority": "P0",
        "days": 7,
        "min_cny": 5000,
        "max_cny": 10000,
        "depends_on": [
          "material"
        ],
        "rule_ids": [],
        "legal_deadline": null,
        "suggested_start": "2027-02-16",
        "suggested_finish": "2027-02-23",
        "schedule_shortfall_days": 0
      },
      {
        "id": "test",
        "title": "确认缺口并预约产品检测",
        "owner": "质量",
        "priority": "P1",
        "days": 21,
        "min_cny": 15000,
        "max_cny": 25000,
        "depends_on": [
          "design"
        ],
        "rule_ids": [],
        "legal_deadline": null,
        "suggested_start": "2027-02-23",
        "suggested_finish": "2027-03-16",
        "schedule_shortfall_days": 0
      },
      {
        "id": "file",
        "title": "整理符合性资料",
        "owner": "质量",
        "priority": "P3",
        "days": 3,
        "min_cny": 0,
        "max_cny": 0,
        "depends_on": [
          "test"
        ],
        "rule_ids": [],
        "legal_deadline": null,
        "suggested_start": "2027-03-16",
        "suggested_finish": "2027-03-19",
        "schedule_shortfall_days": 0
      },
      {
        "id": "operator",
        "title": "核实欧盟经营主体",
        "owner": "合规",
        "priority": "P1",
        "days": 3,
        "min_cny": 0,
        "max_cny": 0,
        "depends_on": [],
        "rule_ids": [],
        "legal_deadline": null,
        "suggested_start": "2027-03-02",
        "suggested_finish": "2027-03-05",
        "schedule_shortfall_days": 0
      },
      {
        "id": "register",
        "title": "办理责任注册",
        "owner": "合规",
        "priority": "P1",
        "days": 14,
        "min_cny": 3000,
        "max_cny": 5000,
        "depends_on": [
          "operator"
        ],
        "rule_ids": [],
        "legal_deadline": null,
        "suggested_start": "2027-03-05",
        "suggested_finish": "2027-03-19",
        "schedule_shortfall_days": 0
      },
      {
        "id": "translate",
        "title": "准备包装及标签译稿",
        "owner": "运营",
        "priority": "P2",
        "days": 5,
        "min_cny": 0,
        "max_cny": 0,
        "depends_on": [],
        "rule_ids": [],
        "legal_deadline": null,
        "suggested_start": "2027-03-07",
        "suggested_finish": "2027-03-12",
        "schedule_shortfall_days": 0
      },
      {
        "id": "pack",
        "title": "核验采购包装并调整",
        "owner": "采购",
        "priority": "P2",
        "days": 7,
        "min_cny": 2000,
        "max_cny": 5000,
        "depends_on": [
          "translate"
        ],
        "rule_ids": [],
        "legal_deadline": null,
        "suggested_start": "2027-03-12",
        "suggested_finish": "2027-03-19",
        "schedule_shortfall_days": 0
      },
      {
        "id": "classify",
        "title": "复核商品归类与贸易范围",
        "owner": "关务",
        "rule_ids": [],
        "priority": "P1",
        "days": 3,
        "depends_on": [],
        "min_cny": 0,
        "max_cny": 0,
        "legal_deadline": null,
        "suggested_start": "2027-03-16",
        "suggested_finish": "2027-03-19",
        "schedule_shortfall_days": 0
      }
    ],
    "critical_path": [
      "material",
      "design",
      "test",
      "file"
    ],
    "duration_days": 34,
    "launch_shortfall_days": 0,
    "first_actions": [
      "material",
      "design",
      "test"
    ],
    "cost": {
      "currency": "CNY",
      "one_time": [
        25000,
        45000
      ],
      "recurring": null,
      "recurring_note": "年度回收及申报费用待询价",
      "source": "模拟估算",
      "estimated_on": "2026-12-19",
      "scope": "任务内列明的一次性整改、检测与注册"
    },
    "paths": [
      {
        "name": "整改原型号",
        "one_time_cny": [
          25000,
          45000
        ],
        "duration_days": 34,
        "tradeoff": "保留原型号，依赖材料核验及检测排期",
        "quote_template": ""
      },
      {
        "name": "改用已有报告的备选型号",
        "one_time_cny": [
          19000,
          33000
        ],
        "duration_days": 28,
        "tradeoff": "模拟估算。需复核备选型号报告覆盖范围、功能差异及当地注册。",
        "quote_template": "请提供备选型号的规格、材料声明、检测报告、当地注册范围、差异测试费用与交期。"
      }
    ]
  },
  "completed_tasks": []
};

// Display examples only when there is no assessment for this market.
example.cards = [
 ['材料与成分确认','核对材料清单及供应商声明。','P0'],
 ['供应链责任分工','确认进口商与制造商的联系人。','P0'],
 ['检测报告覆盖范围','核对测试型号与销售型号是否一致。','P1'],
 ['产品规格核对','检查铭牌与规格书中的电气参数。','P1'],
 ['包装说明翻译','对照包装设计稿检查翻译。','P2'],
 ['归类资料整理','汇总商品结构、用途和归类依据。','P2']
].map(([title,next_step,priority],i)=>({title,next_step,priority,rule_id:'demo-'+i,status:i%2?'信息不足':'尚未完成',reason:'离线示例，仅用于演示资料检查流程。'}));

// Isolate demo progress for every company and country. Never use the
// reference product's specs, HS code or legal conclusions for a platform SKU.
export function previewProject(company,market,risks) {
  const project=structuredClone(example);
  project.id=`sample-${company.id}-${market}`;
  const {planning_date,launch_period_days}=project.product;
  project.product={product_name:company.product,origin:'CN',destination:market,planning_date,launch_period_days};
  if(company.type==='C') Object.assign(project.product,{power:1500,voltage:120,capacity_l:5,hs_code:'851660',electric:true,supply:'AC',food_contact:true});
  project.classification={regulatory_queries:[]};
  project.conclusion='资料预检，待正式评估';
  project.cards.unshift(...risks.map((r,i)=>({
    rule_id:'precheck-'+i,title:r.title,priority:{high:'高',medium:'中',low:'低'}[r.level],
    status:'待复核',reason:'来自当前 SKU 的平台资料预检，尚未核验官方条文。',next_step:r.correction
  })));
  if(market!=='DE') project.plan.tasks.find(t=>t.id==='operator').title='核实当地经营主体';
  if(company.type==='B') {
    project.cards.find(c=>c.rule_id==='demo-0').title='设备材料与部件确认';
    project.cards.find(c=>c.title==='产品规格核对').next_step='核对设备铭牌、动力形式和作业场景。';
  }
  project.plan.paths[0].quote_template=`请按${company.product}的规格、BOM、现有报告及目标市场 ${market} 列出测试缺口、费用和交期。`;
  return project;
}
export function previewRisk(project,market) {
  const items = [market==='德国'?'欧盟经营主体信息核查':'当地经营主体信息核查', '电子电气回收注册动态', '包装标签要求跟踪'].map((title, i) => ({
    title,
    source_id: 'S' + i,
    relevant: true,
    reason: market+'市场'+project.product.product_name+'的演示风险信号。',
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
