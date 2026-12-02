# 赑屃材料供给与军阵归属复核

## COD1 巨力赑屃

| 入口 | 当前发行数据和程序的结果 |
| --- | --- |
| 天朝帝陵 `dynasty:imperial_tomb` | `dynasty:bixi_sites` 指向这个结构，`TombStructure` 提供合格的 `TombPiece`。其生成群系取 `#dynasty:celestial`。`BlueprintSpawns.tick` 仅在主世界扫描赑屃站点，`spawnAuthoredGroup` 又单独拒绝天朝维度。 |
| 主世界同名帝陵 | Forge biome modifier 注册的是 placed feature。`ImperialTombFeature.place` 写入方块、箱子和装饰，没有对应的 `StructureStart` 或赑屃登记。 |
| `dynasty:legacy_imperial_tomb` | 有自己的 `StructureStart`，其 `LegacyBuildingPiece` 包装旧 feature。旧结构 ID 不在赑屃标签中，其 piece 类型也不符合扫描条件。 |
| 普通刷怪与手工放置 | `EcologyRules` 的赑屃站点组禁用自然生成，`EcologyBiomeModifier` 不把它加入刷怪列表。原生命令的临时 `/place structure` 和 `/place feature` 不走世界生成持久登记 `setStartForStructure`。注册刷怪蛋和召唤命令可由管理工具生成实体。 |

源码定位为 `BlueprintSpawns.java:215–247,383–415,566–570`、`ImperialTombFeature.java:47–65`、`EcologyRules.java:35–36`、`EcologyBiomeModifier.java:20–27`。两种维度限制都需纳入修复验证。现有成员释放从主世界读取 `BlueprintSpawnState`，若放开天朝生成，还须证明天朝击杀、离开、重载时能按原站点键清理所属成员。

离线夹具执行发行 `tick` 的准入段、`spawnBixi`、`spawnAuthoredGroup`、`BlueprintSpawnState` 和旧 `TombPiece` 解码。7 个 tick 控制用例确认天朝在读取结构注册表前退出，黄泉会读通用注册表，随后赑屃落点 helper 拒绝黄泉。10 个赑屃准入用例覆盖主世界正例、关闭刷怪、和平、站点未加载和实体入世界遭拒。已有成员 UUID 阻止重复生成，已清理站点继续关闭，死亡开始 12000 tick 冷却，截止同刻恢复资格。4 个旧布局用例确认布局 1 或未保存字段与布局 2/3 的赑屃落点不同。改变站点键可绕过旧键防重，旧档迁移需要保持站点与成员的绑定。另一用例从天朝调用 `releaseMember`，实测仅修改主世界成员和冷却，天朝同 UUID 的登记原样保留。夹具未执行正式区块注册。旧 GameTest 分批以构造的主世界位置直接调用生成方法，历史包与当前包的 `BlueprintSpawns.class` 有差异。旧实机行走和死亡记录缺少同 UUID、自然结构来源与材料拾取的完整回执。

扫描了已安装 Dynasty JAR 和三个发行载体中的 Dynasty JAR，选定 17 个类字节一致。配套依赖核到两个 Modrinth 载体各 82 个、项目已安装包 84 个、CurseForge 71 个（79 个锁定外部依赖中 68 个精确哈希匹配，另有 3 个内置依赖）。已核输入未找到对赑屃、材料或四个天朝群系的外部数据覆盖。CurseForge 另有 11 个依赖缺少锁定字节。在项目内同名松散 JAR 和 85 个已存 `.mrpack`、`dynasty*.zip` 里按 SHA-256 追查，没有找到精确副本。CurseForge 的依赖结论限于已核输入。

`dynasty:juli_bixi_kuilei` 实体掉落是已核数据中的两个原物入口，壳 1–2，拓片 0–1。已存在的存活赑屃沿普通掉落入口结算。帝陵箱、旧包装箱、进度奖励、已核配方与结构模板未发现另一处提供原物的生存入口。回收配方消耗原物。铜锭与铁锭可合炼青铜，纸与朱砂可制符纸。四个精确原物任务节点 `10d3330c6f8bfa41`、`10d3fcfc47f0c7f1`、`10d3b67e4d995f2b`、`10d3d11ce3353817` 仍需壳或拓片。两个壳节点各自阻塞后续煤炭节点 `10d3a5c20e238e3e` 与 `10d31168be99d016`。

