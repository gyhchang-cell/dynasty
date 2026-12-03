# COD2-DUN-01 沉沙玄宫双人领取、部分入包和重载

在现有 `main` 从 `81e435d92` 接续。先读军阵分开保存及沉沙领取收据，再补完整的 `DungeonStateStore` 根标签与两份独立玩家库存。新夹具绑定项目安装、三个发行载体和本地 Forge 缓存。三个输出各执行两遍，逐字节一致。12 个恢复组合另逐项执行，与全量输出对应行一致。[沉沙上一批](../resume-20261202/PROGRAM-ARMY-CHENSHA-CLAIM-CHECKPOINT.md) · [军阵分开保存](../resume-20261202/COD6-ARMY-SPLIT-SAVE-CHECKPOINT.md)

| 复核范围 | 收据 SHA-256 |
| --- | --- |
| [双人部分入包与地牢存档](cod2-chensha-two-player-claim-reload.json) | `8a7ab9b51eec57328a5ad7bcd14a57ed853683a8c239fe92a3669be73e431f25` |
| [重载后走公开内棺领取入口](cod2-chensha-two-player-claim-admission.json) | `2c936e78ec9fdc63420014fe3081a359b4e26601ad0023519126a6d9014ac24b` |
| [发行测试绑定奖励表的多栈样本](cod2-chensha-two-player-claim-payloads.json) | `10bb6517ab9d95311a1a8d9a45a4fe645c59faebb45a7761f0d2f5c19d88c7fe` |

## 分开保存与重复领取

甲先开棺，世界奖励 2 件归甲，个人奖励各为甲 1 件、乙 3 件。两人先在满包状态登记资格，再各腾出 1 件匹配容量。甲先收到 1 件世界奖励，乙随后收到 1 件自己的奖励。地牢分别保存两人都未收到、只有甲收到、两人各收到 1 件的三份根标签。每个玩家各提供投递前后两份库存，构成 12 种恢复组合。恢复后两人都留出足够容量，再由乙先领、甲后领。逐人逐栈检查库存、待领余额与重复领取。

| 快照组合 | 甲世界／甲个人／乙个人首次领完时的数量 |
| --- | --- |
| 三份都在投递前，或三份都在投递后 | 2／1／3 |
| 只有两份玩家档更新 | 3／1／4 |
| 只有地牢档更新 | 1／1／2 |
| 甲旧、乙新、地牢停在两次投递之间 | 1／1／4，合计仍为 6 件 |

上述组合都有已持久化的领取权，重试消尽余额后留下 3 个空收据，不生成新奖励。若地牢档回到世界首领领奖权登记**之前**，但甲库存已留有 1 件，再次领取会重新生成世界奖励。无论甲还是乙先点，最终两人共持有 3 件世界奖励；乙先点还会成为新世界奖励所有者。应核对真实读取到的三份存档和 UUID，并按世界与个人余额分别查实收。

坏存档的两个合成对照移除收据的 `Owner`。旧键仍保留、原余额无变化，重复也不重掷。世界奖励收据缺所有者且甲的个人奖励已领完时，甲反复收到“已领完”，实际仍有 2 件世界物无法投递。乙的个人收据缺所有者时，即使背包有空位也会反复收到“背包已满”，原 3 件仍留在收据内。两种界面消息均不能单独用作实收。

## 公开领取入口与依赖恢复

从地牢及两份玩家标签恢复后，实际运行 `claimChensha`、`entrant` 和 `ready`。13 个拒绝对照都未改变库存、余额或掉落。死亡、旁观、创造、错误维度、矩形边界外、矩形内但椭圆外这 6 项在读取存档前拒绝。其余覆盖错误遗址、无参战 UUID、暂缺 Boss 绑定、缺实体注册、缺必需物品、世界表或个人表缺失。已有待领物时依赖仍须通过；恢复同一绑定和表后领取原余额，未重新生成。

甲先只腾出一格，领完世界余量并得到“背包已满”，个人奖励仍待领，乙的余额保持不变。再次重载并腾出足够容量，两人到齐后领完各自个人奖励，分别达到 2／1 和 3 件；重载再点均已领完。该夹具覆盖公开领取入口及地牢存储键，棺位方块实体的六格交互距离与真实网络登录仍待原生验收。[公开入口源码](../../../../src/main/java/com/dynasty/dungeon/DungeonEncounters.java#L173) · [棺位交互源码](../../../../src/main/java/com/dynasty/dungeon/DungeonMechanismBlockEntity.java#L61)

## 发行表内容与已有原生证据

从三个发行载体共用的 JAR 和项目安装核对了两份内置测试绑定奖励表。世界表包含带有专用 NBT 与名字的残简，个人表有保证的蓝图和高阶机关图纸，以及 3–5 次食物、箭、金锭抽取。夹具从可能结果中固定为面包 ×3、箭 ×12、金锭 ×1，再加两件保证的图纸。甲已有另一册同物品 ID、不同 NBT 的书，满包第一轮只收 1 个面包。乙的第一轮只收 4 支箭。从完整标签读回后，甲收原残简，乙无残简，两人都各补齐剩余口粮、箭、金锭和两类图纸，重登不再生成。实际抽签、物品构造与服务端网络仍未运行。

旧原生日志第 1151 行登记 `cod2_encounter` 的 6 项测试，第 1606 行报告 690 项必测通过。归档测试 JAR 的五个内棺相关 class 与项目安装逐字节相同，其中原生双人用例验证满包托管、地牢标签读回、世界与个人领取、其他玩家不得窃取及同类第二遗址不得重掷。该旧测试沿用同一组玩家对象，生产昭明帝绑定与玩家／地牢异步落盘仍无实机收据。[历史日志](../../../maintenance/validation/continue-20261010-network-final/delivery-corpse-full.log.gz) · [历史测试源码](../../../../src/main/java/com/dynasty/dungeon/DungeonEncounterGameTests.java#L116)

## 复跑

```sh
python3 -B tools/cod4/program-release-regression/run_chensha_claim_reload.py --historical
python3 -B tools/cod4/program-release-regression/run_chensha_claim_reload.py --case mixed_owners
python3 -B tools/cod4/program-release-regression/run_chensha_claim_admission.py
python3 -B tools/cod4/program-release-regression/run_chensha_claim_payloads.py
```

本轮只补适用机制的离线验收，正式研究计数新增 0。生产、用户存档、共享包、前台、Git 提交与主清单均无本批变动，未启动 Java、Gradle、游戏或定时任务。中国标准时间 18:26 至 18:38 有本批执行记录，该时段未折算为主动工时，未达到三小时。
