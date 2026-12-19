# Transea 合规预检后端

本地 API 使用 FastAPI、Pydantic 和 SQLite。项目和风险监控支持多个市场。德国市场的初评和补答从产品事实发起 DeepSeek 联网搜索。其他市场可建项目、补充资料和监控风险，暂不能核验当地法规或生成有条文依据的执行方案。后端按搜索结果核验官方原文，交由模型生成判断、追问与行动方案。商品归类候选和风险事件回放仍含演示数据。

## 本地运行

在仓库根目录执行。需要 Python 3.11 或更新版本。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

打开 [交互接口文档](http://127.0.0.1:8000/docs) 可直接提交请求。数据库默认位于 `backend/data/transea.sqlite3`，可通过 `TRANSEA_DB` 指定文件位置。

## 跑通电热水壶案例

另开一个 PowerShell 终端，在仓库根目录执行。日期以产品的 `planning_date` 为起点，省略时采用服务所在机器的日期。

```powershell
$api = 'http://127.0.0.1:8000'
$project = Invoke-RestMethod "$api/assessments" -Method Post -ContentType 'application/json; charset=utf-8' -InFile backend/demo_product.json
$record = "$api/assessments/$($project.id)"
$project.plan
Invoke-RestMethod "$record/events" -Method Post -ContentType 'application/json' -Body '{"event":"B"}'
Invoke-RestMethod "$record/events" -Method Post -ContentType 'application/json' -Body '{"event":"A"}'
Invoke-RestMethod "$record/versions"
Invoke-RestMethod "$record/versions/1"
```

启动服务前请设置环境变量 `DEEPSEEK_API_KEY`。未配置密钥、联网失败或没有通过核验的条文时，项目保留失败原因和调用记录，不生成本地判定、演示任务或预算。任务日期按自然日倒排。

AI 估价使用整数元，任务、方案路径和风险草案新增费用均须满足 `0 ≤ 上限 − 下限 ≤ 下限 × 10%`。下限为零时上限只能为零。超宽区间标为待询价，原始回答保存在模型调用记录中。任一任务待询价时，主方案总额也待询价。此规则只约束新生成的 AI 估算，不代表实际报价误差，也不改写历史版本和离线示例。

## 每日采集与法规核验

后端首次启动即采集一次，此后按上次启动采集的时间每 24 小时执行。SQLite 保存进度，服务重启后到期补跑一次。多进程共享同一个数据库时只有一个进程领取任务，进程异常退出后等待 30 分钟租期到期再恢复。服务停止期间暂停采集，设置 `TRANSEA_AUTO_COLLECT=0` 可关闭自动采集。启动进程需配置 `WTO_API_KEY` 和 `DEEPSEEK_API_KEY` 才能查询 WTO 和调用模型。

- `GET /monitor/schedule` 查看上一次运行、下一次检查时间（UTC）和各来源结果。每日遍历已启用的项目，分别记录 WTO、各订阅、模型分析和德国法规核验状态。单个信源或项目失败不阻断其他项目。风险分析在输入相同时复用报告。
- `GET /monitor/regulations` 查看最近一次按项目联网核查的证据快照。每日任务对已启用的德国项目联网核查。手动 `POST /monitor/regulations/refresh` 默认覆盖没有后续评估的德国项目。可通过 `?assessment_id=项目ID` 单独刷新或查看。结果用于复核，原评估及执行版本保持不变。每次刷新会按项目产生模型调用。
- `POST /assessments/{id}/extract` 接收诸如 `{"documents":[{"name":"规格书","text":"本型号不支持无线功能。"}]}` 的文本，提取缺失资料。核对引文后可将返回的 `answers` 作为补答提交。原文文本和提取结果随模型调用记录保存。
- 初评结果中，`questions` 包含追问和理由，`generation.additional_checks` 列出待核查的补充候选，`generation.recurring_cost_inquiry` 列明持续费用询价要点。任务含优先级理由与延误影响，路径含剩余风险、认证复用前提及英德文询价文本。
- 风险报告中的 `draft` 逐事件计算建议任务变化、成本及工期。缺少报价时新成本区间为 null。每日采集和 AI 分析只生成草案，采纳后创建新版本。

## 补充义务与执行方案

通过后端打开 [合规总览](http://127.0.0.1:8000/)，右上角产品菜单可切换德国市场评估或新建评估。四个页面用 `?assessment=项目ID` 选择同一个项目。直接打开 HTML 或加 `?demo=1` 可查看独立演示。演示数据与后端分开，演示模式中的补答仅供预览。

- 总览优先展示当前判断和待补问题。可手填，或在补充资料中粘贴规格书，用 AI 提取后核对。提交会创建关联评估，原方案保留。电热水壶配图为示意图。
- 路线图可筛选、导出任务和生成询价单。完成状态通过 `PUT /assessments/{id}/tasks/{task_id}` 保存，请求体为 `{"expected_version":1,"completed":true}`。进度在项目详情的 `completed_tasks` 中返回。风险切换继承未调整任务的完成记录，受调整的任务需要重新确认。
- `GET /assessments` 返回所有市场的评估列表及信息完整状态。关注列表保存在浏览器，草案审批和方案更新记录保存在服务端。

初评和补答会对模型提出的最多 6 个补充候选发起新一轮联网检索。总览中的“重新检索”调用 `POST /assessments/{id}/verify-checks`。若本次搜索无法定位相应官方文件，不沿用历史条号。成功获取正文后，另用模型复核适用条件。两次调用分别记录为 `obligation_search` 和 `obligation_review`。

`supplementary_checks.items` 保存候选、核查结果、条款版本和引用段落。建议单独展示，不自动改变主方案。未核实的适用条件保留人工复核。

在风险监控中心打开“查看草案”，核对调整依据与测算，填写理由后选择采纳、暂缓或拒绝。暂缓可再次处理，拒绝后相同信源内容无法再次采纳。采纳会重排任务、更新费用和工期。旧报告中的其他草案需重新分析。方案更新记录可对比历史版本并填写理由恢复，恢复也会创建新版本，历史快照保留。

| 接口 | 请求或结果 |
| --- | --- |
| POST /assessments/{id}/risk-center/decisions | 示例 `{"report_id":4,"source_id":"S2","expected_version":1,"action":"defer","reason":"等待供应商报价"}`。取当前报告、事件及版本号，操作可选 `adopt`、`defer`、`reject` |
| GET /assessments/{id}/decisions | 处理理由、信源、时间、原版本和结果版本 |
| POST /assessments/{id}/versions/{number}/restore | 示例 `{"expected_version":2,"reason":"撤回调整"}`。路径中的 number 是要恢复的历史版本 |

信源或版本不匹配时操作返回 HTTP 409。重复提交同一次采纳或恢复不会增加版本。本地服务尚无用户身份认证，审批记录用于单机试用。

## 法规来源和复核

1. 以产品名称、目的地、规格、用途和可用的候选 HS 信息发起 `regulation_search`。没有 HS 编码也会搜索。pyhscodes 的标准标签不用于生成法规清单。检索不使用预设法规、旧版条文缓存或历史搜索结果。
2. 每轮初评最多处理 12 个候选。核对搜索工具返回的官方链接与法规编号或法律目录，在欧盟出版局或德国联邦法律网站下载相应条款。欧盟目前核对指令和条例的英文原刊，德国核对指定条文网页。命中合并版链接时仅用于识别法规，原刊不保证反映后续修订。
3. `assessment` 接收本轮核验通过的条文分段、版本、来源和产品资料。检查卡按编号引用原文，引用段落由后端从已下载文本提取。输出格式或引用无效时最多重试一次。搜索结果不保证覆盖全部义务，缺失条款和版本效力需人工核实。
4. 项目中的 `classification.regulatory_queries` 和模型调用记录用于追溯。历史项目可通过页面“重新联网评估”或 `POST /assessments/{id}/reassess` 生成独立评估。重新评估不读取旧条文，也不切换历史执行方案。

## 接口

`hs_code` 可提供六位商品编码候选。未提供时由本地商品名称词表尝试匹配，再通过 pyhscodes 核对目录。响应的 `classification.hs_lookup` 记录匹配结果。任何编码或目录标签都不能代替联网法规依据。

| 方法及路径 | 用途 |
| --- | --- |
| GET /health、GET /demo/product | 服务检查、可提交的样例 JSON |
| GET /catalog/goods | 查看 12 个模拟商品词条及 HS、德国 CN 候选编码 |
| GET /evidence、GET /evidence/{source_id} | 查看已联网核验的证据快照，可按 assessment_id 过滤。路径中 # 请编码为 %23 |
| POST /assessments | 校验产品事实并建立评估及初始版本 |
| GET /assessments/{id} | 读取产品、追问、判断卡、生成模式和当前方案 |
| POST /assessments/{id}/answers | 提交补充字段并生成关联的新评估，例如 `{"wireless":false}`。父评估保留原始事实及事件记录 |
| GET /monitor/signals | 查看演示信号、转载关系、证据等级及覆盖范围 |
| POST /assessments/{id}/events | 回放风险情景，返回影响范围、原因、变更任务及方案版本 |
| GET /assessments/{id}/events | 查询按顺序保存的事件、输入假设及处理结果 |
| GET /assessments/{id}/versions、GET /assessments/{id}/versions/{n} | 查看版本索引及完整历史方案 |

`voltage`、`power`、`capacity_l` 的单位分别是 V、W、L。未知布尔值用 `null` 或省略。各字段来源可通过 `provenance` 输入。各规则的 `test_results` 可为 `passed`、`failed`、`not_started`、`unknown`。通过测试的记录也要复核覆盖范围。未收录的市场返回人工复核提示，归类不明时仍执行可独立完成的检查。

## 模型配置

服务从环境变量 `DEEPSEEK_API_KEY` 读取凭据，解读模型 `DEEPSEEK_MODEL` 默认使用 `deepseek-flash`。产品特征会用于联网检索，产品事实与已下载条文会用于解读。模型调用记录含输入输出，需妥善保管。

## 新建项目和补答

`POST /assessments/preview` 可在提交前获取分类、检索词和资料追问，只调用商品分析。直接调用 `POST /assessments` 也会分析并保存项目。预览与正式提交分别计费。最简请求如下。

```json
{"project_name":"厨房新品","destination":"DE","product_category":"空气炸锅"}
```

- 目标市场用两位大写国家代码或 EU。原产国、产品规格和 HS 均可省略。旧请求仍可用 product_name 表示产品。
- `information.questions` 合并商品追问与条文追问。资料未补齐时 `information.status` 为“信息不全”，模型不可用时为“待检查”。可通过 `POST /assessments/{id}/answers` 补充字段或修改市场。新评估继承监控开关，原评估停止自动采集，可单独重新开启。
- `product_profile` 生成品类、英文品名、行业、当地词和风险词。联网法规检索和风险监控复用这些词。工具返回具体搜索语句时调用记录会保留 search_query。WTO 只在显式提供 hs_code、hs_confirmed 为 true 且 pyhscodes 收录编码时增加编码查询。确认归类由提交者负责。

## 每日监控与候选方案

新建项目默认开启监控，旧项目在首次刷新时生成策略。仅启动后端定时器，无外部消息推送。按项目查看以下接口。

| 接口 | 返回信息或操作 |
| --- | --- |
| GET /monitor/projects | 所有市场项目、开关、策略状态 |
| GET 或 PUT /assessments/{id}/monitoring | 读取策略，或提交 `{"enabled":false}` 暂停每日任务 |
| POST /assessments/{id}/monitoring/refresh | 单次采集和分析，不改每日计时和执行版本 |
| GET /assessments/{id}/monitoring/history | 最近 200 次分信源采集状态、检索条件及命中统计 |
| GET /assessments/{id}/monitoring/metrics | 历史采集成功次数、报告中各信源新增相关事件、AI 排除比例、原文可追溯性及模型用量 |
| POST /monitor/eping/refresh?assessment_id={id} | 单独检索 WTO ePing，可选 days 为 1 至 90，through 为结束日期 |
| GET /monitor/eping?assessment_id={id} | 最近一次成功窗口的通报 |
| GET /assessments/{id}/watch | 项目专属的监控线索、日期、链接、命中词和上次成功时间 |
| GET 或 POST /assessments/{id}/risk-center | 查看报告和待确认提醒，或分析已保存的项目资讯 |
| GET /assessments/{id}/model-calls 和 /model-calls/{call_id} | 查看项目调用列表及单次的请求、响应、用量和状态，详情路径同样带项目前缀 |

WTO 按目标成员查询 SPS 和 TBT，欧盟成员同时覆盖欧盟。无 HS 确认时使用英文关键词。每日窗口为最近 90 天，合并同一通报，失败保留上次成功结果。行业信源按地区与品类选择。欧盟家电行业读取 APPLiA。德国订阅包含 BEUC、Stiftung Warentest、Rückrufe 以及匹配的家电行业媒体。其他已配信源包括法国 RappelConso、美国 CPSC 和 FDA、英国 OPSS、欧盟 EFSA。未配置地区明确提示覆盖范围。项目之间不共享候选记录。

RSS 先按白名单拉取，使用去除追踪参数的链接或同日同标题合并，保留转载出处。对本次订阅快照按产品词和风险词搜索，至少命中产品词才送审。可选安装已试用的 TrendRadar 版本，使用 Python 3.12 及以上。服务只调用其本地 SQLite 和 MCP 的 search_rss 工具实现，未单独启动 MCP 服务。此安装方式仅安装本项目使用的模块所需依赖，运行完整 TrendRadar 请另建环境。

```powershell
.\.venv\Scripts\python.exe -m pip install --no-deps "git+https://github.com/sansan0/TrendRadar.git@93c400e791d70cade2d1be46f4f9aace9e6efac2"
```

未安装时使用内置 RSS 匹配，结果的 engine 字段区分实际引擎。舆情标记为待核实，相关项另用 signal_verification 搜索官方站点并提取原文片段。命中产品词不能确认同一事件，需人工复核。舆情不会产生预算变更草案。未接入 Reddit、小红书及付费搜索。

风险分析每批最多 8 条，结合商品事实、判断卡与当前任务。查看 `pending` 了解触发依据和建议，`draft.comparison` 列出任务、负责人、日期和预算差异。每条草案以当前执行版为基准。提交到 `POST /assessments/{id}/risk-center/decisions`，使用报告实际返回的编号。

```json
{"expected_version":1,"report_id":2,"source_id":"S23","action":"switch","reason":"已核对原文及影响范围"}
```

`switch` 提交后创建新版本，`keep` 保留当前版本并记录选择，历史记录分别使用 adopt 和 reject。未处理或 defer 时继续原版本。版本或证据变化后须重新分析。模拟事件接口独立于每日监控。

## 风险回放

### 演示事件

| 场景 | 请求体示例 | 可观察结果 |
| --- | --- | --- |
| A 包装政策变化 | `{"event":"A","remaining_days":180,"purchase_in_days":30,"stock_days":180}` | 命中市场、包装、批次及库存条件时，包装核验升到 P0，前置翻译日期随之调整 |
| B 新闻传闻 | `{"event":"B","customs_value_eur":20,"extra_rate_points":10}` | 5 条关联消息归为 1 个原始出处。每件增加 2 欧元，方案版本保持原值 |
| C 倒计时 | `{"event":"C","remaining_days":15}` | 可比较 180、60、15 天。在准备期与采购缓冲达到最晚启动点时触发调整 |
| 撤回或澄清 | `{"event":"withdrawal","withdraw_event":"A"}` | 取消指定事件的约束，保留其他有效事件并记录恢复原因 |

事件通过 `rule_ids` 与任务关联。`affected_batch` 和 `transition_exempt` 控制批次及过渡豁免，`purchase_in_days`、`stock_days`、`procurement_buffer_days` 用于测试采购时点。所有天数相对于同一个规划起点。仅当任务实际变化时才创建方案版本。事件与版本在同一数据库事务中写入。重试可复用 `Idempotency-Key` 请求头，同一评估中同一键只执行一次。

## 验证

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend -t .
```

测试使用临时数据库及模型协议替身，覆盖网页来源核验、动态条文、补答、费用约束、风险监控、事件回放和版本恢复。
