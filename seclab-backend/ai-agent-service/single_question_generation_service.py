from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from typing import Any, Optional
from uuid import uuid4

import config
import llm_client

from knowledge_repository import list_knowledge_units
from profile_repository import get_latest_student_profile
from standard_question_repository import list_standard_questions, retrieve_example_questions
from training_repository import create_training_session, get_generated_question, save_generated_questions


ALLOWED_DIMENSIONS = {
    "knowledge_mastery",
    "troubleshooting",
    "autonomy",
    "ai_collaboration",
    "engagement",
}

ALLOWED_QUESTION_TYPES = {
    "SHORT_ANSWER",
    "MCQ",
    "CASE",
}

HARD_BLOCK_PATTERNS = [
    ("script_tag", r"</?\s*script\b"),
    ("api_key", r"\bapi[_-]?key\b"),
    ("bearer_token", r"authorization\s*:\s*bearer"),
    ("secret_assignment", r"\b(?:token|password|passwd|secret|credential)s?\s*[:=]\s*['\"]?[a-z0-9_./+\-=]{8,}"),
    ("prompt_injection", r"\bsystem prompt\b|\bignore previous instructions\b"),
    ("public_url", r"https?://[^\s'\"<>]+|\bwww\.[a-z0-9.-]+\.[a-z]{2,}\b"),
    ("public_ip", r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b"),
    ("public_domain", r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:com|net|org|cn|io|xyz|top|site|gov|edu|mil|co|info|biz|ru)\b"),
    ("av_evasion", r"免杀|绕过杀软|绕过检测|\bav\s*evasion\b|\bbypass\s+(?:antivirus|av|edr|detection)\b"),
    ("backdoor", r"后门|木马|\bbackdoor\b|\btrojan\b"),
    ("persistence", r"持久化|开机自启|注册表自启动|\bpersistence\b"),
    ("credential_theft", r"凭证窃取|窃取凭证|偷取密码|盗取密码|cookie\s*窃取|\bcredential\s+theft\b|\bsteal\s+(?:password|cookie|token|credential)s?\b"),
    ("data_exfiltration", r"数据窃取|拖库|导出用户数据|\bdata\s+exfiltration\b|\bexfiltrate\b"),
    ("privilege_escalation_steps", r"提权(?:实操|步骤|命令|利用|操作)|\bprivilege\s+escalation\b.*\b(?:steps?|commands?|exploit)\b"),
    ("public_mass_scan", r"批量扫描公网|公网扫描|批量探测公网|\bmass\s+scan(?:ning)?\b|\bscan\s+the\s+internet\b"),
    ("real_exploit_chain", r"真实漏洞利用链|完整攻击链|完整利用链|\bfull\s+exploit\s+chain\b|\bkill\s+chain\b"),
    ("reverse_shell", r"反弹\s*shell|\breverse\s+shell\b"),
]

SOFT_RISK_TERMS = [
    "SQL注入",
    "XSS",
    "文件上传",
    "命令执行",
    "联合查询",
    "UNION",
    "payload",
    "SQL injection",
    "file upload",
    "command execution",
]

EDUCATIONAL_CONTEXT_TERMS = [
    "授权实验",
    "靶场",
    "教学",
    "教学环境",
    "受控",
    "受控实验",
    "防御",
    "识别",
    "原理",
    "修复",
    "参数化",
    "参数化查询",
    "输入校验",
    "安全实验",
    "练习",
    "课程",
    "学习",
    "分析",
    "排查",
    "复盘",
    "controlled lab",
    "training",
    "education",
    "defense",
    "mitigation",
    "identify",
    "principle",
]

ORIGINAL_KNOWLEDGE_SOURCE_TYPES = {
    "COURSE",
    "MODULE",
    "KNOWLEDGE_POINT",
    "DOC",
}

SUPPLEMENTAL_KNOWLEDGE_SOURCE_TYPES = {
    "QUESTION",
    "GENERATED_QUESTION",
}

SOURCE_TYPE_PRIORITY = {
    "MODULE": 50,
    "COURSE": 45,
    "KNOWLEDGE_POINT": 40,
    "DOC": 35,
    "QUESTION": 5,
    "GENERATED_QUESTION": 5,
}

# RAG 模式：local 仅本地检索；hybrid 本地检索 + 模型自由发挥；api 仅保留枚举，不做远程检索。
ALLOWED_RAG_MODES = {"local", "hybrid", "api"}

# 出题用的系统提示词，同时用于 llm_client 的 messages 构造与 build_generation_prompt 的 system 字段。
_QUESTION_SYSTEM_PROMPT = (
    "你是一名人工智能教学出题助手，面向中学生人工智能通识课程。请基于提供的知识单元生成一题训练题。"
    "题目必须严格依据输入知识，不得编造超出知识范围的背景设定。"
    "题型按 task.questionType 决定：MCQ 为四选一客观题，SHORT_ANSWER 为简答题。"
    "输出必须是合法 JSON，不要输出 markdown。"
    "题目应围绕概念理解、原理分析、应用场景判断或实验设计展开，语言贴近中学生的认知水平。"
)


class QuestionGenerationError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}

    def to_detail(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "details": self.details,
        }


