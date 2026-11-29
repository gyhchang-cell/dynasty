# 私有横扫回环 driver 的 SRG 包

审阅稿已用旧 driver 的 Forge Renamer 2.0.4、原映射和顺序相同的 109 个已缓存依赖打包。新包只有 5 个 driver 类和旧包的 3 份元数据。源码、离线编译结果、当前 `c32b9eb3…` 候选及原 QA03 都有哈希绑定。旧 driver 仍作为单独的已审查产物保存。两份 driver 使用相同 `modId`，新独立准备只能选其中一份。

静态链接核对了新 driver 的 346 条成员引用，未解析项为 0。回环监听实际映射为 `m_9711_(InetAddress,int)`，反汇编的端口参数为 `0`，并检查了 `f_9703_` 反射字段、实际端口回读和权限刷新入口。两份旧内部类 `Schedule` 和 `RawImport` 的指令反汇编逐字一致。当前候选内的四个横扫 SRG 类继续匹配 0/1 刻修复收据。Renamer 有 12 条旧有传播告警，内容与旧 driver 构建记录逐条一致。

完整 JAR、Renamer 日志、成员解析和反汇编在 `build/cod4-sweep-loopback-srg-20261120/run-001/`。本次没有应用旧或新准备计划。新 driver 的哈希需要进入后续私有准备与独立审查。实际动态监听、零 LAN 公告、双客户端权限和故障关闭仍待运行验收。

独立复核可在项目内运行 `python3 -B tools/cod4/sweep-native-acceptance/loopback-review-20261120/verify_srg.py`。已有链接结果会被逐项重新比对。
