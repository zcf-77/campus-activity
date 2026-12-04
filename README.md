# 校园活动报名、签到与积分管理系统

519 小队软件工程课程设计。学生浏览活动、报名、签到并查询积分。管理员维护本人活动和名单，按有效签到记录结算积分。

## 本地启动

环境为 Windows 11、Python 3.13、Flask、Jinja2 和 SQLite。以下命令在项目根目录的 PowerShell 中执行。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

打开 [本机登录页](http://127.0.0.1:5000/)。已装好依赖时只需最后一行。PyCharm 可选择项目下的 `.venv\Scripts\python.exe` 作为解释器，运行 `run.py`。按 Ctrl+C 停止服务。

首次运行创建 `instance/demo.db`，后续启动保留数据。业务时间统一为北京时间，含开始时刻、不含截止时刻。应用每次启动默认生成随机会话密钥，因此重启后需重新登录。

## 演示账号

| 身份 | 账号 | 口令 |
|---|---|---|
| 活动创建人 | admin01 | Admin519! |
| 第二位管理员 | admin02 | Admin519! |
| 学生 | student01 至 student32 | Student519! |

仅用于本机课程演示。不要在公网部署或使用真实个人资料。可按[演示流程](docs/demo.md)用两个独立会话核对结果。

## 自动化测试

先安装 Microsoft Edge。首次运行 Selenium Manager 需要联网获取匹配的驱动，也可以在当前 PowerShell 会话设置 `$env:EDGE_DRIVER` 为匹配的 msedgedriver.exe 绝对路径。

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit tests/integration -q
.\.venv\Scripts\python.exe -m pytest -q --html=evidence/report.html --self-contained-html
```

第二条命令执行完整测试，包含 Edge 无头浏览器与本机性能采样。测试夹具自行启动 127.0.0.1:5001，按用例创建临时 test.db。请保持该端口空闲。手动运行 `run.py --mode test` 只创建独立空库 `instance/test.db`，不加载账号或自动化快照。

主流程输入与预期见 [cases.csv](tests/data/cases.csv)，界面专项回归见 [test_ui.py](tests/e2e/test_ui.py)。默认报告位于 `evidence/report.html`，采样明细在 `evidence/performance/`。可把 `CAMPUS_EVIDENCE` 设置为单批次目录，并将 --html 指向同一目录。数据库、测试证据和虚拟环境均保留在本机。

## 工程说明

- [接口、权限与业务约束](docs/contracts.md)
- [分支及交付规则](docs/workflow.md)
- [演示步骤与测试说明](docs/demo.md)

本仓库共 24 个节点，包括首版开发 18 个和界面优化 6 个。2026 年 12 月 10 日至 20 日的 Git 作者与提交日期是课程项目的模拟时间线。实际测试时间以本机生成的报告为准。
