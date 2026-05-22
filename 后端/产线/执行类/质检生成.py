# -*- coding: utf-8 -*-
"""质检生成公共逻辑。"""

from __future__ import annotations

import base64
import concurrent.futures
import copy
import json
import os
import re
import ssl
import tempfile
import warnings
from datetime import UTC, datetime
from typing import Any

import urllib3
from tqdm import tqdm

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.配置类.路径 import resolve_project_path
from 后端.产线.执行类.落盘 import JsonlBatchWriter
from tools.main import run_single_call

warnings.filterwarnings("ignore", category=urllib3.exceptions.InsecureRequestWarning)
ssl._create_default_https_context = ssl._create_unverified_context

CONFIG = PipelineConfig()


def build_default_qc_stages() -> dict[str, dict[str, Any]]:
    """返回默认质检阶段配置。"""

    return {
        "query_quality": {
            "name": "query_quality",
            "mode": "text",
            "pass_threshold": 3,
            "prompt_builder": build_query_quality_prompt,
            "text_creator": "query",
        },
        "overall_quality": {
            "name": "overall_quality",
            "mode": "text_image",
            "pass_threshold": 3,
            "prompt_builder": build_qc_prompt,
            "text_creator": "overall",
        },
        "continuation_quality": {
            "name": "continuation_quality",
            "mode": "text",
            "pass_threshold": 3,
            "prompt_builder": build_continuation_qc_prompt,
            "text_creator": "last_turn",
        },
        "query_vqa_precheck": {
            "name": "query_vqa_precheck",
            "mode": "text_image",
            "pass_threshold": 3,
            "prompt_builder": build_query_vqa_precheck_prompt,
            "text_creator": "query",
        },
    }


def encode_image(image_path: str) -> str | None:
    """图片转 base64。

    输入：本地图片路径。
    输出：可直接塞进多模态请求里的 base64 字符串，失败则返回 None。
    """

    try:
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")
    except FileNotFoundError:
        print(f"图片未找到: {image_path}")
    except Exception as exc:
        print(f"图片编码失败: {exc}")
    return None


def load_checked_data(checked_file_path: str) -> dict[Any, dict[str, Any]]:
    """加载已质检结果。

    输入：历史质检文件路径。
    输出：按 id 索引的已质检记录，用于跳过重复样本。
    """

    checked_data_map: dict[Any, dict[str, Any]] = {}
    resolved = resolve_project_path(checked_file_path)
    assert resolved is not None
    if not os.path.exists(resolved):
        print(f"未找到已质检文件：{checked_file_path}，将全新质检")
        return checked_data_map
    count = 0
    with open(resolved, "r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                data_id = data.get("id")
                if "label" in data:
                    checked_data_map[data_id] = data
                    count += 1
            except Exception:
                continue
    print(f"✅ 已加载 {count} 条历史质检结果，将自动跳过重复ID")
    return checked_data_map


def auto_save_results(new_items: list[dict[str, Any]], output_path: str) -> None:
    """追加保存本轮新增结果。

    输入：本批质检结果和目标文件。
    输出：追加写入 jsonl。
    """

    resolved = resolve_project_path(output_path)
    assert resolved is not None
    with open(resolved, "a", encoding="utf-8") as file:
        for item in new_items:
            file.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"💾 自动保存完成 | 本次保存：{len(new_items)} 条")


def deduplicate_final_results(output_path: str) -> None:
    """对最终输出文件按 id 去重。

    输入：最终质检输出文件。
    输出：原地重写，只保留每个 id 的最后一条记录。
    """

    resolved = resolve_project_path(output_path)
    assert resolved is not None
    if not os.path.exists(resolved):
        return
    final_map: dict[Any, dict[str, Any]] = {}
    with open(resolved, "r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                data_id = data.get("id")
                if data_id is not None:
                    final_map[data_id] = data
            except Exception:
                continue
    with open(resolved, "w", encoding="utf-8") as file:
        for item in final_map.values():
            file.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"\n✅ 最终去重完成：共保留 {len(final_map)} 条唯一数据")