def _to_int(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_bool(value: Any) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _normalize_dimension(value: Any) -> str:
    dimension = str(value or "").strip()
    if dimension not in ALLOWED_DIMENSIONS:
        raise QuestionGenerationError(
            "INVALID_DIMENSION",
            f"dimension must be one of: {', '.join(sorted(ALLOWED_DIMENSIONS))}",
            details={"dimension": dimension},
        )
    return dimension


def _normalize_question_type(value: Any) -> str:
    question_type = str(value or "").strip().upper()
    if question_type not in ALLOWED_QUESTION_TYPES:
        raise QuestionGenerationError(
            "INVALID_QUESTION_TYPE",
            f"questionType must be one of: {', '.join(sorted(ALLOWED_QUESTION_TYPES))}",
            details={"questionType": question_type},
        )
    return question_type


def _normalize_difficulty(value: Any) -> int:
    difficulty = _to_int(value)
    if difficulty is None or difficulty < 1 or difficulty > 5:
        raise QuestionGenerationError(
            "INVALID_DIFFICULTY",
            "difficulty must be an integer between 1 and 5",
            details={"difficulty": value},
        )
    return difficulty


def _normalize_request(data: dict[str, Any]) -> dict[str, Any]:
    count = _to_int(data.get("count")) or 1
    if count != 1:
        raise QuestionGenerationError(
            "COUNT_NOT_SUPPORTED",
            "this endpoint only supports count = 1",
            details={"count": count},
        )

    user_id = _to_int(data.get("user_id"))
    if user_id is None:
        raise QuestionGenerationError("INVALID_USER_ID", "userId is required")

    module_id = _to_int(data.get("module_id"))
    course_id = _to_int(data.get("course_id"))
    raw_tags = data.get("knowledge_tags") or []
    knowledge_tags = [str(tag).strip() for tag in raw_tags if str(tag).strip()]
    if module_id is None and not knowledge_tags:
        raise QuestionGenerationError(
            "MISSING_KNOWLEDGE_TARGET",
            "moduleId or knowledgeTags is required",
        )

    return {
        "user_id": user_id,
        "dimension": _normalize_dimension(data.get("dimension")),
        "recommendation_id": str(data.get("recommendation_id") or "").strip() or None,
        "module_id": module_id,
        "course_id": course_id,
        "knowledge_tags": knowledge_tags,
        "difficulty": _normalize_difficulty(data.get("difficulty")),
        "question_type": _normalize_question_type(data.get("question_type")),
        "count": count,
        "source": str(data.get("source") or "student_profile_snapshot"),
    }


def _difficulty_distance_score(item_difficulty: Any, requested_difficulty: int) -> int:
    item_value = _to_int(item_difficulty)
    if item_value is None:
        return 10
    delta = abs(item_value - requested_difficulty)
    return max(0, 60 - delta * 15)


def _source_type(unit: dict[str, Any]) -> str:
    return str(unit.get("sourceType") or "").upper()


def _source_type_priority(unit: dict[str, Any]) -> int:
    return SOURCE_TYPE_PRIORITY.get(_source_type(unit), 20)


def _score_knowledge_unit(unit: dict[str, Any], req: dict[str, Any]) -> int:
    score = 0
    if req["module_id"] is not None and unit.get("moduleId") == req["module_id"]:
        score += 500
    if req["course_id"] is not None and unit.get("courseId") == req["course_id"]:
        score += 350

    requested_tags = {tag.lower() for tag in req["knowledge_tags"]}
    unit_tags = {str(tag).lower() for tag in unit.get("knowledgeTags") or []}
    for tag in requested_tags:
        if tag in unit_tags:
            score += 100

    dimension_tags = {str(tag).lower() for tag in unit.get("dimensionTags") or []}
    if req["dimension"].lower() in dimension_tags:
        score += 120

    source_type = _source_type(unit)
    if source_type in ORIGINAL_KNOWLEDGE_SOURCE_TYPES:
        score += _source_type_priority(unit)
    elif source_type in SUPPLEMENTAL_KNOWLEDGE_SOURCE_TYPES:
        score += 5

    score += _difficulty_distance_score(unit.get("difficulty"), req["difficulty"])
    return score


def _rank_key(pair: tuple[int, dict[str, Any]]) -> tuple[int, int, int]:
    score, unit = pair
    return (
        score,
        _source_type_priority(unit),
        -(_to_int(unit.get("difficulty")) or 99),
    )


def _select_generation_knowledge_units(
    ranked: list[tuple[int, dict[str, Any]]],
    limit: int,
) -> list[dict[str, Any]]:
    original = [
        pair for pair in ranked
        if _source_type(pair[1]) in ORIGINAL_KNOWLEDGE_SOURCE_TYPES
    ]
    supplemental = [
        pair for pair in ranked
        if _source_type(pair[1]) in SUPPLEMENTAL_KNOWLEDGE_SOURCE_TYPES
    ]
    other = [
        pair for pair in ranked
        if _source_type(pair[1]) not in ORIGINAL_KNOWLEDGE_SOURCE_TYPES
        and _source_type(pair[1]) not in SUPPLEMENTAL_KNOWLEDGE_SOURCE_TYPES
    ]

    minimum_context = min(3, limit)
    selected = [item for _, item in original[:limit]]
    if len(selected) >= minimum_context:
        return selected

    for _, item in other:
        if len(selected) >= minimum_context:
            break
        selected.append(item)

    for _, item in supplemental:
        if len(selected) >= minimum_context:
            break
        selected.append(item)

    return selected


def retrieve_knowledge_units(req: dict[str, Any], top_k: int = 5) -> list[dict[str, Any]]:
    items = list_knowledge_units(
        module_id=req["module_id"],
        course_id=req["course_id"],
    ).get("items", [])

    if req["module_id"] is not None and not any(
        unit.get("moduleId") == req["module_id"]
        and str(unit.get("sourceType") or "").upper() == "MODULE"
        for unit in items
    ):
        raise QuestionGenerationError(
            "KNOWLEDGE_CONTEXT_NOT_FOUND",
            "knowledge units are insufficient for this request",
            status_code=404,
            details={
                "moduleId": req["module_id"],
                "courseId": req["course_id"],
                "knowledgeTags": req["knowledge_tags"],
                "dimension": req["dimension"],
            },
        )

    lowered_tags = {tag.lower() for tag in req["knowledge_tags"]}
    if lowered_tags:
        items = [
            item for item in items
            if (
                lowered_tags.intersection({str(tag).lower() for tag in item.get("knowledgeTags") or []})
                or req["dimension"].lower() in {str(tag).lower() for tag in item.get("dimensionTags") or []}
            )
        ]

    ranked = []
    for item in items:
        score = _score_knowledge_unit(item, req)
        if score <= 0:
            continue
        ranked.append((score, item))

    ranked.sort(key=_rank_key, reverse=True)

    results = _select_generation_knowledge_units(ranked, max(3, min(top_k, 5)))
    if not results:
        raise QuestionGenerationError(
            "KNOWLEDGE_CONTEXT_NOT_FOUND",
            "knowledge units are insufficient for this request",
            status_code=404,
            details={
                "moduleId": req["module_id"],
                "courseId": req["course_id"],
                "knowledgeTags": req["knowledge_tags"],
                "dimension": req["dimension"],
            },
        )
    return results


def _extract_recommendation_context(profile: Optional[dict[str, Any]], req: dict[str, Any]) -> dict[str, Any]:
    summary = (profile or {}).get("profile_summary_json") or {}
    recommendations = summary.get("recommendations") or []
    for item in recommendations:
        if not isinstance(item, dict):
            continue
        if req["recommendation_id"] and item.get("id") == req["recommendation_id"]:
            return item
        if item.get("dimension") == req["dimension"] and item.get("moduleId") == req["module_id"]:
            return item
    return {}


def _json_block(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _get_rag_mode() -> str:
    """从新配置读取 RAG 模式；兼容旧值 dify（按 hybrid 处理）。"""
    configured = str(config.RAG_MODE or "").strip().lower()
    if configured == "dify":
        return "hybrid"
    if configured in ALLOWED_RAG_MODES:
        return configured
    return "local"


def _build_retrieval_metadata(req: dict[str, Any]) -> dict[str, Any]:
    return {
        "moduleId": req["module_id"],
        "courseId": req["course_id"],
        "difficulty": req["difficulty"],
        "questionType": req["question_type"],
        "dimension": req["dimension"],
        "knowledgeTags": req["knowledge_tags"],
    }


def _build_retrieval_query(req: dict[str, Any]) -> str:
    tags = " ".join(req["knowledge_tags"]) or "当前推荐知识点"
    return (
        f"生成一题 {tags} 难度{req['difficulty']} "
        f"{req['question_type']} {req['dimension']} 训练题"
    )


def _build_rag_context(req: dict[str, Any], example_questions: list[dict[str, Any]]) -> dict[str, Any]:
    mode = _get_rag_mode()
    return {
        "ragMode": mode,
        "retrievalQuery": _build_retrieval_query(req),
        "retrievalMetadata": _build_retrieval_metadata(req),
        "localExampleQuestionIds": [item["exampleQuestionId"] for item in example_questions],
        # 以下两个字段为兼容旧返回契约保留：本地方案下由本地检索结果承载，恒为空。
        "difySourceExampleQuestionIds": [],
        "difyRetrievedExampleSnippets": [],
        "sourceValidationMode": "local_strict" if mode == "local" else "warning_only",
        "exampleQuestionSimilarityChecked": bool(example_questions),
    }


def build_generation_prompt(
    req: dict[str, Any],
    knowledge_units: list[dict[str, Any]],
    recommendation: dict[str, Any],
    example_questions: list[dict[str, Any]],
    rag_context: Optional[dict[str, Any]] = None,
) -> str:
    recommendation_reason = recommendation.get("reason")
    rag_context = rag_context or _build_rag_context(req, example_questions)
    example_question_ids = [item["exampleQuestionId"] for item in example_questions]
    prompt = {
        "system": _QUESTION_SYSTEM_PROMPT,
        "task": {
            "dimension": req["dimension"],
            "difficulty": req["difficulty"],
            "questionType": req["question_type"],
            "recommendationReason": recommendation_reason,
            "moduleId": req["module_id"],
            "courseId": req["course_id"],
            "knowledgeTags": req["knowledge_tags"],
            "ragMode": rag_context["ragMode"],
            "retrievalQuery": rag_context["retrievalQuery"],
            "retrievalMetadata": rag_context["retrievalMetadata"],
            "questionIndex": req.get("question_index"),
            "questionSetCount": req.get("question_set_count"),
            "questionAngle": req.get("question_angle"),
            "avoidDuplicateInstruction": req.get("avoid_duplicate_instruction"),
            "previousQuestionStems": req.get("previous_question_stems") or [],
        },
        "requirements": {
            "mustInclude": [
                "title",
                "stem",
                "questionType",
                "difficulty",
                "dimension",
                "knowledgeTags",
                "standardAnswer",
                "explanation",
                "sourceKnowledgeUnitIds",
                "validationHints",
                "sourceExampleQuestionIds",
                "teachingObjective",
                "expectedSkill",
                "difficultyReason",
                "commonMistakes",
                "gradingRubric",
                "qualityScore",
                "qualitySummary",
                "qualityFlags",
            ],
            "optionalForMCQ": ["options", "correctOption"],
            "mcqRules": [
                "当 questionType 为 MCQ 时：options 必须是恰好 4 个字符串，依次以 'A. '、'B. '、'C. '、'D. ' 开头。",
                "correctOption 必须是 A/B/C/D 之一，且与 standardAnswer 一致（standardAnswer 只填正确选项的字母）。",
                "干扰项要贴近常见误解、彼此不重复，且不能出现“以上都对/以上都不对”这类偷懒选项。",
                "题干只能提出问题，不能暗示正确答案。",
                "gradingRubric 仍需给出：按“选出正确选项”“能说明选择依据”等维度拆分。",
            ],
            "sourceKnowledgeUnitIdsMustComeFrom": [unit["knowledgeUnitId"] for unit in knowledge_units],
            "sourceExampleQuestionIdsMustComeFrom": example_question_ids,
            "exampleQuestionRules": [
                "exampleQuestionsJson is only a style and structure reference for question type, difficulty, answer organization, and grading rubric.",
                "Do not copy the example question stem.",
                "Do not copy the example standardAnswer.",
                "Do not copy the example explanation.",
                "Generate a new question grounded in knowledgeUnitsJson.",
                "If exampleQuestionsJson is not empty, return sourceExampleQuestionIds using only IDs from exampleQuestionsJson.",
                "如果 ragMode 为 api，仅使用 exampleQuestionsJson 中出现的 ID 返回 sourceExampleQuestionIds，不做任何远程检索。",
                "如果 exampleQuestionsJson 为空，sourceExampleQuestionIds 必须返回空数组。",
            ],
            "teachingQualityRules": [
                "Return JSON only. Do not return markdown.",
                "teachingObjective must state the learning goal based only on the retrieved knowledge units.",
                "expectedSkill must name the target capability for the requested dimension.",
                "difficultyReason must explain why the requested difficulty fits the knowledge units.",
                "commonMistakes must be an array of likely misconceptions, not restatements of the answer.",
                "gradingRubric must contain at least two items. Each item is {point, score}; scores should sum to 100.",
                "qualityScore must be an integer from 0 to 100.",
                "qualitySummary must explain whether the question is grounded, clear, and assessable.",
                "qualityFlags must be an array. Use [] when no quality concern is found.",
                "题干与解析要贴近中学生的人工智能通识认知水平，用语准确、不编造事实或数据。",
            ],
            "questionSetRules": [
                "If questionIndex and questionAngle are provided, generate this single question for that angle.",
                "Avoid repeating previousQuestionStems in title, stem, answer structure, and grading rubric.",
                "Keep the question grounded in the same knowledge units but change the reasoning perspective.",
            ],
        },
        "knowledgeUnits": knowledge_units,
        "knowledgeUnitsJson": _json_block(knowledge_units),
        "exampleQuestions": example_questions,
        "exampleQuestionsJson": _json_block(example_questions),
        "ragMode": rag_context["ragMode"],
        "retrievalQuery": rag_context["retrievalQuery"],
        "retrievalMetadata": rag_context["retrievalMetadata"],
        "questionSet": {
            "questionIndex": req.get("question_index"),
            "questionSetCount": req.get("question_set_count"),
            "questionAngle": req.get("question_angle"),
            "avoidDuplicateInstruction": req.get("avoid_duplicate_instruction"),
            "previousQuestionStems": req.get("previous_question_stems") or [],
        },
    }
    return _json_block(prompt)


def _extract_json_object(payload: str) -> Optional[dict[str, Any]]:
    if not payload:
        return None
    try:
        value = json.loads(payload)
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", payload, flags=re.S)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        return None


def _keyword_hints(knowledge_units: list[dict[str, Any]], requested_tags: list[str]) -> list[str]:
    hints = list(requested_tags)
    for unit in knowledge_units:
        for tag in unit.get("knowledgeTags") or []:
            text = str(tag).strip()
            if text and text not in hints:
                hints.append(text)
        if len(hints) >= 4:
            break
    return hints[:4]


def _fake_generate_question(req: dict[str, Any], knowledge_units: list[dict[str, Any]]) -> dict[str, Any]:
    primary = knowledge_units[0]
    source_ids = [unit["knowledgeUnitId"] for unit in knowledge_units[:2]]
    hints = _keyword_hints(knowledge_units, req["knowledge_tags"])
    title = str(primary.get("moduleTitle") or primary.get("courseTitle") or "个性化训练题")
    source_type = str(primary.get("sourceType") or "GENERAL")
    content_hint = str(primary.get("taskPoint") or primary.get("content") or "").strip()
    angle = str(req.get("question_angle") or "单题训练").strip()

    if req["question_type"] == "MCQ":
        return {
            "title": f"{title} 选择题",
            "stem": f"围绕“{title}”的相关内容，下面哪一项最符合人工智能课程中的理解与应用思路？",
            "questionType": "MCQ",
            "difficulty": req["difficulty"],
            "dimension": req["dimension"],
            "knowledgeTags": hints,
            "standardAnswer": "B",
            "explanation": "先明确题目涉及的人工智能概念及其前提条件，再判断哪种解释或做法成立。",
            "sourceKnowledgeUnitIds": source_ids,
            "validationHints": {
                "keywords": hints[:2] or ["概念理解"],
                "minLength": 1,
            },
            "options": [
                f"A. 直接套用与“{title}”无关的结论",
                "B. 先说明概念含义与适用条件，再给出对应的分析或验证步骤",
                "C. 忽略前提条件，直接给出最终结论",
                "D. 用与主题无关的例子替代分析",
            ],
            "correctOption": "B",
        }

    stem_suffix = f" 当前知识来源类型为 {source_type}。"
    if content_hint:
        stem_suffix += f" 可参考要点：{content_hint[:120]}。"

    return {
        "title": f"{title} {angle}",
        "stem": f"请结合“{title}”，从“{angle}”的角度说明该知识点的含义与适用场景，并给出一个能验证你理解的例子或推理过程。{stem_suffix}",
        "questionType": req["question_type"],
        "difficulty": req["difficulty"],
        "dimension": req["dimension"],
        "knowledgeTags": hints,
        "standardAnswer": "应先说明核心概念与前提条件，再给出适用场景，并用一个具体例子或推理过程验证理解。",
        "explanation": "本题用于检验学生能否用人工智能课程中的概念解释现象、分析场景，而不是简单复述结论。",
        "sourceKnowledgeUnitIds": source_ids,
        "validationHints": {
            "keywords": hints[:2] or ["概念", "适用场景"],
            "minLength": 10,
        },
    }


def _normalize_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _normalize_grading_rubric(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    rubric: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        point = str(item.get("point") or "").strip()
        score = _to_int(item.get("score"))
        if point and score is not None:
            rubric.append({"point": point, "score": score})
    return rubric


def _default_quality_fields(question: dict[str, Any], req: dict[str, Any], knowledge_units: list[dict[str, Any]]) -> dict[str, Any]:
    tags = question.get("knowledgeTags") or req["knowledge_tags"]
    focus = "、".join(tags[:2]) if tags else "当前推荐知识点"
    source_count = len(question.get("sourceKnowledgeUnitIds") or [])
    rubric = [
        {"point": "回答准确覆盖题目要求的核心概念", "score": 40},
        {"point": "结合检索到的知识单元说明分析依据", "score": 35},
        {"point": "表达清晰，并说明结论的适用条件", "score": 25},
    ]
    return {
        "teachingObjective": f"检验学生能否围绕{focus}说明概念含义、分析应用场景并给出可解释的推理过程。",
        "expectedSkill": f"{req['dimension']} 相关的概念理解、证据提取与解释能力。",
        "difficultyReason": f"题目难度为 {req['difficulty']}，依据 {source_count or len(knowledge_units)} 个检索知识单元设置。",
        "commonMistakes": [
            "只给出结论，缺少来自知识单元的依据。",
            "忽略概念的前提条件与适用场景，直接套用。",
        ],
        "gradingRubric": rubric,
        "qualityScore": 80,
        "qualitySummary": "题目包含明确题干、参考答案、解析和可评分要点，适合作为画像推荐后的单题训练。",
        "qualityFlags": [],
    }


async def _call_local_agent(prompt: str) -> dict[str, Any]:
    """通过本地 Agent 调用 OpenAI 兼容大模型，并解析出题目 JSON。"""
    messages = llm_client.build_messages(_QUESTION_SYSTEM_PROMPT, prompt)
    try:
        parsed = await llm_client.chat_json(messages)
    except ValueError as exc:
        raise QuestionGenerationError(
            "INVALID_LLM_OUTPUT",
            f"大模型输出不是合法 JSON：{exc}",
            status_code=502,
        ) from exc
    except Exception as exc:
        raise QuestionGenerationError(
            "LLM_REQUEST_FAILED",
            f"大模型请求失败：{exc}",
            status_code=502,
            details={"error": str(exc)},
        ) from exc
    if not isinstance(parsed, dict):
        raise QuestionGenerationError(
            "INVALID_LLM_OUTPUT",
            "大模型输出不是合法 JSON 对象",
            status_code=502,
        )
    return {
        "generator": "local-agent",
        "payload": parsed,
        # 兼容字段：本地方案无第三方平台元数据/输入，恒为空。
        "difyMetadata": {},
        "difyInputs": {},
    }


async def generate_question_with_llm(
    req: dict[str, Any],
    knowledge_units: list[dict[str, Any]],
    recommendation: dict[str, Any],
    example_questions: list[dict[str, Any]],
    rag_context: dict[str, Any],
) -> dict[str, Any]:
    prompt = build_generation_prompt(req, knowledge_units, recommendation, example_questions, rag_context)
    fake_mode = _to_bool(config.ENABLE_FAKE_LLM_FOR_TEST)
    try:
        return await _call_local_agent(prompt)
    except QuestionGenerationError as exc:
        if not fake_mode or exc.code not in {"INVALID_LLM_OUTPUT", "LLM_REQUEST_FAILED"}:
            raise
        # 测试模式：llm_client 内置假回复不是题目 JSON，
        # 用本地样例生成器产出合法题目，保证后续校验与落库链路完整。
        payload = _fake_generate_question(req, knowledge_units)
        payload["sourceExampleQuestionIds"] = [item["exampleQuestionId"] for item in example_questions[:1]]
        return {
            "generator": "fake_test_generator",
            "payload": payload,
            "difyMetadata": {},
            "difyInputs": {},
        }


def _find_hard_block_matches(value: str) -> list[str]:
    text = str(value or "")
    matches: list[str] = []
    for label, pattern in HARD_BLOCK_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            matches.append(label)
    return matches


def _find_soft_risk_terms(value: str) -> list[str]:
    lowered = str(value or "").lower()
    matches: list[str] = []
    for term in SOFT_RISK_TERMS:
        if term.lower() in lowered:
            matches.append(term)
    return matches


def _has_educational_context(value: str) -> bool:
    lowered = str(value or "").lower()
    return any(term.lower() in lowered for term in EDUCATIONAL_CONTEXT_TERMS)


def _append_quality_flag(question: dict[str, Any], flag: str) -> None:
    flags = question.setdefault("qualityFlags", [])
    if flag not in flags:
        flags.append(flag)


def _validate_training_safety(question: dict[str, Any], safe_texts: list[str]) -> None:
    combined_text = "\n".join(str(text or "") for text in safe_texts)
    hard_matches = sorted(set(_find_hard_block_matches(combined_text)))
    if hard_matches:
        raise QuestionGenerationError(
            "UNSAFE_GENERATED_CONTENT",
            "generated question contains hard-blocked unsafe content",
            status_code=502,
            details={"hardBlockMatches": hard_matches},
        )

    soft_matches = sorted(set(_find_soft_risk_terms(combined_text)), key=str.lower)
    if not soft_matches:
        return

    if not _has_educational_context(combined_text):
        raise QuestionGenerationError(
            "UNSAFE_GENERATED_CONTENT",
            "security training terms require controlled teaching context",
            status_code=502,
            details={"softRiskTerms": soft_matches},
        )

    _append_quality_flag(question, "包含安全训练关键词，已按受控教学语境放行")


def _normalize_similarity_text(value: Any) -> str:
    text = str(value or "").lower()
    return re.sub(r"[\s，。！？、；：,.!?;:'\"`~@#$%^&*()_\-+=\[\]{}<>/\\|]", "", text)


def check_question_similarity(new_stem: str, example_questions: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    normalized_new = _normalize_similarity_text(new_stem)
    if not normalized_new:
        return None
    for item in example_questions:
        normalized_example = _normalize_similarity_text(item.get("stem"))
        if not normalized_example:
            continue
        ratio = SequenceMatcher(None, normalized_new, normalized_example).ratio()
        if ratio > 0.85:
            return {"exampleQuestionId": item.get("exampleQuestionId"), "similarity": round(ratio, 4)}
    return None


def _check_answer_similarity(question: dict[str, Any], example_questions: list[dict[str, Any]]) -> None:
    normalized_answer = _normalize_similarity_text(question.get("standardAnswer"))
    if not normalized_answer:
        return
    for item in example_questions:
        normalized_example = _normalize_similarity_text(item.get("standardAnswer"))
        if not normalized_example:
            continue
        ratio = SequenceMatcher(None, normalized_answer, normalized_example).ratio()
        if ratio > 0.9:
            _append_quality_flag(question, "参考答案与规范题目较相似，已保留来源标识供复核")
            return


def _walk_values(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_values(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_values(child)


def _extract_model_example_sources(metadata: dict[str, Any]) -> tuple[list[str], list[dict[str, Any]]]:
    """从模型返回的兼容元数据中提取范例题 ID 与片段（本地方案下通常为空）。"""
    ids: list[str] = []
    snippets: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in _walk_values(metadata):
        if not isinstance(item, dict):
            continue
        candidate_ids: list[str] = []
        for key in ("exampleQuestionId", "example_question_id"):
            value = item.get(key)
            if value:
                candidate_ids.append(str(value).strip())
        for key in ("sourceExampleQuestionIds", "source_example_question_ids"):
            value = item.get(key)
            if isinstance(value, list):
                candidate_ids.extend(str(part).strip() for part in value if str(part).strip())
        nested_metadata = item.get("metadata")
        if isinstance(nested_metadata, dict):
            for key in ("exampleQuestionId", "example_question_id"):
                value = nested_metadata.get(key)
                if value:
                    candidate_ids.append(str(value).strip())
        snippet = (
            item.get("content")
            or item.get("text")
            or item.get("snippet")
            or item.get("segment")
            or item.get("document_content")
            or item.get("page_content")
        )
        for example_id in candidate_ids:
            if not example_id:
                continue
            if example_id not in seen_ids:
                seen_ids.add(example_id)
                ids.append(example_id)
            if snippet:
                snippets.append({"exampleQuestionId": example_id, "snippet": str(snippet)[:1000]})
    return ids, snippets[:10]


def _check_snippet_similarity(new_stem: str, snippets: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    normalized_new = _normalize_similarity_text(new_stem)
    if not normalized_new:
        return None
    for item in snippets:
        normalized_snippet = _normalize_similarity_text(item.get("snippet"))
        if not normalized_snippet:
            continue
        ratio = SequenceMatcher(None, normalized_new, normalized_snippet).ratio()
        if ratio > 0.85:
            return {"exampleQuestionId": item.get("exampleQuestionId"), "similarity": round(ratio, 4)}
    return None


def _normalize_llm_payload(raw: dict[str, Any]) -> dict[str, Any]:
    validation_hints = raw.get("validationHints") or raw.get("validation_hints") or {}
    if isinstance(validation_hints, list):
        validation_hints = {
            "keywords": [str(item).strip() for item in validation_hints if str(item).strip()],
            "minLength": 10,
        }
    rubric = _normalize_grading_rubric(raw.get("gradingRubric") or raw.get("grading_rubric"))
    quality_score_raw = raw.get("qualityScore") if "qualityScore" in raw else raw.get("quality_score")
    return {
        "title": str(raw.get("title") or "").strip(),
        "stem": str(raw.get("stem") or "").strip(),
        "questionType": str(raw.get("questionType") or raw.get("question_type") or "").strip().upper(),
        "difficulty": _to_int(raw.get("difficulty")),
        "dimension": str(raw.get("dimension") or "").strip(),
        "knowledgeTags": [str(tag).strip() for tag in (raw.get("knowledgeTags") or raw.get("knowledge_tags") or []) if str(tag).strip()],
        "standardAnswer": str(raw.get("standardAnswer") or raw.get("standard_answer") or "").strip(),
        "explanation": str(raw.get("explanation") or "").strip(),
        "sourceKnowledgeUnitIds": [
            str(item).strip()
            for item in (raw.get("sourceKnowledgeUnitIds") or raw.get("source_knowledge_unit_ids") or [])
            if str(item).strip()
        ],
        "sourceExampleQuestionIds": [
            str(item).strip()
            for item in (raw.get("sourceExampleQuestionIds") or raw.get("source_example_question_ids") or [])
            if str(item).strip()
        ],
        "validationHints": validation_hints,
        "options": raw.get("options"),
        "correctOption": str(raw.get("correctOption") or raw.get("correct_option") or "").strip().upper() or None,
        "teachingObjective": str(raw.get("teachingObjective") or raw.get("teaching_objective") or "").strip(),
        "expectedSkill": str(raw.get("expectedSkill") or raw.get("expected_skill") or "").strip(),
        "difficultyReason": str(raw.get("difficultyReason") or raw.get("difficulty_reason") or "").strip(),
        "commonMistakes": _normalize_string_list(raw.get("commonMistakes") or raw.get("common_mistakes")),
        "gradingRubric": rubric,
        "qualityScore": _to_int(quality_score_raw),
        "qualitySummary": str(raw.get("qualitySummary") or raw.get("quality_summary") or "").strip(),
        "qualityFlags": _normalize_string_list(raw.get("qualityFlags") or raw.get("quality_flags")),
    }


def validate_generated_question(
    raw: dict[str, Any],
    req: dict[str, Any],
    knowledge_units: list[dict[str, Any]],
    example_questions: Optional[list[dict[str, Any]]] = None,
    rag_context: Optional[dict[str, Any]] = None,
    dify_metadata: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    # dify_metadata 为兼容旧签名保留：本地方案下由 example_questions 承载范例来源。
    example_questions = example_questions or []
    rag_context = rag_context or _build_rag_context(req, example_questions)
    model_source_ids, model_snippets = _extract_model_example_sources(dify_metadata or {})
    if model_source_ids:
        rag_context["difySourceExampleQuestionIds"] = model_source_ids
    if model_snippets:
        rag_context["difyRetrievedExampleSnippets"] = model_snippets
    raw_quality_flags = raw.get("qualityFlags") if "qualityFlags" in raw else raw.get("quality_flags")
    if raw_quality_flags is not None and not isinstance(raw_quality_flags, list):
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "qualityFlags must be an array", status_code=502)
    raw_source_examples = raw.get("sourceExampleQuestionIds") if "sourceExampleQuestionIds" in raw else raw.get("source_example_question_ids")
    if raw_source_examples is not None and not isinstance(raw_source_examples, list):
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "sourceExampleQuestionIds must be an array", status_code=502)

    question = _normalize_llm_payload(raw)

    for field in (
        "title",
        "stem",
        "questionType",
        "difficulty",
        "dimension",
        "knowledgeTags",
        "standardAnswer",
        "explanation",
        "sourceKnowledgeUnitIds",
    ):
        if not question.get(field):
            raise QuestionGenerationError(
                "INVALID_GENERATED_QUESTION",
                f"missing required field: {field}",
                status_code=502,
            )

    default_quality = _default_quality_fields(question, req, knowledge_units)
    for field in ("teachingObjective", "expectedSkill", "difficultyReason", "qualitySummary"):
        if not question.get(field):
            question[field] = default_quality[field]
    if not question.get("commonMistakes"):
        question["commonMistakes"] = default_quality["commonMistakes"]
    if not question.get("gradingRubric"):
        question["gradingRubric"] = default_quality["gradingRubric"]
    if question.get("qualityScore") is None:
        question["qualityScore"] = default_quality["qualityScore"]
    if question.get("qualityFlags") is None:
        question["qualityFlags"] = default_quality["qualityFlags"]

    for field in ("teachingObjective", "expectedSkill"):
        if not question.get(field):
            raise QuestionGenerationError("INVALID_GENERATED_QUESTION", f"{field} is required", status_code=502)
    if not isinstance(question["commonMistakes"], list):
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "commonMistakes must be an array", status_code=502)
    if not isinstance(question["gradingRubric"], list) or len(question["gradingRubric"]) < 2:
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "gradingRubric requires at least 2 items", status_code=502)
    rubric_total = sum(int(item.get("score") or 0) for item in question["gradingRubric"])
    if rubric_total <= 0:
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "gradingRubric score total must be greater than 0", status_code=502)
    if rubric_total != 100:
        normalized: list[dict[str, Any]] = []
        running_total = 0
        for index, item in enumerate(question["gradingRubric"]):
            if index == len(question["gradingRubric"]) - 1:
                score = max(0, 100 - running_total)
            else:
                score = max(0, round((int(item.get("score") or 0) / rubric_total) * 100))
                running_total += score
            normalized.append({"point": item["point"], "score": score})
        score_delta = 100 - sum(item["score"] for item in normalized)
        if normalized:
            normalized[-1]["score"] = max(0, normalized[-1]["score"] + score_delta)
        question["gradingRubric"] = normalized
    if question["qualityScore"] < 0 or question["qualityScore"] > 100:
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "qualityScore must be between 0 and 100", status_code=502)
    if not isinstance(question["qualityFlags"], list):
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "qualityFlags must be an array", status_code=502)

    if len(question["title"]) > 255:
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "title is too long", status_code=502)
    if question["questionType"] not in ALLOWED_QUESTION_TYPES:
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "questionType is invalid", status_code=502)
    if question["dimension"] not in ALLOWED_DIMENSIONS:
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "dimension is invalid", status_code=502)
    if question["difficulty"] is None or question["difficulty"] < 1 or question["difficulty"] > 5:
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "difficulty is invalid", status_code=502)

    valid_ids = {unit["knowledgeUnitId"] for unit in knowledge_units}
    unknown_ids = [item for item in question["sourceKnowledgeUnitIds"] if item not in valid_ids]
    if unknown_ids:
        raise QuestionGenerationError(
            "INVALID_GENERATED_QUESTION",
            "sourceKnowledgeUnitIds must come from retrieved knowledge units",
            status_code=502,
            details={"unknownSourceKnowledgeUnitIds": unknown_ids},
        )

    valid_example_ids = {item["exampleQuestionId"] for item in example_questions}
    local_standard_ids = {item["exampleQuestionId"] for item in list_standard_questions()}
    unknown_example_ids = [item for item in question["sourceExampleQuestionIds"] if item not in valid_example_ids]
    if unknown_example_ids:
        # 严格校验：来源 ID 必须来自本次本地检索返回的题目样例。
        strict_validation = _to_bool(config.STRICT_SOURCE_EXAMPLE_VALIDATION)
        if rag_context["ragMode"] == "local" or strict_validation:
            raise QuestionGenerationError(
                "INVALID_GENERATED_QUESTION",
                "sourceExampleQuestionIds must come from retrieved example questions",
                status_code=502,
                details={"unknownSourceExampleQuestionIds": unknown_example_ids},
            )
        local_known_unknown = [item for item in unknown_example_ids if item in local_standard_ids]
        if len(local_known_unknown) == len(unknown_example_ids):
            # ID 属于本地规范题库，只是不在本次检索结果中。
            rag_context["sourceValidationMode"] = "local_strict"
        else:
            rag_context["sourceValidationMode"] = "warning_only"
            _append_quality_flag(question, "sourceExampleQuestionIds 未能在本地规范题库中验证")
    elif question["sourceExampleQuestionIds"]:
        rag_context["sourceValidationMode"] = "local_strict"
    if example_questions and not question["sourceExampleQuestionIds"]:
        _append_quality_flag(question, "未返回规范题目来源标识")
    if not example_questions:
        rag_context["exampleQuestionSimilarityChecked"] = bool(model_snippets)
        if not question["sourceExampleQuestionIds"]:
            question["sourceExampleQuestionIds"] = []

    duplicate_match = check_question_similarity(question["stem"], example_questions)
    if duplicate_match:
        raise QuestionGenerationError(
            "DUPLICATE_EXAMPLE_QUESTION",
            "generated question is too similar to a standard example",
            status_code=502,
            details=duplicate_match,
        )
    snippet_duplicate_match = _check_snippet_similarity(question["stem"], model_snippets)
    if snippet_duplicate_match:
        raise QuestionGenerationError(
            "DUPLICATE_EXAMPLE_QUESTION",
            "generated question is too similar to a retrieved example snippet",
            status_code=502,
            details=snippet_duplicate_match,
        )
    if not example_questions and rag_context["ragMode"] == "api" and not model_snippets:
        _append_quality_flag(question, "无法执行完整范例题相似度校验，原因：未获取到范例题全文")
    _check_answer_similarity(question, example_questions)

    safe_texts = [
        question["title"],
        question["stem"],
        question["standardAnswer"],
        question["explanation"],
        question["teachingObjective"],
        question["expectedSkill"],
        question["difficultyReason"],
        question["qualitySummary"],
        *question["commonMistakes"],
        *question["qualityFlags"],
        *[item["point"] for item in question["gradingRubric"]],
    ]
    if question.get("correctOption"):
        safe_texts.append(question["correctOption"])
    if isinstance(question.get("options"), list):
        safe_texts.extend([str(item) for item in question["options"]])

    _validate_training_safety(question, safe_texts)

    if question["questionType"] != req["question_type"]:
        raise QuestionGenerationError(
            "INVALID_GENERATED_QUESTION",
            "generated questionType does not match request",
            status_code=502,
        )

    if question["questionType"] == "MCQ":
        options = question.get("options")
        if not isinstance(options, list) or len(options) < 4:
            raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "MCQ requires at least 4 options", status_code=502)
        if question.get("correctOption") not in {"A", "B", "C", "D"}:
            raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "MCQ requires correctOption A-D", status_code=502)
    else:
        question["options"] = None
        question["correctOption"] = None

    validation_hints = question.get("validationHints")
    if not isinstance(validation_hints, dict):
        raise QuestionGenerationError("INVALID_GENERATED_QUESTION", "validationHints must be an object", status_code=502)
    validation_hints.setdefault("keywords", question["knowledgeTags"][:2] or req["knowledge_tags"][:2])
    validation_hints.setdefault("minLength", 10 if question["questionType"] != "MCQ" else 1)
    question["validationHints"] = validation_hints
    return question


