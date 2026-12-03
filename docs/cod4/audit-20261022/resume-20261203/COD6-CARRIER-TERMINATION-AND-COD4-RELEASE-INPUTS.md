# COD6 载体终态与 COD4 迁移发行输入

从 `main` 的 `1bd8efbae` 接续。沿用上批原生购买样本、收阵四种存档组合及收费证据。本批只补原生回调语义、下一步收据约束及发布构建的实物来源。[原收阵回执](COD6-ARMY-RECALL-SAVE-BOUNDARIES-CHECKPOINT.md)

| 新回执 | SHA-256 |
| --- | --- |
| [Forge 终止与目的地接纳](cod6-army-carrier-native-signals.json) | `ebb2fb69844ca0d074753a4f9c0f888b1da6db71e2a6ec3d070058a31b2eebdb` |
| [28 项收据恢复条件](cod6-army-carrier-evidence-contract.json) | `3e5e8a69dfbf6a405aea593f77a92ac22da9040a4718d4e3e294224b5309c5d0` |
| [迁移订阅器的构建与发布输入](cod4-legacy-release-build-input-selection.json) | `1afd69e18f22329706289ecec0443feb109887bf7bf993ca51103960bfd1526b` |

## COD6 何时有载体终态

运行固定 Forge `Entity.setRemoved`、`shouldBeSaved` 和实体区回调。五种原因均可结束跟踪并从内存 UUID 表移除实体。只有 `KILLED` 和 `DISCARDED` 会触发运行期销毁回调。`UNLOADED_TO_CHUNK` 允许保存，后发的 `DISCARDED` 调用不会翻转已经登记的卸载原因，也不再触发区回调。`UNLOADED_WITH_PLAYER` 和 `CHANGED_DIMENSION` 虽然不从源位置保存，却都不触发销毁。原生 `EntityLeaveLevelEvent` 在停止跟踪时发出，不能区分上述终态。实体存储把写入交给异步 IO，成功进入回调或从查询中消失无法证明磁盘已提交。

在正常购入的存档兵员上，运行末地旅行所用的 `Entity.changeDimension`、`ServerLevel.addDuringTeleport` 和目标区的 Forge 加入／UUID 守卫。分别注入目的地接纳、加入事件否决、目标区已有同一 UUID 但低一代的载体。**三例都返回非空的新对象，而且都把来源标记为 `CHANGED_DIMENSION`。** 只有第一例把这一次的对象写入目的地区成员。第三例按 UUID 查得到旧对象，代次与本次旅行不同。源方法返回非空、源已移除、目的地有同 UUID，单独观察都不能证明本次载体成功进入目的地。

本批读取了由当前类直接调用的原生实体存取指令。旧档里的“玩家仍是 `DEPLOYED` 且世界里查不到载体”，未留下可验证的终态或新位置，无法用现有信息恢复。上批合成的零血量尸体仍可通过原 UUID 读取并正常转重伤；归档中的尸体既没有同侧玩家档，也没有生效期终态收据，不用于自动改兵册。

## COD6 最小恢复条件与反例

本批把下列条件写成独立的惰性契约。它从固定发行的购入档和收阵方法取得付费 ID 及待领载体形状，用测试装备检查嵌套 NBT、原血量与冷却。持久回读、签发方及终态封存由夹具提供，项目没有因此具备可用的持久收据。

| 观察 | 恢复条件 |
| --- | --- |
| 只看到卸载、未加载或 40 刻已经过去 | 保留 `DEPLOYED` 待核。无造兵、补发或扣费动作。 |
| 要确认是成功换维 | 同一操作的来源退场及目的地实际接纳都可持久回读，核对主人、付费 ID、载体 UUID、代次和源／目标维度。旧来源写入已被阻断。只更新维度，原载体及兵员身份不变。 |
| 要修复“世界先保存、玩家仍旧” | 从可回读且有唯一终态的收据取得原对象、精确 NBT 和来源代次，并能拒绝后续读出的旧载体。健康的原收阵回预备役，确认死亡回重伤。应用与消费标记写进同一玩家快照。 |
| 离线主人、错代次、来源或目的地不一致 | 不改当前兵册。在线后以同一已验证操作重新对账。 |
| 同操作出现两个终态，或尚无唯一终态 | 保留兵册等待确认。未提交的缓存与未封存的持久记录都不足以写入新状态。 |

