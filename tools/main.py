import json


def _flatten_text(messages):
    texts = []
    for msg in messages or []:
        if msg.get("role") == "system":
            texts.append(str(msg.get("content", "")))
        elif msg.get("role") == "user":
            content = msg.get("content", "")
            if isinstance(content, list):
                for part in content:
                    if part.get("type") == "text":
                        texts.append(part.get("text", ""))
            else:
                texts.append(str(content))
    return "\n".join(texts)


def _normalize_last_content(messages):
    """提取最后一条消息的纯文本内容。"""

    last_content = messages[-1].get("content", "") if messages else ""
    if isinstance(last_content, list):
        last_content = "\n".join(
            part.get("text", "")
            for part in last_content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return str(last_content)


def _is_qc_prompt(prompt: str) -> bool:
    """判断是否是质检提示词。"""

    return "请你作为数据质检员" in prompt or "质检" in prompt


def _is_react_prompt(prompt: str, prompt_low: str) -> bool:
    """判断是否是需要工具调用的提示词。"""

    return "tool调用" in prompt or "tool_call" in prompt_low or "react" in prompt_low or "工具" in prompt


def _build_mock_response(last_content: str) -> str:
    """按最后一条内容构造 mock 回复。"""

    if "<tool_response>" in last_content:
        return "我结合刚查到的信息看，这个带老虎的徽章是马来西亚国徽，常用来代表国家身份与官方纪念意义。"
    return "这是一个 mock 回复。"


def run_single_call(messages, model=None):
    """按提示词关键字返回可控的 mock 结果。"""

    prompt = _flatten_text(messages)
    prompt_low = prompt.lower()
    last_content = _normalize_last_content(messages)

    if _is_qc_prompt(prompt):
        content_parts = '{"label":"合格","reason":""}'
    elif "<tool_response>" in last_content:
        content_parts = _build_mock_response(last_content)
    elif _is_react_prompt(prompt, prompt_low):
        content_parts = (
            "好的呢，我这就去查查这个徽章的来历。"
            "<think>先识别纪念碑，再查徽章对应的国家符号含义。</think>"
            "<tool_call>{'name':'image_search','input_schema':{'bounding_box':[725,439,860,678]}}</tool_call>"
            "<tool_call>{'name':'text_search','input_schema':{'query_list':['马来西亚国徽含义','国家英雄纪念碑 徽章']}}</tool_call>"
        )
    else:
        content_parts = _build_mock_response(last_content)

    return {
        "model": model or "mock-model",
        "content_parts": content_parts,
        "raw": json.dumps({"mock": True}, ensure_ascii=False),
    }
