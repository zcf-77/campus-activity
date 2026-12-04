# 首版接口与数据约束

所有写请求先验证会话及请求令牌。登录页由服务端提供匿名令牌。表单传 csrf_token，JSON 请求传 X-CSRF-Token。页面只信任服务端确认的身份、角色与资源归属。

## 页面和表单

| 编号 | 方法与路径 | 行为 |
|---|---|---|
| P01 | GET / | 按角色跳转 |
| P02、A01 | GET、POST /login | 登录页或提交 account、password |
| A02 | POST /logout | 退出登录 |
| P03 | GET /activities | status 取 all 或 open |
| P04 | GET /activities/{id} | from 取 list、registrations、points，来自列表可保留 status |
| P05 | GET /me/registrations | 本人的报名和签到 |
| P06 | GET /me/points | 从已入账流水累计 |
| P07、A03 | GET、POST /admin/activities | 管理员本人活动或新建活动 |
| P08 | GET /admin/activities/new | 空表单 |
| P09 | GET /admin/activities/{id}/edit | 本人草稿回填 |
| P10、A04 | GET、POST /admin/activities/{id} | 本人名单分页或保存本人草稿 |

A03、A04 使用 action=save 或 publish，接受 title、location、description、capacity、points、reg_start、reg_end、start_at、end_at、checkin_start 和 checkin_end。表单时间精确到分钟，入库补齐秒。保存返回 303，重读页面不会重新写入。提交结果不明时先核对管理列表或原活动详情。

P07 可用 status=all、draft、published、settled。P10 用 page 从 1 开始，每页 20 行，按报名时间、编号升序。管理员只能看本人名单。学生只能查看公开活动及本人记录。

## 局部请求

| 编号 | 方法与路径 | 输入及成功结果 |
|---|---|---|
| J01 | POST /api/activities/{id}/registrations | 空对象，返回首次凭证和当前余量 |
| J02 | POST /api/activities/{id}/checkins | checkin_code 六位数字字符串，返回首次签到时间 |
| J03 | GET /api/admin/activities/{id}/code | 已发布且活动未结束时返回本场码及签到窗口。管理页面在签到截止时提前关闭展示入口 |
| J04 | GET /api/admin/activities/{id}/settlement | 返回预览或已发放结果 |
| J05 | POST /api/admin/activities/{id}/settlement | 空对象，确认并返回本次结算 |

局部结果包含 code、message、data、errors。失败时 data 为 null，字段提示按名称索引。完整状态及提示见 [错误码清单](../app/common/errors.py)。每次请求的 X-Request-ID 用于定位异常。

报名与签到首次成功返回 201，重复提交返回 200 和原凭证。签到记录按报名唯一，积分流水按签到唯一。结果不明时先查询本人的活动详情。

预览不写库。确认时在单一写事务中重新校验归属、状态、时间和有效签到名单。零人仍写结算时间。SET03 表示已确认回滚，可重新预览。SYS02 表示结果无法确认，先读 J04。重复确认不重复入账。