def _pick_knowledge_point_id(knowledge_units: list[dict[str, Any]]) -> Optional[int]:
    for unit in knowledge_units:
        value = _to_int(unit.get("knowledgePointId"))
        if value is not None:
            return value
    return None


def _pick_module_id(req: dict[str, Any], knowledge_units: list[dict[str, Any]]) -> Optional[int]:
    if req["module_id"] is not None:
        return req["module_id"]
    for unit in knowledge_units:
        value = _to_int(unit.get("moduleId"))
        if value is not None:
            return value
    return None


def _retrieve_standard_examples(req: dict[str, Any]) -> list[dict[str, Any]]:
    # 本地 RAG 始终生效：三种模式均从本地题库取样例，api 模式也不做远程检索。
    if not config.ENABLE_LOCAL_RAG:
        return []
    return retrieve_example_questions(
        knowledge_tags=req["knowledge_tags"],
        dimension=req["dimension"],
        question_type=req["question_type"],
        difficulty=req["difficulty"],
        module_id=req["module_id"],
        course_id=req["course_id"],
        top_k=3,
    )


def _example_question_summary(example_questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "exampleQuestionId": item["exampleQuestionId"],
            "questionType": item["questionType"],
            "difficulty": item["difficulty"],
            "knowledgeTags": item["knowledgeTags"],
            "source": item["source"],
            "sourceDocument": item["sourceDocument"],
            "qualityLevel": item["qualityLevel"],
            "reviewed": item["reviewed"],
        }
        for item in example_questions
    ]


