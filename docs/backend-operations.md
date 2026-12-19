# Transea 后端验收与接入

## 用同一单号追踪试单

工作台原有一句话下单继续可用。通过 API 创建试单时，在 `POST /api/{company}/approvals` 的 `kind: "order"` 草案中加入 `contact_id`。系统保存客户原话与需求卡的版本快照，确认时原子创建订单、项目及五个流程节点，返回 `order_id` 和 `order_number`。可同时传 `experiment_id`、`offer_id`，锁定同企业、目标市场及 SKU 的报价组合。已有本地订单在启动时补发单号并关联原项目。

`GET /api/{company}/orders/{order_id}` 返回需求快照、所有凭证版本和当前节点。`POST /api/{company}/orders/{order_id}/evidence` 归档阶段凭证。每个请求需要 `event_id`、`expected_revision`、`actor` 和对应类型字段。重复提交使用同一个 `event_id`。凭证变更使用新的提交编号及当前版本。销售、合规、采购和交付必须有对应凭证，才能完成有客户快照的订单节点。

| `kind` | 凭证字段 |
| --- | --- |
| `sales` | `confirmation_ref`、`notes` |
| `compliance` | `clearance_ref`、`notes`。关联 hegui 时同时填写 `assessment_id`、`assessment_version` |
| `supply` | `plan_ref`、`source_system`、`expected_ship_on`、`simulated: false` |
| `delivery` | `delivery_ref`、`delivered_at`、`notes` |

如需读取实际排程服务，设置 `TRANSEA_ORDER_SUPPLY_URL` 与可选的 `TRANSEA_ORDER_SUPPLY_TOKEN`，调用 `POST /api/{company}/orders/{order_id}/supply-sync`。请求需要 `event_id`、`expected_revision`、`actor`、`approved: true`。适配服务接收 GET 查询参数 `order_number`、`sku`、`quantity`、`market`。返回这些同名字段与 `status: "scheduled"`、`simulated: false`、`plan_ref`、`source_system`、`expected_ship_on`。目前原 gongyinglian 排程样例继续用于工作台演示。

## 恢复模拟与渠道发送

模拟输入与外发授权在同一数据库事务中入队。每个任务用带过期时间的领取令牌互斥执行。过期的模拟可恢复执行一次，优先回写上一次已生成的结果，缺少结果时使用相同实验编号和独立运行目录重跑。超期任务的旧结果无法覆盖新领取者的结果。

本机默认随 API 启动模拟、消息和素材三个独立执行线程。独立部署可以设置 `TRANSEA_EMBEDDED_WORKERS=0`，另启使用同一个 `TRANSEA_PLATFORM_DB` 的进程。

```powershell
python -m transea.worker --kind simulation
python -m transea.worker --kind message
python -m transea.worker --kind media
```

向下游发消息时复用授权 ID 作为幂等键。设置 `TRANSEA_MESSAGE_STATUS_URL` 后，未收到回执的任务通过 GET 传入 `idempotency_key` 对账。返回 JSON 必须回显相同的 `idempotency_key`。`status: "sent"` 需同时返回 `receipt`。`status: "rejected"` 表示渠道已知拒绝。结果持续不明时，授权进入 `needs_review`，可用 `POST /api/{company}/approvals/{id}/reconcile` 重新查询。使用 `GET /api/{company}/approvals/{id}` 查看执行状态。

默认只查询回执。只有网关提供可靠的持久幂等，并明确返回 `status: "not_received", final: true` 时，才可启用 `TRANSEA_MESSAGE_REPLAY_ON_NOT_FOUND=1`，用同一键自动补发一次。普通 404、超时或未知状态无需补发。

## 卡点及外部等待

节点启动时保存同企业、同节点、同时钟与时区的历史阈值。按开始时间向前取 90 天内最近最多 60 个样本。少于三个用阶段预设，三到四个取均值，五个以上去除两端极端值后计算均值。后台使用到期索引，只扫描已到检查时刻的活动节点。

默认时钟兼容旧项目的自然小时。新建项目传 `clock: "business"` 和 IANA `timezone` 后，按当地周一到周五 09:00–17:00 计时。此版本工作日历以周末划分，法定节假日需要业务日历。可通过 `PUT /api/{company}/workflow/nodes/{node_id}/wait` 写入 `waiting: true` 和原因。恢复传 `waiting: false`。节点返回自然经过时间、外部等待时间、扣减的 SLA 时间和负责人计时。应用升级会补齐旧库字段，并重算仍在进行的旧节点。

## 用真实反馈检验价格及线索排序

`POST /api/{company}/feedback` 记录带 `event_id`、`market`、`occurred_at`、`actor`、`evidence` 及关联对象的业务事件。支持已触达、实际报价、真实回复、有效询价、接受报价和成交。价格反馈关联 `contact`、`experiment` 与 `offer`，先记录实际出示报价，后记录同组合的反馈。成交还需有关联订单及销售确认凭证。渠道发出回执会为关联潜客记录已触达事件。

`GET /api/{company}/feedback?market=US&days=90` 查看漏斗和报价队列统计。提供 `experiment_id` 可聚焦实验。报价转化率使用统计窗口内实际收到该报价的唯一联系人作分母，TinyTroupe 的购买票数保留在模拟结果中。潜客排序保留公开资料匹配分，并单列近 90 天真实反馈加分。成交看是否有真实证据，样本规模由报价分母和触达分母直接展示。通过 `GET /api/{company}/feedback/events?market=US` 查看带凭证的原始事件。

## 验证

```powershell
python -m pytest -q tests/test_platform.py tests/test_operations.py tests/test_market_simulation.py hegui/backend
```

联调用隔离数据库与模拟渠道回执，覆盖旧单迁移、凭证锁定、任务抢占、重启后回执对账、暂停期间的工作时钟和真实反馈去重。生产排程服务与发信网关需要单独配置和验收。
