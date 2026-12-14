# P1 基座构建记录

基座来源：`nano-muse/nanoMuse`，commit
`85b5b789224bc308ec37446fdecffdcc2afab07e`。源码位于
`clients/loom-agent/`，保留上游 GPL-3.0-or-later 声明。

## 首道构建门

| 组件 | 命令 | 结果 |
| --- | --- | --- |
| Python 治理内核 | `.venv/bin/pytest -q` | exit 0, 106 passed |
| Web | `cd clients/loom-agent/web && npm ci --ignore-scripts && npm run build` | exit 0 |
| 桌面 | `cd clients/loom-agent/harness/desktop && npm ci --ignore-scripts && npm run typecheck` | exit 0 |
| Android | `cd clients/loom-agent/android/src/android && ./gradlew :app:assembleDebug --console=plain --no-daemon` | exit 1 |

Android 在 `:app:compileDebugAidl` 阶段被上游依赖 `:rclone:` 缺失阻塞。该阻塞未被
绕过，也没有将失败端标记为通过。Android 的构建需要先恢复或提供该上游 native
依赖，再补跑 assembleDebug。

## 选择性维护策略

客户端基座冻结使用。增量功能进入 Python 治理内核和中文连接器，不在本轮重写上游
客户端内部模块。relay 存内容的行为差异登记为 P4 处理项。可见 Web 标题、PWA 名称、
包名和图标已替换为 `loom-agent`；Android 和桌面中用于保持上游可拉取性的内部模块名
保留，并在第三方声明中登记来源和基座 commit。

本轮未发布 npm/PyPI，未创建 tag，未复制任何 secret。Flutter 客户端尚未位于该基座
源码中，因此没有编造 Flutter 构建结果。