28 项对照覆盖来源／目的地倒序、同 UUID 的高低错误代次、缺装备的终态负例、不一致主人及维度、同操作冲突、重复回执、玩家文件连同消费标记一起回退。允许转移时没有第二个载体，允许收回时原付费兵员及 52 银币保持。已提交转移后，旧来源收据不能覆盖目的地，有效目的地收阵仍可接续。又测试了同一载体跨维后返回原维度，此时主人、兵员、载体 UUID 与代次都可能与最初相同，所以按每次交接推进的版本仍须独立核对；此前未消费的收据也不能覆盖当前队列。正式实现还需先录定目的地接纳或先封存，避免目的地首个阵形 tick 按旧维度误删。旧源实体回读的拒绝、真正持久化和终态唯一性仍须独立验收。

## COD4 遷移訂閱器的建置與打包

三份发行载体内的本体与当前默认 `build/libs/dynasty-1.4.0.jar` **逐字节相同**，SHA-256 为 `eb9faca1…`，构建清单时间为 10 月 23 日。三份均缺 `LegacyItemMappings` 和 `LegacyPlayerProgression`。工程的 `modpack/mods` 则为另一份 10 月 21 日本体，同样缺类。11 月 17 日的 Git 提交 `6b15700a0` 将两个源码加入主源码区；10 月旧构建目录的未跟踪输入没有留下，无法反推当时每个本地文件。

11 月 22 日封存的 `compileJava → jar → reobfJar` 日志和 JAR 均验出两类及其订阅注解。它的输出由初始化脚本重定向到 `build/dynasty-gradle-offline-check-20261122/output/libs/`。常规打包脚本仍按版本名从固定 `build/libs` 选本体，写到 `modpack/mods` 后供 CurseForge 和公开 Modrinth 使用，完整 FTB 包也直接读固定 `build/libs`。已核实的丢失点是**被打包的本体输入本来就缺类**，同时隔离构建的正确类并未进入默认导出路径。另有同名覆盖风险，一键实例组装先复制 `build/libs`，再复制 `modpack/mods`，这发生在刷新 staging 之前，即使默认本体更新，游戏实例也可能拿到旧 staging。已用惰性选择表复核，未执行导出或覆盖。

历史隔离 JAR 只证明正常编译与重混淆包含订阅器，整份 JAR 的其余差异尚未作为候选发行验收。两个订阅器已有内存覆盖及 Forge 发现回执，本轮沿用。历史规则和迁移源码固定读取原审查提交 `1bd8efbaef2cec8d4792a07da4af617c2ca5a7f7`。该提交的 `build.gradle` 第 238 行是发行导出入口，第 413 行是一键实例入口。工作树导出脚本有新改动时仍可重算原 SHA-256。[隔离构建](../resume-20261122/current-main-offline-gradle-build-and-t45-drift-20261122.json) · [原规则回执](cod4-legacy-release-build-input-selection.json)

## 復核

```sh
python3 -B tools/cod4/program-release-regression/run_army_carrier_native_signals.py
python3 -B tools/cod4/program-release-regression/run_army_carrier_evidence_contract.py
python3 -B tools/cod4/legacy-native-acceptance/audit_release_migration_build_inputs.py
```

三份回执各生成两遍，输出逐字节一致。军阵正式研究信用新增 0，未满足生产修复门槛；迁移闭合仍需获准的新发行输入与双玩家原生验收。本批未启动 Java、Gradle、游戏或前台，未改生产、真档、共享包、主清单和 Git。北京时间 20:33 起有可核实执行记录，未达三小时主动工时。
