# V2.0 页面、接口与数据约束

## 请求规则

浏览器使用同源 Cookie 登录。表单提交 csrf_token，JSON 和上传请求带 X-CSRF-Token。修改资料、报名、签到、发布、发通知、结算等写请求需 Idempotency-Key，普通表单使用 request_key。同一操作重试沿用原键，不同参数复用返回 REQ05。GET /api/me/receipts/{key} 只能查自己的回执，查不到时应先核对原业务。

JSON 响应包含 code、message、data、errors。成功码为 OK，错误定义见 [errors.py](../app/common/errors.py)。AUTH01 需重新登录，AUTH03 表示权限不足，REV01 表示版本已更新，REV02 要重新核对预览。预览绑定用户和业务快照，10 分钟失效。SYS02 表示结果未确认，应重查再操作。Excel 下载返回二进制内容。

## 共用入口

- GET / 按身份跳转。GET、POST /login 读取或提交账号密码，POST /logout 退出。学生进入 /home，管理员进入 /admin。
- GET /me/profile 查看个人中心。PATCH /api/me/profile 提交 version 及联系方式或管理员时间提醒偏好。GET、POST、DELETE /api/me/avatar 读取、上传、移除头像。
- POST /api/me/password 修改密码。临时口令有效期为 24 小时，首次登录须设置新密码，修改完成后重新登录。常规改密还需提供当前密码。
- GET /api/me/messages 获取本人收件箱，GET /api/me/messages/{id} 查看消息，POST 其 /read 标记已读。POST /api/me/messages/read-all 携带 through_id，仅处理已展示范围内的消息。

## 学生

活动中心 /activities 及详情 /activities/{id}，我的活动 /me/registrations，我的积分 /me/points，消息中心 /me/messages。以下操作以 /api/activities/{id} 为前缀。

- POST /registration-preview 获取 conflicts 和 preview_token。POST /registrations 提交预览凭证，重叠时还需 confirmed=true。时间首尾相接不冲突。
- POST /registrations/{rid}/withdraw 按报名批次退出。退出后名额释放，重新报名使用新编号。调整影响下的特殊退出权只属于原有效批次。
- POST /checkins 接收六位数字字符串 checkin_code，保留前导零。本人签到和补签共用一条记录。
- GET /cover 读取有权查看的活动封面。草稿只对创建者可见。

## 管理员

工作台 /admin。活动管理 /admin/activities 下有 /new、/{id} 和 /{id}/edit。POST /api/admin/activities/preview 核对安排及影响人数，POST /admin/activities 或 /admin/activities/{id} 以表单提交。以下接口以 /api/admin/activities/{id} 为前缀，限创建者。

- DELETE 当前资源仅删除草稿。POST /cancel-preview、/cancel 预览和取消活动，保留参与记录并通知有效报名者。
- GET /attendance 查看名单，full_screen=1 排除成员信息。GET /code 在签到截止前返回本场码。POST /checkins 携带 registration_id、reason 人工补签。
- GET /settlement 返回人数、分值、成员、合计及待确认凭证。POST /settlement 提交 preview_token 后在写事务内复核，落账并通知。零人时仅完成结算。结算后重复请求不会再次入账。
- POST /export-preview 和 /export 分别预览及下载，type 取 roster 或 points。名单可带 state、q。历史积分按 /api/admin/settlements/export-preview 和 /export 导出，可带 activity_id、from_date、to_date。

签到管理 /admin/attendance，通知管理 /admin/notices，积分管理 /admin/settlements，学生管理 /admin/students。活动通知和校园公告分别按活动归属和 campus_publish 授权决定范围。POST /api/admin/notices/preview 核对接收快照，POST /api/admin/notices 发送，GET /api/admin/notices/{id} 核对记录。

学生管理要求 student_manage 授权。/api/admin/students 支持 POST 建档，下级 /{id} 支持 GET、PATCH。POST /{id}/status-preview、/{id}/status、/{id}/reset-password 分别核对影响、切换状态和重置密码。GET /template 下载模板，POST /import-preview、/import 两步导入同一份工作簿。

## 数据约束

北京时间按开始时刻包含、结束时刻排除计算。有效报名以 withdrawn_at 为空判断，活动取消后保留历史。数据库以部分唯一索引防止重复占位，以签到记录和积分记录的唯一外键防止重复入账。完整定义见 [schema.sql](../database/schema.sql)。

单次请求上限 6 MiB，非 multipart 请求上限 128 KiB，头像及封面仅接收 JPEG、PNG，文件最多 5,000,000 字节。学生导入 xlsx 上限 2 MiB、500 条。图片归属和数据库均按运行环境隔离。
