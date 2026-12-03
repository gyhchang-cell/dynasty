# 金吾返姿、山魈攀爬与次级怪体模来源

## 金鳞镇门兽返姿

重启原件中，host 和 peer 都关联到服务器 **第 2787 tick** 的同一条 `STUN`，服务器截止为 2589，超期 **198 tick**。两个客户端观察时钟分别为 2790 和 2786。采样代码把同一份服务端 `combat-live.json` 的 `actor` 写进客户端结果，客户端本身只核实体 UUID、渲染器和 `root` 骨骼。单机对照中的 `IDLE` 也来自其服务器记录，实体 UUID 与双端轮次不同。旧报告里“两端仍读到 STUN”限定为同一服务端快照的双端关联。两个最终画面在单独的保存点取得，机位遮住或裁走了目标姿势，没有同帧剪辑。旧 `network22` 的 `charge`、`hurt` 原图确实记录运行剪辑，但各阶段使用不同 UUID 的旧人形体，只能各自作对照。 [采样输入和原始图哈希](jinwu-body-return/measure.json) · [采样写入代码](../../../../tools/blueprint/qa-src/com/dynasty/client/JinwuCombatClientQa.java#L181)

现版身体控制器在同步阶段仍为 `STUN` 且技能为空时选 `hurt`，GeckoLib 4.8.4 将 `thenPlayAndHold` 停在末姿。按当前四足体模逐面采样 `hurt`、`idle`、`walk` 的 **255 个姿势**。`hurt` 峰值在第 1.6 tick，顶点距离休止姿最大 0.421 格。第 9 tick 结束姿与首姿最大只差 0.000080 格，单张站立图容易被当成已解除眩晕。可判的画面是同一 UUID 的连续颈、面甲、尾部和脚步，加上 `body` 实际剪辑名。`idle` 第 0 到 20 tick 范围内，以这两时点对照，颈及面甲最大移动约 0.177 格，尾巴约 0.258 格，四足站定。 [当前动画选择](../../../../src/main/java/com/dynasty/blueprint/elite/Jinwu.java#L119) · [逐姿势数据](jinwu-body-return/measure.json)

现版实机验收应在同一 UUID 的冲锋被打断后持续采样。覆盖 `hurt` 首姿与第 9 tick、`StunUntil−1/0/+1`、到期后 20 tick 以及恢复移动。每帧一起记录服务端阶段、客户端同步阶段、实际剪辑、剪辑时钟、颈尾位置。保留无遮挡全身机位和固定的目标距离，避免新技能覆盖返姿。

## 山魈脱墙与攀爬时钟

现版 `climb` 周期 **12 tick**。`TemplateMob` 在 `RUNNING` 时传入从 `climbStartTime` 开始的绝对年龄。GeckoLib 到周期末请求重置，重置调用采第 0 tick。下一次进入 `RUNNING` 又读到未回绕的绝对年龄，于是再次采第 0 tick。用 Python 执行安装包及 GeckoLib 4.8.4 的相关字节码，确认贴墙年龄 13 tick 仍采首姿，本地时钟对照进入第 1 tick。按当前动作原稿，第 1 tick 左右肩应有约 ±2.828° 的摆动。程序化墙面抓握用独立的 6 tick 时钟，仍可能有爪脚动作。 [发行包指令与回放](shanxiao-climb-controller/release-clock.json) · [逐半 tick 对照与库源哈希](shanxiao-climb-controller/readback.json) · [当前控制器](../../../../src/main/java/com/dynasty/blueprint/TemplateMob.java#L819)

两个旧服务器序列都实际跨过该边界。双端第 1107、1108 tick 是贴墙年龄 12、13，1109 脱墙，1113 落地。单机对应 987、988、989、993。旧原件能确认连续状态和同一 UUID，已存客户端贴墙取样均在年龄 1 tick。可匹配现版体模的 `ape-wall1` 另存了不同 UUID 的贴墙取景，遗漏攀爬纪元，所以不能从它判断第二圈。`ape-dao1` 同一 UUID 的扑击第 14、18 tick 保留着地与飞行图，属于独立扑击原件。 [原始行和图像归属](shanxiao-climb-controller/readback.json)

脱墙时，当前渲染器直接切回普通旋转，程序化关节在每次绘制前归零，下一剪辑由技能、受击和水平速度决定。旧脱墙样本的水平速度平方小于 `.001`，按当前判定且无同步差异或受击时，候选剪辑为 `idle`。受击可以优先选 `hurt`，根朝向、关节墙面逻辑和贴墙时钟仍会采用贴墙标记。回放给已进入 `RUNNING` 的 `hurt` 一次贴墙年龄 12.5 tick 的输入，其计龄越过 10 tick 剪辑长度，进入 `PAUSED`。实机优先在连续攀墙年龄 10–15、脱墙至落地，以及贴墙年龄大于 10 时单次受击分别取同一实体帧。 [旋转边界](../../../../src/main/java/com/dynasty/blueprint/client/TemplateMobRenderer.java#L82) · [选段与时钟](../../../../src/main/java/com/dynasty/blueprint/TemplateMob.java#L789) · [程序化关节](../../../../src/main/java/com/dynasty/blueprint/client/TemplateSecondaryMotion.java#L120)

## COD4-1 次级怪面数的可验子范围

25 只首版 Geo 均逐字节匹配 `ef1c4c210`、留存原稿和快照 SHA。首版生成器自行生成七类体模。在该提交实际存在的 18 个 COD1 基础怪 Geo 中，25 只均没有整套骨骼、枢轴、原语布局完全相等的对应。现版逐项读取运行模型和 run-03 原生烘焙记录。 [25 只逐项确认、源哈希及数量](cod4-1-fixed-body-lineage/lineage.json)

| 可独立验收的事实 | 原语与面数 |
|---|---|
| 山贼喽啰与卒伍刀手来自同一个 Steve 素体生成源，六块裸身的几何、枢轴、父链完全相同 | 共用素体 6 立方体、36 面。各自完整模型为 21 立方体、126 面和 26 立方体、156 面，分别含各自随身体烘焙的装备。 |
| 灰隼、精卫鸟、机关木鹊由同一个鸟类建模函数生成 | 首版有 13 个完全相同的立方体，现版有 9 个仍位于完全相同的骨骼上。现版分别 22/132、23/138、27/162。三者均属于次级怪。 |
| 现版模型与各自留存原稿的固定比较 | 山贼喽啰 126 ≤ 174，流民饥民 156 ≤ 168。比较对象是同一实体的首版。 |

山贼和卒伍刀手有明确的技术对照，可以复算 126 ≤ 156。原任务仍没有明确指定这一配对作为产品验收基准，本批只核销可复算部分。 [Steve 素体原语定义](../../../../tools/art/steve-fighters-v25/create.py#L27) · [鸟类分支](../../../../tools/art/secondary-cuboid/build_fliers.py#L101)

## T35 已付款编队

对照新归档的 10 月 10 日和 22 日真购买原件，两批各有刀、弩、盾购买时的前后记录。六个购买 ID 记录于 `RESERVE`，槽位 −1。这两个世界快照另有六条实体载体记录，它们的购买 ID 与这六次购买完全无交集。10 月 22 日的后续链路从真实购买存档读入，后续载体 UUID 为夹具。现存材料仍缺同一已付款编队从行进、转向到停阵的连续画面。 [购买与实体快照](cod6-army-frozen-roster-and-entity-archives.json) · [购买和夹具载体来源](cod6-army-paid-carrier-lineage.json)

## 复算

在 Dynasty 根目录使用 `build/guiche-art-venv/bin/python -B docs/cod4/audit-20261022/resume-20261203/jinwu-body-return/measure.py`，以及 `python3 -B` 运行相邻目录中的 `trace.py`、`readback.py` 和 `replay_release_clock.py`。脚本只读既有资源与证据，将 JSON 写到标准输出。