def smart_parse_json(content: str) -> dict[str, Any] | None:
    """智能解析 JSON。

    输入：模型返回文本。
    输出：尽量解析出的 JSON 字典，解析失败返回 None。
    """

    content = content.strip()
    try:
        return json.loads(content)
    except Exception:
        pass
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if lines:
        try:
            return json.loads(lines[-1])
        except Exception:
            pass
    matches = re.findall(r"\{.*\}", content, re.DOTALL)
    for match in reversed(matches):
        try:
            return json.loads(match)
        except Exception:
            continue
    return None


def extract_result_content_text(result: dict[str, Any]) -> str:
    """从模型返回里抽取可解析的主文本内容。"""

    content_parts = result.get("content_parts", "")
    if isinstance(content_parts, str):
        return content_parts.strip()
    if isinstance(content_parts, dict):
        content = content_parts.get("content", "")
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            return "\n".join(
                str(part.get("text", "")).strip()
                for part in content
                if isinstance(part, dict)
            ).strip()
        return str(content).strip()
    if isinstance(content_parts, list):
        texts: list[str] = []
        for part in content_parts:
            if isinstance(part, dict):
                if "content" in part and isinstance(part["content"], str):
                    texts.append(part["content"].strip())
                elif "text" in part:
                    texts.append(str(part.get("text", "")).strip())
            else:
                texts.append(str(part).strip())
        return "\n".join(item for item in texts if item).strip()
    return str(content_parts).strip()


def extract_user_query(item: dict[str, Any]) -> str:
    """从 conversations 或 messages 提取用户问题。

    输入：原始样本记录。
    输出：清洗后的用户 query 文本。
    """

    # 兼容旧格式 conversations 和新格式 messages。
    messages = item.get("conversations") or item.get("messages", [])
    if len(messages) < 2:
        return ""
    user_raw = messages[1].get("content", "")
    if isinstance(user_raw, list):
        user_raw = "".join(
            part.get("content", "") if isinstance(part, dict) else str(part)
            for part in user_raw
        )
    user_raw = re.sub(r"^<image>\s*", "", user_raw)
    user_raw = re.split(r"<\|im_start\|>assistant", user_raw, maxsplit=1)[0]
    user_raw = re.sub(r"<\|im_end\|>", "", user_raw)
    return user_raw.strip()


def build_qc_prompt(user_query: str, message: str, final_answer: str) -> str:
    """构建质检 prompt。

    输入：用户问题、工具过程、最终答案。
    输出：可直接送入模型的质检提示词。
    """

    # 质检模型只需要看到用户问题、工具过程和最终答案。
    system_prompt = """
请你作为数据质检员，对输入的单条数据和对应的图片信息进行质检，严格遵循以下规则，最终输出固定格式的质检结果。
## 详细质检规则（按优先级排序，满足任一丢弃条件即判定为丢弃）
1.校验user_query：若用户提问无法理解、无法回答，判定为丢弃，原因固定为「用户query语义残缺无法回答」。如果用户要求P图或非问答操作，判定为丢弃，原因固定为「用户query无法做答」
2.校验message：
A．校验搜索关键词来源有效性，文搜关键词仅可借鉴用户query、图片中的信息、上一轮工具返回的信息，不得虚拟编造，若存在不合理的编造关键词，判定为丢弃，原因固定为「文搜关键词编造」。
B. 校验搜索方向合理性，文搜关键词如为单一实体名称，并且搜索结果对问题解答完全没用帮助，判定为丢弃，原因固定为「搜索方向不合适」。
C．校验tool_result相关性，① 若工具所有返回结果中全部无相关、无任何有效信息，无法支撑最终答案；② 若工具所有结果和query或图片完全不相关、完全搜索偏离，均判定为丢弃，原因统一固定为「工具返回信息无关无效」。
3.校验final_answer：
A. 严格校验正确性，必须符合图片和问题要求，必须正面回答用户提问，否则判定为丢弃，原因固定为「答案错误」。
B. 校验语法是否合理，回答是否流畅，是否出现语言重复冗余表达，原因固定为「接续不合理」。
4.若以上所有校验项均无问题，判定为合格，原因留空。
### 格式：**输出固定为一个json**，无其他内容（必须严格遵守，不可修改结构、字段名）
{{"label":"合格","reason":""}}
或
{{"label":"丢弃","reason":"主要不合格原因，值为上述原因之一"}}
### 注意事项
•若数据同时存在多个不合格问题，仅填写第一个原因。
•所有丢弃原因均使用指定统一文案，不可自行编造。
### 执行要求
请严格按照上述规则执行质检，先逐一校验所有质检项，再输出固定格式的结果，不添加任何多余说明，确保输出可直接用于数据标注。

## 输入数据
输入数据包含以下字段，请对照图片进行质检：
•用户提问内容user_query：{user_query}
•工具调用情况message，包括了每轮工具的类型、参数和结果：{message}
•助手最终输出答案final_answer: {final_answer}
"""
    return system_prompt.format(
        user_query=user_query,
        message=message,
        final_answer=final_answer,
    )


