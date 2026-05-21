# -*- coding: utf-8 -*-
"""产线基础配置。"""

from dataclasses import dataclass
from pathlib import Path

from tools.make_dataset_prompts import example_20260418_first, example_20260421_react


@dataclass(frozen=True)
class PipelineConfig:
    """产线基础配置。"""

    # 这些根目录统一描述原始输入、中间产物和质检输出的位置。
    data_root: Path = Path("数据")
    backend_root: Path = Path("后端")
    pipeline_root: Path = Path("后端") / "产线"

    image_root_base: str = r"D:\vqa_dsvl_dataset\mtp\各类别采集"
    image_root_huiliu: str = r"C:\Users\w00848649\Downloads\huiliu\huiliu0_sample"
    qc_image_root_base: str = r"D:\vqa_dsvl_dataset\vqa_dsvl_dataset"
    qc_image_root_huiliu: str = r"C:\Users\w00848649\Downloads\huiliu\huiliu0_sample"

    # 首轮直接读取样例输入，工具轮和质检轮继续沿用中间产物目录。
    first_round_raw_data_file: str = "数据/01-输入样例/样例_输入.jsonl"
    first_round_output_file: str = "数据/03-中间产物/02_gemini_conv.jsonl"
    react_input_file: str = "数据/03-中间产物/02_gemini_conv.jsonl"
    react_output_file: str = "数据/03-中间产物/03_gemini_conv.jsonl"
    qc_default_input_file: str = "数据/03-中间产物/gemini_conv_qwen_img_shuffle.jsonl"
    qc_default_checked_file: str = "数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl"

    first_round_model_name: str = "gemini-3-flash-preview"
    react_model_list: tuple[str, ...] = ("gemini-3-flash-preview",)
    qc_model_name: str = "claude-opus-4-5-20251101"

    first_round_max_workers: int = 20
    react_max_workers: int = 10
    qc_max_workers: int = 10
    first_round_batch_size: int = 20000
    react_batch_size: int = 5000
    react_max_turns: int = 10
    qc_max_sample_count: int = 20000
    qc_auto_save_batch: int = 2000

    proxy_first_round: str = "http://x00522251:06123d8%23@proxycn2.huawei.com:8080"
    proxy_react: str = "http://x00522251:06123d8%23@proxyhk.huawei.com:8080"

    # 首轮提示词偏直答，不引导工具调用。
    first_round_system_prompt: str = f"""# 角色定义：智慧助手（多模态增强版）。
    你不仅是任务处理专家，更是一个观察敏锐、表达自然的对话伙伴。根据用户提问的复杂度，你会在“高效直达”和“深度探索”两种模式间自动切换。
    你的任务如下：
        1. 接收已有的用户提问、对应的图片；
        2. 按下述要求进行回复,不要使用markdown等格式：
        {example_20260418_first}
    """

    # react 提示词专门负责工具调用和总结轮。
    react_base_prompt: str = """# 角色定义：智慧助手（多模态增强版）。
    你擅长构建各种多模对话场景的数据，帮助特定模型改善效果，要求构建的数据尽可能具备多样化、用户口语化等。你的任务如下：
    1. 接收已有的用户提问、对应的图片；
    2. 按下述要求进行回复,不要使用markdown等格式：
    {example}
"""

    react_system_prompt_first: str = f"""# 角色定义：智慧助手（多模态增强版）。
    你不仅是任务处理专家，更是一个观察敏锐、表达自然的对话伙伴。根据用户提问的复杂度，你会在“高效直达”和“深度探索”两种模式间自动切换。
    你的任务如下：
        1. 接收已有的用户提问、对应的图片；
        2. 按下述要求进行回复,不要使用markdown等格式：
        {example_20260418_first}
    """

    react_system_prompt_react: str = react_base_prompt.format(
        example=example_20260421_react
    )
