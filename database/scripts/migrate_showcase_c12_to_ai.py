"""把教师端 showcase-c12-* 这套演示题从 Web 安全主题迁移为人工智能通识主题。

这套数据不是由 SQL 种子脚本创建的（仓库里没有对应脚本），所以单独用脚本就地改写：
1. 按旧知识点 id 映射到新知识点 id 与新的题干/答案/解析；
2. 答对的 attempt 同步替换为新的参考答案，答错的保留“步骤不完整”这类通用错答；
3. 清掉旧的教师课程分析缓存，后续由 run_course_analysis 重新生成。

用法：python Lab/database/scripts/migrate_showcase_c12_to_ai.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "seclab-backend" / "ai-agent-service"))

from config import MYSQL_HOST, MYSQL_PORT, MYSQL_PASSWORD, MYSQL_USER  # noqa: E402
import pymysql  # noqa: E402

TEMPLATES = {
    101: (
        1001,
        "通用智能体的能力构成",
        "通用智能体通常需要哪几类能力协同工作？请分别说明它们的作用。",
        "需要感知、认知、决策、行为四类能力：感知获取信息，认知理解判断，决策选择方案，行为执行动作，四者协同才能完成完整任务。",
        "四类能力缺一不可，单靠其中一种无法应对真实环境的复杂需求。",
    ),
    102: (
        1002,
        "人工智能的现状与战略",
        "为什么通用人工智能研究强调“为机器立心”，而不只是提升算力？",
        "通用智能体不仅要感知世界，还需要理解、判断与价值取向等认知层面的能力，这样才能做出符合人类价值的选择。",
        "只堆算力解决的是计算问题，而通用智能要求机器具备认知与价值层面的能力。",
    ),
    201: (
        1003,
        "视觉快系统任务辨析",
        "图像分类和目标检测属于哪一类视觉任务？为什么？",
        "属于快系统任务，依靠经验快速判断，不需要显式的复杂推理过程。",
        "视觉任务分快慢两类：快系统接近直觉判断，慢系统需要逐步推理。",
    ),
    301: (
        1004,
        "视觉慢系统的推理特点",
        "三维重建和视觉推理为什么被归为视觉慢系统任务？",
        "因为它们需要从二维信息恢复结构、逐步推断场景关系，计算过程更复杂，无法靠一次直觉判断完成。",
        "慢系统强调推理链条，与快系统的经验式判断形成对比。",
    ),
    401: (
        1005,
        "语义歧义的消解",
        "机器理解自然语言时，为什么必须结合上下文才能消解歧义？",
        "同一个词或句子在不同语境下含义不同，只有结合上下文与常识才能判断具体所指。",
        "歧义是自然语言处理的核心难点，语境是消歧的关键依据。",
    ),
    402: (
        1006,
        "大语言模型的能力边界",
        "大语言模型能流畅对话，为什么仍可能出现事实性错误？",
        "模型依据训练语料中的统计规律生成文本，并不真正校验事实，遇到知识盲区就可能编造内容。",
        "流畅表达不等于事实正确，使用时需要核对来源。",
    ),
    501: (
        1008,
        "回归与分类的区别",
        "回归任务和分类任务的区别是什么？请各举一个例子。",
        "回归预测连续数值，如根据身高体重预测具体数值；分类预测离散类别，如判断图片是猫还是狗。",
        "区别在于输出空间的连续性，而不是输入数据的形态。",
    ),
    601: (
        1009,
        "相关性不等于因果",
        "为什么“两个变量同时变化”不能直接说明存在因果关系？请举例说明。",
        "同时变化只说明相关，可能存在共同原因或巧合；例如公鸡打鸣与太阳升起相关，但打鸣并不引起日出。",
        "因果需要排除共同原因、验证干预效果，不能只看相关性。",
    ),
}


def main() -> None:
    conn = pymysql.connect(
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        charset="utf8mb4",
        database="seclab_profile",
        autocommit=False,
    )
    cur = conn.cursor(pymysql.cursors.DictCursor)
    updated_questions = 0
    updated_attempts = 0
    for old_kp, (new_kp, title, stem, reference, explanation) in TEMPLATES.items():
        cur.execute(
            """
            UPDATE generated_question
            SET knowledge_point_id = %s,
                title = %s,
                stem = %s,
                reference_answer = %s,
                standard_answer = NULL,
                explanation = %s,
                module_id = NULL,
                task_id = NULL
            WHERE generated_question_id LIKE 'showcase-c12-%%'
              AND knowledge_point_id = %s
            """,
            (new_kp, title, stem, reference, explanation, old_kp),
        )
        updated_questions += cur.rowcount
        cur.execute(
            """
            UPDATE generated_question_attempt a
            JOIN generated_question gq ON gq.generated_question_id = a.generated_question_id
            SET a.answer_json = %s
            WHERE gq.generated_question_id LIKE 'showcase-c12-%%'
              AND gq.knowledge_point_id = %s
              AND a.is_correct = 1
            """,
            (json.dumps(reference, ensure_ascii=False), new_kp),
        )
        updated_attempts += cur.rowcount

    cur.execute("DELETE FROM teacher_course_analysis")
    deleted_analysis = cur.rowcount
    cur.execute("DELETE FROM teacher_knowledge_analysis WHERE knowledge_point_id < 1000")
    deleted_kp_analysis = cur.rowcount
    conn.commit()
    print(
        f"questions={updated_questions} attempts={updated_attempts} "
        f"course_analysis_cleared={deleted_analysis} kp_analysis_cleared={deleted_kp_analysis}"
    )
    conn.close()


if __name__ == "__main__":
    main()
