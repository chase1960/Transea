# Transea 出海增长平台

Transea 把市场预演、行动方案、客户跟进和执行追踪接成一个工作台。两个演示企业分别销售大型扫地机器车和空气炸锅。工作台统一管理市场、企业与 SKU，后端把模拟结果、合规评估、客户卡片、出海单和运营授权持久化。

![Transea 技术架构](docs/architecture.png)

## 启动工作台

需要 Python 3.12。开启 TinyTroupe 新模拟时使用第二套依赖。供应链排程另外需要 Node.js 18 以上。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-platform.txt
.\.venv\Scripts\python.exe -m uvicorn transea.app:app --host 127.0.0.1 --port 8765
```

打开 [出海工作台](http://127.0.0.1:8765) 或 [API 文档](http://127.0.0.1:8765/docs)。工作台适用于本机单用户运行。演示数据随项目提供，前端通过同源 FastAPI 接口连接后端。平台库默认保存在 `var/platform.sqlite3`，hegui 库默认保存在 `hegui/backend/data/`。可用 `TRANSEA_PLATFORM_DB` 和 `TRANSEA_DB` 分别指定路径。

在独立终端启动供应链演示，并打开执行追踪中的「查看排程」。

```powershell
$env:PORT = '8766'
$env:RESCUE_ENGINE = 'local'
$env:RESCUE_STATE_DIR = Join-Path $PWD 'var/supply'
node gongyinglian/server.mjs
```

`local` 模式使用原工程的木板供货异常台账。已有 frePPLe 数据与 Docker 环境时，可按 [供应链说明](gongyinglian/README.md) 启用原生求解器，并设置 `TRANSEA_SUPPLY_URL` 指向供应链服务。

## 配置真实服务

| 能力 | 配置 |
| --- | --- |
| TinyTroupe 新模拟 | 安装 `requirements-simulation.txt`。复用 `engineering/provider.py` 的 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`SIM_MODEL`、`SIM_JSON_MODE` 配置。Windows 已有 Airbridge DPAPI 凭据也可由原模块读取。 |
| 合规预检与监控 | `DEEPSEEK_API_KEY`、`WTO_API_KEY`。在工作台确认后调用 hegui。需周期采集时设置 `TRANSEA_HEGUI_AUTO_COLLECT=1`。官方条文核验目前覆盖德国。 |
| 潜客公开检索 | `TRANSEA_SEARCH_KEY`。从 Brave Search 返回的公开 Instagram、LinkedIn 资料筛选至多 5 条。 |
| 渠道发送 | `TRANSEA_MESSAGE_WEBHOOK`、可选 `TRANSEA_MESSAGE_TOKEN`。消息网关负责渠道会话与官方权限。 |
| 客户需求模型复核 | `TRANSEA_CRM_API_KEY`、可选 `TRANSEA_CRM_BASE_URL`、`TRANSEA_CRM_MODEL`。 |
| 营销素材 | Pillow 生成 PNG。FFmpeg 或安装依赖自带的 imageio-ffmpeg 生成 MP4。 |

消息网关接收 JSON `recipient` 和 `text`，请求头提供 `Idempotency-Key`。网关应以该键去重，并在平台确认发出后返回 `{"status":"sent","receipt":"渠道回执"}`。网关未配置时，工作台提供渠道会话链接供人工发送。服务对 LinkedIn 公开资料生成组合会话链接，实际跳转取决于账号会话权限和平台行为。

## 实现文档

- [PRD 验收映射及产品说明](docs/implementation.md)
- [订单追踪、任务恢复、卡点规则与反馈 API](docs/backend-operations.md)
- [交付调优和兼容接口](docs/delivery-tuning.md)
- [TinyTroupe 源码与 MIT 许可证](vendor/TinyTroupe/LICENSE)
- [原合规后端说明](hegui/backend/README.md)
- [原 Odoo 工程说明](ERP/README.md)

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q tests/test_platform.py
```

## 复测前端关键路径

安装 Python 的 Playwright 包后运行 `python scripts/check_workflow.py`。Windows 默认使用本机 Edge，测试会启动临时的 API、供应链演示服务和数据库。覆盖市场预演、信号登记、合规评估、宣传图下载、出海建单、演示排程和手机端客户录入。测试使用演示资料和隔离数据库。
