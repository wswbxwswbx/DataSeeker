# -*- coding: utf-8 -*-
"""工具轮生成公共逻辑。"""

from __future__ import annotations

import ast
import concurrent.futures
import json
import logging
import os
import random
import threading
import traceback
from typing import Any

from tqdm import tqdm

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.配置类.路径 import resolve_project_path
from 后端.产线.执行类.工具轮状态 import (
    GENERATION_TERMINAL_STATES,
    classify_generation_state,
)
from 后端.产线.执行类.首轮生成 import process_first_round_record
from tools.connect2dasou_xgate import postprocess_xgate_result, request_dasou
from tools.dataset_utils import process_image
from tools.main import run_single_call
from tools.utils import extract_rag_plan
from tools.vision_agg import extWebInfo, get_9_position, get_webInfo, img2base64
from 后端.产线.执行类.落盘 import JsonlBatchWriter


CONFIG = PipelineConfig()


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    encoding="utf-8",
)
logger = logging.getLogger(__name__)
FILE_LOCK = threading.Lock()


def normalize_generation_record(record: dict[str, Any]) -> dict[str, Any]:
    """规范化统一生成记录视图。"""

    image_id = str(record.get("image_id") or record.get("image") or "")
    image_path = str(record.get("image_path") or (resolve_image_path(image_id) if image_id else ""))
    final_gemini_ann = record.get("final_gemini_ann")
    if final_gemini_ann:
        normalized_final_ann = list(final_gemini_ann)
    elif record.get("gemini_ann"):
        normalized_final_ann = [record.get("gemini_ann")]
    else:
        normalized_final_ann = []
    data = {
        **record,
        "messages": list(record.get("messages") or []),
        "final_gemini_ann": normalized_final_ann,
        "question": record.get("question") or record.get("query") or "",
        "image_path": image_path,
    }
    clean_data_item(data)
    return data


def is_repetition_garbage(text: str, threshold: float = 0.3) -> bool:
    """检测文本是否为重复垃圾内容。"""

    import re

    if not text or len(text) < 20:
        return False
    patterns = [
        r"</?think>",
        r"</?tool_call>",
        r'"name"\s*:',
        r'"arguments"\s*:',
        r'"bounding_box"\s*:',
        "image_search",
    ]
    clean_text = re.sub("|".join(patterns), "", text, flags=re.IGNORECASE)
    clean_text = re.sub(r"\s+", "", clean_text)
    if len(clean_text) < 10:
        return False
    char_rate = 1 - len(set(clean_text)) / len(clean_text)
    ngrams = [clean_text[i : i + 4] for i in range(len(clean_text) - 3)]
    ngram_rate = 1 - len(set(ngrams)) / len(ngrams) if ngrams else 0
    return ngram_rate > threshold or (len(clean_text) > 100 and char_rate > 0.85)


