# 騙子與流民的封存出生證據

原生自然出生 **24/30**、材料同一原掉落 UUID 拾取 **9/10**。正式生態參考 **97/1000**，最近項目 `EA-0098`。本批完成八份可重算收據。三條固定來源機制仍待獨立審閱。

## 騙子

三座沙漠商隊都有已生成的原結構起點及各自的伺服器右鍵事件。兩份互動封存的商隊近點為沙漠、乾燥、砂岩承托，並可查到 `ecology/roads`。兩份世界從建立時就關閉自然刷怪，兩份生態封存在同種子下都沒有三座商隊的原點區塊。

四段舊沙漠觀測的錨點在 X2112.5、Z−719.5。實際紀錄共 628 筆沙漠自然加入，含 473 筆 `MONSTER`、83 筆 `AMBIENT`、72 筆 `UNDERGROUND_WATER_CREATURE`，沒有 `CREATURE` 正例。離已知商隊判定框最近的記錄傳送點仍有約 1,221 格。固定錨點的距離檢查範圍加一區塊引用圈，兩份封存各有 234 個 FULL 資料包，裡面沒有道路標籤的結構起點或型別引用。這個圈對應固定錨點，移動中的觀測者和實際出生點仍須分別紀錄。

原版沙漠資料有兔子條目，兩份另行保存的 Dynasty 群系列表都讀到騙子、流民和更夫。四段舊日誌涵蓋 26 個固定原版的名義 400 刻節拍，沒保存這些刻的類別呼叫或前後狀態，只能確認當時未記到 `CREATURE` 入世。

## 流民

樂律遺跡屬於 `secondary/ruins`。兩份封存一致讀到 22 個平原草地乾燥點，其中 15 個還依賴 Minecraft 的地形包圍框擴張。原掃描網格中有 8 個符合靜態條件。八個舊伺服器分段都先在戰場寫出三個流民正例，正好比當次草原掃描早 60 刻。第八段的固定觀測器證實已收滿三點就跳過回呼，因此空白不能認定為流民被拒絕。

十個實際承托、型別引用與結構起點區塊，在兩份快照中都有相同的解壓縮內容與零 `InhabitedTime`，磁碟 `LastUpdate` 為刻 55669 至 55671。第八段掃描讀到結構的原事件在刻 55686。固定 Minecraft 先增加 `InhabitedTime` 才能走到該區塊的自然刷怪呼叫。現有資料確認保存和結構可讀，缺掃描當刻的活動票據及後續生物回呼。

## 可用於日後驗收的對照點

流民選 `(930,70,-814)` 與 `(930,70,-813)`，兩點同區塊、平原、草地且共用相同的型別引用。商隊各保留三對兩份存檔均可找到的座標，第一個可用對照為 `(2909,63,271)` 與 `(2908,63,271)`。驗收要在同一刻記錄候選、型別引用所在區塊與結構起點的載入狀態，接上實際類別評估、抽中條目、首個拒絕或確實入世，再用同一實體 UUID 作後續讀回。

## 待獨立審閱的機制

- Vampirism 在控制權切換後執行現場人員處置，允許事件干預生物更換。舊遷移收據涵蓋保存和讀取。本次候選只涵蓋控制權切換後的處置，保留舊實體、跳過更換、建立新 UUID 和實際入世各自的界線。
- MineColonies 旅店可先用訪客資料 ID 佔名額，之後才把實體加入世界。重開時先載訪客資料再重綁旅店權屬，舊的有償雇用與檔案恢復範圍已查重。只把旅店的名額和定時出現邏輯提交複核。
- 原版及 Forge 的掉落容器受傷時可在父物品移除前以新 UUID 釋出內容。直接受損的普通燈油沒有容器內容可釋出。舊觀測器沒有記這條銷毀與子實體事件，原燈油仍缺同一原 UUID 的接收者和入袋量，不重跑已通過的九種材料。

## 重算記錄

| 收據 | SHA-256 |
| --- | --- |
| [三座沙漠商隊與實際互動](general-ecology-swindler-desert-caravan-natural-birth-boundary-20261203.json) | `ce057ca023d951add70d2902b1a4dfc707afc4cec5eaf7a315397187f925be5f` |
| [樂律遺跡和平原承托點](general-ecology-refugee-music-ruin-plains-edge-and-scan-coverage-20261203.json) | `80047a46081c145173e391d858548377429a688c1a3aa08eff40574130ad0858` |
| [沙漠原錄與遺跡區塊時鐘](general-ecology-swindler-refugee-archived-terrain-activity-20261203.json) | `bb6c9f0564d253696dd3af3f2bbbc4a2f59c38ac3e83b9fcdd624205b70178c4` |
| [同區塊結構邊界對照](general-ecology-refugee-and-swindler-matched-structure-box-edges-20261203.json) | `9ad2d31bfb14d5d4e57a1e4960017617c648d185dbc136f40991a9e98b830dc6` |
| [沙漠原生實體的註冊類別](general-ecology-swindler-desert-native-category-witness-20261204.json) | `811f36eea4aa10e69364a3236fa7648ce7ae8fa033a94eead7bd45e4da74d51a` |
| [Vampirism 佔領轉換候選](general-ecology-vampirism-control-transition-resident-custody-candidate-20261203.json) | `690913c4ba2bfc2a9703d0e343a1230fd57e1b69bf7597ebd0e2b3c4f67d1171` |
| [MineColonies 旅店訪客候選](general-ecology-minecolonies-tavern-record-before-arrival-candidate-20261203.json) | `84c9e1574d6277180c1317362699fa3383a9f8bf0591a0f4d1f835b601b501f7` |
| [容器受損釋出新掉落候選](general-ecology-item-damage-and-container-release-origin-candidate-20261204.json) | `841388ece7ef8a19678d78a8d5000312e02e726f9dd0720a190fe66588c56605` |

八份收據已以 Python 離線 `--verify` 重算。保護原存檔、包、正式帳與待辦，沒有執行 Java、Gradle、遊戲或提交推送。上海時間可核對的執行窗口從 12 月 3 日 23:36 至 12 月 4 日 00:06，約半小時，未達三小時。這個窗口並非扣除等待後的實際工時。