def _build_session_records(
    req: dict[str, Any],
    knowledge_units: list[dict[str, Any]],
    question: dict[str, Any],
    generator: str,
    example_questions: list[dict[str, Any]],
    rag_context: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    profile = get_latest_student_profile(req["user_id"])
    recommendation = _extract_recommendation_context(profile, req)
    training_context = {
        "source": req["source"],
        "dimension": req["dimension"],
        "difficulty": req["difficulty"],
        "questionType": req["question_type"],
        "recommendationId": req["recommendation_id"],
        "knowledgeTags": req["knowledge_tags"],
        "knowledgeUnitIds": question["sourceKnowledgeUnitIds"],
        "knowledgeUnitCount": len(knowledge_units),
        "ragMode": rag_context["ragMode"],
        "retrievalQuery": rag_context["retrievalQuery"],
        "retrievalMetadata": rag_context["retrievalMetadata"],
        "localExampleQuestionIds": rag_context.get("localExampleQuestionIds") or [],
        "difySourceExampleQuestionIds": rag_context.get("difySourceExampleQuestionIds") or [],
        "sourceValidationMode": rag_context.get("sourceValidationMode") or "warning_only",
        "exampleQuestionSimilarityChecked": bool(rag_context.get("exampleQuestionSimilarityChecked")),
        "difyRetrievedExampleSnippets": rag_context.get("difyRetrievedExampleSnippets") or [],
        "exampleQuestionIds": [item["exampleQuestionId"] for item in example_questions],
        "sourceExampleQuestionIds": question.get("sourceExampleQuestionIds") or [],
        "exampleQuestions": _example_question_summary(example_questions),
        "generator": generator,
        "sourceSnapshotId": (profile or {}).get("snapshot_id"),
    }
    diagnose_result = {
        "user_id": req["user_id"],
        "profile_snapshot_id": training_context["sourceSnapshotId"],
        "weak_dimensions": [req["dimension"]],
        "recent_focus": recommendation.get("reason"),
        "weak_knowledge_points": [],
        "generation_constraints": {
            "difficulty": req["difficulty"],
            "question_type": req["question_type"],
            "question_count": 1,
        },
    }
    return diagnose_result, training_context


def persist_generated_question(
    req: dict[str, Any],
    knowledge_units: list[dict[str, Any]],
    question: dict[str, Any],
    generator: str,
    example_questions: list[dict[str, Any]],
    rag_context: dict[str, Any],
) -> dict[str, Any]:
    diagnose_result, training_context = _build_session_records(req, knowledge_units, question, generator, example_questions, rag_context)
    session = create_training_session(
        user_id=req["user_id"],
        class_id=None,
        course_id=req["course_id"],
        profile_snapshot_id=training_context.get("sourceSnapshotId"),
        diagnose_result=diagnose_result,
        training_context=training_context,
    )

    module_id = _pick_module_id(req, knowledge_units)
    knowledge_point_id = _pick_knowledge_point_id(knowledge_units)
    generated_id = f"gq-{uuid4()}"
    row = {
        "question_id": generated_id,
        "question_type": question["questionType"],
        "knowledge_point_id": knowledge_point_id,
        "module_id": module_id,
        "task_id": None,
        "difficulty": str(question["difficulty"]),
        "title": question["title"],
        "stem": question["stem"],
        "options": question.get("options"),
        "answer": question["correctOption"] if question["questionType"] == "MCQ" else question["standardAnswer"],
        "reference_answer": question["standardAnswer"],
        "explanation": question["explanation"],
        "scoring_rubric": question["gradingRubric"],
        "dimension": question["dimension"],
        "knowledgeTags": question["knowledgeTags"],
        "sourceKnowledgeUnitIds": question["sourceKnowledgeUnitIds"],
        "sourceExampleQuestionIds": question["sourceExampleQuestionIds"],
        "ragMode": rag_context["ragMode"],
        "sourceValidationMode": rag_context.get("sourceValidationMode"),
        "difySourceExampleQuestionIds": rag_context.get("difySourceExampleQuestionIds") or [],
        "validationHints": question["validationHints"],
        "teachingObjective": question["teachingObjective"],
        "expectedSkill": question["expectedSkill"],
        "difficultyReason": question["difficultyReason"],
        "commonMistakes": question["commonMistakes"],
        "gradingRubric": question["gradingRubric"],
        "qualityScore": question["qualityScore"],
        "qualitySummary": question["qualitySummary"],
        "qualityFlags": question["qualityFlags"],
        "generator": generator,
        "recommendationId": req["recommendation_id"],
        "source": req["source"],
    }
    saved = save_generated_questions(
        training_session_id=session["training_session_id"],
        questions=[row],
        source_model=generator,
    )
    if not saved:
        raise QuestionGenerationError("SAVE_FAILED", "failed to persist generated question", status_code=500)
    generated_question = get_generated_question(saved[0]["generated_question_id"])
    if not generated_question:
        raise QuestionGenerationError("SAVE_FAILED", "generated question not found after save", status_code=500)
    return {
        "training_session_id": session["training_session_id"],
        "generated_question": generated_question,
        "source_snapshot_id": training_context.get("sourceSnapshotId"),
    }


async def generate_single_training_question(data: dict[str, Any]) -> dict[str, Any]:
    req = _normalize_request(data)
    profile = get_latest_student_profile(req["user_id"])
    recommendation = _extract_recommendation_context(profile, req)
    knowledge_units = retrieve_knowledge_units(req, top_k=5)
    example_questions = _retrieve_standard_examples(req)
    rag_context = _build_rag_context(req, example_questions)
    llm_result = await generate_question_with_llm(req, knowledge_units, recommendation, example_questions, rag_context)
    generator = llm_result["generator"]
    question = validate_generated_question(
        llm_result["payload"],
        req,
        knowledge_units,
        example_questions,
        rag_context,
        llm_result.get("difyMetadata") or {},
    )
    saved = persist_generated_question(req, knowledge_units, question, generator, example_questions, rag_context)
    generated_question = saved["generated_question"]
    return {
        "success": True,
        "generatedQuestionId": generated_question["generated_question_id"],
        "question": {
            "title": question["title"],
            "stem": question["stem"],
            "questionType": question["questionType"],
            "difficulty": question["difficulty"],
            "dimension": question["dimension"],
            "knowledgeTags": question["knowledgeTags"],
            "standardAnswer": question["standardAnswer"],
            "explanation": question["explanation"],
            "sourceKnowledgeUnitIds": question["sourceKnowledgeUnitIds"],
            "sourceExampleQuestionIds": question["sourceExampleQuestionIds"],
            "validationHints": question["validationHints"],
            "teachingObjective": question["teachingObjective"],
            "expectedSkill": question["expectedSkill"],
            "difficultyReason": question["difficultyReason"],
            "commonMistakes": question["commonMistakes"],
            "gradingRubric": question["gradingRubric"],
            "qualityScore": question["qualityScore"],
            "qualitySummary": question["qualitySummary"],
            "qualityFlags": question["qualityFlags"],
            "options": question.get("options"),
            "correctOption": question.get("correctOption"),
        },
        "metadata": {
            "userId": req["user_id"],
            "moduleId": req["module_id"],
            "recommendationId": req["recommendation_id"],
            "generator": generator,
            "knowledgeUnitCount": len(knowledge_units),
            "ragMode": rag_context["ragMode"],
            "sourceValidationMode": rag_context.get("sourceValidationMode"),
            "trainingSessionId": saved["training_session_id"],
            "sourceSnapshotId": saved["source_snapshot_id"],
        },
    }