生态可用性研究总表为 94/1000，缺 906，且总表明确未授权正式改动。适用证据还须覆盖站点所属维度、旧键和 UUID、生成与释放、拾取与四个原物任务的衔接。本批保持生产未改。

| 收据 | SHA-256 |
| --- | --- |
| [发行供给与历史证据](cod1-bixi-release-spawn-and-materials-readback.json) | `57617a1dfecd8a425bbde5d61fa53169ca096421d11d2337c0dea99e57e03b00` |
| [站点准入与旧字段夹具](cod1-bixi-site-and-legacy-admission-readback.json) | `0380680416496fd90a3a41d285f2d3f3762ce55b4b6928f60148e373ff83e13d` |

## COD6 军阵归属

原顺序回执定位了交接断点。同刻清场把战利品从来源清掉时，玩家物品栏可能已结束死亡清点并等待 Clone，或者接收方拒收。成功合并的一部分与仍待投递的余量须单独记录。已有 `WON`、历史布尔 `LootReceipts` 与剩余 `Loot` 不能单独证明已交多少，自动从它们重发会误补已收部分。

| 固定实现 | 可复用结果与限制 |
| --- | --- |
| `DynastyWorldEventManager.finish` 和 `WorldEventInstance.PendingRewards` | 结算先给对应 UUID 保留堆叠，再清理现场。离线用发行 codec、投递分支与缓存的原生 Inventory 验证两名 UUID 的有标签物品。离线时保留 2 件，在线其他 UUID、死亡原 UUID、旁观原 UUID 也收不到。首次只合并 1 件，序列化后仍保留原标签和 1 件，同 UUID 的新玩家对象重载后补收 1 件。完成状态记录 `RewardGranted=true` 和空余额，重载后即使背包有空间也没有再发或掉地。现有重试只处理该世界中存活、非旁观且 UUID 匹配的玩家。读档上限 64 个所有者、每人 128 栈，同一 UUID 的重复行以后读覆盖先读。 |
| `DungeonRewardReceipt`、镇渊保留箱 | 可复用满包、部分投递、准确余量和指定目的地验证。旧记录可证明容器内防重复，不能证明玩家文件与世界文件跨崩溃一致。发行 `SavedData` 保存路径的写入失败边界已单独记录。 |
| Corpse、Forestry 邮件 | Corpse 在普通死亡掉落事件接管已有物品，此时军阵 END tick 的迟到奖励尚未产生。其生成调用也丢弃实体准入返回值。Forestry 的既有独立价值是收件方实际接纳后才消耗寄件侧资源。两者无军阵迟到结算的原生投递回执。 |

军阵正式修复研究按该范围单独计，本批只固定可重放证据，未增加正式参考数。仍缺结束时稳定的 UUID 返还地址、旧记录的去重边界、世界与玩家文件各自失败时的恢复，以及当前包双玩家原生验收。没有使用其他专项的千项参考抵扣。

| 收据 | SHA-256 |
| --- | --- |
| [已有军阵顺序回执](cod6-army-custody-sequence-readback.json) | `57ad8c0cbef0b1d44a48bb1fad267978f5af348affbd505c865f88955b1440ba` |
| [固定归属、重试及对照实现](cod6-army-retained-custody-reuse-readback.json) | `96af34a7349f4e4b3c52afefcff11ad6008404687996775643e43c2c19489b15` |

## 本批边界

2026-12-02（中国标准时间）20:03 至 20:35 有可查执行记录。该区间是记录范围，未累计为主动工时，本批未达到三小时。工作在现有 `main`，只写离线工具与本批回执。Java、Gradle、游戏、存档、发行包、主清单与 Git 提交均未执行或写入。
