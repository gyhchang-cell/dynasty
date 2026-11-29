# T45 六份 Boss 几何分叉暂停断点

2026-11-20 收到主协调暂停通知。已读取 [T45 导出审计](../../cod4/audit-20261022/resume-20261120/cod6-t45-current-export-audit01.json)，比对 v43 资源收据与源码渲染绑定，开始逐项检查导出包。六项逐一比对尚未完成。

已实际校验本地 `build/cod6-t45-current-private-export-20261120/inputs/dist/dynasty-1.4.0.mrpack` 及其内嵌 `overrides/mods/dynasty-1.4.0.jar` 的 SHA-256，与原审计一致。检查首项公孙无妄时，Geo 源码／包内 SHA 分别核对为 `1d6f7b39d2152372ab3e4f30b5a1f364d70993cb37b5bbcc1e25459552f9cb06` 与 `a5df71b9cff08b4f4025ace507f861c323c93324ef0968ab0f7b9105e22488e8`。同名动画两侧均可读取，尚未落盘动画等价结论。尝试读取当前源码 Renderer 指向的 `assets/dynasty/textures/entity/blueprint/boss/gongsun_wuwang_body.png` 时，内嵌 JAR 中未找到该路径，程序在此停止。该发现仅针对指定归档。包内 Renderer 采用何种路径尚未核验，不能从当前源码推断包内必然缺图。

已读的现有证据：

- `build-verification-20261030/report.json` 记录公孙两形和饕宴两形的 v43 构建资源哈希，验收范围为构建与封包。
- `wood-kite/delivery.json` 与 `wood-kite/reexport-check.json` 记录鲁班两形 v43 材质导出。三组 `native-bake-check.json` 都是无窗口 GeckoLib 烘焙，实机仍待验。
- 源码的 `BlindMarshalRenderer` 按形态选择公孙 `*_body.png`。 `WoodKiteRenderer` 在金属形态且不在转场时才选 `_metal`。 `TaoyanCauldronRenderer` 在二阶段转场前32 tick 使用一期体图，几何和动画已走二期。上述均为源码观察。
- 当前 v43 提交 `8ec0bfb29983a0079b032c47fdb596eb7ef9d850` 的公孙首形差异可见16×16到512×512及逐面UV调整。六份几何的非UV结构、动画引用骨骼与挂点等价性仍未完成比对。

等待恢复后再逐项核对六份 Geo、绑定贴图和包内 Renderer，分别判定历史封包、静态烘焙和实机证据是否绑定同一版本。T45 保留未定，原建模研究一并暂停。共享包、素材、主清单与存档保持原状。未启动游戏。
