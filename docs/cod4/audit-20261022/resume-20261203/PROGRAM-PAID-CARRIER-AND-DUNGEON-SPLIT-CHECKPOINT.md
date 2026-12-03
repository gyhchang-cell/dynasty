# 付費兵員跨維、沉沙分開存檔與 T45

在現有 `main` 從上批軍陣、沉沙和水銀閘回執接續。四份新回執各重算兩次，逐字節一致。每份綁定專案安裝及三份發行載體，使用 Python 離線執行適用的發行方法。[兵員上一批](COD6-ARMY-CARRIER-HANDOFF-ORDER-CHECKPOINT.md) · [沉沙上一批](COD2-MERCURY-AND-COFFIN-BOUNDARIES-CHECKPOINT.md)

| 可重算回執 | SHA-256 |
| --- | --- |
| [付費兵員原始身份](cod6-army-paid-carrier-lineage.json) | `02aa66f9d8824ecf00b8938bc18bd3ae6df4b584a61c83f65fba9b2f6bdea2da` |
| [水銀閘房間與區塊分開讀回](cod2-mercury-split-marker-save.json) | `9b9c1fbf24641f2dca3a9fc0755d362c43819a490cb187c2f4e0df20ec4a477d` |
| [沉沙內棺與領取權分開讀回](cod2-chensha-split-marker-claim.json) | `bb1ef076ed0f629ed3b056d9f74a8ea61e0451b015bf7df8a63693dca61698f6` |
| [T45 發行畫面的圖集取樣](cod5-infusion-crest-render-boundary.json) | `56ea859fda3d5a9e4d8b04e65ee2549eaaf5be0d7268e74ec38cc93a1bce12c7` |

## COD6 軍陣付費兵員

封存生存玩家原檔的同一 UUID，付款前銀幣 64、兵冊無兵，付款後銀幣 52 且只有付費 ID `19f240a1-96af-4364-922c-a3515e69b995`。沿該付費記錄回放主世界出陣。兩版發行陣形方法都發出同樣的兩個陣位導航目標。主人轉視角時，載體仍用原出陣朝向。超過 96 格及主人已在另一維度的兩個對照均停導航並清除攻擊目標，保留原兵冊及載體。[陣形判定](../../../../src/main/java/com/dynasty/entity/ImperialSoldier.java#L147)

實際 `PlayerChangedDimensionEvent` 處理收回舊維度原載體。重讀玩家標籤，再從末地用虎符出陣時，付費 ID、主人、陣位 0、321 生命、物品磨損和 17 攻擊冷卻均保留。載體 UUID 換新、代次由 1 變 2。出陣時不能移出陣位。當前載體經注銷回調收回，再重讀玩家檔後，移出編隊只把陣位設為 −1，仍有同一付費兵員與 52 銀幣。[收陣及換維回調](../../../../src/main/java/com/dynasty/army/ArmyRoster.java#L135) · [陣位操作](../../../../src/main/java/com/dynasty/army/ArmyMenu.java#L88)

付款兩端來自真實封存檔。跨維度落點、載體 UUID、裝備、地形與玩家接納順序由夾具給出，導航回放只確認移動請求。實機仍需讓主人從真實傳送入口換維，用第二個客戶端留在來源側查原載體，核對兩側實體表與玩家檔重開後的同一身份。

## COD2 水銀閘房間檔與出口區塊

用封存 60 個標記的原始座標，分別構造兩眼、第三眼已記但開門 0 刻、開門完成 12 刻的房間快照，與發行方法實際產生的乾淨或已開啟出口方塊狀態交叉回讀。出口標記第一次更新按房間權威修正結果。[出口視覺與安全關門](../../../../src/main/java/com/dynasty/dungeon/DungeonMechanismBlockEntity.java#L181)

| 恢復輸入 | 發行方法的結果 |
| --- | --- |
| 兩眼舊房間與已開出口區塊 | 仍只承認兩眼，出口首刻恢復全方塊碰撞。 |
| 已記第三眼、開門 0 刻的房間與已開出口區塊 | 先合攏出口，按原開門時鐘接續。 |
| 開門已滿 12 刻的房間與閉合舊區塊 | 出口標記首刻恢復空碰撞。核心先 tick、標記晚載入時，仍在標記第一刻開啟。 |
| 舊房間但已開出口格有存活非旁觀者 | 保持該格開啟，離開後核心下次更新才合攏。 |

新舊切割與佔位均為合成，實機須在兩個客戶端分別觀察佔位與開閘，以隔離世界實際重載兩個存檔來源，記錄標記首刻與真實碰撞。

## COD2 沉沙內棺與雙人領取權

三組歷史區域檔在 `(95,-46,81)` 都有同一實例的原內棺，連到 `(88,-56,76)` 的核心。配套地牢存檔的 `Encounters` 和 `Rewards` 都是空的。這實證內棺原先存在並正確綁定，無法從這三份舊檔取得實際擊殺或分發回執。新的回放執行發行版棺位 NBT 的身份和場次來源驗證，沿用兩個玩家的合成部分入包對照。[標記載入](../../../../src/main/java/com/dynasty/dungeon/DungeonMechanismBlockEntity.java#L316) · [場次與領取權](../../../../src/main/java/com/dynasty/dungeon/DungeonEncounters.java#L173)

舊場次資料搭配顯示已開的棺位仍回報「封鎖」。新場次資料搭配缺來源或錯核心的棺位時，兩人的待領餘額都留存。讀回原始閉合棺位標籤，配對正確的已擊敗場次及待領資料後，兩人各自補齊 2／1／3 件，無重新擲獎。先前完成的 12 組玩家／地牢庫存快照矩陣沿用，本批增驗棺位區塊這個獨立來源。實機尚需兩位玩家打倒實際 Boss，用原棺點擊，捕捉出物與兩個玩家檔、地牢檔各自提交的順序。

## T45 灌注圖集缺陷與修復邊界

歷史 40 格圖集與目前兩種發行輸入逐字節相同。執行發行版的 `DynastyInfusion` 槽位讀取及圖示繪製呼叫後，辰砂仍正確，`cold_ward` 佔用原龍晶格，龍晶移到下一格，朱雀羽取樣從原本 `(144,48)` 變成 `(0,64)`，超出 160×64 紋理。未知物品 ID 及空槽仍畫原有點號。NBT 存物品名稱，封包用容器、動作、槽位及版本號。修復範圍可限於畫面的效果到歷史格位映射，新效果在有有效圖示前有單獨的空圖示狀態。適用的 1000 項研究門檻目前沒有核實，保留生產缺陷與實機畫面驗收。[既有圖集稽核](../resume-20261122/cod5-infusion-crest-atlas-audit.json) · [渲染與封包](../../../../src/main/java/com/dynasty/infusion/InfusionScreen.java#L50)

## 重算

    python3 -B tools/cod4/program-release-regression/run_army_paid_carrier_lineage.py
    python3 -B tools/cod4/program-release-regression/run_mercury_split_marker_save.py
    python3 -B tools/cod4/program-release-regression/run_chensha_split_marker_claim.py
    python3 -B tools/cod4/program-release-regression/run_infusion_crest_render_boundary.py

本批新增正式參考信用 0。沒有執行 Java、Gradle、遊戲或前台操作，也沒有修改共享包、原存檔、四份主清單或 Git。
