# mcPvPmax 1.10.10 / build40：继续版本适配，仅候选

2026-11-20。用户明确要求继续代码和离线验证，**等用户说可以测试后才能游戏实测，通过后才能同步**。本批未启动应用或游戏，未改变焦点、声音、亮度、锁屏或权限；未替换桌面/dist，未提交或推送。

候选 `.app`：`../../.build/candidates/cross-version-20261120-next/app/mcPvPmax.app`。源码、候选和正式版哈希以及验证范围见同目录 `receipt.json`。前一候选 1.10.9 保留在原候选目录，桌面保持 1.10.4。

## 实际改动

- 新增 **36 个精确版本**的只读适配（33 份原版映射及 26.1.1/26.1.2/26.3 命名客户端）。原有 11 份配置逐字节不变；目前现代兼容组件共 44 份原版/别名配置，准入 44 个精确版本。原版 1.8.9 继续使用原读数组件。
- 1.14.4 的位置/朝向、1.15/1.16 的朝向及背包/能力使用实际字段；后续版本保持原 getter 路线。缺少落地 getter 时读取实际 `onGround` 字段，没有将缺失值当作“已落地”。字段/方法选择在连接建立时固定解析。
- 1.14.4/1.15 的方块状态方法位于 `BlockState`，用实际 `Material.isAlwaysDestroyable()` 和 `ItemStack.canDestroySpecial()` 计算相对挖掘进度；新版本保持原 `BlockStateBase` / 正确工具判定。
- 1.20.5/1.20.6 的组件附魔以 Enchantment 为键；1.21 后续使用 Holder。分别读取效率等级，避免把旧组件键误当 Holder 导致整条读数断流。1.21.11 的 ResourceKey 改名仍走实际 `identifier()` 接口。
- 增加 `compat/coverage.json` 打包准入：读数组件或已核查配置变化后，旧哈希不能继续打包；构建只采用清单中的配置和精确版本。新增 `.map` 文件不会自动开放支持。该清单表示接口已检查，**不表示游戏已验收**。
- Java 入口也读取版本准入清单，未知版本在检查 JVM 前即拒绝。配置和准入资源放入组件自己的版本命名空间，命名空间哈希包含版本清单，解决旧组件已加载时全局 `/profiles/` 路径可能读取旧配置的问题。新旧真实 Jar 同时加载、旧 Jar 优先的回归已通过。
- 所有 Swift 源码与 1.10.9 候选一致。TellyController、旧版 StateAgent、26.1 ModernAgent 和 Policy 与 git HEAD 一致；没有改变搭路轨迹、视角、点击上限、R/T 收尾、剑斗或锚动作。

## 接口核查覆盖

| 范围 | 精确版本 |
| --- | --- |
| 旧版保留 | 1.8.9，原组件，未扩大实测结论 |
| 新兼容层早期版本 | 1.14.4；1.15、1.15.1、1.15.2 |
| 1.16–1.18 | 1.16、1.16.1–1.16.5；1.17、1.17.1；1.18、1.18.1、1.18.2 |
| 1.19 | 1.19、1.19.1、1.19.2、1.19.3、1.19.4 |
| 1.20 | 1.20、1.20.1–1.20.6 |
| 1.21 | 1.21、1.21.1–1.21.11 |
| 命名客户端 | 26.1、26.1.1、26.1.2、26.2、26.3 |

这是原版精确接口与既有部分别名的覆盖；不等于这些版本的每种 Forge/Fabric/NeoForge 组合均通过。未增加未核查加载器别名。

## 验证与保留证据

