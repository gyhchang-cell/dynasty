# COD2-DUN-01 水銀閘與內棺的離線驗收

兩份回執使用固定 Forge 47.4.10 和三份已發行載體。執行的 Dynasty 類與專案安裝相同。內棺位置來源類在安裝與發行不同，其 `coffinOffset` 方法指令一致，兩邊都定位到 `(31,10,17)`。每份回執各生成兩遍並逐字節比較。[上一批雙人領取](COD2-CHENSHA-TWO-PLAYER-CLAIM-CHECKPOINT.md)

| 回執 | SHA-256 |
| --- | --- |
| [水銀閘的佔位、開門與重載](cod2-mercury-occupancy-handoff.json) | `45aae0174e164c90485c29ed67ffd05ea83cc556d54c00fa6ef9b11cce55a7e1` |
| [內棺右鍵與 Forge 距離對照](cod2-chensha-coffin-use-boundary.json) | `67d28ef79bd1a40d13b934140f8d82e0d3fea97f7b16a3835fc6c22c179e99a9` |

## 水銀閘截止前最後兩刻

從封存的原生隔離 QA 區域讀取同一實例的 60 個核心及標記。用固定 Forge 箭命中入口記前兩眼，從 1198 刻開始更換場內或附近的玩家，執行發行版核心及閘門更新。以下各項保留已亮的兩眼，出口保持關閉。[核心附近判定](../../../../src/main/java/com/dynasty/dungeon/DungeonMechanismBlockEntity.java#L219) · [房內重試判定](../../../../src/main/java/com/dynasty/dungeon/DungeonMechanismBlockEntity.java#L267)

| 原參試者離場後唯一在場的人 | 截止回調 | 原參試者返回時 |
| --- | --- | --- |
| 房外、距核心 95.5 格的生存玩家，或房內創造玩家 | 到 1200 刻、入口開啟，同刻清掉失敗旗 | 直接開新一輪，從 0 刻開始 |
| 房外、距核心剛好 96 格的生存玩家，或房內旁觀者 | 停在 1198 刻、入口在回放中仍閉合 | 繼續原輪剩餘兩刻，逾時後入口開啟 |
| 房內另一名合資格生存玩家 | 到 1200 刻、入口開啟，失敗旗保留 | 仍是失敗的一輪，直至合資格玩家全離場 |

第三眼打中後完成旗可先寫入。只剩旁觀者時，閘門開啟計數保持 0。改成只有創造玩家在附近，計數可在 12 個有效遊戲刻後推進到出口開啟。計時佔位與參試資格是兩個判斷，現有需求尚未定義是否應更改這兩個範圍。

另用發行版 `DungeonStateStore` 和房間方法寫出 1198／最後更新 1300 的標籤，再從五種世界時鐘讀回。核心首刻差值為 +2 或 +4 就會當刻逾時。差值為 −2、0 或 +6 時，首刻保留 1198，下一次正常相隔兩刻的核心更新才逾時。這補上先前只驗較長斷檔的範圍。兩份磁碟檔能否在原生伺服器真實讀成某個偏移，仍須在獨立存檔中驗證。[房間計時與讀回](../../../../src/main/java/com/dynasty/dungeon/DungeonRoomController.java#L61) · [上一批標籤讀回](../resume-20261126/cod2-mercury-room-save-reload-fixture-output.json)

## 沉沙雙人從內棺實際入口領取

補走發行版 `DungeonMechanismBlock.use → DungeonMechanismBlockEntity.interact → claimChensha`。副手、邏輯客戶端、腳位距棺中心超過六格的點擊都未讀取獎勵存檔。乙在六格邊界只能先併入一件自己的物品，發出「背包已滿」，甲的世界餘額仍為一件。重載雙人與地牢標籤後，甲補齊世界獎勵兩件和個人獎勵一件，乙補齊個人三件。再重載後兩人各點一次仍為「已領完」，無重掷或落地。[棺位交互方法](../../../../src/main/java/com/dynasty/dungeon/DungeonMechanismBlockEntity.java#L61) · [歸屬與實收](../../../../src/main/java/com/dynasty/dungeon/DungeonEncounters.java#L179)

固定 Forge 的兩個距離方法以眼位量到棺中心，棺位方塊實體則從玩家腳位量。對照證實腳位貼六格邊界時可能通過棺位但被 Forge 拒絕，眼位貼邊界也可能只過 Forge。回執另定位了封包處理進入遊戲模式，以及 Forge 右鍵事件取消在方塊調用之前的位置。測試沒有實際發封包，六格內部邊界不能直接當作兩個客戶端可點到的距離。

## 重算與驗收缺口

    python3 -B tools/cod4/program-release-regression/run_mercury_occupancy_handoff.py
    python3 -B tools/cod4/program-release-regression/run_chensha_coffin_use.py

水銀閘的原生驗收需用兩位生存玩家和真實箭，在核心同刻記下兩種佔位判斷、最後兩刻與門狀態，再跨區塊或重登復核。內棺須用兩個真正客戶端經正常封包進入，驗昭明帝實際掉落、半包餘量和玩家檔／地牢檔分開提交的結果。既有研究記錄仍未證實這些缺陷達到適用的 1000 項修復門檻。本批只有離線夾具與稽核產物，正式研究信用新增 0。[適用門檻](../resume-20261129/program-army-custody-and-mercury-admission-mechanisms.json)

北京時間 21:26 至 21:44 有本批可查的執行記錄，該時間窗未折算為主動工時，本批未達三小時。軍陣沿用上一批已核對的回執，程序續批優先處理了水銀閘與沉沙未覆蓋的入口。[軍陣斷點](COD6-ARMY-CARRIER-HANDOFF-ORDER-CHECKPOINT.md)
