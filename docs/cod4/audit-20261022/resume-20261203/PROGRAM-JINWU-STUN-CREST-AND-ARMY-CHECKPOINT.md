# 金鱗鎮門獸眩暈同步、T45 圖集與軍陣撤離

| 離線回執 | SHA-256 |
| --- | --- |
| [金吾現版眩暈到期與資料同步](cod1-jinwu-current-stun-expiry.json) | `9d1c331ccf142828f3670ac33a7cce090ba1aa68344d0da44fee7ac6721b60d3` |
| [T45 歷史 40 格與額外效果查找](cod5-infusion-crest-binding-contract.json) | `d011cbcb82fd15b7f1cf0ea50482cf9839bb67fd9c4fc99ad2856ddccf3678eb` |
| [軍陣撤離時載體暫時不可見](cod6-army-encounter-unloaded-carrier.json) | `141f2be264ed68faa3f3b5383ed3b5df62872bc7127ae05c85d5b2a8762e2510` |

## 金鱗鎮門獸

原始紀錄中的身體 UUID 為 `e1899b1d-3380-4280-9124-be78ad97b441`。在同一實體對照到期當刻及之後的伺服器樣本，原封存 237 筆，重啟後另有 42 筆。原封存最長樣本在世界刻 649，該次 `StunUntil=191`，相差 458 刻。首次重啟讀回本身保留的是另一個原技能的 `RECOVERY`，後續新一輪才出現到期仍為 `STUN`。主客兩端的舊資料有同步階段和技能值，沒有記錄實際幀使用的 GeckoLib 剪輯。

從原執行清單回讀凍結的舊 `Jinwu.class` 和 `TimedAttack.class`，兩份原清單雜湊相同，舊類位元組與現版發行類不同。比較原類與現版可見，時鐘的 `state` 和 `stun` 指令簽名一致，兩版 `combat` 的無技能跳轉都略過 `sync`。現版綁定安裝 JAR 及三個發行載體。連續執行 498 次眩暈後的 AI 更新，並在每刻運行追蹤資料的髒值封包路徑。[舊主客觀察](cod1-continuous-body-traces/restart-body-identity-and-jinwu-stun-selection.json)

| 回放對照 | 邏輯、同步與動作選擇 |
| --- | --- |
| 固定在第 151 刻的衝鋒撞停輸入 | 發行分支取消技能並設 `StunUntil=191`，送出 `PHASE=STUN`。碰撞旗與位置由夾具供應。 |
| 第 190 刻 | 邏輯、伺服器同步欄位與客戶端均為 `STUN`，選擇 `hurt`。 |
| 第 191 刻至第 649 刻，期間無可用目標 | 邏輯從第 191 刻起為 `IDLE`。同步欄位沒有寫回，追蹤器沒有送出更正，客戶端仍保留 `STUN`，取樣時仍選擇 `hurt`。 |
| 在到期前讀檔，或在到期當刻及其後讀檔 | 到期前讀檔會同步 `STUN`，之後無 AI 分支可重現停住。到期當刻及其後讀檔立即取 `IDLE`。 |
| 到期後單獨呼叫原同步方法 | 發送一次 `PHASE=IDLE`，客戶端改選 `idle`，原技能冷卻仍保留。 |

`TimedAttack` 已正確判斷期限，讀檔也會同步。停住發生在活體沒有技能時跳過同步，並非伺服器仍在延長眩暈。若研究門檻達成，最小修復面是無技能且同步階段與當前時鐘不同的服務端分支。驗收需保留正常受傷計時、攻擊冷卻、死亡和讀檔分支，在新原生雙端證明實際動作退出 `hurt`。本批適用修復門檻尚未核實。[時鐘](../../../../src/main/java/com/dynasty/blueprint/combat/TimedAttack.java#L43) · [AI 同步與衝鋒撞停](../../../../src/main/java/com/dynasty/blueprint/elite/Jinwu.java#L62) · [讀檔與身體選擇](../../../../src/main/java/com/dynasty/blueprint/elite/Jinwu.java#L116)

## T45 歷史格位

固定歷史提交的 40 格圖集與現用發行圖集逐字節相同。用發行槽位讀取與繪製指令依次驗 102 個材料，確認仍有 34 個舊效果偏位，只有朱雀羽越界。新增七個材料中的六個分別沿用已有的效果與舊格。只有 `fox_pelt → cold_ward` 是新增效果，原圖集沒有對應格。測試中的固定效果鍵對照能保留 40 個唯一格位，未配置的額外效果不查舊圖集。這是驗收對照，正式畫面、NBT、封包與貼圖維持原工程寫法。適用研究門檻仍待核實。[舊格位回執](cod5-infusion-crest-render-boundary.json) · [現行畫面取樣](../../../../src/main/java/com/dynasty/infusion/InfusionScreen.java#L48)

## COD6 軍陣跨維撤離

沿用原生已付款的玩家標籤，先在備戰期出陣，然後對照 `PREPARE` 和 `ACTIVE` 各自跨維、退出並重讀。場次仍在內部狀態時，換維與注銷都不強制收陣。執行發行版撤離結算前半段，原健康載體可查到時，回到預備役並保存 321 生命和 19 冷卻。原載體暫時從查詢隱去時，兩種場次都把同一兵員記為重傷，清掉載體 UUID。之後把健康原載體放回查詢，陣形驗證將它丟棄。銀幣仍為 52。

已驗的是結算處理暫時不可見載體的決策。跨維完成、載體隱去、後續出現與開戰狀態由夾具安排。真實雙人驗收須讓另一位玩家控制來源區塊的保留或卸載，觀察撤離與再次載入同一隊員時的實際結果。現有軍陣研究門檻尚未支持改動這條失聯判定。[收陣事件](../../../../src/main/java/com/dynasty/army/ArmyRoster.java#L185) · [撤離時判定](../../../../src/main/java/com/dynasty/army/ArmyEncounters.java#L104) · [原付費身份](cod6-army-paid-carrier-lineage.json)

## 重算

    python3 -B tools/cod4/program-release-regression/run_jinwu_stun_expiry.py
    python3 -B tools/cod4/program-release-regression/run_infusion_crest_binding_contract.py
    python3 -B tools/cod4/program-release-regression/run_army_encounter_unloaded_carrier.py

可查執行記錄由北京時間 22:28 起，本批未達三小時主動工時。新產物僅為專案內離線夾具與證據。本批沒有 Java、Gradle、遊戲或前台執行，也未寫入正式程式、貼圖、共享包、原存檔、主清單或 Git。