- 实际客户端类文件检查：48 组，3809 项字段/方法与 Executor 继承关系核对，零缺失；统计见 `profile-verification.json` 和 `profile-validation.log`。全程没有加载/执行游戏类。
- 7 组新增接口方言、3 组前轮接口方言各 26 项，再加原始 24 项，共 284 项模拟读数检查。覆盖字段/方法切换、旧 NBT、材料判定、原始附魔/Holder 附魔、新计时器、快捷栏 getter、实体排除、菜单暂停、工具与同材质身份。
- 4 份前轮完整模拟快照与最终组件结果一致，仅忽略进程内 world identity；证据 `snapshot-preservation.json`。模拟一致不替代游戏稳定性比较。
- 完整既有离线回归通过：真实 Java→Swift 解码、UDP 超时/重连、argv、键位/版本解析、真实应用 R 入口与疾跑交接、物品/工具、旧搭路几何、战斗和右键独立等；见 `full-validation.log`。
- 打包后 141 项真实 Swift 路由检查通过；44 份配置与源码字节一致，旧 Swift/配置哈希保留；见 `package-validation.log`。8 项实际构建准入检查验证未知版本、重复版本、命名空间混用、路径、读数源码/配置哈希变化等拒绝行为；编译器调用被替换，未执行游戏。
- 真实新旧 Jar 同时加载的 54 项检查通过：旧全局资源确实先被命中作为对照，新组件仍能读到自己新增的配置和 44 个版本准入；未知版本不会触发 JVM 检查。只加载本软件的 Java 类，没有加载游戏、attach 或建立游戏读数会话，见 `resource-validation.log`。
- 构建和严格签名校验通过。桌面稳定版哈希保持 `7dc1a57390fa0d1f7993120172e9d69136bcb4c54addb97ba482df2cada4d9dc`。

## 来源及复查

官方 [Mojang 版本元数据](https://piston-meta.mojang.com/mc/game/version_manifest_v2.json) 留在 `version-manifest.json`。每个版本的元数据、官方 client_mappings URL/SHA1/大小和下载结果分别留在 `metadata/`、`mappings/*.source.json`、`downloads.json`；26.x 命名客户端不需要混淆映射。元数据、映射和未执行的客户端归档均核对 SHA1；客户端只放在项目内 `.build/compat-client-cache/`，没有创建游戏实例、获取账户或安装模组。原始映射供开发使用，由本目录 `.gitignore` 排除；软件只打包提取后的配置。

下载脚本使用进程锁与独立临时文件名；中途重复下载导致的一次临时哈希失败未进入最终产物，最终输入均重新验证。没有忽略 TLS 或跳过哈希。

复查顺序（项目目录内执行）：

1. `python3 research/cross-version-20261120-next/fetch_sources.py`（需要时获取/校验来源，不启动游戏）。
2. `python3 compat/generate_profiles.py`。
3. `python3 compat/verify_profiles.py`。
4. `python3 research/cross-version-20261120-next/record_coverage.py`。
5. `python3 research/cross-version-20261120-next/validate.py --full`。
6. 用 `MC_MACRO_OUTPUT_DIR` 指向候选目录运行 `build.sh`，TMPDIR 和 Swift/Clang 缓存均设为项目内。
7. `python3 research/cross-version-20261120-next/validate_package.py`、`check_packaging_guards.py` 与 `check_resources.py`。

## 仍未完成

- 全部新接口仍需实际 R/T 连续搭路、两模式切换、正常松 R 收尾、持续物理左键换方块选工具、同材质补料和菜单返回验收。用户当前禁止开游戏测试，因此停在候选。
- 1.9–1.13 系列及 1.14–1.14.3 未适配。官方元数据中 1.14–1.14.3 没有 client_mappings，已记录缺口，未套用邻近配置。更早版本、快照和其余加载器也未冒充支持。
- 现代物理、服务器延迟、特殊移动属性/方块、切换式潜行/疾跑与电影镜头尚未完整验证；保持现有拒绝条件。不能据接口检查宣称跨版本连续搭路、全版本或 100% 无失误。
- 历史 1.10.5–1.10.9 候选的未验部分仍保留原未验状态，未随本次打包升级为成功基线。
