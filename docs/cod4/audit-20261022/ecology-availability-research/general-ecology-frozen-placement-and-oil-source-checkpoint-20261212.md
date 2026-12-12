# 12 月 12 日生態核查斷點

正式帳實讀 **102/1000**。ProjectE 和 Ender IO 刷怪籠沿用 `EA-0102`、`EA-0103`。原生出生 **24/30**，同 UUID 拾取 **9/10**。

## 固定來源與去重

- **Reliquary**。動態登記的怪物在直接玩家擊殺事件中另走單一機率抽選，碎片帶物種類型。普通合成要求各碎片類型一致。修補只對第一件材料核對類型，且成品計算沒有套用匹配階段的動態倍率。固定戰利品表附加池沿用舊候選，新查的擊殺事件和型別消費端待獨立驗收。[動態碎片](general-ecology-reliquary-dynamic-fragment-source-20261212.json)
- **Occultism**。交易與冶煉共用實際插入後忽略餘量的路徑。交易候選聚焦逐次加權選取、扣款和扣款後改寫產出的事件，共用抽取器不單獨計數。[抽取器對照](general-ecology-occultism-shared-extractor-dedup-20261212.json)
- **Embers**。石板保存進度、已耗灰分類及五格原料。基座另存實際庫存。耗灰資料缺基座座標及逐筆交割 ID，既有物件重讀只覆寫收到的分類。作為原候選的保存邊界。[耗灰保存](general-ecology-embers-ash-tally-persistence-boundary-20261212.json)

## 封存原件

- **出生**。六種生物的完整放置範圍共涉及六個具名區塊，從前後兩份封存重讀 12 筆。地形、結構、高度圖及 FULL 狀態一致。活躍區塊狀態、實際抽選及首個拒絕仍需當次事件。[放置範圍](general-ecology-frozen-placement-footprint-20261212.json)
- **燈油**。九枚原掉落各自對上燈籠鬼的自然入世 UUID、死亡時的玩家傷害、原掉落及首次查回。固定私有包中燈籠鬼與更夫兩張表都保留玩家擊殺及 55% 條件。九條舊鏈都來自燈籠鬼，仍缺同一次交割的玩家接收者及背包槽位實增量。[燈油來源鏈](general-ecology-lantern-oil-original-source-chain-20261212.json)

| 收據 | SHA-256 |
| --- | --- |
| Reliquary | `e118a7395aded544a3ed664fc84ab195f5377e981b006a37bbc2e2a623ccef7f` |
| Occultism | `2bafb9350e7d83f599976271250613f41144fce6bc19f5ad94492cd19d8ff81a` |
| Embers | `21a54f22cfceb50b94c122b50fcebced8e59f233cecd4ea8d1413e0aa8fbe651` |
| 放置範圍 | `174af9d9a6c1e2369f0004ab01a4227dfe649c758e9b36384352cf4d4ee497d6` |
| 燈油來源鏈 | `8c873900aaedb9dd1b395b53814223d2ef908b359195a14245d48c091868e4a8` |

離線查核自上海時間 11:48 開始，可核對窗口未達三小時。專項目錄內保存重算程式和收據。
