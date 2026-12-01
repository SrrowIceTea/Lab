-- ============================================================
-- 课程元数据对齐「立心之约·中学生人工智能微课」十讲
--
-- 背景：此前只批量改过 course.course_name，description / tags / type
--       仍是网络安全时代的内容，导致个人中心的 AI 推荐与 AI 出题
--       全部回落到 SQL 注入 / XSS 这类旧主题。
--
-- 依据：ai-agent-service/video_transcripts.json 十讲真实字幕。
-- 影响：课程列表与详情页简介、个人画像推荐、AI 智能出题的知识单元。
-- 回滚：Lab/db-backup/course-before-ai-*.sql
-- ============================================================

UPDATE `course` SET
  `course_description` = '从通用人工智能的视角梳理 AI 的发展现状与战略布局：什么是通用智能体，感知、认知、决策、行为如何协同，以及人工智能研究为什么强调为机器立心。',
  `difficulty` = 1,
  `tags` = '["人工智能通识","通用人工智能","现状与趋势"]',
  `type` = '人工智能通识'
WHERE `id` = 1;

UPDATE `course` SET
  `course_description` = '沿着让计算机描述它所看到的东西这条主线，理解图像分类、目标检测、目标分割等快系统任务与三维重建、视觉推理等慢系统任务的区别，认识机器视觉的能力边界。',
  `difficulty` = 2,
  `tags` = '["计算机视觉","图像分类","三维视觉"]',
  `type` = '智能感知'
WHERE `id` = 2;

UPDATE `course` SET
  `course_name` = '第3讲 语言与机器的火花碰撞：自然语言处理',
  `course_description` = '从语言文字的沟通本质出发，理解机器处理自然语言的核心难点：歧义消解、语义理解与情感倾向判断，并结合机器翻译与对话系统认识大语言模型的能力边界。',
  `difficulty` = 2,
  `image_url` = NULL,
  `tags` = '["自然语言处理","语义理解","大语言模型"]',
  `type` = '语言智能'
WHERE `id` = 3;

UPDATE `course` SET
  `course_name` = '第4讲 认知科学与AI世界的邀约：认知推理',
  `course_description` = '借助婴幼儿的物理与社会常识实验，理解人类如何形成物体恒存、因果推断与意图理解等认知能力，并思考如何把这些常识与推理机制引入人工智能系统。',
  `difficulty` = 3,
  `tags` = '["认知推理","认知科学","常识推理"]',
  `type` = '认知智能'
WHERE `id` = 4;

UPDATE `course` SET
  `course_description` = '从学习即具有语义信息的高效传输这一视角切入，比较人类学习与机器学习的异同，梳理回归、分类、聚类、关系挖掘等统计学习任务，并辨析相关性与因果性的区别。',
  `difficulty` = 3,
  `tags` = '["机器学习","统计学习","因果推理"]',
  `type` = '机器学习'
WHERE `id` = 5;

UPDATE `course` SET
  `course_description` = '认识智能机器人如何感知与行动：编码器、惯性单元等传感器如何完成定位，构型空间如何用于避障与路径规划，以及机器人在真实环境中面临的工程挑战。',
  `difficulty` = 3,
  `tags` = '["智能机器人","定位与导航","路径规划"]',
  `type` = '智能机器人'
WHERE `id` = 6;

UPDATE `course` SET
  `course_description` = '用博弈论的视角理解多个智能体之间的协作与竞争：完全信息与不完全信息博弈、纳什均衡，以及需要推断他人想法的共同知识推理。',
  `difficulty` = 3,
  `tags` = '["多智能体","博弈论","协作与竞争"]',
  `type` = '多智能体'
WHERE `id` = 7;

UPDATE `course` SET
  `course_description` = '了解如何用三维重建与物理仿真构建机器生活的世界：从场景几何获取到数字人动作生成，仿真如何为智能体提供可交互、可重复的训练环境。',
  `difficulty` = 4,
  `tags` = '["仿真模拟","三维重建","数字人"]',
  `type` = '仿真与交叉'
WHERE `id` = 8;

INSERT IGNORE INTO `course`
  (`id`, `cost_time`, `course_description`, `difficulty`, `image_url`, `instructor`, `course_name`, `schedule`, `course_status`, `tags`, `type`)
VALUES
  (9, NULL, '从音乐的数学结构出发，探讨人工智能如何参与作曲、演奏与音乐理解，并思考音乐人工智能背后艺术与科学交叉的审美问题。', 3, NULL, '李伟', '第9讲 舞动科技的音符：人工智能音乐', NULL, 1, '["人工智能音乐","音乐生成","艺术与科技"]', '艺术与科技');

UPDATE `course` SET
  `course_description` = '回顾北京大学智能学科的建设历程与人才培养体系，理解人工智能作为一级学科的知识版图，以及从通识学习走向专业研究需要具备的能力。',
  `difficulty` = 2,
  `tags` = '["人工智能通识","学科建设","人才培养"]',
  `type` = '人工智能通识'
WHERE `id` = 10;

UPDATE `course` SET
  `course_description` = '综合运用十讲中的核心概念，围绕一个真实问题完成提出问题、设计方案、验证改进的实践任务，把对人工智能的理解转化为可解释的成果。',
  `difficulty` = 3,
  `tags` = '["综合实践","项目式学习","人工智能"]',
  `type` = '人工智能实践'
WHERE `id` = 12;
