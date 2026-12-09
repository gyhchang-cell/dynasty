# 12 月 9 日生態與材料交割核查

正式參考 **100/1000**，末筆 `EA-0101`。自然出生 **24/30**，同一原掉落 UUID 拾取 **9/10**。本批有三份封存及原版證據核查、六條固定來源候選。全部已離線重算。

## 燈油拾取

沿用歷史已確認的九枚原掉落 UUID。背包同步封包傳送物品欄或選單狀態，拾取動畫封包使用執行期實體 ID。兩者沒有共用的拾取交易 ID。完整選單內容可由重新同步觸發，`-1` 指向游標，`-2` 才直接使用玩家物品欄索引。選單索引 36 對應玩家快捷欄索引 0。新增的固定來源核查指出，追蹤開始封包帶有執行期 ID 和原 UUID，物品資料另按 ID 更新。51 份已固定的舊文字檔皆無這些封包名稱，保存的客戶端紀錄也沒有可配對的槽位交易。結案仍需原掉落 UUID、伺服器接收玩家 UUID、物品實增量，並與同次地上堆疊扣量相符。[燈油與原版選單同步](general-lantern-oil-native-slot-sync-causality-20261209.json)

## 自然出生

- **採藥人山地**。固定私有包接受森林和山地標籤。兩次舊註冊快照都在六種山地列出權重 1 的採藥人和另外四種 Dynasty 生物。舊自然場次在六個群系均沒有陽性放置點或自然入世事件，採藥人的 24 筆陽性是八個刻點重複採到的三處森林座標。現有資料可確認群系生成池有條目，實際抽選與拒絕階段仍缺證據。[山地註冊及採樣範圍](general-ecology-herb-picker-mountain-pool-and-observation-scope-20261209.json)
- **地府對照**。七份同種子紀錄都在地府荒原 `(0, 80, 0)` 執行直接放置檢查。六種缺出生物和燈籠鬼均回傳 false，兩個地府群系的讀回也沒有這七種生物的生成條目。末次測試的來源雜湊與當時的輸入清單一致。這批資料只有固定點檢查和結構觀測，不能補上主世界抽選、實際入世或燈油交割。[七輪地府收據](general-ecology-underworld-direct-gates-and-no-custody-20261209.json)

## 待獨立審閱的固定來源

| 實作 | 來源核查所得 |
| --- | --- |
| [Tinkers 自動冶煉](general-ecology-tinkers-projectile-attributed-autosmelt-candidate-20261209.json) | 以投射物留存的工具修飾資料判斷來源，再以配方替換已生成掉落堆疊。 |
| [ProjectE 吸引與分流](general-ecology-projecte-attraction-and-destination-remainders-candidate-20261209.json) | 玩家與袋內用法可只改速度，底座會依序向周圍容器交付同一地上實體的剩餘量。 |
| [Ender IO 經驗收取](general-ecology-enderio-xp-transfer-quantization-candidate-20261209.json) | 真實入槽流體量、整數 XP 扣量、模擬請求量有不同邊界。收據包含可重算的整數例子。 |
| [Ender IO 刷怪籠材料](general-ecology-enderio-pending-spawn-type-craft-chain-candidate-20261209.json) | 下一筆待刷種類先寫入掉落材料，之後合成帶類型的機器，實際出怪另經付費與入世驗收。 |
| [Create 收割機](general-ecology-create-moving-harvester-replant-and-storage-candidate-20261209.json) | 移動到新格後讀取植株狀態，可先扣一件種源，接著嘗試機械內收納，再由地上實體承接餘量。重植本身另有方塊判定。 |
| [Mekanism 數位採礦機](general-ecology-mekanism-miner-transaction-and-join-diversion-candidate-20261209.json) | 上一次掃描的座標會重新判定。普通掉落需全數入庫才進入下一步，方塊替換引發的額外物品加入可轉為機器自身的溢出庫存。 |

## 收據校驗

| 收據 | SHA-256 |
| --- | --- |
| 燈油及選單同步 | `19ff2555f24d072b6d13956ea9beecd4597caa30b8f0f2e4e0019d77f60da3b2` |
| 採藥人山地 | `686bb92e3d1344aaddcae2f44cbb348ae33a4eb1c4803e38b27fad699263f562` |
| 地府固定點 | `812755a938f1e3240d1f63b7fe89cd8e39141f6892a6818096882f3e2e37e346` |
| Tinkers | `1b1c180ecdd39f89d1dc178155c93f63d7c00a2743f636a9aac50bd4221a683b` |
| ProjectE | `cc5d908dd3ac29ee007564b17153451872c51ef5abc5a507d2e61a41e58d6bfc` |
| Ender IO 經驗 | `018dc8a4d25020930247230fa1b3a54bd8efcb18a66f74e55e570a9efbdb4a9f` |
| Ender IO 刷怪籠 | `70cd792c50b8fb2e76b54f6d40e6d4252049dc16612f980844dc74747649c0f1` |
| Create 收割機 | `4e320beca60ff26201c50536c555c37fcf1ffe28b1824db7d4ba6ceda468caee` |
| Mekanism 採礦機 | `e5e1a9c947c1378c93ce9d70924409e92672b0313d7ccd908243c45cd5982166` |

本節從上海時間 19:05 開始查核。可核對的執行窗口未達三小時。全程離線，未啟動 Java、Gradle 或遊戲。這批只寫專項收據、重算程式和檢查點，保留主協調的正式帳和待辦，沒有提交。
