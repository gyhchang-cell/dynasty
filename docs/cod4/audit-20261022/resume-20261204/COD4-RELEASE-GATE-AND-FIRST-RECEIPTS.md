# COD4 普通實例、發行本體及首次領取

## 普通實例與 QA

`dynastyModpack` 和 HMCL 同步交給同一個普通遊玩選檔器。唯一 Dynasty 本體來自 Gradle 本次重映射輸出，其餘 JAR 從 `modpack/mods` 依既有發行規則選取。選檔器讀取 Forge 宣告，排除改名後的 `dynastyaudit` 或第二份 `dynasty`，並在寫入前報告現有普通實例中的未管理 QA 或重複模組。中斷時保留足以追蹤部分複製結果的清單，下一次同步可以移除已失效的受管檔案。[Gradle 入口](../../../../build.gradle) · [普通同步器](../../../../tools/art/sync_instance_mods.py)

用既有隔離候選和現有依賴目錄唯讀排出 83 個 JAR，兩個宣告 `dynastyaudit` 的構建輸出均未入選。UI QA 與玩法 QA 各自的歷史 `mods` 快照只含一個各自的 QA 供應者。兩個 QA 啟動器保留各自的顯式複製流程。[實際選檔與 QA 快照](cod4-release-gate-and-first-receipts.json)

## 發行本體

`verifyReleaseCore` 接在 `jar` 和 `reobfJar` 後，供 `syncHmcl`、`exportMod`、`exportModpack` 與 `dynastyModpack` 使用。它核對 Forge、Minecraft、模組和封裝版本、兩個遷移類及其 Forge 事件簽名。暫存與各成品的內嵌本體再以 SHA-256 比對本次輸出。普通實例同步在成品檢查後進行。檢查也涵蓋 CurseForge 的實際覆蓋目錄以及 MRPACK 在同一安裝路徑的下載或端別覆蓋。[Gradle 門檻](../../../../build.gradle) · [離線檢查器](../../../../tools/art/verify_release_core.py)

兩個現行 MRPACK 及現行 CurseForge ZIP 均被拒絕。三份都裝入 `eb9faca14934773092fe506c4c5471bd6f407944f60eec50044d6388d29d8e85`，缺 `LegacyPlayerProgression` 和 `LegacyItemMappings`。既有隔離構建 `6af93944a9059913213977218430a875a80b5087e62dcd0645d3774bafa4e3fa` 通過。候選的 `LegacyItemMappings` 與先前 Forge 掃描和物品映射測試的補丁類各有自己的類 SHA，但四個方法的規範化指令、連結宣告和無例外表條件相符。原先 27 個映射決策仍取自既有測試。[本批成品及類比對](cod4-release-gate-and-first-receipts.json) · [既有映射測試](../resume-20261129/coordinator-quest-and-migration.json)

## 首次領取

回放綁定同一份通過檢查的候選，以及現行發行本體中逐位元組相同的 `DynastyBossCombat`。在一個已封存玩家資料的記憶體副本中注入叛軍首殺憑證，再經死亡或末地返回、替身保存和重讀，最後呼叫實際發獎方法。受控背包有空位，可以記錄重新發放的功名與物品。憑證是合成控制，玩家身份和底層存檔格式有封存來源。[十二組回放](cod4-release-gate-and-first-receipts.json)

| 換身前的憑證 | 現行發行本體於再次擊殺增加 | 通過檢查的候選於再次擊殺增加 |
| --- | --- | --- |
| 舊版根層有首殺憑證 | 240 功名、1 個首級 | 0 |
| `PlayerPersisted` 有首殺憑證 | 0 | 0 |
| 無憑證，仍可領取首殺獎勵 | 240 功名、1 個首級 | 240 功名、1 個首級 |

死亡與末地返回得到相同結果。每次回放在第一次呼叫後重試，物品和功名都維持原值。另沿用同一整包 SHA 的先前回放，說明書在首次登入發一次，換身和重登後仍為一次。[玩家事件與說明書既有回執](../resume-20261203/cod4-legacy-player-event-chain.json)

## 驗收與斷點

18 個本批 Python 測試及 40 個既有匯出測試通過。實際檔案回執 SHA-256 為 `3fc052c098885e1b476f4784dcbac293571862915455d37161abf739734cc77d`。12 月 3 日舊組裝回執的程式改用當時 Git blob，重算得到舊 SHA-256 `fa353a4b77e1c824f23d71f8b722fc84d1c270f2394422077b78a736f2e49b23`。[重算本批回執](../../../../tools/cod4/legacy-native-acceptance/audit_release_gate_and_first_receipts.py)

本批驗收停在離線階段。Gradle 端到端構建、替換三個舊成品與雙人實機驗收仍待准入。發行檔、實例和封存玩家資料均採唯讀驗證。變更限於普通組裝、發行檢查與程序回執，主清單及 Git 收尾由主協調處理。
