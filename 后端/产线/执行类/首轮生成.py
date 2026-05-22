# -*- coding: utf-8 -*-
"""首轮生成公共逻辑。"""

from __future__ import annotations

import copy
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from tqdm import tqdm

from tools.dataset_utils import process_image
from tools.main import run_single_call

from 后端.产线.配置类.配置 import PipelineConfig
from 后端.产线.配置类.路径 import resolve_project_path
from 后端.产线.配置类.schema import FirstRoundRecord
from 后端.产线.执行类.落盘 import JsonlBatchWriter


CONFIG = PipelineConfig()


def _to_record_dict(record: FirstRoundRecord | dict[str, Any]) -> dict[str, Any]:
    if is_dataclass(record):
        return asdict(record)
    return copy.deepcopy(record)


def convert_image_path(image_id: str) -> str:
    """沿用旧脚本的图片路径转换规则。"""

    # 首轮输入仍然沿用历史数据集路径，需要映射到本地训练机目录。
    image_name = os.path.basename(image_id)
    if "huiliu" in image_id:
        return os.path.join(CONFIG.image_root_huiliu, image_name)

    replaced = image_id.replace(
        "/home/ma-user/work/dataset/小艺看世界DPO数据生产-FP采集/各类别采集",
        "",
    )
    replaced = replaced.lstrip("/\\")
    return os.path.join(CONFIG.image_root_base, replaced)


def build_first_round_messages(
    record: FirstRoundRecord | dict[str, Any],
    system_prompt: str,
) -> list[dict[str, Any]]:
    """构建首轮消息。"""

    # 首轮只保留用户图片和问题，不带工具历史。
    record_dict = _to_record_dict(record)
    user_question = str(record_dict.get("query", "")).replace("<image>\n", "")
    image_id = str(record_dict.get("image_id", ""))
    image_path = convert_image_path(image_id)
    image_base64 = process_image(image_path)

    return [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{image_base64}",
                        "detail": "high",
                    },
                },
                {"type": "text", "text": user_question},
            ],
        },
    ]


def process_first_round_record(
    record: FirstRoundRecord | dict[str, Any],
    system_prompt: str,
    model_name: str,
) -> dict[str, Any] | None:
    """处理单条首轮记录。"""

    try:
        record_dict = _to_record_dict(record)
        messages = build_first_round_messages(record_dict, system_prompt)
        model_result = run_single_call(messages, model=model_name)
        result_item = copy.deepcopy(record_dict)
        result_item["gemini_ann"] = model_result
        return result_item
    except Exception as e:
        record_id = None
        if isinstance(record, dict):
            record_id = record.get("id")
        elif hasattr(record, "id"):
            record_id = getattr(record, "id")
        print(f"❌ 处理行 {record_id} 失败：{str(e)}")
        return None


def run_first_round_records(
    records: list[FirstRoundRecord | dict[str, Any]],
    system_prompt: str = CONFIG.first_round_system_prompt,
    model_name: str = CONFIG.first_round_model_name,
    max_workers: int = CONFIG.first_round_max_workers,
    output_file: str | None = None,
    save_batch_size: int = 50,
    flush_interval_seconds: float = 3.0,
) -> list[dict[str, Any]]:
    """对内存中的首轮记录执行生成。"""

    # 这层负责并发生成，必要时也可以按小批次及时落盘。
    if not records:
        return []
    processed: list[dict[str, Any]] = []
    writer = JsonlBatchWriter(
        output_file,
        batch_size=save_batch_size,
        flush_interval_seconds=flush_interval_seconds,
    ) if output_file else None
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_tasks = [
                executor.submit(process_first_round_record, record, system_prompt, model_name)
                for record in records
            ]
            for future in tqdm(future_tasks, desc="处理进度"):
                processed_data = future.result()
                if processed_data:
                    processed.append(processed_data)
                    if writer:
                        writer.add(processed_data)
    finally:
        if writer:
            writer.close()
    return processed


