-- 教师端展示数据：人工智能通识教学班（教学班 ID 1）
-- 目标：32 名学生、40 道生成题、17 条错答、一份可直接展示的班级分析。
-- 题目主题对齐「立心之约·中学生人工智能微课」十讲，知识点 id 1001-1014。
-- 只维护 showcase-20260715-* 前缀数据，可重复执行，不删除其他历史数据。

START TRANSACTION;

SET @teaching_class_id := 1;
SET @teacher_id := 1;
SET @admin_class_id := 3;

DELETE FROM `seclab_profile`.`teacher_typical_question`
WHERE `generated_question_id` LIKE 'showcase-20260715-%';

DELETE FROM `seclab_profile`.`question_knowledge_point`
WHERE `generated_question_id` LIKE 'showcase-20260715-%';

DELETE FROM `seclab_profile`.`generated_question_attempt`
WHERE `attempt_id` LIKE 'showcase-20260715-%';

DELETE FROM `seclab_profile`.`generated_question`
WHERE `generated_question_id` LIKE 'showcase-20260715-%';

DELETE FROM `seclab_profile`.`learning_event`
WHERE `event_id` LIKE 'showcase-20260715-%';

DELETE FROM `seclab_profile`.`training_session`
WHERE `training_session_id` LIKE 'showcase-20260715-%';

DELETE tsa
FROM `seclab_profile`.`teacher_student_analysis` tsa
INNER JOIN `userservice`.`user` u ON u.`user_id` = tsa.`student_id`
WHERE tsa.`teaching_class_id` = @teaching_class_id
  AND u.`user_student_number` BETWEEN '202321040501' AND '202321040532';

DELETE tcs
FROM `userservice`.`teaching_class_student` tcs
INNER JOIN `userservice`.`user` u ON u.`user_id` = tcs.`student_id`
WHERE tcs.`teaching_class_id` = @teaching_class_id
  AND u.`user_student_number` BETWEEN '202321040501' AND '202321040532';

DELETE FROM `userservice`.`user`
WHERE `user_student_number` BETWEEN '202321040501' AND '202321040532';

