# 产线

这里放数据产线的公共目录约定、配置、数据契约和统一编排逻辑。

## 目录结构

- `配置类/路径.py`：统一路径定义
- `配置类/配置.py`：产线默认参数、prompt、文件路径
- `配置类/schema.py`：首轮、工具轮、质检轮共用的数据结构
- `应用层/`：文件级流程、断点续跑、脚本转调的统一服务层
- `应用层/生成服务.py`：首轮和工具轮的统一生成入口
- `执行类/首轮生成.py`：首轮生成逻辑，负责补出 `gemini_ann`
- `执行类/工具轮状态.py`：统一生成状态机，负责判断当前记录该走哪一步
- `执行类/工具轮生成.py`：统一生成推进逻辑，负责首轮、工具调用和总结轮单步推进
- `执行类/质检生成.py`：质检逻辑，负责读取对话并生成 `label` / `reason`
- `流水线.py`：统一编排器，把三段串起来

### 常用接口

- `应用层/生成服务.py`
  - `run_generation_records(...)`
  - `run_generation_file(...)`
- `应用层/质检服务.py`
  - `run_qc_file(...)`
  - `run_qc_inplace_stage(...)`
- `执行类/首轮生成.py`
  - `load_raw_data(...)`
  - `run_first_round_records(...)`
  - `run_parallel_process(...)`
- `执行类/工具轮状态.py`
  - `classify_generation_state(...)`
- `执行类/工具轮生成.py`
  - `normalize_generation_record(...)`
  - `advance_generation_record(...)`
  - `build_react_context(...)`
  - `run_react_record(...)`
  - `run_react_records(...)`
- `执行类/质检生成.py`
  - `process_single_item(...)`
  - `run_qc_records(...)`
  - `process_jsonl_file(...)`
- `流水线.py`
  - `run_generation_stage(records)`
  - `run_qc_stage(records)`
  - `run_pipeline(records, max_turns=3)`

## 整体流程

产线按下面的顺序跑：

`样例输入` -> `统一生成产线（首轮 + 工具轮）` -> `质检轮`

默认数据文件是：

- `数据/01-输入样例/样例_输入.jsonl`
- `数据/03-中间产物/02_gemini_conv.jsonl`
- `数据/03-中间产物/03_gemini_conv.jsonl`
- `数据/03-中间产物/gemini_conv_qwen_img_shuffle.jsonl`
- `数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl`

## 输入输出清单

### 统一生成产线

- 输入：`数据/01-输入样例/样例_输入.jsonl`
- 输出：`数据/03-中间产物/03_gemini_conv.jsonl`
- 转换输出：`数据/03-中间产物/gemini_conv_qwen_img_shuffle.jsonl`
- 产物里会补上 `gemini_ann`、`messages`、`final_gemini_ann`，并在完成态自动映射成质检使用的 `conversations / image / extraInfo` 结构

### 质检轮

- 输入：`数据/03-中间产物/03_gemini_conv.jsonl` 或其它可质检 JSONL
- 输出：`数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl`
- 产物里会补上 `label` 和 `reason`

## 启动脚本

如果你想直接跑，不用先看代码，按这个顺序就行：

### 1. 造统一生成数据

```bash
./.venv/bin/python 脚本/造生成数据.py
```

作用：
- 读取 `数据/01-输入样例/样例_输入.jsonl`
- 写到 `数据/03-中间产物/03_gemini_conv.jsonl`
- 同时写出 `数据/03-中间产物/gemini_conv_qwen_img_shuffle.jsonl`

### 2. 质检数据

```bash
./.venv/bin/python 脚本/质检数据.py
```

作用：
- 默认读取 `数据/03-中间产物/gemini_conv_qwen_img_shuffle.jsonl`
- 生成质检结果到 `数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl`

### 3. 一键跑完整产线

```bash
./.venv/bin/python 脚本/造完整数据.py
```

作用：
- 依次执行统一生成产线、质检轮
- 默认读取 `数据/01-输入样例/样例_输入.jsonl`
- 统一生成产物写入 `数据/03-中间产物/03_gemini_conv.jsonl`
- 质检结果默认写到 `数据/04-质检样例/gemini_conv_qwen_img_shuffle_checked.jsonl`

## 每一段在做什么

### 统一生成

统一生成产线把首轮和工具轮收敛成一个状态机，核心状态包括：

- `need_first_round`
- `need_react_round`
- `need_tool_execution`
- `done_direct`
- `done_react`
- `error`

核心接口主要看：

- `执行类/工具轮状态.py`：统一状态判断
- `执行类/工具轮生成.py`：统一单步推进
- `应用层/生成服务.py`：统一批量/文件调度

统一生成的核心流程是：

1. 没有首轮结果时先补 `gemini_ann`
2. 进入 react 首轮生成 assistant 回复
3. 如果 assistant 发出 `<tool_call>`，执行工具并写回 `<tool_response>`
4. 再继续生成总结轮
5. 直到进入 `done_direct` 或 `done_react`
6. 将完成态记录转换成质检输入格式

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

- `run_generation_stage(records)`
- `run_qc_stage(records)`
- `run_pipeline(records, max_turns=3)`

如果你想把一批内存记录完整跑完，优先看 `run_pipeline`。

`run_generation_stage(records)` 会在同一批记录上连续推进统一生成状态，直到不再变化或者达到上限。

## 脚本入口

`脚本/造生成数据.py`、`脚本/质检数据.py`、`脚本/造完整数据.py` 现在是默认入口。  
如果你只想跑生成链路，优先使用 `脚本/造生成数据.py`；如果你想接文件级流程，优先看 `应用层/生成服务.py`；如果你想串起整条内存版流程，优先看 `流水线.py` 的 `run_pipeline(...)`。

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