def deduplicate_jsonl(file_path: str) -> None:
    """JSONL文件去重。"""

    resolved = resolve_project_path(file_path)
    assert resolved is not None
    if not os.path.exists(resolved):
        return

    unique_data: dict[Any, dict[str, Any]] = {}
    with open(resolved, "r", encoding="utf-8") as f:
        for line in f:
            try:
                item = json.loads(line.strip())
                data_id = item.get("id")
                if data_id not in unique_data or item.get("gemini_ann") is not None:
                    unique_data[data_id] = item
            except Exception:
                continue

    temp_file = f"{resolved}.tmp"
    with open(temp_file, "w", encoding="utf-8") as f:
        for data_id in sorted(unique_data.keys()):
            f.write(json.dumps(unique_data[data_id], ensure_ascii=False) + "\n")

    os.replace(temp_file, resolved)
    print(f"✅ 去重完成！有效记录数：{len(unique_data)}")


def build_task_list(
    raw_data: list[dict[str, Any]],
    processed_ids: set[Any],
    batch_size: int,
) -> list[tuple[Any, dict[str, Any]]]:
    """构建待处理任务列表。"""

    task_list: list[tuple[Any, dict[str, Any]]] = []
    for data in raw_data[:batch_size]:
        if data.get("id") not in processed_ids:
            task_list.append((data["id"], data))
    return task_list


def load_raw_data(raw_data_file: str) -> list[dict[str, Any]]:
    """读取首轮输入数据，兼容 JSONL 和 JSON 数组。"""

    resolved = resolve_project_path(raw_data_file)
    assert resolved is not None
    with open(resolved, "r", encoding="utf-8") as f:
        content = f.read().strip()

    if not content:
        return []

    if content[0] == "[":
        return json.loads(content)

    records: list[dict[str, Any]] = []
    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        records.append(json.loads(line))
    return records


def run_parallel_process(
    raw_data_file: str = CONFIG.first_round_raw_data_file,
    output_file: str = CONFIG.first_round_output_file,
    system_prompt: str = CONFIG.first_round_system_prompt,
    model_name: str = CONFIG.first_round_model_name,
    max_workers: int = CONFIG.first_round_max_workers,
    batch_size: int = CONFIG.first_round_batch_size,
) -> None:
    """主函数：多线程并发执行首轮生成。"""

    resolved_output = resolve_project_path(output_file)
    assert resolved_output is not None
    os.makedirs(resolved_output.parent, exist_ok=True)

    exist_count = 0
    if os.path.exists(resolved_output):
        with open(resolved_output, "r", encoding="utf-8") as f:
            exist_count = len(f.readlines())
    print(f"📊 当前已存在记录数：{exist_count}")

    processed_ids: set[Any] = set()
    if os.path.exists(resolved_output):
        with open(resolved_output, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    data = json.loads(line.strip())
                    if data.get("gemini_ann") is not None:
                        processed_ids.add(data["id"])
                except Exception:
                    continue

    all_raw_data = load_raw_data(raw_data_file)

    task_list = build_task_list(all_raw_data, processed_ids, batch_size)
    print(f"待处理任务数量: {len(task_list)}")

    if not task_list:
        print("🎉 所有数据已处理完毕！")
        return

    print(f"🚀 待处理数据条数：{len(task_list)}")
    records = [record for _, record in task_list]
    processed_records = run_first_round_records(
        records,
        system_prompt=system_prompt,
        model_name=model_name,
        max_workers=max_workers,
        output_file=output_file,
    )

    deduplicate_jsonl(output_file)
    print("✅ 全部任务执行完成！")


def main() -> None:
    """命令行入口。"""
    from 后端.产线.应用层.生成服务 import run_generation_file

    os.environ["HTTP_PROXY"] = CONFIG.proxy_first_round
    os.environ["HTTPS_PROXY"] = CONFIG.proxy_first_round
    run_generation_file(
        input_file=CONFIG.first_round_raw_data_file,
        output_file=CONFIG.react_output_file,
        converted_output_file=CONFIG.qc_default_input_file,
        max_steps=CONFIG.react_max_turns,
    )


if __name__ == "__main__":
    main()
