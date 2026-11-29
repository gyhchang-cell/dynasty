# 横扫私有 QA 的回环监听与端口回读

可沿用 COD3 私有 QA 直接打开 Minecraft TCP 监听的做法。现存 `Cod3ClientQa` 源码哈希与 10 月 10 日实机收据一致。它从集成服务器线程调用 `startTcpServerListener`，显式绑定 `127.0.0.1:25591`，peer 从标题页直连。两角色各有 82 个场景和 140 张截图的通过记录。该记录支持直接回环监听和真实双客户端路径。固定端口的记录没有验证横扫所需的动态端口回读，也没有 UDP 抓包结论。

横扫 driver 当前依赖 `IntegratedServer.publishServer` 完成三件事：建立 TCP 监听、发布 LAN 公告、设置生存及命令权限。该方法传空地址给底层 TCP 监听，导致通配绑定，还会启动 `LanServerPinger` 向组播端口 4445 发送公告。pinger 循环先发送再休眠，先发布后取消仍可能发出首次公告。`IntegratedServer.getPort()` 只返回传给发布方法的 `publishedPort`。

建议下一次仅调整新私有 driver 的 host 启动阶段，继续使用原本的 Minecraft/Forge 监听和双客户端握手：

1. 保留原私有根、世界、会话、候选哈希和双角色 UUID 校验。在服务器线程检查 listener 还在运行、没有已有 TCP 监听且集成服务器未发布。保留同一世界的生存校验。调用 `startTcpServerListener` 时显式传 IPv4 `127.0.0.1` 和端口 `0`，由同一次 Netty 绑定分配端口。主端走直接监听分支，预期不构造 LAN pinger。
2. 用 QA 专属、只读的映射字段访问取得监听 future。Forge 47.4.10 的 `ServerConnectionListener.channels` 在 SRG 为 `f_9703_`，类型是 `List<ChannelFuture>`。可沿用 Forge 的映射感知反射帮助器，无需把这个字段开放给生产代码或增加游戏 Mixin。监听前后按对象身份比较列表快照，只接收唯一新增且已完成、成功、活动的监听 future。通过 `channel().localAddress()` 核实确切的 `127.0.0.1` 和非零端口。原集成主客户端使用的 `LocalAddress` 不应被计为 TCP 监听。公开的 `getConnections()` 是已接受连接列表，无法在 peer 加入前替代这一步。
3. 只有端点校验成功，才按新计划与 host 会话写入真实端口。可保持旧协议含义，先以 `CREATE_NEW` 写 `port.txt`，再发布带相同端口的 `port.json`，peer 继续核对来源并直连。任何预检查、绑定或回读不符都走私有 QA 的既有失败和关闭路径，终止后由 `ServerConnectionListener.stop()` 关闭挂在原列表里的通道。不要提前宣告就绪。
4. 保留 `/sweepqa` 的 level 2 门槛。peer 发 `arm`，host 发 `dump` 和 `clear`，两边都依赖权限和命令树。移除 LAN 发布调用时要补回私有测试权限设置。复用原 `allowCheatsForAllPlayers` 可最接近旧测试语义，且需要配合原双 UUID 检查与 host 命令树刷新。若新计划采用只授权两名玩家，原生 `PlayerList.op` 会为已在线目标刷新权限和命令树，另需确认 Forge 未取消授予。权限变动属于新私有会话，生产命令的权限判断照旧。

这次只确认了复用先例和代码边界。新的 driver、隔离计划和实机验收尚未执行。以后需要用真实监听地址、端口记录、两客户端的连接证据以及无 LAN 公告的独立观察验证组合行为。仅用 peer 能连上回环地址，不能证明 host 的监听范围或组播状态。