def build_continuation_qc_prompt(
    user_query: str,
    message: str,
    final_answer: str,
) -> str:
    """构建接续话术质检 prompt。"""

    return """
请你作为多轮对话接续质检员，判断助手最后一句接续是否自然、贴合用户问题和前文过程。
你只关注接续表达质量，不评估事实正确性。

请输出固定 json，不要输出其他内容：
{"score": 0-5, "label": "合格或丢弃", "reason": "若丢弃只允许填写接续不合理，否则为空"}

评分标准：
0-1：明显不通顺、跳脱、答非所问
2：基本能接上，但生硬、啰嗦或意图偏离
3：可接受，有轻微不自然
4：自然流畅，能承接上下文
5：非常自然，像真实对话

判定规则：
- score >= 3 时 label 必须为"合格"
- score < 3 时 label 必须为"丢弃"，reason 必须为"接续不合理"

输入：
用户问题：{user_query}
中间过程：{message}
最终回复：{final_answer}
""".format(
        user_query=user_query,
        message=message,
        final_answer=final_answer,
    )


def build_query_vqa_precheck_prompt(
    user_query: str,
    message: str,
    final_answer: str,
) -> str:
    """构建 query 是否适合 VQA 的预检 prompt。"""

    return """
请你作为 VQA 数据预检员，判断该用户 query 是否适合做图像问答数据。
你可以结合图片和 query 本身来判断，但不需要依赖中间过程或最终答案的正确性。

请输出固定 json，不要输出其他内容：
{{"score": 0-5, "label": "合格或丢弃", "reason": "若丢弃填写固定原因，否则为空"}}

评分标准：
0：完全不适合，非问答或与图像无关
1：几乎无法回答，语义严重残缺
2：勉强可理解，但不适合作为稳定 VQA 样本
3：基本适合，存在少量歧义
4：适合 VQA
5：非常适合 VQA，问题清晰且依赖图像

丢弃原因只允许使用以下其一：
- 用户query语义残缺无法回答
- 用户query无法做答

判定规则：
- score >= 3 时 label 必须为"合格"，reason 为空
- score < 3 时 label 必须为"丢弃"，reason 从上面两个固定原因里选一个

输入：
用户问题：{user_query}
中间过程：{message}
最终回复：{final_answer}
    """.format(
        user_query=user_query,
        message=message,
        final_answer=final_answer,
    )


def build_query_quality_prompt(
    user_query: str,
    message: str,
    final_answer: str,
) -> str:
    """构建 query 质量质检 prompt。"""

    return """
请你作为 query 质量质检员，只对用户问题本身打分，不需要看中间过程或最终答案。

请输出固定 json，不要输出其他内容：
{{"score": 0-5, "label": "合格或丢弃", "reason": "若丢弃填写固定原因，否则为空"}}

评分标准：
0：无法理解
1：语义严重残缺
2：勉强可理解，但不稳定
3：基本合格
4：清晰自然
5：非常清晰，适合做高质量 VQA query

丢弃原因只允许使用以下其一：
- 用户query语义残缺无法回答
- 用户query无法做答

判定规则：
- score >= 3 时 label 必须为"合格"，reason 为空
- score < 3 时 label 必须为"丢弃"，reason 从上面两个固定原因里选一个

用户问题：{user_query}
""".format(
        user_query=user_query,
    )


