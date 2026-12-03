# 燈油、銅錢與自然出生的封存追證

本批七份收據已離線重算。原生出生仍為 **24/30**，燈油同 UUID 拾取仍為 **9/10**，正式研究仍為 **95/1000**。

## 銅錢持有與合堆

- 封存私有世界有四個不同的銅錢掉落 UUID。三個堆疊為 60、62、64 枚，保存 QA 玩家為 `Owner`，沒有 `Thrower`。另一個完整的 64 枚堆疊保留 QA 玩家為 `Thrower`，沒有 `Owner`。客戶端在原欄位請求丟棄 64 枚。前一份玩家欄位有 64 枚，後一份沒有，丟棄統計從 0 變 64，拾取統計維持 63。封存紀錄缺伺服器「丟棄返回物件」的 UUID，第四個堆疊仍只可作為最吻合的對照。 [四個物件與玩家欄位](general-ecology-coins-thrower-player-slot-and-merge-endpoints-20261203.json)
- 依照固定原生合堆判定，`Owner` 不同時地面兩堆無法直接合併。四個現存堆疊的任一對也都超出 64 枚上限。這能排除在已知對象及數量狀態下的直接合堆，歷史上另一筆減量、分流或欄位改寫仍缺同次紀錄。 [合堆的實體欄位及數量](general-ecology-coins-thrower-player-slot-and-merge-endpoints-20261203.json)
- 封存私有包的四個直接 setter 呼叫類別已逐一核對。Architectury 和 JEI 有發放溢出的掉落路徑，Crafting Tweaks 有合成餘料路徑，Dynasty 另有一個升降台測試類別。它們可能寫出相同的 `Owner` 結果。原始歷史紀錄缺這幾條入口與三個銅錢 UUID 的實際配對。這是原拾取保留候選的補證。 [私有包的拾取對象寫入入口](general-ecology-exact-private-coin-target-writers-20261203.json)

## 燈油與六種出生

- 原始及後期私有 QA 世界的實體區域檔保留 336 個已脫離索引但完整可解碼的資料包，依維度、區塊與原始內容去重剩 181 個。沒有找到九個原燈油 UUID、四個銅錢 UUID、散落燈油或六種缺失生物。較早移交副本是相同位元組。兩個較早 watchdog 對應的嘗試沒有進入世界或整合伺服器，另一份飛行審閱事件則是 runtime-03 原檔副本。 [實體歷史扇區與旁路事件](general-ecology-inactive-region-and-auxiliary-origins-20261203.json)
- 兩份 QA 世界的 26,445 個已索引地形資料包也經過比對。這是有別於普通實體區域的暫存路徑。找到四隻同 UUID 的待載入羊，兩個時點都標記 `CHUNK_GENERATION`，其餘部分是結構或未標記實體，沒有目標生物或原燈油。這仍無法補出生加入或拾取入袋收據。 [地形暫存實體對照](general-ecology-terrain-protochunk-resident-origin-screen-20261203.json)
- 舊紀錄的 34 筆冷洋沉屍都位於 Y56 或以下。河流有 97 筆位於 Y58 或以上，其中一筆 Y62 的自然事件與三份存檔的 UUID 相符。固定生境分支解釋了河流與冷洋的高度差異。沉屍屬 `MONSTER`，無法推及螺女的 `CREATURE` 抽選。這份證據補充既有沉屍研究，正式機制計數增加 0。 [沉屍深度與同 UUID 收據](general-ecology-drowned-river-depth-native-archive-support-20261203.json)

## 可供獨立複核的固定來源

- **Forge 同物件延長壽命**。過期回呼可在原物件加長 `Lifespan`，年齡繼續，原生合堆仍有自己的 `Age < 6000` 條件。兩份存檔的 260 個地面物品都保留預設壽命，資料沒有顯示原燈油觸發這條路。舊燈油最後的 6,000 是世界 tick 差，實體年齡未擷取。 [過期回呼及年齡存檔](general-ecology-item-expiry-same-uuid-and-saved-age-candidate-20261203.json)
- **AoA 原物件換堆疊**。固定原碼中滿月投擲熔融升級器時，原 `ItemEntity` 的堆疊會換成月石。用原 UUID 驗收拾取時，還需要原物件在移交前的物品類型、資料和數量。**PneumaticCraft** 另有電路板在原生過期前倒回年齡的實作，來源已留供協調核對它與 Forge 延期是否重疊。兩份模組源碼沒有被當作 Dynasty 實機證據。 [兩個固定模組對照](general-ecology-fixed-mod-same-object-stack-and-age-candidates-20261203.json)

上海時間 2026-12-03 21:26:11 至 21:52:00 是本批已核對的執行窗口，約 26 分鐘，未達三小時。在 Dynasty 現有 `main` 內讀取既有資料並保存獨立收據。全程沒有啟動 Java、Gradle、遊戲或前台操作。未改 cap、清怪、寫入存檔或生產資源，亦未提交、推送或更改正式清單。
