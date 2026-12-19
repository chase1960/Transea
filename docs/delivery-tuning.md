# 交付调优与验收

本轮沿用原 PRD、四页工作台和已有外部接入方式。模型由部署端通过 `SIM_MODEL` 和 `TRANSEA_CRM_MODEL` 各自设置，以实际账号能够调用的型号为准。

| 优先级 | 调整 | 验收方式 |
| --- | --- | --- |
| 1 | 外发和营销素材可异步提交。PNG 和 MP4 写入成功后再原子改名。素材进程中断时优先复用已完成文件。 | 重载行动方案页，从最近操作重新查看状态与下载。用隔离库模拟渲染完成但进程退出。 |
| 2 | 订单预览、预演提交、新建联系人支持请求级幂等。请求结果不明时，同一标签页重用同一操作编号。 | 用相同编号并发预览，再模拟响应丢失后重试，核对最终只存在一张出海单。 |
| 3 | 切页取消过期读取。市场页只显示当前市场，预演轮询只查任务状态。跟踪单个订单时读取对应流程。 | 在预演运行时填写表单并切页，检查数据没有被状态刷新清空或旧请求覆盖。 |
| 4 | TinyTroupe 访谈提取只读取公开发言并核对引文。价格统计直接读取按报价编号给出的明确表态。 | 验证私有思考不进入提取、冲突或缺失报价归入未知，完整样本才给真人验证候选。 |
| 5 | 企业信息页显示交付就绪检查与队列状态。 | 未配置发信网关或实际排程时，验证人工会话和凭证登记路径。 |

## 接口兼容

- `POST /api/{company}/approvals/{id}` 支持 `Prefer: respond-async`。长操作返回 HTTP 202 后可通过原状态接口查询。未使用该偏好的旧客户端保留同步行为。
- `POST /api/{company}/approvals`、`POST /api/{company}/research/jobs` 和 `POST /api/{company}/contacts` 可传 `Idempotency-Key`。服务端按企业、操作和请求内容去重。相同编号换内容会返回 409。
- `GET /api/{company}/research/jobs?market=US&compact=true` 返回画像与报价展示所需字段。单任务轮询使用 `GET /api/{company}/research/jobs/{job_id}/status`。原完整列表保留。
- `GET /api/{company}/readiness` 只检查本地依赖、服务配置和队列积压。运行时联网权限、账号额度、真实排程及发送回执需用部署环境验收。
- 历史价格记录没有明确样本分母时，页面显示空值。真实价格反馈与合成样本继续分开统计。

```powershell
python -m pytest -q tests/test_delivery_tuning.py tests/test_market_simulation.py tests/test_operations.py tests/test_platform.py hegui/backend
python scripts/check_workflow.py
```
