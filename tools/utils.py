import re


def extract_rag_plan(text, pattern):
    return re.findall(pattern, text or "", re.DOTALL)

