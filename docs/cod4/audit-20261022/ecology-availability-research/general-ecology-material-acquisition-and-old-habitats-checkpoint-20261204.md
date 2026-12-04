# 生態與材料取得的離線核查

正式參考 **100/1000**，最後已接納項目 `EA-0101`。原生出生仍為 **24/30**，同一原掉落 UUID 拾取仍為 **9/10**。本批共十一份可重算收據，其中八條固定來源候選待獨立審閱。

## 封存舊案

- **燈油**。九筆原始燈油都能用活體來源的 UUID 對上該客戶端攻擊，與伺服器死亡紀錄相差至多一刻。142 筆客戶端槽位動作全是較早的雜物丟棄請求，最後一筆在 97420 刻，第一筆燈油掉落在 117775 刻。當時的客戶端沒有完整物品欄事件。狀態仍缺同一原掉落的實際接收者、槽位與入袋量。 [客戶端與原伺服器紀錄](general-lantern-oil-exact-client-attack-vs-slot-witness-20261204.json)
- **螺女**。另行封存的群系讀回顯示沼澤有權重 1 的 `CREATURE` 條目。七段具名沼澤觀測留下 55 筆蟹將、河童和鯉魚精從 `NaturalSpawner` 新入世的原始事件，三種都屬 `MONSTER`。最近的鯉魚精和觀測錨點水平相距約 3.6 格，位於隔壁區塊。八次初次沼澤掃描都發生在冷洋探針已寫滿三個螺女正例之後。固定最後一版觀測器會跳過已達上限的物種，沼澤缺螺女抽選與回呼紀錄。 [沼澤舊觀測](general-ecology-snail-maiden-swamp-live-habitat-control-20261204.json)
- **精衛鳥**。海灘、雪灘、石岸的權重 1 條目各在兩次封存診斷中讀到。舊事件有 683 筆海灘加入和 105 筆石岸加入，皆屬其他生成類別，雪灘為零。兩次靜態診斷都沒有採樣這三個群系的直接位置，舊觀測也無專門的海岸行程。森林的 24 筆直接回呼正例原樣保留，海岸仍沒有精衛鳥原生出生。 [海岸舊觀測](general-ecology-jingwei-bird-coastal-pool-and-raw-observer-boundary-20261204.json)

## 待審閱的固定實作

| 機制 | 本批核實的差異 |
| --- | --- |
| Occultism 靈體交易 | 按職業匹配加權配方，逐筆先扣手持材料再交割。目的地存在時，插入餘量沒有走地上掉落的後備路徑。 |
| Botania 花袋 | 玩家拾取前，第一個有空間的花袋可直接吃入一部分，同一原 UUID 留下餘量。正常拾取回呼被攔下，因此應核對實際花袋槽位。 |
| Embers 煉金臺 | 開工只驗材料最低量，再從多座臺逐步扣灰。完工重讀配方，按接近種子指定配比的程度生成原結果或診斷廢料。 |
| 原版商人 | 菜單報價、兩格付款與玩家端結果移動各有執行點。Forge 的交易事件包含玩家、商人和報價，沒有實際收貨槽位和數量。 |
| Goety 靈魂吸收器 | 材料可先裝入，作業時才找下方 Arca 的現任擁有者。收益被取消或儲存已滿時，輸入仍可能消耗。 |
| Blood Magic 區域祭壇 | 活體動作成功後才呼叫祭壇，但祭壇可能因容量收不到任何量。儀式網路扣費另外在整輪尾端執行。 |
| Reliquary 額外掉落池 | 以實際戰利品表 ID 附加兩個各自帶玩家擊殺與附魔條件的池。兩個池的配置和最終物品實體、玩家接收均須核對。 |
| Create 購物單 | 結帳使用現場清單重新計價、付款後派送有地址的包裹。收款、派送及拆包入袋各自需要證據。 |

已排除 Botania Loonium 的既有生成與掉落鏈重複。AoA 彩池圖騰的保存方向與中獎標記也已有舊遷移收據。這兩條不列入本批候選。

## 可重算收據

| 項目 | SHA-256 |
| --- | --- |
| [Occultism 靈體交易](general-ecology-occultism-spirit-trade-post-debit-destination-candidate-20261204.json) | `1aa2adeec2e036706ff016c3319bf62d503cab4bdd78ebdf12be1cf599fb2d3c` |
| [Botania 花袋](general-ecology-botania-first-pouch-pre-pickup-remainder-candidate-20261204.json) | `59d821ef5cdde7e46795a37c9c53b50eeca67525afe82de99a43c9fdbc5a4400` |
| [Embers 煉金臺](general-ecology-embers-live-ash-debit-and-graded-failure-candidate-20261204.json) | `e7b7cbb895f9128147c93315308ff92396f7b379a5bd2e6e33a12f0100a70de9` |
| [原版商人](general-ecology-native-merchant-paid-quote-and-delivery-candidate-20261204.json) | `b5ad374205bade7f49763d5406caf1a6ef1a3a4e4acf6babc778603d5eebaa61` |
| [Goety 靈魂吸收器](general-ecology-goety-absorber-resolved-owner-and-credit-candidate-20261204.json) | `96b06e2ea64141bcadf6bf0c313b3525926951127bd1ac38e04ed6b19bd94c3a` |
| [Blood Magic 活體及祭壇](general-ecology-bloodmagic-area-accepted-action-to-altar-candidate-20261204.json) | `04d040fc6465595c4311c4c65d2e130736be6b9c7cf72f80c260742ce2ec9bf4` |
| [Reliquary 額外戰利品](general-ecology-reliquary-dual-pool-global-loot-origin-candidate-20261204.json) | `477c1b14966b5c0500a2b665ed934b34599284893db033e969622bd9401b4077` |
| [Create 購物單](general-ecology-create-live-cart-to-addressed-package-candidate-20261204.json) | `95df5b9c26c42dfa357d0a9ae715f4a993962d750e16b4bc40424e2ce13e6c4c` |
| [燈油客戶端攻擊及物品槽](general-lantern-oil-exact-client-attack-vs-slot-witness-20261204.json) | `a1d4623367f19f3454fe8db51fa46a177de68fda922ba15505c1d54f512bdf87` |
| [螺女沼澤出生對照](general-ecology-snail-maiden-swamp-live-habitat-control-20261204.json) | `9e6369a8ad8fccadf19401fa3fabc22f73ee3a7eea0303c4210d5bfc76f628be` |
| [精衛鳥海岸候選及觀測](general-ecology-jingwei-bird-coastal-pool-and-raw-observer-boundary-20261204.json) | `5920b80063648ef9f14be791d65711e0a4a7f90cdaef1b8b8de91aefbb059d56` |

十一份均已用 Python 離線重算。只在現有 `main` 的生態研究目錄寫入工作產物。沒有使用 Java、Gradle、遊戲、前台、存檔、正式清單、提交或推送。本批上海時間可核對窗口為 12 月 4 日 00:20 至 00:47，約 27 分鐘，未達三小時。原生結案仍需要本次封存缺失的物種抽選、實際入世，或原掉落到玩家欄位的交割事件。
