# loom-agent

[English](README.md) | [简体中文](README.zh-CN.md)

**带 LOOM（Loop Orchestration & Operations Management）治理内核的多端 personal agent。**

本仓库是 Python 治理内核：可审计的 memory ledger、本地每日 digest、绑定计划的审批、effect
门禁、能力授权、双重日预算，以及文件实现的 kill switch。`clients/` 下选择性导入的 nanoMuse
多端基座与连接器是独立产品层——本 Python 包是治理内核，不是产品 UI。

许可证：GPL-3.0-only。见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
（导入组件与未来复制组件的来源追踪策略）。

## 状态

`loom-agent` 仍在开发中：未发布到 npm 或 PyPI，也不宣称任何正式发布 tag。包版本为 `0.1.0`，
依赖已发布的运行时 `loom-runtime>=0.0.10,<0.1`，`uv.lock` 钉在已发布的 `0.0.12`。

当前已强制并有证据的部分：

- **P2 运行时边界** —— 运行时对来源分类并隔离外部材料；工具计价取自注册的工具类，绝不取自
  模型参数；`supersedes` 把运行时 memory id 映射到内核 claim id；内核账本先于运行时投影写入；
  长期授权持久化 tool/scope/target/conversation/参数 hash；journal 校验与重放可发现篡改并恢复
  claim 状态。
- **P4 仅路由中继** —— `loom_agent.connectors.relay.RouteOnlyRelay` 是独立的 opt-in 层，只持久化
  配对/撤销状态与载荷元数据 hash。导入基座仍存在含内容的存储，审计见
  [docs/p4-relay-report.md](docs/p4-relay-report.md)。
- **P6 准备** —— 审批卡片绑定计划 hash、effect、过期时间、预算快照与可见的 kill switch 状态；
  主动触达计量把有用/打扰反馈、触达事件与抑制记入 journal，并受同一套日限额约束。这只是准备：
  14 天实验尚未开始，也不使用真实租户。卡片契约与数据流见
  [docs/mobile-approval-design.md](docs/mobile-approval-design.md)。

证据：[docs/p2-injection-report.md](docs/p2-injection-report.md) 记录了 `67` 项 P2/Sentinel 测试与
`106` 项内核回归测试，并给出可复现的 journal 重放命令。此后测试继续增长：在
`loom-runtime==0.0.12` 上 `.venv/bin/pytest -q` 报告 `154 passed, 3 skipped`，skip 的是需要导入
客户端运行时的可选 WebUI 行为测试。

2026-12-25 在 `loom-runtime==0.0.12` 上做过一次真实模型 digest smoke，端点与 key 只通过环境变量
注入，用量记账见 [docs/real-model-digest-evidence.md](docs/real-model-digest-evidence.md)。默认
离线路线仍是 `ScriptedModel`。绝不把 key 写进 config、journal、文档或仓库。

## 安装与开发

