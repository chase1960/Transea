# AI 供应链救单工作台

在 frePPLe 源码仓库中启动原生环境并运行工作台。需要 Node.js 18 或更新版本、Docker Desktop，无需安装 npm 依赖。

```powershell
docker compose -f rescue-workbench/compose.native.yaml up -d
docker exec -e RESCUE_NATIVE_ACTION=seed bayhack-frepple-native frepplectl shell -c 'exec(open("/rescue/native_data.py").read())'
npm run rescue
```

工作台浏览地址 `http://127.0.0.1:8765`，原生 frePPLe Web 管理端 `http://127.0.0.1:9000`。

Docker 已启动且本地视觉模型安装完成后，也可以在仓库内运行 `powershell -ExecutionPolicy Bypass -File rescue-workbench/Start-Rescue.ps1`，启动原生容器、视觉服务以及独立工作台进程。

本地演示采用 PRD 的三笔订单及单 SKU 数据。工作台通过 JSON API 读取 frePPLe Django ORM 中的 PostgreSQL 台账，使用 frePPLe C++ 原生 MRP 对原始计划、等待、A、B 四个隔离场景计算订单、工序及物料追踪。预算、赔偿、方案排序、人工确认由工作台业务服务处理。

frePPLe 源码对应的模型及迁移参考：

| 工作台模型 | 上游源码 |
| --- | --- |
| 销售需求与承诺交期 | `freppledb/input/models/demand.py` |
| SKU、库存与供应 | `freppledb/input/models/buffer.py`、`operationplan.py` |
| 供应商、提前期、起订量、成本 | `freppledb/input/models/supplier.py` |
| 工序及依赖 | `freppledb/input/models/operation.py` |
| 约束计划及订单风险 | `src/solver/solverdemand.cpp`、`solverbuffer.cpp`、`solveroperation.cpp`、`freppledb/output/views/constraint.py` |

原生版本由 `compose.native.yaml` 使用官方 frePPLe Community Edition 9.19.0 镜像和独立 PostgreSQL 卷提供。`native_data.py` 使用原生 Django 数据模型读取或初始化带 BAYHACK 前缀的模拟台账，`native_plan.py` 直接调用容器内已编译 C++ 求解器及其 pegging 追踪 API。原生模式为默认模式，求解失败直接返回错误。若需要离线开发前端，可显式设置 `RESCUE_ENGINE=local` 使用原有本地演示算法。

P0 仅支持单 SKU、预确认批次工序窗口和已有候选供应报价。实际企业的合同赔偿、供应商材料规格和生产资源仍需接入真实数据。模拟确认只保存行动单。

截图识别默认通过独立 Ollama 本地视觉服务 `127.0.0.1:11435` 调用 `qwen3-vl:2b-instruct`。模型文件使用 D 盘 `D:\Codex工具\models\ollama`。上传 PNG/JPEG 后自动提取采购单、数量、原预计到货、新预计到货及原文证据，匹配原生采购台账，人工确认后调用四场景的原生求解器。截图原始图片仅用于当前识别请求，状态文件保存结构化提取、确认字段、原文及图片 SHA-256。

视觉服务可使用以下命令独立启动（已有 Ollama 安装）：

```powershell
$env:OLLAMA_MODELS='D:\Codex工具\models\ollama'
$env:OLLAMA_HOST='127.0.0.1:11435'
$env:OLLAMA_TMPDIR='D:\Codex工具\temp\ollama-vision'
ollama serve
```

若模型尚未安装，在另一个 PowerShell 中设置同样的 `OLLAMA_HOST` 并运行 `ollama pull qwen3-vl:2b-instruct`。可通过 `RESCUE_OLLAMA_URL`、`RESCUE_OLLAMA_MODEL` 指定其他本地视觉服务。若要使用云模型，可显式设置 `RESCUE_VISION_PROVIDER=dashscope` 或 `openai` 并在环境变量设置对应 API Key，亦可配置 `RESCUE_VISION_URL`（完整请求地址）、`RESCUE_VISION_MODEL`、`RESCUE_VISION_KEY`。模型不可用时仍可粘贴文字或人工校对。演示数据及已确认行动单保存在本目录 `data/state.json`。

上游 frePPLe 社区版许可见仓库根目录 `COPYING`。
