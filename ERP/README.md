# ERP

Odoo Community 18.0 和 [Odoo MCP Server](https://github.com/ivnvxd/mcp-server-odoo) 的 Windows 本地部署。Odoo、PostgreSQL 16.16 和 MCP 都使用 Windows 进程。数据库和应用日志保存在 `.local`，Web 和数据库端口均绑定到 `127.0.0.1`。

## 启动与登录

双击本目录的 `Open ERP.cmd`，脚本会启动服务并在默认浏览器打开登录页。

在本目录打开 PowerShell。全新安装需要 `uv`、Git 和网络访问，并使用 Python 3.12 环境。

```powershell
.\erp.ps1 Setup    # 首次安装与初始化
.\erp.ps1 Start    # 日常启动
.\erp.ps1 Status   # 检查进程
.\erp.ps1 Stop     # 关闭本地实例
.\erp.ps1 Install-Autostart  # 为当前 Windows 用户登录时启动，并在进程意外退出时恢复
```

手动执行 `Stop` 会暂停自动恢复。再次双击 `Open ERP.cmd` 或执行 `Start` 可恢复运行。自启动任务可在 Windows 任务计划程序中管理，名称为 `BHsim2real ERP`。

访问 [ERP 登录页](http://127.0.0.1:8069/web/login)，用 `admin` 和 `.local/login.txt` 中的密码登录。数据库为 `erp`，已配置联系人、销售、采购、库存和会计模块，初始化时不导入演示数据。

Odoo 的 PDF 报表依赖 wkhtmltopdf。当前部署尚未配置此组件。

## 连接 MCP 客户端

使用支持 stdio 的 MCP 客户端。以下配置适用于使用 `mcpServers` 的客户端。如果项目移动，更新 Python 和脚本的绝对路径。

```json
{
  "mcpServers": {
    "odoo": {
      "command": "D:\\BHsim2real\\ERP\\.local\\mcp-venv\\Scripts\\python.exe",
      "args": ["D:\\BHsim2real\\ERP\\launch-mcp.py"]
    }
  }
}
```

默认通过 Odoo XML-RPC 提供只读访问，使用专门的 `erp-mcp` 用户。需要创建、修改或删除业务记录时，可在客户端启动参数末尾加 `--enable-writes`，写入仍受 `erp-mcp` 的 Odoo 权限控制。

## 验证

ERP 启动后以下命令会验证管理员凭据、已安装模块、Web 登录和应用资源，再执行 MCP 握手与一次真实的公司数据查询。

```powershell
.\.local\mcp-venv\Scripts\python.exe .\verify.py
```

Odoo 来源固定到 Community 18.0 的 `3eab9e6dd3c6673116e9adc3d34a5b82b0509fbe`，MCP Server 为 `0.9.0`（`64b52df7ae3bb13cd6e07bebaf36913a1141ac48`）。