def deduplicate_list(input_list: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """列表去重，保留顺序。"""

    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in input_list:
        if item.get("content") == "<tool_response>\n</tool_response>":
            result.append(item)
            continue
        key = json.dumps(item, sort_keys=True)
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def clean_data_item(data_item: dict[str, Any]) -> None:
    """清理对话与标注数据中的重复/无效内容。

    输入：包含 `messages` 的单条记录。
    输出：原地修改 `messages`，删除重复 assistant 文本和明显的垃圾输出。
    """

    messages = data_item.get("messages")
    if not messages:
        return
    deduplicated = deduplicate_list(messages)
    data_item["messages"] = [
        msg
        for msg in deduplicated
        if not (
            msg["role"] == "assistant"
            and (
                is_repetition_garbage(msg.get("content", ""))
                or len(msg.get("content", "")) > 1000
            )
        )
    ]


def resolve_image_path(image_id: str) -> str:
    """把原始图片路径转换成本地可访问路径。

    输入：数据集里的原始 `image_id`。
    输出：本机可直接读取的图片绝对路径。
    """

    image_name = os.path.basename(image_id)
    if "huiliu" in image_id:
        return os.path.join(CONFIG.image_root_huiliu, image_name)
    replaced = image_id.replace(
        "/home/ma-user/work/dataset/小艺看世界DPO数据生产-FP采集/各类别采集",
        "",
    )
    replaced = replaced.lstrip("/\\")
    return os.path.join(CONFIG.image_root_base, replaced)


def build_react_context(record: dict[str, Any]) -> dict[str, Any]:
    """把原始记录整理成 react 阶段需要的上下文。

    输入：首轮产物或历史续跑记录。
    输出：统一结构的上下文字典，后续 `advance_react_turn` 直接消费。
    """

    data = normalize_generation_record(record)
    return {
        "id": record.get("id"),
        "status": classify_generation_state(data),
        "data": data,
        "image_path": data.get("image_path", ""),
        "question": data["question"],
    }


def advance_generation_record(data_item: dict[str, Any]) -> dict[str, Any]:
    """推进一次统一生成状态。"""

    normalized = normalize_generation_record(data_item)
    state = classify_generation_state(normalized)
    if state in GENERATION_TERMINAL_STATES:
        return {"status": state, "data": normalized}
    if state == "need_first_round":
        result = process_first_round_record(
            normalized,
            CONFIG.first_round_system_prompt,
            CONFIG.first_round_model_name,
        )
        if not result:
            return {"status": "error", "data": normalized}
        updated = normalize_generation_record(result)
        return {"status": classify_generation_state(updated), "data": updated}
    if state == "need_react_round":
        return api_worker(
            {
                "id": normalized.get("id"),
                "status": state,
                "question": normalized.get("question", ""),
                "image_path": normalized.get("image_path", ""),
                "data": normalized,
            }
        )
    if state == "need_tool_execution":
        return tool_worker(
            {
                "id": normalized.get("id"),
                "status": state,
                "question": normalized.get("question", ""),
                "image_path": normalized.get("image_path", ""),
                "data": normalized,
            }
        )
    return {"status": "error", "data": normalized}


def advance_react_turn(data_item: dict[str, Any]) -> dict[str, Any]:
    """兼容旧接口，内部转调统一生成推进器。"""

    return advance_generation_record(data_item)


def run_react_record(record: dict[str, Any], max_turns: int = 3) -> dict[str, Any]:
    """把单条记录推进到 react 阶段结束。

    输入：一条完整样本。
    输出：包含 react 最终状态的上下文。
    """

    context = build_react_context(record)
    for _ in range(max_turns):
        current_state = classify_generation_state(context["data"])
        if current_state in GENERATION_TERMINAL_STATES:
            break
        next_context = advance_generation_record(context["data"])
        context = {
            **context,
            "status": next_context.get("status", context["status"]),
            "data": next_context.get("data", context["data"]),
        }
        if context["status"] in GENERATION_TERMINAL_STATES:
            break
    return context


def run_react_records(
    records: list[dict[str, Any]],
    max_turns: int = CONFIG.react_max_turns,
) -> list[dict[str, Any]]:
    """把一批记录完整跑完 react 阶段。

    输入：内存中的记录列表。
    输出：每条记录的 react 结果列表。
    """

    if not records:
        return []
    results: list[dict[str, Any]] = []
    for record in records:
        results.append(run_react_record(record, max_turns=max_turns)["data"])
    return results


def deduplicate_output_file(output_file: str = CONFIG.react_output_file) -> None:
    """输出文件按 ID 去重，保留最新有效数据。

    输入：落盘后的 react JSONL 文件路径。
    输出：原文件被原地重写，只保留每个 id 的最新有效记录。
    """

    resolved = resolve_project_path(output_file)
    assert resolved is not None
    if not os.path.exists(resolved):
        return
    unique_records: dict[Any, dict[str, Any]] = {}
    with open(resolved, "r", encoding="utf-8") as file:
        for line in file:
            try:
                item = json.loads(line.strip())
                data_id = item.get("id")
                if data_id is not None and (
                    data_id not in unique_records or item.get("gemini_ann")
                ):
                    unique_records[data_id] = item
            except Exception:
                logger.warning("去重解析失败")
    temp_file = f"{resolved}.tmp"
    with open(temp_file, "w", encoding="utf-8") as file:
        for item in unique_records.values():
            file.write(json.dumps(item, ensure_ascii=False) + "\n")
    os.replace(temp_file, resolved)
    logger.info("去重完成，有效记录：%s", len(unique_records))


def safe_write_jsonl(item: dict[str, Any], output_file: str = CONFIG.react_output_file) -> None:
    """线程安全写入单条数据。

    输入：单条结果和目标 JSONL 文件。
    输出：追加一行记录到文件。
    """

    resolved = resolve_project_path(output_file)
    assert resolved is not None
    with FILE_LOCK:
        with open(resolved, "a", encoding="utf-8") as file:
            file.write(json.dumps(item, ensure_ascii=False) + "\n")
            file.flush()


def set_proxy(enable: bool) -> None:
    """设置或关闭代理。

    输入：是否启用 react 阶段代理。
    输出：修改当前进程环境变量。
    """

    if enable:
        os.environ["HTTP_PROXY"] = CONFIG.proxy_react
        os.environ["HTTPS_PROXY"] = CONFIG.proxy_react
        return
    os.environ.pop("HTTP_PROXY", None)
    os.environ.pop("HTTPS_PROXY", None)


def load_processed_records(output_file: str = CONFIG.react_output_file) -> dict[int, dict[str, Any]]:
    """加载已处理的历史记录。

    输入：历史 react 输出文件。
    输出：按 id 索引的记录字典，供断点续跑使用。
    """

    records: dict[int, dict[str, Any]] = {}
    try:
        resolved = resolve_project_path(output_file)
        assert resolved is not None
        with open(resolved, "r", encoding="utf-8") as file:
            for line in file:
                item = json.loads(line.strip())
                clean_data_item(item)
                records[item["id"]] = item
    except FileNotFoundError:
        logger.info("输出文件不存在，从头处理")
    except Exception as exc:
        logger.error("加载历史记录失败：%s", exc)
    logger.info("已加载历史记录：%s 条", len(records))
    return records


def build_task_contexts(
    batch_size: int,
    exist_records: dict[int, dict[str, Any]],
    input_file: str = CONFIG.react_input_file,
) -> list[dict[str, Any]]:
    """构建待处理任务上下文。

    输入：待跑批次大小、已处理记录、react 输入文件。
    输出：每条任务的标准上下文，供 API 线程池和工具线程池复用。
    """

    contexts: list[dict[str, Any]] = []
    resolved = resolve_project_path(input_file)
    assert resolved is not None
    with open(resolved, "r", encoding="utf-8") as file:
        for line in file.readlines()[:batch_size]:
            raw = json.loads(line.strip())
            data_id = raw["id"]
            img_path_original = raw["image_id"]
            image_path = resolve_image_path(img_path_original)
            data = normalize_generation_record(exist_records.get(data_id, raw.copy()))
            status = classify_generation_state(data)
            contexts.append(
                {
                    "id": data_id,
                    "status": status,
                    "data": data,
                    "image_path": image_path,
                    "question": raw["query"],
                }
            )
    return contexts


def call_model_api(messages: list[dict[str, Any]]) -> dict[str, Any] | None:
    """调用模型 API。

    输入：OpenAI/Gemini 风格消息列表。
    输出：模型返回字典，失败���返回 None。
    """

    try:
        model = random.choice(list(CONFIG.react_model_list))
        result = run_single_call(messages, model=model)
        return result if result and result.get("content_parts") else None
    except Exception as exc:
        logger.warning("API调用失败：%s", exc)
        return None


def build_api_messages(context: dict[str, Any]) -> list[dict[str, Any]]:
    """构建 API 请求消息。

    输入：单条任务上下文。
    输出：可直接传给 `run_single_call` 的消息列表。
    """

    img_b64 = process_image(context["image_path"])
    user_content = [
        {
            "type": "image_url",
            "image_url": {
                "url": f"data:image/jpeg;base64,{img_b64}",
                "detail": "high",
            },
        },
        {"type": "text", "text": context["question"]},
    ]
    if context["status"] == "need_react_round" and not context["data"].get("messages") and not context.get("force_react"):
        return [
            {"role": "system", "content": CONFIG.react_system_prompt_first},
            {"role": "user", "content": user_content},
        ]
    messages = [
        {"role": "system", "content": CONFIG.react_system_prompt_react},
        {"role": "user", "content": user_content},
    ]
    messages.extend(context["data"].get("messages", []))
    return messages


def parse_tool_calls(response: str) -> list[dict[str, Any]]:
    """解析工具调用指令。

    输入：模型输出文本。
    输出：解析出的工具调用列表，供工具轮逐个执行。
    """

    tools: list[dict[str, Any]] = []
    for content in extract_rag_plan(response, r"<tool_call>(.*?)</tool_call>"):
        try:
            data = json.loads(content.replace("'", '"'))
            tools.extend(data if isinstance(data, list) else [data])
        except json.JSONDecodeError:
            continue
    return tools


def execute_text_search(query_list: list[str]) -> list[str]:
    """执行文本搜索。

    输入：一组搜索词。
    输出：每个搜索词对应的整理后结果文本。
    """

    results: list[str] = []
    for query in query_list:
        _, result, _ = request_dasou(query)
        results.append(postprocess_xgate_result(result, 3))
    return results


def execute_image_search(
    bounding_box: list[int] | list[float] | None,
    image_path: str,
) -> list[str]:
    """执行图片搜索。

    输入：归一化 bbox 和图片路径。
    输出：图搜返回的文本列表。
    """

    if bounding_box:
        valid_bbox = [value / 1000 for value in bounding_box]
        if len(valid_bbox) == 4:
            valid_bboxes = [valid_bbox]
        else:
            valid_bboxes = []
    else:
        valid_bboxes = []
    tool_results: list[str] = []
    try:
        if valid_bboxes:
            for bbox in valid_bboxes:
                bbox[0], bbox[1] = bbox[1], bbox[0]
                bbox[2], bbox[3] = bbox[3], bbox[2]
                b64, height, width = img2base64(image_path, bbox, True)
                info = extWebInfo(
                    get_webInfo(b64),
                    height,
                    width,
                    3,
                    False,
                    get_9_position([(bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2]),
                )
                tool_results.append(info)
        else:
            b64, height, width = img2base64(image_path, None, True)
            tool_results.append(extWebInfo(get_webInfo(b64), height, width, 3, True))
    except Exception:
        traceback.print_exc()
        raise
    return tool_results


def api_worker(context: dict[str, Any]) -> dict[str, Any]:
    """API 执行任务。

    输入：react 上下文。
    输出：补充 assistant 初始回复后的上下文。
    """

    try:
        context = dict(context)
        if context.get("status") == "need_react_round" and not context["data"].get("messages"):
            question = str(context.get("question", ""))
            context["force_react"] = any(
                keyword in question
                for keyword in ("什么牌子", "哪个地方", "哪国", "哪座", "徽章", "纪念碑")
            )
        messages = build_api_messages(context)
        result = call_model_api(messages)
        if not result:
            context["status"] = "error"
            return context
        content = result["content_parts"].replace("tool▁call>", "tool_call>")
        context["data"]["final_gemini_ann"].append(result)
        messages.append({"role": "assistant", "content": content})
        context["data"]["messages"] = messages[2:]
        context["status"] = classify_generation_state(context["data"])
        return context
    except Exception:
        logger.exception("API执行异常 ID:%s", context["id"])
        context["status"] = "error"
        return context


def tool_worker(context: dict[str, Any]) -> dict[str, Any]:
    """工具执行任务。

    输入：已经产生 tool_call 的 react 上下文。
    输出：补充 `<tool_response>` 之后的上下文，供总结轮继续生成。
    """

    try:
        data = context["data"]
        messages = data.setdefault("messages", [])
        if not (messages and messages[-1]["role"] == "assistant"):
            last_ann = data["final_gemini_ann"][-1]
            messages.append(
                {"role": "assistant", "content": last_ann.get("content_parts", "")}
            )
        tool_results: list[str] = []
        # 模型可能一次发多个工具调用，这里逐个执行并合并结果。
        for tool in parse_tool_calls(messages[-1]["content"]):
            try:
                func = ast.literal_eval(str(tool)).get("name")
            except Exception:
                func = tool.get("name")
            if func == "text_search":
                query_list = (
                    tool.get("input_schema", {}).get("query_list")
                    or tool.get("arguments", {}).get("query_list")
                    or []
                )
                tool_results.extend(execute_text_search(query_list))
            elif func == "image_search":
                bounding_box = (
                    tool.get("arguments", {}).get("bounding_box")
                    or tool.get("input_schema", {}).get("bounding_box")
                )
                tool_results.extend(
                    execute_image_search(bounding_box, context["image_path"])
                )
        for item in tool_results:
            if not item:
                raise ValueError("工具执行结果为空，请检查工具调用")
        tools_str = "\n".join(tool_results)
        messages.append(
            {"role": "user", "content": f"<tool_response>\n{tools_str}</tool_response>"}
        )
        data["messages"] = messages
        context["status"] = classify_generation_state(data)
        return context
    except Exception:
        logger.exception("ID %s 工具执行异常", context["id"])
        context["status"] = "error"
        return context


def run_tasks(
    items: list[dict[str, Any]],
    worker: Any,
    desc: str,
    output_file: str = CONFIG.react_output_file,
    save_batch_size: int = 20,
    flush_interval_seconds: float = 3.0,
) -> None:
    """并发执行任务。

    输入：待处理任务、worker 函数和输出文件。
    输出：结果直接落盘，不返回列表。
    """

    if not items:
        return
    set_proxy(enable=("api" in worker.__name__))
    writer = JsonlBatchWriter(
        output_file,
        batch_size=save_batch_size,
        flush_interval_seconds=flush_interval_seconds,
    )
    try:
        with concurrent.futures.ThreadPoolExecutor(CONFIG.react_max_workers) as executor:
            futures = [executor.submit(worker, item) for item in items]
            for future in tqdm(
                concurrent.futures.as_completed(futures),
                total=len(futures),
                desc=desc,
            ):
                try:
                    result = future.result()
                    if result and result["status"] != "error":
                        writer.add(result["data"])
                except Exception as exc:
                    logger.error("任务失败：%s", exc)
    finally:
        writer.close()


def run_react_file(
    input_file: str = CONFIG.react_input_file,
    output_file: str = CONFIG.react_output_file,
    batch_size: int = CONFIG.react_batch_size,
    max_turns: int = CONFIG.react_max_turns,
) -> list[dict[str, Any]]:
    """按文件执行 react 阶段并落盘。

    输入：react 输入文件和输出文件。
    输出：本次 batch 的上下文列表，方便后续继续串质检。
    """

    exist_records = load_processed_records(output_file)
    tasks = build_task_contexts(batch_size, exist_records, input_file=input_file)
    api_tasks = [t for t in tasks if t["status"] in REACT_NEED_API_STATES]
    tool_tasks = [t for t in tasks if t["status"] == "need_tool"]
    if not api_tasks and not tool_tasks:
        logger.info("所有数据已处理完成！")
        return []
    results: list[dict[str, Any]] = []
    if api_tasks:
        run_tasks(api_tasks, api_worker, "API任务执行中", output_file=output_file)
    if tool_tasks:
        run_tasks(tool_tasks, tool_worker, "工具任务执行中", output_file=output_file)
    deduplicate_output_file(output_file)
    for task in tasks:
        results.append(task["data"])
    return results


def main(
    batch_size: int = CONFIG.react_batch_size,
    input_file: str = CONFIG.react_input_file,
    output_file: str = CONFIG.react_output_file,
) -> None:
    """执行单批工具轮主流程。

    输入：批大小、输入文件、输出文件。
    输出：直接写盘，不返回数据。
    """
    from 后端.产线.应用层.工具轮服务 import run_react_file_service

    logger.info("批次大小：%s", batch_size)
    run_react_file_service(
        input_file=input_file,
        output_file=output_file,
        batch_size=batch_size,
        max_turns=CONFIG.react_max_turns,
    )


def run_tasks_loop(max_turns: int = CONFIG.react_max_turns) -> None:
    """沿用旧脚本的多轮入口。

    这是兼容旧命令的壳，实际仍然走统一 react 文件流程。
    """
    from 后端.产线.应用层.工具轮服务 import run_react_loop_service

    run_react_loop_service(max_turns=max_turns)


if __name__ == "__main__":
    run_tasks_loop()
