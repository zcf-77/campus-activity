# V3.1 页面、接口与数据约束

## 请求规则

浏览器使用同源 Cookie 登录。表单提交 csrf_token，JSON 和上传请求带 X-CSRF-Token。修改资料、报名、签到、发布、发通知、结算等写请求需 Idempotency-Key，普通表单使用 request_key。同一操作重试沿用原键，不同参数复用返回 REQ05。GET /api/me/receipts/{key} 只能查自己的回执，查不到时应先核对原业务。

JSON 响应包含 code、message、data、errors。成功码为 OK，错误定义见 [errors.py](../app/common/errors.py)。AUTH01 需重新登录，AUTH03 表示权限不足，REV01 表示版本已更新，REV02 要重新核对预览。预览绑定用户和业务快照，10 分钟失效。SYS02 表示结果未确认，应重查再操作。Excel 下载返回二进制内容。

## 共用入口

- /register 注册学生或活动管理员，POST /api/auth/register 接收身份、编号、资料和密码。/recover 提供演示验证码和人工恢复两条路径。/choose 仅供已有双身份的账号切换。
- GET / 按身份跳转。GET、POST /login 读取或提交账号密码，POST /logout 退出。学生进入 /home，管理员进入 /admin。
- GET /me/profile 或 /admin/profile 查看个人中心。PATCH /api/me/profile 携带 version 更新资料，修改登录标识需当前密码。PATCH /api/me/preferences 保存可选提醒。GET、POST、DELETE /api/me/avatar 读取、上传、移除头像。
- POST /api/me/password 修改密码。临时口令有效期为 24 小时，首次登录须设置新密码，修改完成后重新登录。常规改密还需提供当前密码。
- GET /api/me/messages 获取本人收件箱，GET /api/me/messages/{id} 查看消息，POST 其 /read 标记已读。POST /api/me/messages/read-all 携带 through_id 和可选 kind，仅处理已展示范围内的消息。

## 学生

活动中心 /activities 及详情 /activities/{id}，我的活动 /me/registrations，我的积分 /me/points，消息中心 /me/messages。以下操作以 /api/activities/{id} 为前缀。

- POST /registration-preview 获取 conflicts 和 preview_token。POST /registrations 提交预览凭证，重叠时还需 confirmed=true。时间首尾相接不冲突。
- POST /registrations/{rid}/withdraw 按报名批次退出。退出后名额释放，重新报名使用新编号。调整影响下的特殊退出权只属于原有效批次。
- POST /waitlist 排队，GET /waitlist/me 看状态，POST /waitlist/{wid}/confirm 或 /leave 确认或离开。候补按序留位，确认时限取 15 分钟与报名截止时间中更早的一个。
- POST /checkins 接收六位数字字符串 checkin_code，保留前导零。本人签到和补签共用一条记录。
- GET /cover 读取有权查看的活动封面。草稿只对创建者可见。

## 管理员

工作台 /admin。活动管理 /admin/activities 下有 /new、/{id} 和 /{id}/edit。POST /api/admin/activities/preview 核对安排及影响人数，POST /admin/activities 或 /admin/activities/{id} 以表单提交。以下接口以 /api/admin/activities/{id} 为前缀，默认由当前负责人操作，协作者只可办理授权任务。

- DELETE 当前资源仅删除草稿。POST /cancel-preview、/cancel 预览和取消活动，保留参与记录并通知有效报名者。
- GET /attendance 查看名单，full_screen=1 排除成员信息。GET /code 在签到截止前返回本场码。POST /checkins 携带 registration_id、reason 人工补签。
- GET /settlement 返回人数、分值、成员、合计及待确认凭证。POST /settlement 提交 preview_token 后在写事务内复核，落账并通知。零人时仅完成结算。结算后重复请求不会再次入账。
- POST /export-preview 和 /export 分别预览及下载，type 取 roster 或 points。名单可带 state、q。历史积分按 /api/admin/settlements/export-preview 和 /export 导出，可带 activity_id、from_date、to_date。

签到管理 /admin/attendance，通知管理 /admin/notices，积分管理 /admin/settlements，学生管理 /admin/students。活动通知和校园公告分别按活动归属和 campus_publish 授权决定范围。POST /api/admin/notices/preview 核对接收快照，POST /api/admin/notices 发送，GET /api/admin/notices/{id} 核对记录。

学生管理按 student_manage 或学院范围授权。/api/admin/students 支持 POST 建档，下级 /{id} 支持 GET、PATCH。POST /{id}/status-preview、/{id}/status、/{id}/reset-password 分别核对影响、切换状态和重置密码。GET /template 下载模板，POST /import-preview、/import 两步导入同一份工作簿。

