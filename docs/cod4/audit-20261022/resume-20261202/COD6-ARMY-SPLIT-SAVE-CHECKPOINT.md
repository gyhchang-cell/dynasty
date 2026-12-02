# COD6 §6.14 军阵结算的角色与世界分开保存

用项目安装和三个发行载体中逐字节相同的世界事件类，重放现成的暂存发奖机制。玩家侧运行固定 Forge 的 Entity、LivingEntity、Player 与 Inventory 存取指令，世界侧运行 `WorldEventInstance.save/load` 的余额字段和 `DynastyWorldEventManager.deliverPending`。每一行都从两份独立的合成标签重建玩家、库存和暂存实例。军阵 §6.14 的发行实现把场次银行及来源布尔回执放在玩家标签内，先写终局再发奖。这里验证的是把余额放进独立世界档的参考机制，军阵同刻阵亡的发行路径见上一批。[本批回执](cod6-army-split-save-readback.json) · [军阵结算顺序](COD6-ARMY-LIFECYCLE-ORDER-CHECKPOINT.md)

## 四种最小验收夹具

单件用例发 1 件，投递前背包无同类物。部分入包用例原有带相同 NBT 的 63 件，奖品 2 件，第一次只进包 1 件。恢复后移走另一格无关物品，给待领余额提供足够空间。表中“实收”扣除原有物品。每行检查领取者 UUID、物品与嵌套标签、实际数量和余量，并验证再次投递及重存重载都不增加发放。

| 夹具参数 `--pair` | 玩家快照 | 世界快照 | 单件最终实收 | 部分入包最终实收 | 判据 |
| --- | --- | --- | ---: | ---: | --- |
| `both_before` | 投递前 | 投递前 | 1/1 | 2/2 | 余额完整，重登补发 |
| `player_after` | 投递后 | 投递前 | 2/1 | 3/2 | 背包留下旧实收，余额也保留，重领 1 件 |
| `world_after` | 投递前 | 投递后 | 0/1 | 1/2 | 余额已扣，背包回到旧快照，漏领 1 件 |
| `both_after` | 投递后 | 投递后 | 1/1 | 2/2 | 已入包部分保留，后续只补剩余 |

```sh
python3 -B tools/cod4/program-release-regression/run_army_split_save.py --historical
python3 -B tools/cod4/program-release-regression/run_army_split_save.py --probe partial --pair world_after
```

完整执行两次输出逐字节一致，分别用时 1.847 秒和 1.929 秒。两种容量下的八种组合也逐项独立执行，各自与全量结果对应行完全一致。夹具 SHA-256 `e421b00f08f184014fc8063878258f4578bb55c94d25506a39671e0866534971`。回执 SHA-256 `4bbde96989d0b0af1d9465002a91d00be96375c32775d1c6fef8da1f805d6f2e`。[可执行夹具](../../../../tools/cod4/program-release-regression/run_army_split_save.py)

## 补充对照

- 双玩家同一世界档取两次投递之间的快照，第一位加载投递前的角色档，第二位加载投递后的角色档。发行方法重试后两人分别拿 0 件和 2 件，总数仍为应发的 2 件。验收按各玩家 UUID 与各栈核对。
- 满背包重新连接的两例都同步一次菜单、实收 0 件，旧世界快照仍欠 2 件，新世界快照仍欠 1 件。记录独立快照并再次恢复，腾出一格后分别额外多领 1 件和正常领完。菜单同步不能用作实收。
- 两份相同的空背包和空余额可以来自漏领，也可以来自已领后合法消耗。有同款同 NBT 的 1 件和待领 1 件也可能来自世界档回退，或来自玩家先前独立取得物品。两组对照分别比较完整的合成标签，标签逐字段相同，所需补发量却不同。旧布尔回执和匹配的现存物品数量不足以决定补发。
- `PlayerList.m_11224_` 选择集成主机的 `level.dat` 下 `Data.Player`。只有客人或主机缺内嵌标签时才读取 `playerdata/UUID.dat`。用相反时点的两份玩家标签做四次对照，结果依序为主机漏 1 件、主机多 1 件、客人实收 1 件、无内嵌标签的主机实收 1 件。磁盘读取由夹具注入，选择分支为固定发行指令。

## 已有原生实收证据

固定 690 项历史运行的日志第 1064 行列世界事件暂存批次，第 1585 行列生命周期批次，第 1606 行报告全体必测通过。该 QA JAR 的 `WorldEventGameTests`、`WorldEventInstance`、`WorldEventStore`、`DynastyWorldEventManager` 四个 class 与项目安装逐字节相同。归档 class 的断言实际包含满包夹具清出容量后只领 1 件蓝图，死者恢复存活后领到 3 件钻石，以及从压缩世界文件读回 7 件离线暂存钻石与冷却。归档日志提供批次及总结果，玩家重登与世界分开落盘的中断组合仍缺原生实测。[归档日志](../../../maintenance/validation/continue-20261010-network-final/delivery-corpse-full.log.gz) · [本批回执的字节码位置](cod6-army-split-save-readback.json#L490)

军阵原生记录的胜利分支检查至少 2 个贼首头颅、军阵成就与撤离。两种首领和末位士兵同刻死亡顺序都检查了重复结算后头颅数没有增加。已有离线发行方法回放还定位了写进旧阵亡对象后、复活新对象丢掉的 3 件。玩家存档替换可能保留旧文件，世界保存可能在写入异常后清掉脏标记，所以正常服务器保存调用的先后不足以约束后续实际读到哪一对文件。后续原生验收需用独立测试 UUID 和可归属的已知奖励，先验证 `PlayerList` 实际读取的来源，再回放四种组合。文件无法读取时须另记录缺失或失败，不能归入可读取的投递前快照。任务书的完成判据继续要求归属到具体玩家的物品实收。[历史军阵证据](../resume-20261129/cod6-army-native-reward-evidence-readback.json) · [存储及事件回执](cod6-army-reference-custody-payment-03.json)

军阵修复适用的 1000 项参考门槛仍未核实，本批正式研究计数新增 0。未启动 Java、Gradle 或游戏，无原存档、共享包、生产代码、主清单或 Git 提交变动。中国标准时间 22:08 至 22:21 有本批执行记录，该区间未折算为主动工时，未达到三小时。[既有门槛记录](../resume-20261129/program-army-custody-and-mercury-admission-mechanisms.json)
