# T36 现有实机夹具回查

上一批 9 只精英的离线模型与挂点见 [动作核验](T36-ELITE-MOTION-EVENTS.md)。继续核对已有服务端夹具及历史结果，本次未启动游戏。

| 对象 | 已有证据 | 当前尚缺 |
| --- | --- | --- |
| 伏波巡海夜叉 | `threeNativeDashesTravelSixBlocksAndWallContactInterrupts` 的旧记录在第三冲跳起断言失败。夹具在起手后移除了目标，所以就算通过也只覆盖移动、跳起和撞墙中断。 | 当前构建的第三冲跳起、墙前中断，以及目标保留时三次受击与叉尖的同帧画面。 |
| 镇墓狻猊铜吼 | `wallAddedAfterLockTrimsActualJetAndProtectsVictim` 的旧记录在火焰遇墙长度断言失败。`lateWallStopsFissurePropagation` 的旧记录在首两段裂纹后停止的断言失败。 | 当前构建以新坐标和同一技能时钟抓取火焰长度、目标健康和画面。裂纹分开核对地面缺口和实体碰撞。 |
| 青灯判官鬼差 | 有 `cutTruncatesAtWallAndCannotRepeatedlyHurtOneVictim` 的源码夹具。 | 当前构建中的通过回执，以及墨痕起点、末端与本体笔尖的同帧。 |
| 撼山铜甲巨猿 | `smashBreaksOnlyOneShallowAllowedCellPerSwing` 的源码夹具到末段才核对首个破地及箱子、矿石保护。 | 首击及后续左右交替回调分别记录破地坐标与拳面。旧夹具不记录每一拳的画面。 |

[历史服务器测试结果](../../../cod6/verification-20261022-army.json)中的失败属于旧载体。它们保留为复测重点，当前构建结果仍待采集。服务端 GameTest 与客户端同帧画面分别取证。