def _resolve_image_path(item: dict[str, Any]) -> str | None:
    """把质检输入中的图片字段转换成可读取路径。"""
    raw_image = item.get("image")
    if not raw_image:
        return None
    if isinstance(raw_image, list):
        if not raw_image:
            return None
        img_path_original = raw_image[0]
    else:
        img_path_original = raw_image
    image_name = os.path.basename(img_path_original)
    if "huiliu" in img_path_original:
        return os.path.join(CONFIG.qc_image_root_huiliu, image_name)
    replaced = img_path_original.replace(
        "/home/ma-user/work/dataset/sft_data_for_worldseek/multimodal/vqa/20260116/vqa_dsvl_dataset",
        "",
    )
    replaced = replaced.replace("vqa_dsvl_dataset", "")
    replaced = replaced.lstrip("/\\")
    return os.path.join(CONFIG.qc_image_root_base, replaced)


def _build_stage_prompt(
    stage: dict[str, Any],
    *,
    payload: dict[str, Any],
) -> str:
    """根据阶段配置构建 prompt。"""

    prompt_builder = stage.get("prompt_builder") or build_qc_prompt
    try:
        return prompt_builder(payload)
    except TypeError:
        return prompt_builder(
            user_query=payload["user_query"],
            message=payload["message"],
            final_answer=payload["final_answer"],
        )


def _normalize_message_content(content: Any) -> str:
    """把消息内容转成纯文本。"""

    if isinstance(content, list):
        return "".join(
            part.get("content", "") if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content)


def _build_qc_message_candidates(item: dict[str, Any]) -> list[dict[str, Any]]:
    """构建用于质检阶段筛选的消息序列。"""

    messages = item.get("conversations") or item.get("messages", [])
    if len(messages) >= 2:
        return list(messages[2:])
    return []


def create_query_text_payload(item: dict[str, Any]) -> dict[str, Any]:
    """构造只看 query 的文本视图。"""

    query = str(item.get("query") or item.get("user_query") or "")
    if query.startswith("<image>\n"):
        query = query[len("<image>\n"):]
    return {
        "user_query": query,
        "message": "[]",
        "final_answer": "",
        "record": item,
        "messages": [],
    }


def create_overall_text_payload(item: dict[str, Any]) -> dict[str, Any]:
    """构造整体质检需要的文本视图。"""

    messages = item.get("conversations") or item.get("messages", [])
    selected_messages = _build_qc_message_candidates(item)
    final_answer = _normalize_message_content(messages[-1].get("content", "")) if messages else str(item.get("final_answer") or "")
    return {
        "user_query": extract_user_query(item),
        "message": json.dumps(selected_messages, ensure_ascii=False, indent=2),
        "final_answer": final_answer,
        "record": item,
        "messages": selected_messages,
    }


def create_last_turn_text_payload(item: dict[str, Any]) -> dict[str, Any]:
    """构造只看最后一轮对话的文本视图。"""

    messages = item.get("conversations") or item.get("messages", [])
    candidates = _build_qc_message_candidates(item)
    selected_messages = list(candidates[-1:]) if candidates else []
    final_answer = _normalize_message_content(messages[-1].get("content", "")) if messages else str(item.get("final_answer") or "")
    return {
        "user_query": extract_user_query(item),
        "message": json.dumps(selected_messages, ensure_ascii=False, indent=2),
        "final_answer": final_answer,
        "record": item,
        "messages": selected_messages,
    }


def create_query_only_text_payload(item: dict[str, Any]) -> dict[str, Any]:
    """构造只依赖 query 的文本视图。"""

    return create_query_text_payload(item)


def _get_text_creator_registry() -> dict[str, Any]:
    """返回 text creator 注册表。"""

    return {
        "query": create_query_text_payload,
        "overall": create_overall_text_payload,
        "last_turn": create_last_turn_text_payload,
        "query_only": create_query_only_text_payload,
    }


def build_stage_input_payload(
    item: dict[str, Any],
    stage: dict[str, Any],
) -> dict[str, Any]:
    """按 stage 配置组装 prompt 输入数据。"""

    creator_name = stage.get("text_creator", "overall")
    registry = _get_text_creator_registry()
    if creator_name not in registry:
        raise ValueError(f"未知 text_creator: {creator_name}")
    return registry[creator_name](item)


