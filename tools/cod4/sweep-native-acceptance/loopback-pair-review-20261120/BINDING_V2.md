# 横扫准备输入 v2 快照

`snapshot_prepare_binding_v2.py` 为新标签 `sweeplb02` 生成准备输入绑定。它重新核对了 79 个自有 QA 世界文件、当前配置和四个组件，并固定了以下运行输入。

| 输入 | 本次绑定 |
| --- | --- |
| 私有资产 | `build/cod4-legacy-native-20261102/assets-official-5-20261109/` 的完整 3,576 文件清单。`indexes/5.json` 与当前安装元数据的大小和 SHA‑1 一致。 |
| 运行库 | 694 文件的完整当前库树，清单摘要为 `b9fb41e5620de29c167c6bc3afb63567e3f3abb11d0aaed1079b8b59d29ccbcc`。93 个新增文件仍在完整清单中，双方显式类路径和模块路径均未引用它们。 |
| 两端命令 | 从现有安装元数据重新生成，`--assetIndex` 仍为 `5`，唯一的 `--assetsDir` 指向私有资产根。除了新角色目录和原生临时路径之外，参数与已复核的候选一致。 |

快照把旧公共资产索引排除在运行输入清单之外，并设置了审计钩子，任何打开公共资产树的尝试都会让快照失败。旧准备工具和它的失败证据仍原样保留。

当前产物是待独立审查的输入快照。它不进入旧准备工具的克隆分支，也不会生成新运行目录或启动许可。复核可在项目内重跑 `python3 -B tools/cod4/sweep-native-acceptance/loopback-pair-review-20261120/snapshot_prepare_binding_v2.py`，结果须与现存快照一致。