## V3.1 业务衔接

- 通知管理支持活动、学院与全校范围。/api/admin/notices 下的 /audience 计算受众，/drafts 存稿，/{id}/remind 与 /{id}/withdraw 处理提醒和撤回。定时发送重新核对收件人和授权，范围改变转待复核。
- /me/tickets 汇总个人申请，/admin/reviews 处理有权办理的工单。待审、待补充的补签单都会阻止结算。活动结束满 24 小时后才能结算。积分申诉窗口为相应到账或结算后的 7 天，差额另记流水。
- /admin/units 维护组织，/admin/admins 管理授权。/admin/statistics 按授权范围统计，/admin/settings 管理学期、演示收件箱及异常任务。运行时路由可通过 `python -m flask --app app:create_app routes` 查询。
- 使用请求回执的操作按原键查询。登录、注册、找回和部分资料设置由独立校验规则保护，不保证所有写请求都能从回执接口查询。

## 数据约束

北京时间按开始时刻包含、结束时刻排除计算。有效报名以 withdrawn_at 为空判断，活动取消后保留历史。数据库以部分唯一索引防止重复占位，以签到记录和积分记录的唯一外键防止重复入账。[schema.sql](../database/schema.sql) 是迁移起点。[v3.sql](../database/v3.sql) 增补旧表，模块由 [migrations.py](../app/migrations.py) 按顺序安装。credit_ledger 将历史签到积分与调整合并查询。

单次请求上限 6 MiB，非 multipart 请求上限 128 KiB，头像及封面仅接收 JPEG、PNG，文件最多 5,000,000 字节。学生导入 xlsx 上限 2 MiB、500 条。图片归属和数据库均按运行环境隔离。

## 验收修订

- 同一来源与规范化账号在 15 分钟内连续登录失败 5 次，第五次返回 AUTH02，限流期间返回 AUTH08。提示给出第五次失败后满 15 分钟的北京时间，业务错误字段为 errors.retry_at。受限重试不延长锁定，到点即可重新登录。
- 学院、专业、年级、班级按所属关系联动。组织资料不授予管理权限。只有新建演示库会初始化演示授权，旧库升级保留原权限。
- 通知范围变化后重新计算人数。发送时重核名单，即使人数相同也要复核成员变化。补签和申诉允许授权上级主动认领，原经办人不能沿用旧页审批。系统设置权限本身不赋予认领权。

## 查询范围和访问入口

- POST /api/auth/register/check 分步预检，POST /api/auth/register 在落库时复核唯一性。密码 8～64 位，8～14 位满足四类中三类，长短语也要经过常见弱密码与个人标识检查。修改登录标识或密码后，相关旧凭据失效。
- 管理员所属单位用 unit_type 区分 college 与 department，名称存于 department。报名组织存入 registration_snapshots，存量信息注明 migration 或 first_profile。后续资料变化不覆盖已知归属。
- GET /me/points 默认显示全部，status 取 all、credited、pending、adjustment 或 uncredited，q 按活动名查询。period 支持 term、1m 和 3m，自定义日期可留空。待到账不计入实际余额。
- GET /admin/messages 查看管理员收件，/admin/notices 管理发件。GET /admin/reviews?tab=mine 与工作台共用待办口径。GET /admin/settlements?status=pending 的 gate 可选 ready、blocked、waiting。已结算的导出按所选批次归集后续调整。
- 演示和自动化测试分别监听 127.0.0.1 的 5000 和 5001 端口。配置校验拒绝非回环地址。

## 桌面端跨模块约束

- POST /api/admin/units/{id}/map 按来源名称、类型及祖先层级定位人员。学院映射同时更新学生的 college 与 unit_type 为 college 的管理员的 department。双身份匹配多列时 count 和 version 只增加一次。关联人员未迁移时直接改名或停用返回 REV01。
- 撤权或授权过期后重新检查经办资格。失效的权限及恢复工单认领会释放，保留状态，记录 release 事件并递增版本。待办及超时通知只发送给当前可办理人。旧版本请求返回 REV01，刷新后按新版本认领。
- 有普通空位时，报名预览绑定本人可用留位。确认成功在同一事务内关联报名与候补，计数只占一席。留位到期导致预览失效返回 REV02。仅余留位时仍需通过递补确认，普通报名返回 REG03。
- 活动列表与详情按本人、本活动汇总净额。有调整时展示已调整和当前净额，详情使用最近调整时间。个人积分明细保留每笔原发与差额。