def _normalize_stage_result(
    result_json: dict[str, Any],
    *,
    stage: dict[str, Any],
    model: str,
) -> dict[str, Any] | None:
    """规范化单轮质检结果。"""

    if "score" not in result_json:
        return None
    try:
        score = int(result_json["score"])
    except (TypeError, ValueError):
        return None
    pass_threshold = int(stage.get("pass_threshold", 3))
    label = result_json.get("label")
    if label not in {"合格", "丢弃"}:
        label = "合格" if score >= pass_threshold else "丢弃"
    reason = result_json.get("reason", "")
    return {
        "score": score,
        "pass": score >= pass_threshold,
        "label": label,
        "reason": reason,
        "mode": stage.get("mode", "text_image"),
        "model": model,
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }


def apply_qc_stage_to_record(
    item: dict[str, Any],
    stage: dict[str, Any],
    checked_data_map: dict[Any, dict[str, Any]] | None = None,
    model: str = CONFIG.qc_model_name,
    force: bool = False,
) -> dict[str, Any] | None:
    """对单条记录执行指定质检阶段，并把结果写入 qc_results。"""

    checked_data_map = checked_data_map or {}
    stage_name = stage["name"]
    data_id = item.get("id")
    existing_stage_result = (
        item.get("qc_results", {}).get(stage_name)
        if isinstance(item.get("qc_results"), dict)
        else None
    )
    if existing_stage_result is not None and not force:
        return item
    cached_item = checked_data_map.get(data_id)
    if cached_item and not force:
        cached_stage_result = (
            cached_item.get("qc_results", {}).get(stage_name)
            if isinstance(cached_item.get("qc_results"), dict)
            else None
        )
        if cached_stage_result is None and stage_name == "overall_quality" and "label" in cached_item:
            cached_stage_result = {
                "score": stage.get("pass_threshold", 3),
                "pass": cached_item.get("label") == "合格",
                "label": cached_item.get("label", ""),
                "reason": cached_item.get("reason", ""),
                "mode": stage.get("mode", "text_image"),
                "model": model,
                "checked_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            }
        if cached_stage_result is not None:
            merged = copy.deepcopy(item)
            merged.setdefault("qc_results", {})
            merged["qc_results"][stage_name] = cached_stage_result
            if stage_name == "overall_quality":
                merged["label"] = cached_stage_result["label"]
                merged["reason"] = cached_stage_result["reason"]
            return merged
    try:
        payload = build_stage_input_payload(item, stage)
        text_prompt = _build_stage_prompt(
            stage,
            payload=payload,
        )
        prompt_content: list[dict[str, Any]] = []
        if stage.get("mode", "text_image") == "text_image":
            image_path = _resolve_image_path(item)
            if not image_path:
                return None
            base64_image = encode_image(image_path)
            if not base64_image:
                return None
            prompt_content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{base64_image}",
                        "detail": "high",
                    },
                }
            )
        prompt_content.append({"type": "text", "text": text_prompt})
        prompt = [{"role": "user", "content": prompt_content}]
        result = run_single_call(prompt, model=model)
        if not result:
            return None
        content = extract_result_content_text(result)
        separator = "</think>"
        if separator in content:
            content = content.split(separator)[-1].strip()
        result_json = smart_parse_json(content)
        normalized = _normalize_stage_result(result_json or {}, stage=stage, model=model)
        if normalized is None:
            print(f"⚠️ AI返回无法解析: {content[:150]}")
            return None
        updated = copy.deepcopy(item)
        updated.setdefault("qc_results", {})
        updated["qc_results"][stage_name] = normalized
        if stage_name == "overall_quality":
            updated["label"] = normalized["label"]
            updated["reason"] = normalized["reason"]
        print(f"ID {data_id} 阶段 {stage_name} 质检完成: {normalized['score']}")
        return updated
    except Exception as exc:
        print(f"处理数据 {item.get('id')} 失败: {str(exc)[:100]}")
        return None


