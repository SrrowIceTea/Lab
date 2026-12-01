from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime
from difflib import SequenceMatcher
from math import ceil
from typing import Any, Optional

import llm_client
from event_repository import save_learning_event
from question_repository import question_numeric_id
from training_repository import get_generated_question, get_training_session, save_generated_question_attempt

# 主观题 AI 评判：超时后回退到规则打分，避免前端一直转圈
AI_GRADING_TIMEOUT_SECONDS = 30.0


class GeneratedQuestionSubmissionError(Exception):
    def __init__(self, code: str, message: str, *, status_code: int = 400, details: Optional[dict[str, Any]] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}

    def to_detail(self) -> dict[str, Any]:
        detail = {"code": self.code, "message": self.message}
        if self.details:
            detail["details"] = self.details
        return detail


def _json_loads(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def _to_int(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _normalize_text(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "").strip().lower())


def _cjk_ngrams(text: str) -> set[str]:
    terms: set[str] = set()
    for block in re.findall(r"[\u4e00-\u9fff]{2,}", text):
        if len(block) <= 4:
            terms.add(block)
        for size in (2, 3, 4):
            for index in range(0, max(0, len(block) - size + 1)):
                terms.add(block[index : index + size])
    return terms


def _extract_terms(value: Any) -> set[str]:
    text = str(value or "").lower()
    terms = {term for term in re.findall(r"[a-z0-9_+#.-]{2,}", text) if len(term) >= 2}
    terms.update(_cjk_ngrams(text))
    return {term for term in terms if term not in {"the", "and", "with", "this", "that"}}


def _normalize_rubric(value: Any) -> list[dict[str, Any]]:
    raw = value if isinstance(value, list) else []
    rubric: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        point = str(item.get("point") or "").strip()
        if not point:
            continue
        try:
            score = float(item.get("score") or 0)
        except (TypeError, ValueError):
            score = 0
        rubric.append({"point": point, "score": max(0, score)})
    total = sum(item["score"] for item in rubric)
    if total > 0 and total != 100:
        for item in rubric:
            item["score"] = round(item["score"] / total * 100, 2)
    return rubric


def _as_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _keyword_hits(answer: str, keywords: list[str]) -> tuple[list[str], list[str]]:
    normalized_answer = _normalize_text(answer)
    hits: list[str] = []
    misses: list[str] = []
    for keyword in keywords:
        candidates = _keyword_candidates(keyword)
        matched = False
        for candidate in candidates:
            normalized_keyword = _normalize_text(candidate)
            if normalized_keyword and normalized_keyword in normalized_answer:
                matched = True
                break
            candidate_terms = _extract_terms(candidate)
            answer_terms = _extract_terms(answer)
            if candidate_terms and len(candidate_terms & answer_terms) >= max(1, ceil(len(candidate_terms) * 0.35)):
                matched = True
                break
        if matched:
            hits.append(keyword)
        else:
            misses.append(keyword)
    return hits, misses


def _keyword_candidates(value: str) -> list[str]:
    text = str(value or "").strip()
    candidates = [text] if text else []
    candidates.extend(match.strip() for match in re.findall(r"['\"]([^'\"]{2,})['\"]", text))
    for part in re.split(r"[、,，/或和\s]+", text):
        part = part.strip("。；;：:（）()[]【】")
        if len(part) >= 2:
            candidates.append(part)
    seen: set[str] = set()
    result: list[str] = []
    for item in candidates:
        key = _normalize_text(item)
        if key and key not in seen:
            seen.add(key)
            result.append(item)
    return result


def _rubric_match(answer_terms: set[str], answer_text: str, point: str) -> bool:
    point_terms = _extract_terms(point)
    if not point_terms:
        return False
    normalized_answer = _normalize_text(answer_text)
    normalized_point = _normalize_text(point)
    if normalized_point and normalized_point in normalized_answer:
        return True
    overlap = point_terms & answer_terms
    required = max(1, ceil(len(point_terms) * 0.18))
    return len(overlap) >= required


def _level(score: int) -> str:
    if score >= 85:
        return "EXCELLENT"
    if score >= 70:
        return "GOOD"
    if score >= 50:
        return "PARTIAL"
    return "NEEDS_REVIEW"


def _safe_similarity(left: Any, right: Any) -> float:
    normalized_left = _normalize_text(left)
    normalized_right = _normalize_text(right)
    if not normalized_left or not normalized_right:
        return 0.0
    return SequenceMatcher(None, normalized_left, normalized_right).ratio() * 100


def _build_feedback(hit_items: list[dict[str, Any]], missed_items: list[dict[str, Any]], score: int) -> tuple[str, str]:
    if score >= 85:
        feedback = "回答覆盖了主要评分点，表达较完整。"
    elif score >= 70:
        feedback = "回答覆盖了主要知识点，但仍有少量评分点可以补充。"
    elif score >= 50:
        feedback = "回答有部分有效内容，但关键评分点覆盖不够完整。"
    else:
        feedback = "回答目前覆盖的评分点较少，建议回到题目要求逐项补充。"

    if missed_items:
        missed_points = "；".join(item["point"] for item in missed_items[:2])
        suggestion = f"建议补充：{missed_points}。"
    else:
        suggestion = "建议保持当前答题思路，并继续补充依据和边界说明。"
    return feedback, suggestion


def _score_answer(question: dict[str, Any], answer: str) -> dict[str, Any]:
    raw_ai = question.get("raw_ai") or {}
    validation_hints = raw_ai.get("validationHints") or raw_ai.get("validation_hints") or {}
    if not isinstance(validation_hints, dict):
        validation_hints = {}
    keywords = _as_string_list(validation_hints.get("keywords"))
    min_length = _to_int(validation_hints.get("minLength")) or 10
    rubric = _normalize_rubric(raw_ai.get("gradingRubric") or question.get("scoring_rubric"))
    answer_terms = _extract_terms(answer)

    hit_items: list[dict[str, Any]] = []
    missed_items: list[dict[str, Any]] = []
    rubric_score = 0.0
    for item in rubric:
        matched = _rubric_match(answer_terms, answer, item["point"])
        view_item = {"point": item["point"], "score": item["score"], "matched": matched}
        if matched:
            rubric_score += item["score"]
            hit_items.append(view_item)
        else:
            missed_items.append(view_item)

    keyword_hits, keyword_misses = _keyword_hits(answer, keywords)
    keyword_score = (len(keyword_hits) / len(keywords) * 100) if keywords else 50.0
    length_score = 100.0 if len(answer.strip()) >= min_length else max(0.0, len(answer.strip()) / max(min_length, 1) * 50)
    standard_similarity = _safe_similarity(answer, question.get("standard_answer") or question.get("reference_answer") or "")

    if rubric:
        score = round(rubric_score * 0.7 + keyword_score * 0.2 + length_score * 0.1)
    else:
        score = round(keyword_score * 0.5 + standard_similarity * 0.4 + length_score * 0.1)
    score = max(0, min(100, int(score)))
    feedback, suggestion = _build_feedback(hit_items, missed_items, score)
    if keyword_misses and not missed_items:
        suggestion = f"建议补充关键词方向：{'、'.join(keyword_misses[:3])}。"

    return {
        "correctnessScore": score,
        "level": _level(score),
        "feedback": feedback,
        "hitRubricItems": hit_items,
        "missedRubricItems": missed_items,
        "keywordHits": keyword_hits,
        "keywordMisses": keyword_misses,
        "suggestion": suggestion,
        "standardAnswerSimilarity": round(standard_similarity, 2),
        "minLength": min_length,
    }


def _option_letter(value: Any) -> str:
    text = str(value or "").strip().upper()
    if not text:
        return ""
    match = re.match(r"^([A-D])(?:[\.、．:：)）]|\s|$)", text)
    return match.group(1) if match else ""


def _score_mcq(question: dict[str, Any], answer: str) -> dict[str, Any]:
    """客观题判分：只看选项字母是否一致，给出正误解析与复习建议。"""
    raw_ai = question.get("raw_ai") or {}
    correct = _option_letter(raw_ai.get("correctOption") or raw_ai.get("correct_option"))
    if not correct:
        correct = _option_letter(question.get("standard_answer") or question.get("reference_answer"))
    options = question.get("options") or []
    if not isinstance(options, list):
        options = []
    chosen = _option_letter(answer)
    if not chosen:
        # 兼容前端直接提交完整选项文本的情况
        normalized_answer = _normalize_text(answer)
        for option in options:
            option_text = _normalize_text(option)
            if option_text and (option_text == normalized_answer or (normalized_answer and normalized_answer in option_text)):
                chosen = _option_letter(option)
                break

    correct_text = next((str(item) for item in options if _option_letter(item) == correct), "")
    chosen_text = next((str(item) for item in options if _option_letter(item) == chosen), "")
    is_right = bool(chosen) and chosen == correct
    score = 100 if is_right else 0
    explanation = str(question.get("explanation") or "").strip()

    if is_right:
        feedback = f"回答正确，选择 {correct}。"
        suggestion = "这道题涉及的概念已经掌握，可以继续下一题。"
        suggestions = ["保持对概念边界的判断，注意区分相近术语。"]
    elif not chosen:
        feedback = "没有识别到有效选项，请选择一个答案后再提交。"
        suggestion = f"正确答案是 {correct}。"
        suggestions = [f"正确答案是 {correct}，请对照选项说明重新判断一次。"]
    else:
        feedback = f"回答不准确，你选了 {chosen}，正确答案是 {correct}。"
        suggestion = f"建议重点复习：{correct_text or correct}。"
        suggestions = [f"正确答案是 {correct}：{correct_text or correct}", "把错误选项与正确选项的差异说清楚，比记住答案更重要。"]
    if explanation:
        feedback = f"{feedback}{explanation}"

    return {
        "correctnessScore": score,
        "level": "EXCELLENT" if is_right else "NEEDS_REVIEW",
        "feedback": feedback,
        "hitRubricItems": [],
        "missedRubricItems": [],
        "keywordHits": [],
        "keywordMisses": [],
        "suggestion": suggestion,
        "suggestions": suggestions,
        "improvedAnswer": correct_text or (f"正确答案：{correct}" if correct else ""),
        "correctOption": correct or None,
        "chosenOption": chosen or None,
        "standardAnswerSimilarity": 100.0 if is_right else 0.0,
        "minLength": 1,
        "gradedBy": "exact_match",
    }


_GRADING_SYSTEM_PROMPT = (
    "你是一名中学人工智能通识课程的阅卷老师。你要根据题干、参考答案和评分点评判学生作答，"
    "并给出能落地的改进建议。只输出合法 JSON，不要输出 markdown。"
)


def _build_grading_prompt(question: dict[str, Any], answer: str, rubric: list[dict[str, Any]]) -> str:
    raw_ai = question.get("raw_ai") or {}
    payload = {
        "task": "grade_short_answer",
        "question": {
            "title": question.get("title"),
            "stem": question.get("stem"),
            "standardAnswer": question.get("standard_answer") or question.get("reference_answer"),
            "explanation": question.get("explanation"),
            "knowledgeTags": raw_ai.get("knowledgeTags") or raw_ai.get("knowledge_tags") or [],
            "difficulty": question.get("difficulty"),
            "teachingObjective": raw_ai.get("teachingObjective"),
            "commonMistakes": raw_ai.get("commonMistakes") or [],
        },
        "rubric": rubric,
        "studentAnswer": answer,
        "requirements": {
            "score": "0-100 的整数，按评分点覆盖程度给分，不要给同情分也不要过分苛刻",
            "feedback": "1-2 句话的总体评价，先肯定答到的部分，再指出主要不足",
            "hitPoints": "命中的评分点原文数组，没有命中返回空数组",
            "missedPoints": "未覆盖或说得不到位的评分点原文数组",
            "suggestions": "2-3 条具体可执行的改进建议，指出要补哪个概念、怎么补",
            "improvedAnswer": "一份面向中学生的改进示范答案，150 字以内，不能直接复制学生原句，也不能引入题干中不存在的姓名或设定",
            "level": "EXCELLENT(>=85) / GOOD(>=70) / PARTIAL(>=50) / NEEDS_REVIEW(<50)",
        },
    }
    return json.dumps(payload, ensure_ascii=False)


def _normalize_ai_grade(payload: Any, question: dict[str, Any], answer: str, rubric: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not isinstance(payload, dict):
        return None
    grade = payload.get("grade") if isinstance(payload.get("grade"), dict) else payload

    def _pick(*keys: str) -> Any:
        for key in keys:
            if key in grade and grade[key] not in (None, ""):
                return grade[key]
        return None

    raw_score = _pick("score", "correctnessScore")
    try:
        score = int(round(float(raw_score)))
    except (TypeError, ValueError):
        return None
    score = max(0, min(100, score))

    hit_points = [str(item).strip() for item in (_pick("hitPoints", "hit_points") or []) if str(item).strip()]
    missed_points = [str(item).strip() for item in (_pick("missedPoints", "missed_points") or []) if str(item).strip()]
    suggestions = [str(item).strip() for item in (_pick("suggestions") or []) if str(item).strip()]
    improved_answer = str(_pick("improvedAnswer", "improved_answer") or "").strip()
    feedback = str(_pick("feedback", "comment") or "").strip()

    hit_items: list[dict[str, Any]] = []
    missed_items: list[dict[str, Any]] = []
    if rubric:
        for item in rubric:
            point = item["point"]
            matched = any(point == hit or point in hit or hit in point for hit in hit_points) if hit_points else False
            view = {"point": point, "score": item["score"], "matched": matched}
            (hit_items if matched else missed_items).append(view)
    else:
        hit_items = [{"point": point, "score": 0, "matched": True} for point in hit_points]
        missed_items = [{"point": point, "score": 0, "matched": False} for point in missed_points]

    if not feedback:
        if rubric:
            feedback = f"本次覆盖 {len(hit_items)}/{len(rubric)} 个评分点，得分 {score}。"
        else:
            feedback = "已完成评判。"
    if not suggestions:
        suggestions = [f"建议补充：{missed_items[0]['point']}。"] if missed_items else ["回答覆盖较完整，可以继续下一题。"]

    return {
        "correctnessScore": score,
        "level": _level(score),
        "feedback": feedback,
        "hitRubricItems": hit_items,
        "missedRubricItems": missed_items,
        "keywordHits": hit_points,
        "keywordMisses": missed_points,
        "suggestion": suggestions[0],
        "suggestions": suggestions[:3],
        "improvedAnswer": improved_answer or str(question.get("standard_answer") or ""),
        "standardAnswerSimilarity": round(_safe_similarity(answer, question.get("standard_answer") or question.get("reference_answer") or ""), 2),
        "minLength": 10,
        "gradedBy": "ai",
    }


async def _ai_grade_answer(question: dict[str, Any], answer: str) -> Optional[dict[str, Any]]:
    raw_ai = question.get("raw_ai") or {}
    rubric = _normalize_rubric(raw_ai.get("gradingRubric") or question.get("scoring_rubric"))
    messages = llm_client.build_messages(_GRADING_SYSTEM_PROMPT, _build_grading_prompt(question, answer, rubric))
    try:
        payload = await asyncio.wait_for(
            llm_client.chat_json(messages),
            timeout=AI_GRADING_TIMEOUT_SECONDS,
        )
    except Exception:
        return None
    return _normalize_ai_grade(payload, question, answer, rubric)


async def submit_generated_question_answer(
    *,
    generated_question_id: str,
    user_id: int,
    answer: str,
    source: str = "user_profile_recommendation",
) -> dict[str, Any]:
    normalized_answer = str(answer or "").strip()
    if not normalized_answer:
        raise GeneratedQuestionSubmissionError("EMPTY_ANSWER", "answer is required", status_code=400)

    question = get_generated_question(generated_question_id)
    if not question:
        raise GeneratedQuestionSubmissionError("GENERATED_QUESTION_NOT_FOUND", "generated question not found", status_code=404)
    question_type = str(question.get("question_type") or "").upper()
    if question_type == "MCQ":
        result = _score_mcq(question, normalized_answer)
    elif question_type == "SHORT_ANSWER":
        if len(normalized_answer) < 3:
            raise GeneratedQuestionSubmissionError("ANSWER_TOO_SHORT", "answer is too short", status_code=400)
        ai_result = await _ai_grade_answer(question, normalized_answer)
        if ai_result:
            result = ai_result
        else:
            # 大模型不可用/超时：退回规则打分，同时补上建议与示范答案
            result = _score_answer(question, normalized_answer)
            result["gradedBy"] = "rule_fallback"
            result["suggestions"] = [result["suggestion"]]
            result["improvedAnswer"] = str(question.get("standard_answer") or question.get("reference_answer") or "")
    else:
        raise GeneratedQuestionSubmissionError("UNSUPPORTED_QUESTION_TYPE", "unsupported question type", status_code=400)
    submitted_at = datetime.utcnow()
    training_session = get_training_session(str(question["training_session_id"])) or {}
    attempt_payload = {
        "answerText": normalized_answer,
        "feedback": result,
        "source": source,
        "submittedAt": submitted_at.isoformat(),
    }
    attempt = save_generated_question_attempt(
        training_session_id=str(question["training_session_id"]),
        generated_question_id=str(question["generated_question_id"]),
        user_id=int(user_id),
        answer=attempt_payload,
        is_correct=result["correctnessScore"] >= 70,
        score=float(result["correctnessScore"]),
        cost_time=None,
        submission_id=None,
        profile_rebuild_snapshot_id=None,
    )

    raw_ai = question.get("raw_ai") or {}
    event_payload = {
        "event_type": "GENERATED_QUESTION_SUBMIT",
        "user_id": user_id,
        "class_id": training_session.get("class_id"),
        "course_id": training_session.get("course_id"),
        "module_id": question.get("module_id"),
        "task_id": question.get("task_id"),
        "question_id": question_numeric_id(question.get("generated_question_id")),
        "event_time": submitted_at,
        "source": source or "user_profile_recommendation",
        "generatedQuestionId": question.get("generated_question_id"),
        "attemptId": attempt["attempt_id"],
        "questionType": question.get("question_type"),
        "dimension": raw_ai.get("dimension"),
        "difficulty": question.get("difficulty"),
        "correctnessScore": result["correctnessScore"],
        "level": result["level"],
        "gradedBy": result.get("gradedBy") or "rule",
        "knowledgeTags": raw_ai.get("knowledgeTags") or raw_ai.get("knowledge_tags") or [],
        "answerLength": len(normalized_answer),
        "request_id": attempt["attempt_id"],
    }
    learning_event = save_learning_event(event_payload)

    return {
        "success": True,
        "generatedQuestionId": question["generated_question_id"],
        "trainingSessionId": str(question["training_session_id"]),
        "attemptId": attempt["attempt_id"],
        "correctnessScore": result["correctnessScore"],
        "level": result["level"],
        "feedback": result["feedback"],
        "hitRubricItems": result["hitRubricItems"],
        "missedRubricItems": result["missedRubricItems"],
        "keywordHits": result["keywordHits"],
        "keywordMisses": result["keywordMisses"],
        "suggestion": result["suggestion"],
        "suggestions": result.get("suggestions") or [result["suggestion"]],
        "improvedAnswer": result.get("improvedAnswer") or "",
        "gradedBy": result.get("gradedBy") or "rule",
        "correctOption": result.get("correctOption") or None,
        "chosenOption": result.get("chosenOption") or None,
        "submittedAt": attempt["submitted_at"],
        "learningEventId": learning_event.get("event_id"),
    }
