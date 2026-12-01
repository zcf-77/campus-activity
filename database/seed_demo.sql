-- 以首次创建演示库的北京时间为基准，分别准备报名、签到、结算和历史查询。
CREATE TEMP TABLE scenes AS
WITH plan(id,title,location,days,capacity,points,code) AS (VALUES
 (1,'校园志愿服务培训','教学楼 A101',2,30,2,'021486'),
 (2,'校园音乐分享会','大学生活动中心',4,60,1,'381254'),
 (3,'校园植物观察工作坊','生物楼实验室',6,20,2,'960350'),
 (4,'大学生职业规划讲座','学术报告厅',10,80,1,'182507'),
 (5,'校园摄影交流会','艺术楼 B203',-7,25,2,'470352'),
 (6,'图书馆志愿服务','图书馆一楼',-12,15,3,'513840'),
 (7,'志愿服务现场签到','教学楼 A101',0,30,2,'021486'),
 (8,'志愿服务结算演练','教学楼 A101',-1,30,2,'027238'))
SELECT *,datetime('now','+8 hours','start of day',days||' days') AS day FROM plan;

INSERT INTO activities(id,owner_id,title,location,description,capacity,points,reg_start,
 reg_end,start_at,end_at,checkin_start,checkin_end,checkin_code,status)
SELECT id,1,title,location,
 CASE id WHEN 1 THEN '学习志愿服务礼仪与现场协作，通过分组演练熟悉校园服务流程。'
 WHEN 2 THEN '现场分享原创音乐与编曲经验。' WHEN 3 THEN '跟随老师辨认校园植物，记录叶片与花形。'
 WHEN 4 THEN '了解行业岗位要求，制定个人职业计划。' WHEN 5 THEN '分享校园摄影作品与构图技巧。'
 WHEN 6 THEN '协助图书分类、上架和阅览区整理。' ELSE '志愿服务实践与现场协作。' END,
 capacity,points,datetime(day,'-7 days'),
 datetime(day,CASE WHEN id=7 THEN '0 hours' ELSE '+14 hours' END),
 datetime(day,CASE WHEN id=7 THEN '0 hours' ELSE '+14 hours' END),
 datetime(day,CASE WHEN id=7 THEN '+24 hours' ELSE '+16 hours' END),
 datetime(day,CASE WHEN id=7 THEN '0 hours' ELSE '+14 hours' END),
 CASE WHEN id=7 THEN datetime(day,'+24 hours') ELSE datetime(day,'+14 hours','+30 minutes') END,
 code,'published' FROM scenes;

INSERT INTO activities(owner_id,title) VALUES(1,'校园读书会');
INSERT INTO registrations(activity_id,student_id,registered_at)
SELECT a.id,u.id,datetime(a.reg_start,'+1 hour',u.id||' minutes')
FROM activities a JOIN users u ON u.role='student'
WHERE (a.id=1 AND u.id BETWEEN 4 AND 21) OR (a.id=3 AND u.id BETWEEN 4 AND 23)
 OR (a.id IN (5,6,7,8) AND u.id<=a.capacity+2)
ORDER BY a.id,u.id;
INSERT INTO checkins(registration_id,checked_at)
SELECT r.id,datetime(a.start_at,(r.student_id-2)||' minutes')
FROM registrations r JOIN activities a ON r.activity_id=a.id
WHERE a.id IN (5,6) OR (a.id=8 AND r.student_id<=30);
UPDATE activities SET status='settled',settled_at=datetime(end_at,'+10 minutes') WHERE id IN (5,6);
INSERT INTO point_records(checkin_id,amount,credited_at)
SELECT c.id,a.points,a.settled_at FROM checkins c JOIN registrations r ON c.registration_id=r.id
JOIN activities a ON a.id=r.activity_id WHERE a.status='settled';