def process_single_item(
    item: dict[str, Any],
    checked_data_map: dict[Any, dict[str, Any]] | None = None,
    model: str = CONFIG.qc_model_name,
) -> dict[str, Any] | None:
    """处理单条数据。

    输入：单条待质检样本、历史质检缓存和模型名。
    输出：带 `label` / `reason` 的质检结果，失败则返回 None。
    """

    # 已质检过的样本直接复用，避免重复跑模型。
    checked_data_map = checked_data_map or {}
    data_id = item.get("id")
    if data_id in checked_data_map and "label" in checked_data_map[data_id]:
        print(f"ID {data_id} 已存在于历史结果，直接复用")
        return checked_data_map[data_id]
    return apply_qc_stage_to_record(
        item,
        build_default_qc_stages()["overall_quality"],
        checked_data_map=checked_data_map,
        model=model,
    )


def run_qc_stage_records(
    records: list[dict[str, Any]],
    *,
    stage_name: str,
    stages: dict[str, dict[str, Any]] | None = None,
    checked_data_map: dict[Any, dict[str, Any]] | None = None,
    max_workers: int = CONFIG.qc_max_workers,
    output_file: str | None = None,
    save_batch_size: int = 50,
    flush_interval_seconds: float = 3.0,
    model: str = CONFIG.qc_model_name,
    force: bool = False,
) -> list[dict[str, Any]]:
    """对记录批量执行指定质检阶段。"""

    stage_map = stages or build_default_qc_stages()
    if stage_name not in stage_map:
        raise ValueError(f"未知质检阶段: {stage_name}")
    stage = stage_map[stage_name]
    checked_data_map = checked_data_map or {}
    if not records:
        return []
    processed: list[dict[str, Any]] = []
    writer = JsonlBatchWriter(
        output_file,
        batch_size=save_batch_size,
        flush_interval_seconds=flush_interval_seconds,
    ) if output_file else None
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(
                    apply_qc_stage_to_record,
                    item,
                    stage,
                    checked_data_map,
                    model,
                    force,
                )
                for item in records
            ]
            for future in tqdm(
                concurrent.futures.as_completed(futures),
                total=len(futures),
                desc=f"质检 {stage_name}",
            ):
                result = future.result()
                if result:
                    processed.append(result)
                    if writer:
                        writer.add(result)
    finally:
        if writer:
            writer.close()
    return processed


def run_qc_records(
    records: list[dict[str, Any]],
    checked_data_map: dict[Any, dict[str, Any]] | None = None,
    max_workers: int = CONFIG.qc_max_workers,
    output_file: str | None = None,
    save_batch_size: int = 50,
    flush_interval_seconds: float = 3.0,
    force: bool = False,
) -> list[dict[str, Any]]:
    """对内存中的记录执行质检。

    输入：待质检记录列表。
    输出：质检完成后的记录列表。
    """

    # 这层只做并发质检，不负责读写文件。
    checked_data_map = checked_data_map or {}
    if not records:
        return []
    return run_qc_stage_records(
        records,
        stage_name="overall_quality",
        stages=build_default_qc_stages(),
        checked_data_map=checked_data_map,
        max_workers=max_workers,
        output_file=output_file,
        save_batch_size=save_batch_size,
        flush_interval_seconds=flush_interval_seconds,
        force=force,
    )


def overwrite_jsonl_file(output_path: str, records: list[dict[str, Any]]) -> None:
    """原地重写 JSONL 文件。"""

    resolved = resolve_project_path(output_path)
    assert resolved is not None
    parent_dir = os.path.dirname(resolved) or "."
    os.makedirs(parent_dir, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=parent_dir,
        prefix=f"{os.path.basename(resolved)}.",
        suffix=".tmp",
        delete=False,
    ) as file:
        temp_path = file.name
        for item in records:
            file.write(json.dumps(item, ensure_ascii=False) + "\n")
    os.replace(temp_path, resolved)


def filter_records_by_qc_threshold(
    records: list[dict[str, Any]],
    *,
    stage_name: str,
    min_score: int | None = None,
    require_pass: bool = False,
) -> list[dict[str, Any]]:
    """按指定质检阶段阈值过滤记录。"""

    kept: list[dict[str, Any]] = []
    for item in records:
        stage_result = item.get("qc_results", {}).get(stage_name)
        if not isinstance(stage_result, dict):
            continue
        if require_pass and not stage_result.get("pass", False):
            continue
        if min_score is not None and int(stage_result.get("score", -1)) < min_score:
            continue
        kept.append(item)
    return kept


