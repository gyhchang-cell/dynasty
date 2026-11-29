# 新私有横扫双客户端入口差异

本目录给出新入口的审阅差异和静态检查。当前尚无可运行的新准备目录。旧运行文件无需作为输入，旧启动器也不负责新候选。

| 环节 | 新入口需要绑定的差异 |
| --- | --- |
| 命名与授权 | 新根 `build/cod4-sweep-loopback-pair-20261120/`。run 只接收 `^sweeplb[0-9]{2,23}$`，要求真实目录且直接位于新根。建议使用独立 `reviewed-loopback-launch-ready.json` 及 `READY_FOR_ONE_BOUNDED_SWEEP_LOOPBACK_RUN`。`check` 仍是默认。`run` 先确认新独立审查文件存在，再采集当前快照并核对其绑定。 |
| 准备的世界 | 来源是既有 mob QA 的自有 `mob-qa-1793198631800`，79 个文件与原审阅清单全等。主客 UUID 的存档均为默认维度的生存模式。后续若准备，只能为 host 安排这个源的新私有副本，peer 仍无本地存档。复制前后均核对源与目标哈希。本批没有克隆世界或模组目录。 |
| 准备的文件 | `loopback-pair-inputs-20261120.json` 固定当前生产的 85 个 mods 条目、23 个配置文件、2 个资源包、缺席的 `defaultconfigs` 和确切私有覆盖。每个角色的预期非存档清单为 116 个文件。与旧清单相比，只替换私有 Dynasty 候选、移除旧 driver 名称、加入新 driver。准备收据和执行时的再检查均须拒绝额外文件。 |
| 单一 driver | 私有 `mods/` 用组合候选 `c32b9eb3…` 替换原同名主包，加入 QA03 `6e442cbf…`、quiet `c942abde…` 和新版 driver `fb35fd4e…`。按 `modId` 查重，每角色只能有一个 `dynastysweepdriver`。新 driver 的 5 类和 3 份元数据直接绑定 SRG 收据，旧 driver 的冻结 Java 并非新运行入口的源码凭据。 |
| 命令合约 | 沿用两角色 offline UUID、`--gameDir`、`forgeclient`、静音、隐藏且未聚焦、禁 early window 和三条关闭的 ecology 属性。继续从受审构造器在未来重建并逐项比较实际命令。原 `java.library.path` 指向已绑定的库读取位置，JNA、LWJGL、Netty 及 JVM 临时路径改为各角色在项目内的确切 `*-native-scratch`，准备/执行都检查路径及空目录。精确参数差异见 `check_argv.review.diff`。 |
| 端口协议 | 启动参数不接收 `--server` 或 `--port`。全新 `bridge/` 只含本轮 `plan.json`，无 `port.txt` 或 `port.json`。运行时只能由 host driver 在核实真实 `127.0.0.1:0` 绑定结果后先写 `port.txt`，再写本轮 `port.json`，其中包含 `bind_address`、同一端口与 run/计划/host 会话身份。peer 自验后直连。 |

新的准备收据应绑定双方文件清单、本次 `plan.json` 和世界清单、当前四个 JAR、入口源码和命令生成器。旧准备配套的世界清单和配置文件可以作为对照，执行器仍应对新私有目录做一次完整的现场再读取。当前读到的命令只用于核查参数结构，未来准备要用当时的实际元数据生成命令，并经新的独立审查。

新的执行入口保留原 `snapshot → 独立审查 → 平台/进程检查 → 再快照 → 原子单次执行标记 → owned pair watchdog` 顺序。继续要求准备来源、空证据目录、空临时目录、固定 JDK/实际运行库、严格 JVM 属性与环境、已清醒显示及无现有游戏或未知 Java。原 watchdog 的启动 240 秒、总计 900 秒、正常保存 60 秒和 15 秒停止预算仍适用。失败只处理自身创建的子进程，不连接已有 PID。`connections.json` 仍只作两端进入的生命周期信号，实际端点、无 LAN 公告和 C2S 仍需单独验收。

`check_inputs.py` 重验项目内现存输入并计算预期角色文件清单。`check_command_delta.py` 重验两份命令结构并检验拒绝固定端口、注入 agent、错误临时路径、旧 run 根和启动生态 QA 的行为。两脚本均没有准备或执行分支。
