# COD6 末地載體交接與收陣順序

從已購兵員的封存玩家檔開始，以固定的 Forge 類和出陣、收陣方法回放。專案安裝與三份發行載體的兵冊類逐字節一致。兩版陣形類的 SHA-256 不同，各自執行到移動判定前，九種對照的結果一致。測試使用隔離的內存物件與受控回調順序。[前批存檔邊界](COD6-ARMY-RECALL-SAVE-BOUNDARIES-CHECKPOINT.md) · [新夾具](../../../../tools/cod4/program-release-regression/run_army_carrier_handoff_order.py)

## 傳送、離線與收陣

| 條件 | 發行方法的結果 |
| --- | --- |
| 末地接納成功 | 先發出加入事件，再接納確切目的物件，最後移除來源。執行目的地 `onAddedToWorld` 時，來源仍可見。兩邊同時可查的窗口來自同步回調，兩個載體各自 tick 或落盤仍未驗。 |
| 末地加入被否決 | 仍移除來源且傳送返回非空。沒有接納或 `onAddedToWorld`，兵冊維度繼續記主世界。 |
| 末地接納後主人退出，兵冊仍記主世界 | 注銷請求看得到目的載體，但原生驗證拒絕收陣。離線期間陣形停導航，載體仍在。主人可用後首個陣形判定丟棄載體，保留 `DEPLOYED` 和強制收陣旗。 |
| 目的地接納已確認，夾具在下一次有效判定前將兵冊維度設成末地 | 等待中的強制收陣可在第一次主人可用的陣形 tick 完成。手動收陣在第 39 刻繼續等待，第 40 刻先收回再處理跨維度停導航。收回保存同一付費 ID、載體 UUID、代次、陣位、251 生命和 21 攻擊冷卻。再次收陣沒有新請求，銀幣仍為 52。 |

維度更新由夾具提供，發行的傳送流程本身未寫入它。可用的目的地證據須能區分加入事件、已接納、來源已退場及持久提交。目的地首次驗證仍須等待可核對的交接結果。[載體證據條件](cod6-army-carrier-evidence-contract.json) · [陣形順序](../../../../src/main/java/com/dynasty/entity/ImperialSoldier.java#L147)

## 兩維度同時查到同 UUID

向已接受傳送的內存世界補一份帶同 UUID 的舊主世界載體，給舊副本 201 生命和 8 攻擊冷卻。相同代次、舊代次、缺失維度及搜尋順序都是合成輸入；封存存檔沒有提供兩份同時出現的實機回執。

| 兵冊與查找順序 | 已到期時再按收陣 | 隨後存回的快照 |
| --- | --- | --- |
| 記末地，先查主世界的舊代或同代副本 | 停在第一個 UUID，兵冊仍為 `DEPLOYED` | 末地載體在陣形 tick 自行完成，251 生命／21 冷卻 |
| 記末地，先查末地的原載體 | 立即回預備役 | 末地，251／21 |
| 玩家舊檔記主世界，先查主世界的同代副本 | 立即回預備役 | 主世界，201／8。真正到達末地的載體隨後被丟棄。 |
| 合成兵冊沒有 `Dimension`，先查主世界或先查末地 | 兩種順序都立即回預備役 | 用先查到的副本。主世界先是 201／8，末地先是 251／21。 |

`recallNow` 只要查到同 UUID 的士兵，就在呼叫 `completeRecall` 後停止掃描，即使驗證失敗。跨維度恢復要保留來源交接次序、目的地身份和原始快照，搜尋順序與缺失維度無法推定哪份副本有效。[收陣掃描](../../../../src/main/java/com/dynasty/army/ArmyRoster.java#L135) · [載體校驗](../../../../src/main/java/com/dynasty/army/ArmyRoster.java#L170)

## 重算與仍缺的驗收

    python3 -B tools/cod4/program-release-regression/run_army_carrier_handoff_order.py
    python3 -B tools/cod4/program-release-regression/run_army_portal_callback_order.py
    python3 -B tools/cod4/legacy-native-acceptance/audit_release_migration_build_inputs.py

| 回執 | SHA-256 |
| --- | --- |
| [九種陣形與收陣順序](cod6-army-carrier-handoff-order.json) | `c57fc5cb6a1d2863c237dfd874530ea1849db128867161e0046e3d012cc73604` |
| [兩種原生傳送回調順序](cod6-army-portal-callback-order.json) | `a4dc9b11ede6f5a5ab56d5700b745847b62038caafb5fed9f654a1e945a091b2` |
| [既有 COD4 歷史打包稽核](cod4-legacy-release-build-input-selection.json) | `1afd69e18f22329706289ecec0443feb109887bf7bf993ca51103960bfd1526b` |

兩份新回執各重算兩次。歷史稽核固定讀取 `1bd8efbaef2cec8d4792a07da4af617c2ca5a7f7` 的打包規則及遷移源碼，拒讀受測工作樹檔案時仍逐字節重現原回執。尚缺生產交接、兩維度獨立存檔後的真實重載與多人原生驗收。適用的 1000 項研究門檻仍未達成，本批新增正式信用 0。[歷史依據](COD6-CARRIER-TERMINATION-AND-COD4-RELEASE-INPUTS.md) · [軍陣研究狀態](../../../../docs/cod6/functional-reference-review-20261023.json)