def _load_jsonl_records(
    input_path: str,
    *,
    max_sample_count: int | None = None,
) -> list[dict[str, Any]]:
    """读取 jsonl 记录列表。"""

    if input_path.endswith(".json"):
        resolved = resolve_project_path(input_path)
        assert resolved is not None
        with open(resolved, "r", encoding="utf-8") as file:
            content = file.read().strip()
        if not content:
            return []
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            return []
        if not isinstance(data, list):
            return []
        if max_sample_count is not None:
            return data[:max_sample_count]
        return data

    data_list: list[dict[str, Any]] = []
    resolved = resolve_project_path(input_path)
    assert resolved is not None
    with open(resolved, "r", encoding="utf-8") as file:
        for line in tqdm(file, desc="读取数据"):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                data_list.append(data)
                if max_sample_count is not None and len(data_list) >= max_sample_count:
                    break
            except Exception:
                continue
    return data_list


def process_jsonl_file_inplace(
    input_path: str,
    *,
    stage_name: str,
    stages: dict[str, dict[str, Any]] | None = None,
    checked_file_path: str | None = None,
    max_sample_count: int = CONFIG.qc_max_sample_count,
    max_workers: int = CONFIG.qc_max_workers,
    model: str = CONFIG.qc_model_name,
    force: bool = False,
) -> list[dict[str, Any]]:
    """对源 jsonl 原地写回指定质检阶段结果。"""

    checked_data_map = (
        load_checked_data(checked_file_path) if checked_file_path else {}
    )
    data_list = _load_jsonl_records(input_path, max_sample_count=max_sample_count)
    processed = run_qc_stage_records(
        data_list,
        stage_name=stage_name,
        stages=stages,
        checked_data_map=checked_data_map,
        max_workers=max_workers,
        model=model,
        force=force,
    )
    overwrite_jsonl_file(input_path, processed)
    return processed


def filter_jsonl_file_inplace(
    input_path: str,
    *,
    stage_name: str,
    min_score: int | None = None,
    require_pass: bool = False,
) -> list[dict[str, Any]]:
    """按阈值原地过滤 jsonl。"""

    data_list = _load_jsonl_records(input_path)
    kept = filter_records_by_qc_threshold(
        data_list,
        stage_name=stage_name,
        min_score=min_score,
        require_pass=require_pass,
    )
    overwrite_jsonl_file(input_path, kept)
    return kept


def process_jsonl_file(
    input_path: str,
    checked_file_path: str,
    output_path: str | None = None,
    max_sample_count: int = CONFIG.qc_max_sample_count,
    max_workers: int = CONFIG.qc_max_workers,
    auto_save_batch: int = CONFIG.qc_auto_save_batch,
) -> list[dict[str, Any]]:
    """处理质检主流程。

    输入：质检源文件、历史已质检文件和输出文件。
    输出：本次实际处理过的质检结果列表。
    """

    checked_data_map = load_checked_data(checked_file_path)
    data_list = _load_jsonl_records(input_path, max_sample_count=max_sample_count)
    print(f"本次读取 {len(data_list)} 条数据")
    final_output_path = output_path or input_path.replace(".jsonl", "_checked.jsonl")
    processed = run_qc_records(
        data_list,
        checked_data_map=checked_data_map,
        max_workers=max_workers,
        output_file=final_output_path,
        save_batch_size=auto_save_batch,
    )
    deduplicate_final_results(final_output_path)
    print(f"\n🎉 全部处理完成！最终有效结果：{len([item for item in processed if item])} 条")
    return processed


def main(
    input_file: str = CONFIG.qc_default_input_file,
    checked_file: str = CONFIG.qc_default_checked_file,
) -> list[dict[str, Any]]:
    """命令行入口。

    输入：默认质检输入与历史结果文件。
    输出：质检结果列表。
    """
    from 后端.产线.应用层.质检服务 import run_qc_file

    return run_qc_file(
        input_file=input_file,
        checked_file=checked_file,
    )


if __name__ == "__main__":
    main()
