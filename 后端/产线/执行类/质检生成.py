# -*- coding: utf-8 -*-
"""质检生成公共逻辑。"""

from __future__ import annotations

import base64
import concurrent.futures
import json
import os
import re
import ssl
import warnings
from typing import Any

import urllib3
from tqdm import tqdm

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.执行类.落盘 import JsonlBatchWriter
from tools.main import run_single_call

warnings.filterwarnings("ignore", category=urllib3.exceptions.InsecureRequestWarning)
ssl._create_default_https_context = ssl._create_unverified_context

CONFIG = PipelineConfig()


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
    if not os.path.exists(checked_file_path):
        print(f"未找到已质检文件：{checked_file_path}，将全新质检")
        return checked_data_map
    count = 0
    with open(checked_file_path, "r", encoding="utf-8") as file:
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

    with open(output_path, "a", encoding="utf-8") as file:
        for item in new_items:
            file.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"💾 自动保存完成 | 本次保存：{len(new_items)} 条")


def deduplicate_final_results(output_path: str) -> None:
    """对最终输出文件按 id 去重。

    输入：最终质检输出文件。
    输出：原地重写，只保留每个 id 的最后一条记录。
    """

    if not os.path.exists(output_path):
        return
    final_map: dict[Any, dict[str, Any]] = {}
    with open(output_path, "r", encoding="utf-8") as file:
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
    with open(output_path, "w", encoding="utf-8") as file:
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
    if data_id in checked_data_map:
        print(f"ID {data_id} 已存在于历史结果，直接复用")
        return checked_data_map[data_id]
    try:
        messages = item.get("conversations") or item.get("messages", [])
        user_query = extract_user_query(item)
        message_content = messages[1:-1] if len(messages) >= 2 else []
        message_str = json.dumps(message_content, ensure_ascii=False, indent=2)
        final_answer = messages[-1]["content"] if messages else ""
        image_path = _resolve_image_path(item)
        if not image_path:
            return None
        base64_image = encode_image(image_path)
        if not base64_image:
            return None
        text_prompt = build_qc_prompt(user_query, message_str, final_answer)
        prompt = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{base64_image}",
                            "detail": "high",
                        },
                    },
                    {"type": "text", "text": text_prompt},
                ],
            }
        ]
        result = run_single_call(prompt, model=model)
        if not result:
            return None
        content = result.get("content_parts", "").strip()
        separator = "</think>"
        if separator in content:
            content = content.split(separator)[-1].strip()
        result_json = smart_parse_json(content)
        if not result_json or "label" not in result_json:
            print(f"⚠️ AI返回无法解析: {content[:150]}")
            return None
        item["label"] = result_json["label"]
        item["reason"] = result_json.get("reason", "")
        print(f"ID {data_id} 质检结果: {result_json['label']}")
        return item
    except Exception as exc:
        print(f"处理数据 {item.get('id')} 失败: {str(exc)[:100]}")
        return None


def run_qc_records(
    records: list[dict[str, Any]],
    checked_data_map: dict[Any, dict[str, Any]] | None = None,
    max_workers: int = CONFIG.qc_max_workers,
    output_file: str | None = None,
    save_batch_size: int = 50,
    flush_interval_seconds: float = 3.0,
) -> list[dict[str, Any]]:
    """对内存中的记录执行质检。

    输入：待质检记录列表。
    输出：质检完成后的记录列表。
    """

    # 这层只做并发质检，不负责读写文件。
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
                executor.submit(process_single_item, item, checked_data_map)
                for item in records
            ]
            for future in tqdm(
                concurrent.futures.as_completed(futures),
                total=len(futures),
                desc="处理中",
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
    data_list: list[dict[str, Any]] = []
    with open(input_path, "r", encoding="utf-8") as file:
        for line in tqdm(file, desc="读取数据"):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                data_list.append(data)
                if len(data_list) >= max_sample_count:
                    break
            except Exception:
                continue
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

    return process_jsonl_file(input_file, checked_file)


if __name__ == "__main__":
    main()