需要 Python 3.12+ 与 [`uv`](https://docs.astral.sh/uv/)。

```sh
uv sync
.venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/python examples/quickstart.py
```

同级 `../loom` 检出对框架开发有用，但不是本包的运行时依赖。

## 快速开始

```sh
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent init
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent digest
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent journal verify
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent run
```

`init` 默认使用 `~/.loom/agent/`，关闭三个 source（`local_files`、`ics`、`web_search`），并配置
每天 08:30、最多三条的 digest。编辑 `config.toml` 启用 source：

- `local_files` —— 数据目录下显式列出的 text/Markdown 路径。
- `ics` —— 该目录下的本地日历路径，读取未来事件。
- `web_search` —— 需要查询词，并通过 LOOM 已有的 `ddgs` 依赖访问网络。

source 只读；外部材料不会自动成为长期记忆。

`digest` 输出 JSON、把结果记入 journal，并在有材料且脚本门禁允许时写
`digests/YYYY-MM-DD.json`。门禁会在空白、安静或当天已生成的情况下不调用模型直接抑制，journal
记录抑制与来源诊断。真实端点的费用若不受配置日预算约束会被拒绝。不可信文本被隔离，不能授权
写入或外部动作。

`run` 在前台轮询配置的每日时间与本地文件 mtime，Ctrl-C 停止。单写者文件锁保证每个数据目录只有
一个 `run` 持有者。本地文件轮询除元数据外还比较 SHA-256 内容 hash，因此在 mtime 粒度粗的文件
系统上同尺寸改写也会触发事件。被触发的运行仍遵守每日门禁。不安装任何后台服务。

默认模型是无 key 的 `ScriptedModel`，用于离线端到端演示，**不是**真实模型评测。要接真实
OpenAI-compatible 端点，通过环境变量提供 `LOOM_MODEL_BASE_URL`、`LOOM_MODEL_API_KEY`
（或 `OPENAI_API_KEY`）与 `LOOM_MODEL`。

### ICS 子集

ICS 解析只覆盖声明过的基本子集：带 `DTSTART`/`DTEND`/`SUMMARY` 的 `VEVENT`（UTC、经系统时区库
处理的 `TZID`、全天 `VALUE=DATE`），以及在未来窗口内展开的 `RRULE` `FREQ=DAILY|WEEKLY` 配
`INTERVAL`/`COUNT`/`UNTIL`。超出该子集的情况（其他 `FREQ`、`BY*` 部分、非法日期、未知时区、
缺 `DTSTART`）一律 fail closed：digest 把该来源标记为 skipped，并在结果与 journal 中给出明确
诊断，而不是静默丢事件。

## 计划、审批、预算与停止

先创建并检查计划，再批准其确切 hash 才能执行。

```sh
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent plan propose "Review milestones" --cost 1.25
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent approvals list
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent approvals approve APPROVAL_ID PLAN_HASH
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent plan execute APPROVAL_ID
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent budget
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent stop
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent resume
```

计划把目标、有序 effect、预估费用与 diff 摘要绑定到一个 SHA-256 hash。参数变化会暂停执行并要求
重新审批。effect 分为 `read`、`propose`、`write`、`external`、`irreversible`，最后一类始终需要显式
审批。日硬限额为 ¥5、3 次触达、3 次审批、3 条 digest；内核会把配置值夹到这些上限。超预算会被
记入 journal 并显式拒绝或排队。`stop` 阻止一切 write 及以上动作，直到执行 `resume`。
`loom-agent update` 只记录用户触发的通知，绝不静默下载或替换自身。

其他 CLI：`plan show`、`approvals show`、`approvals reject`、
`memory list/show/correct/forget`、`journal verify`、`status`，以及离线 Studio 视图
`loom-agent studio`——它渲染同一份 journal 支撑的审批收件箱与回执命令。执行仍归应用与 CLI，
因为本仓库没有框架 Studio 挂载点。

## 连接器

| 连接器 | 读取面 | 默认 | 发送/写入 | 验证边界 |
| --- | --- | --- | --- | --- |
| 飞书 | 经假 `lark-cli` 读日历/任务 | 关闭 | 仅草稿计划 | 假 CLI；无租户 |
| 钉钉 | 经假 `dws` 读日历/任务 | 关闭 | 仅草稿计划 | 假 CLI；无租户 |
| IMAP | 只读邮箱搜索；凭据走环境变量引用 | 关闭 | 仅草稿计划 | 假 IMAP；无邮箱 |
| ICS | 本地只读解析器，RRULE 子集 | 由配置控制 | 无 | 本地夹具 |

启用后的连接器材料属于外部输入，带引用记入 journal，绝不自动晋升为记忆。digest 集成走同一条
带引用的 Material 路径。真实租户凭据、外部发送与生产邮箱行为仍未验证。

要在 digest 运行中启用连接器，设置对应环境变量：`LOOM_FEISHU_CLI=/path/to/lark-cli`、
`LOOM_DINGTALK_CLI=/path/to/dws`，或 `LOOM_IMAP_HOST=imap.example` 搭配 `LOOM_IMAP_USER` 与
`LOOM_IMAP_PASSWORD_REF`（后者的值是另一个环境变量名，该变量存放password）。
未设置即保持连接器关闭。

IMAP 的 `UNSEEN` 是 IMAP 搜索条件，不是全文 `TEXT` 搜索；邮件摘要目前只是显式占位，仅含消息
id，时间戳有意留空，直到实现只读元数据抓取。IMAP 搜索使用 10 秒连接超时；空查询不连接直接返回
空结果；login/select/search 状态失败会作为 skipped 来源记入 journal；任何情况都会尝试 logout。

飞书第一阶段使用注入的 `lark-cli` 子进程适配器。其 manifest 默认关闭，只允许 `calendar.list`
与 `tasks.list`，每条材料带 `feishu:<kind>:<id>` 引用与 journal 记录。`--as user` 与 `--as bot`
身份互斥，绝不共享凭据。消息发送只到草稿：生成 `propose` 计划 hash 与审批接口，不存在未审批
发送路径，本阶段也绝不向真实租户发送。确定性假 CLI 测试覆盖适配器与 fail-closed 命令错误。

## 架构与信任边界

持久化路径刻意保持很小：

```text
read-only sources ──> digest WorkflowSpec/Runner ──> hash-chained journal
                              │                              │
                              └──────────────> digest JSON  │
memory claim ────────────────────────────────────────────────┘
       │
       └──> SQLite claim ledger ──> bounded profile.md projection
```

journal 是审批、预算预留、kill switch 状态迁移、模型结果与 claim 溯源的 append-only 事实来源。
SQLite 是可查询投影，`profile.md` 是有界的活跃 claim 投影。单写者文件锁保护跨 CLI 进程与前台
调度的 journal 写入。外部材料作为带引用的输入被隔离，绝不自动晋升为长期记忆。

## 本地数据与删除

SQLite 账本、hash 链式 JSONL journal、配置与生成的 `profile.md` 都存放在数据目录。
`memory forget ID` 先预览闭包；`--yes` 生成不可逆删除计划，仍需显式审批与执行。M1 对 journal
中的 claim 内容采用不可逆擦除：写入不透明 tombstone digest 并重新链式连接。`budget` 报告当天
计数与硬限额。
`memory confirm ID` 生成晋升隔离 claim 的审批计划：它会取代与之矛盾的活跃 claim，并拒绝外部
材料。claim 可以带过期时间；`profile.md` 达到预算后，最旧的活跃 claim 会归档在账本中。

导出与信任报告是只读库调用：`loom_agent.export.bundle` / `bundle_json` 返回脱敏快照（claims、
审批回执、预算计数、kill switch 状态），`loom_agent.trust_report.report` 返回 journal 链有效性、
状态计数、预算余量与拒绝计数。两者都不写 journal，也都还没有 CLI 子命令。关停/移除仍计划在 M5。

## 选择性客户端基座

`clients/loom-agent/` 下的客户端按 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 记录的提交从
nanoMuse 克隆，保留上游 GPL-3.0-or-later 通知。选择性维护策略冻结导入客户端以供使用，产品增量
工作继续在 Python 治理内核与中文连接器中进行。中继持久化内容是已知差异，由 opt-in 的仅路由层
处理。内部 nanoMuse 模块名在属于上游路径或协议的地方保留；可见的 Web 与包品牌为 loom-agent。
Android 构建仍被导入的 `:rclone:` 依赖阻塞。

## 发布准备与已知缺口

本仓库只记录发布准备：未发布 npm 包，也未创建发布 tag。npm/PyInstaller/CI 打包文件是草稿准备
资产；平台安装包在单独构建与评审前只是占位。发布前需验证两个平台二进制、核对 SHA-256 manifest、
确认 `@loom-community` scope，并取得明确确认后再发布。见
[docs/release-checklist.md](docs/release-checklist.md)。

已知缺口：真实租户连接器行为与真机审批 UX 未验证
（[docs/p6-mobile-true-service-evidence.md](docs/p6-mobile-true-service-evidence.md) 中的 P6 截图
是本地服务的浏览器证据，不是真机证据）；M4 14 天实验尚未开始；Studio 是离线 journal 回执视图，
没有框架挂载点；Linux 二进制与真实外部出网在本地仍未验证；真实模型证据只是一次 digest smoke，
不是模型效果评测。

## 文档与生态

- 双语教程站的 [loom-agent 指南](https://loom-community.github.io/docs/zh/loom-agent/)
  （[English](https://loom-community.github.io/docs/loom-agent/)）。
- 仓内文档：[架构](docs/architecture.md)、[安全模型](docs/security-model.md)、
  [治理可移植性](docs/governance-portability.md)、[P2 注入报告](docs/p2-injection-report.md)、
  [P4 中继报告](docs/p4-relay-report.md)、[P6 准备](docs/p6-preparation.md)、
  [移动端审批设计](docs/mobile-approval-design.md)、
  [14 天实验协议](docs/experiment.md)、
  [发布清单](docs/release-checklist.md)。
- [`loom`](https://github.com/loom-community/loom) —— 提供 journal、policy 门禁与预算语义的运行时
  （`pip install loom-runtime`）。
- [`loom-code`](https://github.com/loom-community/loom-code) —— 治理型 Rust coding agent。
- [`loom-evolve`](https://github.com/loom-community/loom-evolve) —— 进化引擎；本仓库是「何时、
  进化什么」的决策层。

## 许可证

GPL-3.0-only。上游 nanoMuse 通知保留在
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
