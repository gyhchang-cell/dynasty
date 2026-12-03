# Runtime-04 六種自然出生缺口

本輪把六個待驗物種逐一對到私有包實際註冊、18 個舊回呼樣點、封存地形及原生出生與入世流程。原生自然出生仍為 **24/30**，同 UUID 拾取仍為 **9/10**，正式研究帳為 **95/1000**。

## 六種生物

| 物種 | 存檔 Forge ID | 封存版放置與生境 | Runtime-04 原始紀錄 |
| --- | --- | --- | --- |
| 流民 `famished_refugee` | 126 | `ON_GROUND`。戰場附近的平原樣點，需符合 `blueprint/ghost_sites` 或 `secondary/ruins` 結構範圍。 | 有同區塊殭屍 NATURAL 呼叫堆疊、非讀檔入世、其後同 UUID 查回和兩筆距離的獨立對照。三個有紀錄的 `CREATURE` 門檻回傳 false，均無局部判定。 |
| 採藥人 `herb_picker` | 130 | `ON_GROUND`。森林近地面樣點需承托面。 | 三個較早的直接回呼正例。該場封存資料沒有相符區塊的實際 `CREATURE` 視窗。 |
| 精衛鳥 `jingwei_bird` | 146 | `NO_RESTRICTIONS`。森林同一柱含一個有承托及兩個懸空的舊正例。 | 懸空樣點也落在該柱封存高度圖的可採樣高度。該場沒有相符區塊的實際 `CREATURE` 視窗。 |
| 更夫 `night_watchman` | 128 | `ON_GROUND`。靠近道路或軍事結構，另需夜間。 | 該場有主世界夜間時鐘讀數。驛站樣點無相符區塊的實際 `CREATURE` 視窗。 |
| 螺女 `snail_maiden` | 143 | `NO_RESTRICTIONS`。`CREATURE` 候選在冷洋 Y50–52，封存樣點的六面連通水體達到門檻。 | 同次私有測試中，14 隻魷魚和 12 隻鮭魚分別對上原生堆疊、入世後查回及存檔同 UUID。兩者使用獨立的水生類別。 |
| 騙子 `swindler` | 129 | `ON_GROUND`。三個驛站平原樣點鄰近道路。 | 該場沒有相符區塊的實際 `CREATURE` 視窗。 |

全部六種在私有封存版使用 `CREATURE`。啟動與最後的 `level.dat` 內 Forge 活躍實體表數字一致。18 個舊回呼樣點都通過封存高度圖的必要採樣界限，也都在兩份存檔所示的 24 格世界出生點排除區之外。客戶端就緒座標與早期 `level.dat_old` 的玩家座標一致，並能重算下一 tick 同區塊殭屍的兩筆距離。該時點只有流民三個樣點距離玩家 24 至 128 格。

## 結論的證據邊界

- 六種實體都缺該場的有效加權候選池、物種抽選結果、同一嘗試的回呼結果及入世 UUID。舊直接回呼樣點與存檔地形只佐證可用輸入。
- 覆蓋檢查只使用明確記錄的場景與座標。Runtime-04 進入了戰場場景，其他五種對應較早樣點與實際傳送紀錄相距逾 2,700 格。僅驛站的相關整個地區檔案雜湊符合本輪啟動清單。其餘保留的是可比對的分塊欄位，無當時實際區塊的記憶體快照。
- 已核對的 Dynasty 區域 `PositionCheck` 成員表沒有這六種。Forge 仍可在後續 `FinalizeSpawn` 或 `EntityJoinLevelEvent` 拒絕入世。Torchmaster 的出生阻擋器確實載入，啟動前與最後的主世界持久化燈具登錄均為空。這只界定兩個存檔快照，執行中未落盤的登錄及其他回呼結果仍無逐次證據。
- 26 個水生對照可證明當場的觀察器、入世與存檔鏈路確實有成功紀錄。六種的原生出生缺口維持開放。至少需要同場同條件下的實際抽選、放置或位置回傳及 UUID 入世後查回，才能再區分入口拒絕與沒有出生。

## 可重算收據

- [六種候選、舊回呼與原始場內比對](general-ecology-runtime04-six-birth-candidate-trace-20261202.json)
- [實際註冊與候選來源](general-ecology-runtime04-saved-entity-registry-and-candidate-tags-20261202.json)
- [封存版各物種生境分支](general-ecology-runtime04-release-six-habitat-branches-20261202.json)
- [實際場景與傳送覆蓋](general-ecology-runtime04-actual-scene-coverage-20261202.json)
- [18 個歷史點位的高度採樣界限](general-ecology-runtime04-six-heightmap-reach-20261202.json)
- [啟動距離與殭屍對照](general-ecology-runtime04-six-distance-gates-20261202.json)
- [水生原生出生對照](general-ecology-runtime04-surface-water-birth-controls-20261202.json)
- [26 個活體至存檔的 UUID 比對](general-ecology-runtime04-live-to-saved-water-control-uuids-20261202.json)
- [封存觀察器與候選池轉換](general-ecology-runtime04-loaded-observer-and-potential-pool-20261202.json)
- [候選表及放置回呼掃描](general-ecology-runtime04-candidate-event-adapter-screen-20261202.json)
- [物種抽選後的出生回呼](general-ecology-runtime04-position-finalize-listeners-20261202.json)
- [Torchmaster 阻擋器與空能力登錄](general-ecology-runtime04-torchmaster-finalize-veto-20261202.json)
- [實體入世階段的拒絕邊界](general-ecology-runtime04-join-veto-boundaries-20261202.json)

核對使用既有存檔、靜態檔案、封存事件與 Python 重算。2026-12-02 上海時間 22:08:37 至 23:01:17 的可核對執行窗口約 53 分鐘，未達三小時。沒有執行 Java、Gradle 或遊戲，沒有重跑九筆拾取、操作主清單、提交或推送。
