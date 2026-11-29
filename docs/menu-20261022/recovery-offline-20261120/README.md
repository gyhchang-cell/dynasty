# 菜单源码截断恢复与离线检查 · 2026-11-20

本批只恢复两份已经交付、但在当前 `main` 中被截断的源码尾部。没有新增 UI 设计。

| 文件 | 恢复前字节 | 恢复后字节 | 来源 |
| --- | ---: | ---: | --- |
| `DynastyItemInfo.java` | 1936 | 5851 | `c3f0f3aa1ef65d652d7cad5e8245c2dca7bd450d` |
| `DynastyTitleScreen.java` | 14979 | 15555 | 同上 |

恢复前分别严格等于历史完整文件的前缀；恢复后逐字节匹配该提交，也匹配 `docs/menu-20261022/verification.json` 的旧验收源码哈希。原有圆角按钮绘制、刷怪蛋说明过滤得以恢复。没有修改 `RoundedUi.java`、`DynastyWorldMenus.java` 或主界面背景；背景 SHA-256 仍为 `e5464c3606b3f0770d1b1bd143bf1b59b41ded64eda77d335bc18ab6e54c1fed`。

## 本次验证

运行：`python3 -B tools/menu-20261022/offline-recovery-20261120/run.py`。

- 使用 JDK 解析器，固定截断版本复现 3 条 `compiler.err.premature.eof`；恢复后的上述两份源码及 RoundedUi、WorldMenus 共 4 份文件语法错误为 0。
- 编译实际 `DynastyItemInfo`、`RoundedUi`，以隔离的简化 API 执行 270 项断言：刷怪蛋长短说明提前返回、中英货币说明正向对照、圆角边界/对称/透明度/半径限制、常用尺寸的焦点与禁用状态绘制差异。
- 检查前后 4 份源码和背景哈希一致。编译、日志、简化 API、固定截断样本及 Java 临时文件均在 `build/menu-recovery-offline-20261120/`。

`offline-verification.json` 记录命令结果与保护哈希，`recovery.json` 记录恢复来源和前后哈希。源码、简化 API 与可重跑入口在 `tools/menu-20261022/offline-recovery-20261120/`。

这些是离线检查：TitleScreen/WorldMenus 没有完成 Minecraft/Forge 依赖解析；刷怪蛋是合成测试对象，未加载真实注册表；简化栅格不代替实机视觉验收。本次没有启动游戏、构建或覆盖共享 JAR、提交或推送。旧实机验收不冒充本次实机结果。

## 未完成范围

既有四项 SettingsHub 后续问题仍开放：硬编码语言、父页面尺寸、Realms 生命周期、Forge 更新提示锚点。新制作/修复适用的 1000 处实现参考门槛未满足，本批没有增加参考信用，也没有据此删除待办。历史 100 个整合包参考不能替代该新门槛。

## 给主协调的额外只读复核

`story01-independent-readonly.json` 独立确认主协调恢复的剧情章等于历史 `8ec0bfb29983` 的 8211 字节完整版本，12 个唯一节点、11 条章内依赖、无悬空依赖。与先选的 8259 字节版本相比，仅木矛说明从橡木限定改为任意木板，节点其余文本、任务和奖励逐字节守恒。本聊天未修改该剧情文件。
