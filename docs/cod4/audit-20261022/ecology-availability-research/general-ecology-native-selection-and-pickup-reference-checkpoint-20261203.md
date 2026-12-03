# 自然抽選、群組安放與同一掉落物拾取

本批依固定原始碼重新核對正式帳的 95 個語義鍵，留下六份待獨立審閱的候選和一份地形對照。候選收據逐項記錄相近正式條目、重疊邊界、固定來源及實際觀測。原生出生 **24/30**，燈油同 UUID 拾取 **9/10**，正式研究 **95/1000**。

## 森林、驛站與冷洋

- **候選項物件的延續**。原版活體群組在候選位置再次讀取 Forge 回傳名單，要求先前選中的同一個 `SpawnerData` 物件。若同一生物在兩份群系 JSON 各有一條數值相同的項目，兩項仍各自解碼。Forge 的同一條 `add_spawns` 則能在多個群系保留共用項目。驛站的平原與向日葵平原封存點只差 3 格 X、3 格 Z。更夫和騙子的固定群組大小是 1，實際缺口在本組選取或入世。舊紀錄缺該次同位置的兩次名單讀取。 [候選項延續收據](general-ecology-native-group-row-continuity-candidate-20261203.json)
- **河流抽選前篩選**。固定原版標籤只解出河流與凍河。`WATER_AMBIENT` 在這兩類群系可於抽選名單前以約 98% 的原始閾值直接回空。已記錄的河流鮭魚可作同類出生對照，魷魚是另一水生類別。冷洋沒有這個標籤，螺女也使用 `CREATURE`。封存資料沒有該閾值的逐次抽樣事件。 [河流選取收據](general-ecology-river-ambient-predraw-gate-candidate-20261203.json)
- **群組起始格**。同一舊正例高度下，驛站 Y109 有 99 個高度可達的同區塊鄰近格，其中 92 格的方塊會在群組開始前排除該起始位置。森林共同樣點為 54/90。冷洋樣點的大多數水格或水草可通過這一層。這些是 14 個不同封存位置的條件重算，缺歷史抽選位置、機率及到達後的回呼。這份收據只補充先前的高度圖研究。 [起始格地形收據](general-ecology-archived-group-seed-conductor-readback-20261203.json)

## 群組成員

- **美西螈的初始化次序**。固定 `AXOLOTLS` 群組預設前兩個初始化成體，從第三個正常初始化開始設為幼體。成員計數在入世前推進。封存私有測試新增一筆能核到自然出生堆疊、下一 tick 入世後查回與同 UUID 存檔的美西螈對照。較晚存檔的成年年齡無法重建出生序號。美西螈的控制項不增加 Dynasty 出生驗收。 [群組年齡與原生對照](general-ecology-axolotl-ordinal-cohort-age-and-admission-candidate-20261203.json)
- **The Betweenlands 的未初始化實體重用**。固定 1.12 分支允許初始化前拒絕的候選物件在同一群組換位復驗。初始化後若最終碰撞不通過，銷毀該物件，群組資料仍可能被下一個新實體使用。這個邊界已和同庫的環境權重、地穴組預算及入世後朝向候選比對。Dynasty 的固定 Forge 1.20.1 對照在個體檢查前會建立新的實體。 [初始化重用收據](general-ecology-betweenlands-preinit-group-actor-reuse-candidate-20261203.json)
- **Quark 暫留比對**。兩個已保存的 `f8650cf6e1337fec26ffc2114c24fd882358a760` 源碼副本一致。Stoneling 註冊類別為 `CREATURE`，傳給 Zeta 的出生行為 `MONSTER`，實體自己的 `getClassification` 隨馴養狀態變化。現存副本沒有配對的 Zeta 實作或相同版本的原生記帳調用點。原型不完整，本批未新增候選。 [Stoneling 實體](../../../../build/cod4-pack-20261022/language-sources/VazkiiMods__Quark/src/main/java/org/violetmoon/quark/content/mobs/entity/Stoneling.java) · [生成註冊](../../../../build/cod4-pack-20261022/language-sources/VazkiiMods__Quark/src/main/java/org/violetmoon/quark/content/mobs/module/StonelingsModule.java)

## 掉落物的歸屬證據

- **投擲者進度**。原版依目前世界裡是否能解析 `Thrower`，在兩類進度裡分別記給玩家撿取者或玩家投擲者。玩家部分入袋時進度可能讀到地面餘量，豬布林則在扣除前觸發。進度存檔只保留取得時間，無原掉落 UUID 與槽位。既有悅靈交付和豬布林交易各自的正式範圍保持原口徑。 [投擲者判定收據](general-ecology-thrown-pickup-criterion-custody-candidate-20261203.json)
- **拾取對象保留**。`Owner` 限制原版玩家接觸及掉落合堆。原生裝備撿取和漏斗地物吸入各有自己的判定。晚期私有封存有三個銅錢掉落帶 QA 玩家 `Owner`，都沒有 `Thrower`。客戶端丟棄輸入也有一筆同名銅錢，但它缺實體 UUID，原版容器丟棄預設會寫投擲者，無法與保存銅錢歸為同一筆。 [拾取對象與三筆銅錢存檔](general-ecology-pickup-target-reservation-and-coin-nbt-candidate-20261203.json)

七份新收據已用現有檔案離線 `--verify` 重算。上海時間 2026-12-03 20:33:42 至 21:00:25 是本批已核對的執行窗口，約 27 分鐘，未達三小時。期間沒有啟動 Java、Gradle、遊戲或前台操作，沒有改動 cap、程式、原待辦、共享包、存檔或 Git。獨立採納與主清單交由主協調處理。
