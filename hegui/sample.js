// Offline demonstration only. No live project records.
window.sampleProject = {
  "id": "preview",
  "parent_id": null,
  "created": "2026-12-19T12:12:45+00:00",
  "product": {
    "product_name": "电热水壶",
    "origin": "CN",
    "destination": "DE",
    "hs_code": null,
    "voltage": 220.0,
    "power": 1500.0,
    "capacity_l": 1.5,
    "materials": [
      "不锈钢",
      "塑料"
    ],
    "function": null,
    "structure": null,
    "electric": null,
    "supply": "AC",
    "food_contact": true,
    "contact_material": null,
    "material_composition": null,
    "wireless": null,
    "packaged": true,
    "eu_operator": null,
    "packaging_registered": null,
    "weee_registered": null,
    "test_results": {},
    "sales_channel": "Amazon",
    "launch_period_days": 90,
    "planning_date": "2026-12-19",
    "provenance": {
      "voltage": {
        "source": "演示规格书",
        "confidence": 0.98
      }
    }
  },
  "classification": {
    "regulatory_queries": [],
    "recommendation": {
      "description": "电热水壶",
      "hs": "851679",
      "cn": "85167970"
    }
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
        "quote_template": "请按电热水壶的规格、BOM、现有报告及目标市场 DE 列出测试缺口、费用和交期。"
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
