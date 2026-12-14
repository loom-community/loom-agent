# P1 基座构建记录

基座来源：`nano-muse/nanoMuse`，commit
`85b5b789224bc308ec37446fdecffdcc2afab07e`。源码位于
`clients/loom-agent/`，保留上游 GPL-3.0-or-later 声明。

## 首道构建门

| 组件 | 命令 | 结果 |
| --- | --- | --- |
| Python 治理内核 | `.venv/bin/pytest -q` | exit 0, 106 passed |
| Web | `cd clients/loom-agent/web && npm ci --ignore-scripts && npm run build` | exit 0 |
| 桌面 | `cd clients/loom-agent/harness/desktop && npm ci --ignore-scripts && npm run build` | exit 0 |
| Android | `cd clients/loom-agent/android/src/android && ./gradlew :app:assembleDebug --console=plain --no-daemon` | exit 1 |

Android 在 `:app:compileDebugAidl` 阶段被 `:rclone:` 缺失阻塞。排查确认：rclone
Go 源码已随基座导入到 `android/deps/rclone-mobile/`，不是 git submodule；
`android/src/android/app/libs/rclone.aar` 是被 `.gitignore` 排除的生成物。恢复路径是
安装 `gomobile`，准备 Android NDK，然后执行：

```sh
go install golang.org/x/mobile/cmd/gomobile@latest
gomobile init
ANDROID_HOME="$HOME/Library/Android/sdk" \
ANDROID_NDK_HOME="$HOME/Library/Android/sdk/ndk/27.2.12479018" \
  clients/loom-agent/android/deps/build_rclone_android.sh
cd clients/loom-agent/android/src/android
./gradlew :app:assembleDebug --console=plain --no-daemon
```

本机尝试安装 `gomobile` 时因 `proxy.golang.org` 网络连接超时，未能生成 AAR，
因此 Android 仍如实记录为 exit 1，没有提交伪造二进制。

## 选择性维护策略

客户端基座冻结使用。增量功能进入 Python 治理内核和中文连接器，不在本轮重写上游
客户端内部模块。relay 存内容的行为差异登记为 P4 处理项。可见 Web 标题、PWA 名称、
包名和图标已替换为 `loom-agent`；Android 和桌面中用于保持上游可拉取性的内部模块名
保留，并在第三方声明中登记来源和基座 commit。

本轮未发布 npm/PyPI，未创建 tag，未复制任何 secret。Flutter 客户端尚未位于该基座
源码中，因此没有编造 Flutter 构建结果。
