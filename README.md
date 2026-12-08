# 校园活动报名、签到与积分管理系统

519 小队软件工程课程设计 V2.0。学生可浏览活动、报名与退出、签到、接收消息和查询积分。管理员通过独立工作台发布、调整或取消活动，管理通知、签到、补签和积分结算。双方都能在个人中心维护头像、联系方式和密码。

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
| 活动创建人，另有学生管理和校园公告授权 | admin01 | Admin519! |
| 第二位管理员 | admin02 | Admin519! |
| 学生 | student01 至 student32 | Student519! |

仅用于本机课程演示。不要在公网部署或使用真实个人资料。可按[演示流程](docs/demo.md)用两个独立会话核对结果。

## 首版升级与运行

升级前停止旧服务并备份整个 instance 目录。首次启动会在事务中迁移首版五张业务表，校验原字段、外键关系与数据库完整性。迁移失败时检查错误和备份，禁止通过删除原库来修复。首次升级或新建演示库时为演示账号 admin01 配置扩展权限。旧活动没有分类时归入其他活动。

默认演示服务监听本机 5000 端口，并启动站内提醒扫描。测试模式不启动后台扫描。活动和账号存放在本机 SQLite 数据库，上传文件分别放在 instance/media/demo 与 instance/media/test。更新版本或更换电脑时连同媒体目录一起备份。如需回退，先停服并另存当前数据，再配套恢复首版代码和升级前备份。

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

本仓库共 48 个节点，包括首版开发 18 个、首版界面优化 6 个及 V2.0 升级 24 个。2026 年 12 月 10 日至 20 日的 Git 作者与提交日期为课程项目模拟时间线。实际推送时间由 GitHub 记录，实际测试时间以本机报告为准。
