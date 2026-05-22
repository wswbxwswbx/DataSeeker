# 产线

这里放数据产线的公共目录约定、配置、数据契约和统一编排逻辑。

## 目录结构

- `配置类/路径.py`：统一路径定义
- `配置类/配置.py`：产线默认参数、prompt、文件路径
- `配置类/schema.py`：首轮、工具轮、质检轮共用的数据结构
- `应用层/`：文件级流程、断点续跑、脚本转调的统一服务层
- `执行类/首轮生成.py`：首轮生成逻辑，负责补出 `gemini_ann`
- `执行类/工具轮状态.py`：只负责判断当前记录该走哪一步
- `执行类/工具轮生成.py`：工具轮逻辑，负责构建上下文、调用工具、推进总结轮
- `执行类/质检生成.py`：质检逻辑，负责读取对话并生成 `label` / `reason`
- `流水线.py`：统一编排器，把三段串起来

### 常用接口

- `应用层/首轮服务.py`
  - `collect_pending_first_round_records(...)`
  - `run_first_round_file(...)`
- `应用层/工具轮服务.py`
  - `collect_react_records(...)`
  - `run_react_file_service(...)`
- `应用层/质检服务.py`
  - `run_qc_file(...)`
  - `run_qc_inplace_stage(...)`
- `执行类/首轮生成.py`
  - `load_raw_data(...)`
  - `run_first_round_records(...)`
  - `run_parallel_process(...)`
- `执行类/工具轮状态.py`
  - `classify_pipeline_state(...)`
  - `classify_react_state(...)`
- `执行类/工具轮生成.py`
  - `build_react_context(...)`
  - `advance_react_turn(...)`
  - `run_react_record(...)`
  - `run_react_records(...)`
  - `run_react_file(...)`
  - `run_tasks_loop(...)`
- `执行类/质检生成.py`
  - `process_single_item(...)`
  - `run_qc_records(...)`
  - `process_jsonl_file(...)`
- `流水线.py`
  - `run_first_round_stage(records)`
  - `run_react_stage(records)`
  - `run_qc_stage(records)`
  - `run_pipeline(records, max_turns=3)`

## 整体流程

产线按下面的顺序跑：

`样例输入` -> `首轮生成` -> `工具轮` -> `质检轮`

默认数据文件是：

- `数据/01-输入样例/样例_输入.jsonl`
- `数据/03-中间产物/02_gemini_conv.jsonl`
- `数据/03-中间产物/03_gemini_conv.jsonl`
- `数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl`

## 输入输出清单

### 首轮

- 输入：`数据/01-输入样例/样例_输入.jsonl`
- 输出：`数据/03-中间产物/02_gemini_conv.jsonl`
- 产物里最关键的字段是 `gemini_ann`

### 工具轮

- 输入：`数据/03-中间产物/02_gemini_conv.jsonl`
- 输出：`数据/03-中间产物/03_gemini_conv.jsonl`
- 产物里会补上 `messages`、`final_gemini_ann`，以及工具调用相关内容

### 质检轮

- 输入：`数据/03-中间产物/03_gemini_conv.jsonl` 或其它可质检 JSONL
- 输出：`数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl`
- 产物里会补上 `label` 和 `reason`

## 启动脚本

如果你想直接跑，不用先看代码，按这个顺序就行：

### 1. 造首轮数据

```bash
./.venv/bin/python 脚本/造首轮数据.py
```

作用：
- 读取 `数据/01-输入样例/样例_输入.jsonl`
- 生成 `数据/03-中间产物/02_gemini_conv.jsonl`

### 2. 造工具总结轮数据

```bash
./.venv/bin/python 脚本/造工具总结轮数据.py
```

作用：
- 读取 `数据/03-中间产物/02_gemini_conv.jsonl`
- 推进工具轮和总结轮
- 写到 `数据/03-中间产物/03_gemini_conv.jsonl`

### 3. 质检数据

```bash
./.venv/bin/python 脚本/质检数据.py
```

作用：
- 默认读取 `数据/03-中间产物/gemini_conv_qwen_img_shuffle.jsonl`
- 生成质检结果到 `数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl`

### 4. 一键跑完整产线

```bash
./.venv/bin/python 脚本/造完整数据.py
```

作用：
- 依次执行首轮、工具轮、质检轮
- 默认读取 `数据/01-输入样例/样例_输入.jsonl`
- 中间产物写入 `数据/03-中间产物/02_gemini_conv.jsonl` 和 `数据/03-中间产物/03_gemini_conv.jsonl`
- 质检结果默认写到 `数据/03-中间产物/03_gemini_conv_checked.jsonl`

## 每一段在做什么

### 首轮生成

首轮只做一件事：把原始图片问答补成带 `gemini_ann` 的结果。

相关接口主要看 `执行类/首轮生成.py`：

- `load_raw_data(...)`
- `run_first_round_records(...)`
- `run_parallel_process(...)`

### 工具轮

工具轮最容易绕，所以单独拆成了两部分：

- `执行类/工具轮状态.py`：判断当前该走 `need_api_first`、`need_tool`、`need_api_react`、`done` 哪一步
- `执行类/工具轮生成.py`：真正执行首轮 prompt、工具调用、工具回填和总结轮

工具轮的核心流程是：

1. 构建 react 上下文
2. 生成 `think` 和 `tool_call`
3. 执行 `image_search` / `text_search`
4. 写回 `<tool_response>`
5. 再让模型输出总结轮

`run_react_records(...)` 是内存版工具轮入口，`run_react_file(...)` 是文件版工具轮入口；`run_tasks_loop(...)` 只是旧脚本兼容壳。

### 质检轮

质检轮读取对话、工具过程和最终答案，输出：

- `label`
- `reason`

相关接口主要看 `执行类/质检生成.py`：

- `process_single_item(...)`
- `run_qc_records(...)`
- `process_jsonl_file(...)`

其中 `run_qc_records(...)` 适合统一流水线直接调用，`process_jsonl_file(...)` 适合旧的 JSONL 文件式流程。

## 统一入口

现在统一编排在 `流水线.py` 里：

- `run_first_round_stage(records)`
- `run_react_stage(records)`
- `run_qc_stage(records)`
- `run_pipeline(records, max_turns=3)`

如果你想把一批内存记录完整跑完，优先看 `run_pipeline`。

`run_react_stage(records)` 会在同一批记录上连续推进 react 状态，直到不再变化或者达到上限。

## 旧入口

`脚本/造首轮数据.py`、`脚本/造工具总结轮数据.py`、`脚本/质检数据.py`、`脚本/造完整数据.py` 现在只是薄包装入口。  
如果你只想跑某一段产线，直接执行对应脚本就行；如果你想接文件级流程，优先看 `应用层/`；如果你想串起整条内存版流程，优先看 `流水线.py` 的 `run_pipeline(...)`。

## 常用测试

- `测试/产线/test_首轮生成.py`
- `测试/产线/test_工具轮生成.py`
- `测试/产线/test_质检生成.py`
- `测试/产线/test_流水线.py`
- `测试/tools_main测试.py`

建议先跑：

```bash
./.venv/bin/pytest 测试/产线 -q
./.venv/bin/pytest 测试/tools_main测试.py -q
```

## 读代码的顺序

1. `配置类/配置.py`
2. `配置类/路径.py`
3. `执行类/工具轮状态.py`
4. `流水线.py`
5. `执行类/首轮生成.py`、`执行类/工具轮生成.py`、`执行类/质检生成.py`

这样最容易把“配置、状态、编排、执行”分开理解。
