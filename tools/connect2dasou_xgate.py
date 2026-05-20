def request_dasou(query):
    return 200, {"query": query, "result": f"{query} 的 mock 检索结果"}, None


def postprocess_xgate_result(result, topk):
    if isinstance(result, dict):
        return result.get("result", "")
    return str(result)

