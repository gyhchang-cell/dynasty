# 横扫私有 QA 回环启动审阅稿

`SweepStageDriver.patch` 只供审阅，`SweepLoopback.java` 提供配套回环绑定。`compile.py` 把补丁应用到项目 `build/` 内的副本并离线编译。两份既有 driver 和 QA03 JAR 仍使用原先的绑定记录，审阅稿还没有打包或接入。

新启动路径使用当前组合候选的哈希 `c32b9eb3…`。它保留原角色、私有根、会话、存档和产物校验。主端用原生 listener 绑定 `127.0.0.1:0`，检查唯一新增且活动的 channel，再从 `localAddress()` 保存实际端口。端口记录写出前再核对服务器身份、地址和已有记录。该启动路径没有 `publishServer` 或 `LanServerPinger` 调用。

已验 COD3 回环 QA 支持原生直接监听和双客户端握手。动态端口回读沿用 Forge 47.4.10 listener 对 channel future 的管理。审阅稿继续在私有测试中启用原来的命令权限，刷新 host 权限包和命令树，两个客户端都在权限等级和 `/sweepqa` 命令树就绪后才进入用例。服务器另外核对双方权限、身份和 peer 的回环地址。启动失败在能够归属通道时关闭新增监听，并交回原限时关闭流程。

零 LAN 公告、动态端口回读、双客户端命令树就绪和失败关闭属于本稿的运行验收边界。已有证据和静态编译只支撑审阅，不把这些组合行为算作已实测，也未新增生产研究信用。既有 0/1 刻横扫证据和用例矩阵继续有效。

运行 `python3 -B tools/cod4/sweep-native-acceptance/loopback-review-20261120/compile.py` 可用项目内已缓存的实际 Forge 47.4.10 和 QA03 对应映射类重跑类型编译。最终验证见 `build/cod4-sweep-loopback-draft-20261120/compile/run-002/`，每次重跑写入新目录。
