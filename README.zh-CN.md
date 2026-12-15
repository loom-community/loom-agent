# loom-agent

`loom-agent` 是带有 LOOM 治理内核的多端 personal agent。仓库包含 Python 治理内核、可审计 memory ledger、本地 digest、绑定计划的审批、effect gate、能力授权、双重日预算和文件 kill switch。选择性 nanoMuse 多端基座与连接器是独立产品层，本 Python 包是治理内核而不是产品 UI。

项目采用 GPL-3.0-only。未来复制组件的来源追踪策略见 `THIRD_PARTY_NOTICES.md`。

## 选择性客户端基座

`clients/loom-agent/` 下的客户端基于 `THIRD_PARTY_NOTICES.md` 记录的 nanoMuse 提交，并保留上游 GPL-3.0-or-later 通知。选择性维护策略冻结导入客户端，产品开发继续在 Python 治理内核和中文连接器中进行。

## 状态

`loom-agent` 仍在开发中，尚未发布到 npm 或 PyPI。这里不宣称已有正式发布版本。nanoMuse 选择性基座和 Python 治理内核都仍是开发面。P2 治理注入正在进行中，本仓库不把所有设计中的控制宣称为已经在发布产品中 enforced。

参见[双语文档站](https://loom-community.github.io/docs/zh/loom-agent/)的对应指南。

## 开发

需要 Python 3.12+ 和 `uv`。

```sh
.venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/python examples/quickstart.py
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent init
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent digest
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent journal verify
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent run
```

`init` 默认使用 `~/.loom/agent/`，关闭三个 source（`local_files`、`ics`、`web_search`），并配置每天 08:30、最多三条的 digest。编辑 `config.toml` 可启用 source。source 只读，外部材料不会自动成为长期记忆。

`digest` 输出 JSON 并记录 journal 结果。`journal verify` 验证 journal。`run` 在前台轮询配置的日程和本地文件变更。默认模型是无 key 的 `ScriptedModel`，用于离线端到端演示，不是对真实模型的评测。

## 许可证

GPL-3.0-only。nanoMuse 的上游通知保留在 `THIRD_PARTY_NOTICES.md`。
