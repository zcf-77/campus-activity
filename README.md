# 校园活动报名、签到与积分管理系统

519 小队软件工程课程设计 V3.1。学生可注册、维护资料、报名或候补、签到、申请补签和复核积分。管理员可发布和交接活动、选择通知受众、处理申请并按授权范围查看统计。

## 本地启动

环境为 Windows 11、Python 3.13、Flask、Jinja2 和 SQLite。以下命令在项目根目录的 PowerShell 中执行。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

系统仅监听本机回环地址。用电脑浏览器打开 [本机登录页](http://127.0.0.1:5000/)。已装好依赖时只需最后一行。PyCharm 可选择项目下的 `.venv\Scripts\python.exe` 作为解释器，运行 `run.py`。按 Ctrl+C 停止服务。

首次运行创建 `instance/demo.db`，后续启动保留数据。业务时间统一为北京时间，含开始时刻、不含截止时刻。应用每次启动默认生成随机会话密钥，因此重启后需重新登录。

## 演示账号

| 身份 | 账号 | 口令 |
|---|---|---|
| 系统管理员，含校级统计、学生管理和校园公告授权 | admin01 | Admin519! |
| 第二位管理员 | admin02 | Admin519! |
| 学生 | student01 至 student32 | Student519! |

仅用于本机课程演示。不要在公网部署或使用真实个人资料。可按[演示流程](docs/demo.md)用两个独立会话核对结果。

新建演示库包含 10 个学院、39 个专业、312 个班、234 名学生和 20 名管理员。表中账号可直接演示。新增名单样本没有通用初始密码，已有资料不会在重启时被重置。旧库升级不会自动导入样本。

## 旧版升级与运行

升级前停止旧服务并备份整个 instance 目录。支持首版和 V2.0 数据库，启动时在事务中升级至版本 3，校验原字段、历史积分、外键和数据库完整性。新密码 8～64 位，不足 15 位时至少使用大写字母、小写字母、数字、特殊符号中的三类，并通过弱密码检查，已有演示账号兼容原口令。迁移失败时检查错误和备份，禁止通过删除原库来修复。仅新建演示库时为 admin01 配置扩展权限，升级和重启保留原有授权。旧活动没有分类时归入其他活动。

默认演示服务监听本机 5000 端口，并启动站内提醒扫描。测试模式不启动后台扫描。活动和账号存放在本机 SQLite 数据库，上传文件分别放在 instance/media/demo 与 instance/media/test。更新版本或更换电脑时连同媒体目录一起备份。如需回退，先停服并另存当前数据，再配套恢复升级前的代码和升级前备份。

## 自动化测试

先安装 Microsoft Edge。首次运行 Selenium Manager 需要联网获取匹配的驱动，也可以在当前 PowerShell 会话设置 `$env:EDGE_DRIVER` 为匹配的 msedgedriver.exe 绝对路径。

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit tests/integration -q
.\.venv\Scripts\python.exe -m pytest -q --html=evidence/report.html --self-contained-html
```

第二条命令执行完整测试，包含 Edge 无头浏览器与本机性能采样。测试夹具自行启动 127.0.0.1:5001，按用例创建临时 test.db。请保持该端口空闲。手动运行 `run.py --mode test` 只创建独立空库 `instance/test.db`，不加载账号或自动化快照。

主流程输入与预期见 [cases.csv](tests/data/cases.csv)，界面专项回归见 [test_ui.py](tests/e2e/test_ui.py)。默认报告位于 `evidence/report.html`，采样明细在 `evidence/performance/`。可把 `CAMPUS_EVIDENCE` 设置为单批次目录，并将 --html 指向同一目录。数据库、测试证据和虚拟环境均保留在本机。

独立性能验收可运行 `python -m tests.benchmark`。脚本启动临时数据库和本地服务，输出环境、预热数据、每项 30 次样本及 P95。

## 工程说明

- [V3.1 设计与运行说明](docs/design.md)
- [接口、权限与业务约束](docs/contracts.md)
- [分支及交付规则](docs/workflow.md)
- [演示步骤与测试说明](docs/demo.md)
- [阶段九用例与测试证据索引](docs/acceptance.csv)
- [桌面端缺陷专项回归](docs/regression.csv)

本次交付共 120 个节点，包括首版开发 18 个、首版界面优化 6 个、V2.0 升级 24 个、V3.0 升级 36 个、验收修订 6 个、V3.1 完善 22 个和电脑端缺陷修复与验收 8 个。2026 年 12 月 10 日至 20 日的 Git 作者与提交日期为课程项目模拟时间线。实际推送时间由 GitHub 记录，实际测试时间以本机报告为准。
