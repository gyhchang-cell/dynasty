# COD4 舊玩家進度與實際發行接線

本批綁定 Forge 玩家事件類與原生呼叫邊界、現行三份發行載體、專案 staging 本體、既有二類補丁及隔離全量構建。正式遷移帳本維持 1000 項接受、差額 0，帳本 SHA-256 為 `98daffb246d62cf1f2a4a964eb36b64be2d3d9ea93b2423c91f5fddfe100dc7`。[事件回執](cod4-legacy-player-event-chain.json) · [成品與組裝回執](cod4-legacy-current-delivery-and-assembly.json)

## 舊檔、首次登入與 Clone

兩份歷史 `.dat` 和 `.dat_old` 是同一個 9 月玩家 UUID。原始 NBT 為 DataVersion 3465。四筆 `ForgeData` 都是 Int，分別為 `dq_p_18=1`、功名 280、忠誠 10、官階 2。原檔沒有說明書領取旗。首次登入按原規則補發一本說明書，接續登入與保存重開維持一次。滿包對照使用受控的掉落接納，單獨記錄為掉落路徑。[現行登入入口](../../../../src/main/java/com/dynasty/DynastyWorldEvents.java#L103) · [說明書旗與交付](../../../../src/main/java/com/dynasty/DynastyManual.java#L47) · [原檔欄位和事件順序](cod4-legacy-player-event-chain.json)

| 在同 UUID 的替換物件上測試 | 現行成品與 staging | 二類補丁與隔離全量構建 |
| --- | --- | --- |
| 死亡 Clone，`wasDeath=true` | 四個舊根欄位及說明書旗丟失。功名 0、官階 0。 | 四個舊欄位及說明書旗均保留。功名 280、官階 2。 |
| 末地返回 Clone，`wasDeath=false` | 同樣丟失。 | 同樣保留。 |
| Clone 後兩次登入，其中一次經 ForgeData 保存／重讀 | 第一次重新發一本，一整組累計兩本。 | 讀到已領旗，一整組累計一本。 |

本輪執行了原生 `PERFORM_RESPAWN` 的分支段、`PlayerList` 呼叫段、`ServerPlayer.restoreFrom` 的 ForgeData 移交段、Forge 工廠及事件建構與讀取。已換上的活玩家再次收到重生動作，會從原生生命檢查返回，沒有第二次 Clone。封包解碼與執行緒、真正連線和匯流排仍由夾具控制。兩種主要排序均驗過既有的 `ContentProgress` 整容器複製。另以舊死亡原件的皇冠槽旗和兵冊空冊作材料，執行六個相鄰 Clone 聽者的兩種次序，檢查皇冠旗、付費兵冊、離散密事、流派資料與暖酒暫態。Forge 先讓兩個物件共用 `PlayerPersisted`，因此缺槽位資料時，槽位聽者若先執行，能在舊物件的內存資料裡補一個空子結構。兩種順序的已取得皇冠旗都保留。[相鄰聽者與欄位所有權](cod4-legacy-player-event-chain.json)

舊原生死亡實錄保有實際伺服器擊殺、玩家按重生送出 C2S 及前後快照。前後的 16 筆背包紀錄相同，功名 420、官階 3、忠誠 10、`dq_p_18=1`、說明書已領五欄從根資料消失。從兩份原件抽取這五欄另作離線差分，發行類重現丟失，兩份修復都保留。後續官階推導能用保留的 420 功名重建第 3 階待遇，請求 `rank_official` 和 `rank_scholar`。成品及現行任務書的兩個任務、條件與獎勵 ID 均已核對。獨立的成就檔證據限定到歷史重開，FTB 任務實際領獎沒有在本批執行。[原生重生原件](../old-world-acceptance/report.json) · [官階推導](../../../../src/main/java/com/dynasty/DynastyAdvancements.java#L51) · [成就與 FTB 任務 ID](cod4-legacy-current-delivery-and-assembly.json)

## 普通換維與跨版本缺欄

`teleportTo` 和 `changeDimension` 兩個原生事件尾段沿用同一玩家物件並發布出發、到達維度，沒有發出 Clone。**到達後的全服巡查**才走天朝／地府成就及功名結算。舊檔缺兩個維度領取旗，以原有 280 功名開始，在受控的到期掃描各領 40，重掃維持 360。末地返回後，現行包把根資料清成 0，再訪兩地各補 40，結果是 80。補丁及隔離全量構建各保留 360 和兩個領取旗，再訪維持 360。成就請求與功名旗是獨立通道。[維度巡查入口](../../../../src/main/java/com/dynasty/DynastyWorldEvents.java#L53) · [一次性功名規則](../../../../src/main/java/com/dynasty/DynastyMerit.java#L24) · [換維與再訪回放](cod4-legacy-player-event-chain.json)

跨版本對照在同一原檔的內存副本上逐項改欄。沒有 `ForgeData` 時不造付費或成就資料。缺半對功名上限或型別錯誤時只寫診斷，保留其餘合格欄位。合法的 Long／Int 功名上限對及四整數 UUID 原樣保留。舊根首殺標記為 false 而嵌套標記為 true 時，Clone 將根標記補成 true。這一步只搬遷已存在的首殺收據，沒有重新發首殺。

若功名仍為 280、官階欄缺失且已領說明書，兩次登入都讀到官階 0，因為先前手冊旗讓登入時待遇更新提前返回。顯式到達原有 `checkDerived` 則恢復官階 2 和原待遇，功名保持 280。已核收的巡查相位證據另指出，穩態下 40 個相位中有 39 個會一直跳過推導更新。本輪只補了“缺官階但已領手冊”的實際消費路徑，沿用既有相位證據。[跨版本回放](cod4-legacy-player-event-chain.json) · [既有輪詢邊界](../resume-20261126/cod4-7-gift-polling-acceptance-and-research-scope.json)

## 目前可交付的成品差異

現行兩個 MRPACK 和 CurseForge ZIP 都以 SHA-256 `eb9faca14934773092fe506c4c5471bd6f407944f60eec50044d6388d29d8e85` 的內嵌本體為準。它和 staging 的本體都缺 `LegacyPlayerProgression`、`LegacyItemMappings`。二類補丁與隔離全量構建提供兩個訂閱器，且有先前 Forge 掃描和本批 Clone 回放證據。兩個 MRPACK 都內嵌七個固定 FTB 依賴，三個現有檔都收錄 22 個任務配置成員。現行 `-complete.mrpack`、`-complete.zip` 和 `-manual.zip` 路徑尚無成品。[三個當前發行成品與實際內嵌類](cod4-legacy-current-delivery-and-assembly.json)

既有私有 `read02` 本體的遷移類與二類補丁中的 `LegacyPlayerProgression` 同 SHA。它和正式源碼的封存全量構建曾按七個方法比對過規範化指令、異常表與存取旗，結果一致。兩份本體的整包 SHA 各自獨立。沿用該證據，保留 `read02` 原有一次單人世界讀取的範圍。[舊單人候選、全量構建與封存執行邊界](../resume-20261123/cod4-migration-original-uuid-native-evidence-gap.json)

新版匯出入口已把 Gradle 選中的本體傳給 staging 和手動完整包。平台預設使用另一個檔名，兩種完整遊玩檔名也受到保護。既有 44 個寫入器測試直接引用。本輪只跑無寫入的來源選擇，並比對實際現存成品。另發現一條**預設本地實例組裝**的實物衝突。使用 `build/libs` 作本體父目錄時，該入口的檔名過濾會選進 `dynasty-audit-ui-1.4.0.jar` 和 `dynasty-playtest-helper-1.4.0.jar`，兩者的模組宣告同為 `dynastyaudit`。平台發行過濾器會排除兩者，隔離本體父目錄的對照也沒有這個衝突。已驗的是現存檔案和組裝選擇，未啟動 Forge 測試拒載。[實例組裝迴圈](../../../../build.gradle#L434) · [衝突實物和雜湊](cod4-legacy-current-delivery-and-assembly.json)

## 重算與實機缺口

| Python 入口 | 回執 | SHA-256 |
| --- | --- | --- |
| [玩家事件回放](../../../../tools/cod4/legacy-native-acceptance/replay_progression_event_chain.py) | [事件與舊檔結果](cod4-legacy-player-event-chain.json) | `67b648e4f92e52b2133593dcaf6a50751b5d7f2cc34584588a043336e467e030` |
| [現有匯出查驗](../../../../tools/cod4/legacy-native-acceptance/audit_current_migration_delivery.py) | [現行成品與本地組裝](cod4-legacy-current-delivery-and-assembly.json) | `fa353a4b77e1c824f23d71f8b722fc84d1c270f2394422077b78a736f2e49b23` |

由專案根目錄用 `python3 -B` 執行。兩份輸出各重算兩次，結果逐字節相同。這一輪未達三小時，起點為上海時間 23:36。

尚缺含正式訂閱器的最終發行包和同世界第二名原始玩家。最終實機驗收須在合規隔離實例中核同一對原 UUID，取得真實死亡和末地返回的不同 Clone、首次與再次登入、世界重開和已領收據，另留副玩家的前後狀態。現有公開載體、原檔和任務書均只讀比對。