INSERT INTO `userservice`.`user` (
  `user_student_number`, `user_password`, `user_name`, `user_gender`,
  `user_academy`, `user_email`, `class_id_class_id`,
  `is_admin`, `user_role`, `is_deleted`
) VALUES
  ('202321040501', 'e10adc3949ba59abbe56e057f20f883e', '陈宇航', 1, '网络空间安全学院', '202321040501@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040502', 'e10adc3949ba59abbe56e057f20f883e', '周雨桐', 0, '网络空间安全学院', '202321040502@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040503', 'e10adc3949ba59abbe56e057f20f883e', '王子睿', 1, '网络空间安全学院', '202321040503@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040504', 'e10adc3949ba59abbe56e057f20f883e', '林佳宁', 0, '网络空间安全学院', '202321040504@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040505', 'e10adc3949ba59abbe56e057f20f883e', '张博文', 1, '网络空间安全学院', '202321040505@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040506', 'e10adc3949ba59abbe56e057f20f883e', '吴思琪', 0, '网络空间安全学院', '202321040506@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040507', 'e10adc3949ba59abbe56e057f20f883e', '郑凯', 1, '网络空间安全学院', '202321040507@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040508', 'e10adc3949ba59abbe56e057f20f883e', '赵欣怡', 0, '网络空间安全学院', '202321040508@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040509', 'e10adc3949ba59abbe56e057f20f883e', '刘子涵', 0, '网络空间安全学院', '202321040509@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040510', 'e10adc3949ba59abbe56e057f20f883e', '孙浩然', 1, '网络空间安全学院', '202321040510@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040511', 'e10adc3949ba59abbe56e057f20f883e', '李沐阳', 1, '网络空间安全学院', '202321040511@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040512', 'e10adc3949ba59abbe56e057f20f883e', '黄诗涵', 0, '网络空间安全学院', '202321040512@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040513', 'e10adc3949ba59abbe56e057f20f883e', '徐嘉诚', 1, '网络空间安全学院', '202321040513@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040514', 'e10adc3949ba59abbe56e057f20f883e', '何雨欣', 0, '网络空间安全学院', '202321040514@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040515', 'e10adc3949ba59abbe56e057f20f883e', '高梓轩', 1, '网络空间安全学院', '202321040515@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040516', 'e10adc3949ba59abbe56e057f20f883e', '罗梦琪', 0, '网络空间安全学院', '202321040516@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040517', 'e10adc3949ba59abbe56e057f20f883e', '唐俊杰', 1, '网络空间安全学院', '202321040517@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040518', 'e10adc3949ba59abbe56e057f20f883e', '梁若曦', 0, '网络空间安全学院', '202321040518@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040519', 'e10adc3949ba59abbe56e057f20f883e', '宋承泽', 1, '网络空间安全学院', '202321040519@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040520', 'e10adc3949ba59abbe56e057f20f883e', '马依诺', 0, '网络空间安全学院', '202321040520@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040521', 'e10adc3949ba59abbe56e057f20f883e', '胡俊熙', 1, '网络空间安全学院', '202321040521@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040522', 'e10adc3949ba59abbe56e057f20f883e', '郭语彤', 0, '网络空间安全学院', '202321040522@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040523', 'e10adc3949ba59abbe56e057f20f883e', '袁浩宇', 1, '网络空间安全学院', '202321040523@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040524', 'e10adc3949ba59abbe56e057f20f883e', '邓婉清', 0, '网络空间安全学院', '202321040524@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040525', 'e10adc3949ba59abbe56e057f20f883e', '许泽宇', 1, '网络空间安全学院', '202321040525@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040526', 'e10adc3949ba59abbe56e057f20f883e', '曹心怡', 0, '网络空间安全学院', '202321040526@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040527', 'e10adc3949ba59abbe56e057f20f883e', '彭奕辰', 1, '网络空间安全学院', '202321040527@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040528', 'e10adc3949ba59abbe56e057f20f883e', '曾可欣', 0, '网络空间安全学院', '202321040528@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040529', 'e10adc3949ba59abbe56e057f20f883e', '萧景程', 1, '网络空间安全学院', '202321040529@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040530', 'e10adc3949ba59abbe56e057f20f883e', '程悦然', 0, '网络空间安全学院', '202321040530@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040531', 'e10adc3949ba59abbe56e057f20f883e', '沈嘉乐', 1, '网络空间安全学院', '202321040531@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0),
  ('202321040532', 'e10adc3949ba59abbe56e057f20f883e', '杜若彤', 0, '网络空间安全学院', '202321040532@stu.seclab.edu.cn', @admin_class_id, b'0', 'STUDENT', 0)
ON DUPLICATE KEY UPDATE
  `user_name` = VALUES(`user_name`),
  `user_gender` = VALUES(`user_gender`),
  `user_academy` = VALUES(`user_academy`),
  `user_email` = VALUES(`user_email`),
  `class_id_class_id` = VALUES(`class_id_class_id`),
  `is_admin` = b'0',
  `user_role` = 'STUDENT',
  `is_deleted` = 0;

INSERT INTO `userservice`.`teaching_class_student`
  (`teaching_class_id`, `student_id`, `source`, `joined_at`)
SELECT @teaching_class_id, u.`user_id`, 'EXCEL_IMPORT', NOW(6) - INTERVAL 30 DAY
FROM `userservice`.`user` u
WHERE u.`user_student_number` BETWEEN '202321040501' AND '202321040532'
ON DUPLICATE KEY UPDATE `source` = VALUES(`source`), `joined_at` = VALUES(`joined_at`);

DELETE FROM `userservice`.`teaching_class_course`
WHERE `teaching_class_id` = @teaching_class_id;

INSERT INTO `userservice`.`teaching_class_course`
  (`teaching_class_id`, `course_id`, `teaching_order`, `planned_start_date`, `planned_end_date`, `created_at`, `updated_at`)
VALUES
  (@teaching_class_id, 12, 1, '2026-09-07', '2026-09-18', NOW(6), NOW(6)),
  (@teaching_class_id, 1, 2, '2026-09-21', '2026-10-09', NOW(6), NOW(6)),
  (@teaching_class_id, 2, 3, '2026-10-12', '2026-10-23', NOW(6), NOW(6)),
  (@teaching_class_id, 10, 4, '2026-10-26', '2026-11-06', NOW(6), NOW(6)),
  (@teaching_class_id, 5, 5, '2026-11-09', '2026-11-20', NOW(6), NOW(6)),
  (@teaching_class_id, 6, 6, '2026-11-23', '2026-12-04', NOW(6), NOW(6)),
  (@teaching_class_id, 7, 7, '2026-12-07', '2026-12-18', NOW(6), NOW(6)),
  (@teaching_class_id, 8, 8, '2026-12-21', '2027-01-08', NOW(6), NOW(6));

DROP TEMPORARY TABLE IF EXISTS `showcase_students`;
CREATE TEMPORARY TABLE `showcase_students` AS
SELECT
  ROW_NUMBER() OVER (ORDER BY u.`user_student_number`) AS `seq`,
  u.`user_id`,
  u.`user_student_number`
FROM `userservice`.`user` u
WHERE u.`user_student_number` BETWEEN '202321040501' AND '202321040532';

DROP TEMPORARY TABLE IF EXISTS `showcase_question_templates`;
CREATE TEMPORARY TABLE `showcase_question_templates` (
  `seq` INT PRIMARY KEY,
  `knowledge_point_id` BIGINT NOT NULL,
  `module_id` BIGINT NULL,
  `task_id` BIGINT NULL,
  `difficulty` VARCHAR(32) NOT NULL,
  `title` VARCHAR(255) NOT NULL,
  `stem` TEXT NOT NULL,
  `reference_answer` TEXT NOT NULL,
  `explanation` TEXT NOT NULL
);

INSERT INTO `showcase_question_templates` VALUES
  (1, 1001, NULL, NULL, 'easy', '通用智能体的能力构成', '通用智能体通常需要哪几类能力协同工作？请分别说明它们的作用。', '需要感知、认知、决策、行为四类能力：感知获取信息，认知理解判断，决策选择方案，行为执行动作，四者协同才能完成完整任务。', '四类能力缺一不可，单靠其中一种无法应对真实环境的复杂需求。'),
  (2, 1002, NULL, NULL, 'easy', '人工智能的现状与战略', '为什么通用人工智能研究强调“为机器立心”，而不只是提升算力？', '通用智能体不仅要感知世界，还需要理解、判断与价值取向等认知层面的能力，这样才能做出符合人类价值的选择。', '只堆算力解决的是计算问题，而通用智能要求机器具备认知与价值层面的能力。'),
  (3, 1003, NULL, NULL, 'easy', '视觉快系统任务辨析', '图像分类和目标检测属于哪一类视觉任务？为什么？', '属于快系统任务，依靠经验快速判断，不需要显式的复杂推理过程。', '视觉任务分快慢两类：快系统接近直觉判断，慢系统需要逐步推理。'),
  (4, 1004, NULL, NULL, 'medium', '视觉慢系统的推理特点', '三维重建和视觉推理为什么被归为视觉慢系统任务？', '因为它们需要从二维信息恢复结构、逐步推断场景关系，计算过程更复杂，无法靠一次直觉判断完成。', '慢系统强调推理链条，与快系统的经验式判断形成对比。'),
  (5, 1005, NULL, NULL, 'medium', '语义歧义的消解', '机器理解自然语言时，为什么必须结合上下文才能消解歧义？', '同一个词或句子在不同语境下含义不同，只有结合上下文与常识才能判断具体所指。', '歧义是自然语言处理的核心难点，语境是消歧的关键依据。'),
  (6, 1006, NULL, NULL, 'medium', '大语言模型的能力边界', '大语言模型能流畅对话，为什么仍可能出现事实性错误？', '模型依据训练语料中的统计规律生成文本，并不真正校验事实，遇到知识盲区就可能编造内容。', '流畅表达不等于事实正确，使用时需要核对来源。'),
  (7, 1008, NULL, NULL, 'medium', '回归与分类的区别', '回归任务和分类任务的区别是什么？请各举一个例子。', '回归预测连续数值，如根据身高体重预测具体数值；分类预测离散类别，如判断图片是猫还是狗。', '区别在于输出空间的连续性，而不是输入数据的形态。'),
  (8, 1009, NULL, NULL, 'hard', '相关性不等于因果', '为什么“两个变量同时变化”不能直接说明存在因果关系？请举例说明。', '同时变化只说明相关，可能存在共同原因或巧合；例如公鸡打鸣与太阳升起相关，但打鸣并不引起日出。', '因果需要排除共同原因、验证干预效果，不能只看相关性。');

INSERT INTO `seclab_profile`.`training_session` (
  `training_session_id`, `user_id`, `class_id`, `course_id`, `source_type`,
  `diagnose_result_json`, `training_context_json`, `created_at`
)
SELECT
  CONCAT('showcase-20260715-ts-', s.`user_student_number`),
  s.`user_id`, @teaching_class_id,
  CASE WHEN MOD(s.`seq`, 2) = 0 THEN 2 ELSE 1 END,
  'personalized_training',
  JSON_OBJECT('weakKnowledgePoints', JSON_ARRAY(1001 + MOD(s.`seq` - 1, 14))),
  JSON_OBJECT('source', 'student_profile', 'teachingClassId', @teaching_class_id),
  NOW(6) - INTERVAL (33 - s.`seq`) HOUR
FROM `showcase_students` s;

INSERT INTO `seclab_profile`.`generated_question` (
  `generated_question_id`, `question_numeric_id`, `training_session_id`, `question_type`,
  `knowledge_point_id`, `module_id`, `task_id`, `difficulty`, `title`, `stem`,
  `options_json`, `standard_answer`, `reference_answer`, `explanation`,
  `source_model`, `raw_ai_json`, `created_at`
)
SELECT
  CONCAT('showcase-20260715-q-', LPAD(s.`seq`, 2, '0')),
  88000000 + s.`seq`,
  CONCAT('showcase-20260715-ts-', s.`user_student_number`),
  'short_answer', t.`knowledge_point_id`, t.`module_id`, t.`task_id`, t.`difficulty`,
  t.`title`, t.`stem`, NULL, NULL, t.`reference_answer`, t.`explanation`,
  'dify', JSON_OBJECT('generationReason', '根据该生最近一次实验中的具体错误生成'),
  NOW(6) - INTERVAL (41 - s.`seq`) HOUR
FROM `showcase_students` s
INNER JOIN `showcase_question_templates` t ON t.`seq` = MOD(s.`seq` - 1, 8) + 1;

INSERT INTO `seclab_profile`.`generated_question` (
  `generated_question_id`, `question_numeric_id`, `training_session_id`, `question_type`,
  `knowledge_point_id`, `module_id`, `task_id`, `difficulty`, `title`, `stem`,
  `options_json`, `standard_answer`, `reference_answer`, `explanation`,
  `source_model`, `raw_ai_json`, `created_at`
)
SELECT
  CONCAT('showcase-20260715-q-', LPAD(32 + s.`seq`, 2, '0')),
  88000032 + s.`seq`,
  CONCAT('showcase-20260715-ts-', s.`user_student_number`),
  'short_answer', t.`knowledge_point_id`, t.`module_id`, t.`task_id`, t.`difficulty`,
  CONCAT(t.`title`, '（巩固）'), CONCAT('结合一次实验现象说明：', t.`stem`),
  NULL, NULL, t.`reference_answer`, t.`explanation`,
  'dify', JSON_OBJECT('generationReason', '针对首次作答暴露的问题生成巩固题'),
  NOW(6) - INTERVAL (9 - s.`seq`) HOUR
FROM `showcase_students` s
INNER JOIN `showcase_question_templates` t ON t.`seq` = MOD(s.`seq` + 2, 8) + 1
WHERE s.`seq` <= 8;

INSERT INTO `seclab_profile`.`generated_question_attempt` (
  `attempt_id`, `training_session_id`, `generated_question_id`, `user_id`,
  `answer_json`, `is_correct`, `score`, `cost_time`, `submitted_at`
)
SELECT
  REPLACE(gq.`generated_question_id`, '-q-', '-attempt-'),
  gq.`training_session_id`, gq.`generated_question_id`, ts.`user_id`,
  JSON_QUOTE(CASE WHEN gq.`question_numeric_id` <= 88000017
    THEN '只写出了部分步骤，缺少验证依据。'
    ELSE gq.`reference_answer` END),
  CASE WHEN gq.`question_numeric_id` <= 88000017 THEN 0 ELSE 1 END,
  CASE WHEN gq.`question_numeric_id` <= 88000017
    THEN 52 + MOD(gq.`question_numeric_id`, 17)
    ELSE 88 + MOD(gq.`question_numeric_id`, 12) END,
  45 + MOD(gq.`question_numeric_id`, 160),
  gq.`created_at` + INTERVAL 20 MINUTE
FROM `seclab_profile`.`generated_question` gq
INNER JOIN `seclab_profile`.`training_session` ts
  ON ts.`training_session_id` = gq.`training_session_id`
WHERE gq.`generated_question_id` LIKE 'showcase-20260715-q-%';

INSERT INTO `seclab_profile`.`learning_event` (
  `event_id`, `user_id`, `class_id`, `course_id`, `module_id`, `task_id`,
  `event_type`, `event_time`, `payload_json`, `source`
)
SELECT
  CONCAT('showcase-20260715-event-lab-', LPAD(s.`seq`, 2, '0')),
  s.`user_id`, @teaching_class_id, CASE WHEN MOD(s.`seq`, 2) = 0 THEN 2 ELSE 1 END,
  MOD(s.`seq` - 1, 5) + 1, 1, 'LAB_COMPLETE',
  NOW(6) - INTERVAL (34 - s.`seq`) HOUR,
  JSON_OBJECT('summary', '完成本周人工智能微课学习并提交练习结果'), 'student-web'
FROM `showcase_students` s;

INSERT INTO `seclab_profile`.`learning_event` (
  `event_id`, `user_id`, `class_id`, `course_id`, `module_id`, `task_id`,
  `event_type`, `event_time`, `payload_json`, `source`
)
SELECT
  CONCAT('showcase-20260715-event-review-', LPAD(s.`seq`, 2, '0')),
  s.`user_id`, @teaching_class_id, CASE WHEN MOD(s.`seq`, 2) = 0 THEN 2 ELSE 1 END,
  MOD(s.`seq` - 1, 5) + 1, 1,
  CASE WHEN MOD(s.`seq`, 3) = 0 THEN 'HINT_REQUEST' ELSE 'AI_INTERACTION' END,
  NOW(6) - INTERVAL (32 - s.`seq`) HOUR,
  JSON_OBJECT('summary', '根据练习错误请求针对性讲解并完成复盘'), 'student-web'
FROM `showcase_students` s;

INSERT INTO `seclab_profile`.`teacher_class_analysis` (
  `teaching_class_id`, `requested_by`, `analysis_status`, `data_cutoff_at`,
  `analysis_json`, `source_stats_json`, `last_attempt_at`,
  `last_error_message`, `generated_at`
) VALUES (
  @teaching_class_id, @teacher_id, 'READY', NOW(6),
  JSON_OBJECT(
    'overallComment', '本班对人工智能通识的基本概念已有初步认识，但在区分视觉任务的快慢系统、以及区分相关性与因果性这两个容易混淆的点上仍有明显共性问题。建议下一次课先用两道学生生成题作对比讲解，再安排一个短时的概念辨析练习。',
    'commonProblems', JSON_ARRAY(
      JSON_OBJECT(
        'title', '视觉任务快慢系统容易混淆',
        'studentCount', 11,
        'evidence', '11 名学生生成了相关题目，近期作答中有 9 次错误，主要把三维重建、视觉推理这类慢系统任务当成快系统任务。',
        'teacherAction', '课堂上并列展示图像分类与三维重建两个例子，让学生先判断属于快系统还是慢系统，再说明判断依据。',
        'questionIds', JSON_ARRAY('showcase-20260715-q-03', 'showcase-20260715-q-11')
      ),
      JSON_OBJECT(
        'title', '相关性与因果性辨析不到位',
        'studentCount', 8,
        'evidence', '8 名学生的生成题集中在相关与因果的区别，常见问题是把“两个变量同时变化”直接当作因果关系。',
        'teacherAction', '先给出公鸡打鸣与日出的经典例子，再让学生补充一个生活中“相关但非因果”的实例并说明理由。',
        'questionIds', JSON_ARRAY('showcase-20260715-q-08', 'showcase-20260715-q-16')
      )
    )
  ),
  JSON_OBJECT('studentCount', 32, 'generatedQuestionCount', 40, 'incorrectCount', 17),
  NOW(6), NULL, NOW(6)
)
ON DUPLICATE KEY UPDATE
  `requested_by` = VALUES(`requested_by`),
  `analysis_status` = 'READY',
  `data_cutoff_at` = VALUES(`data_cutoff_at`),
  `analysis_json` = VALUES(`analysis_json`),
  `source_stats_json` = VALUES(`source_stats_json`),
  `last_attempt_at` = VALUES(`last_attempt_at`),
  `last_error_message` = NULL,
  `generated_at` = VALUES(`generated_at`);

DROP TEMPORARY TABLE IF EXISTS `showcase_question_templates`;
DROP TEMPORARY TABLE IF EXISTS `showcase_students`;

COMMIT;
