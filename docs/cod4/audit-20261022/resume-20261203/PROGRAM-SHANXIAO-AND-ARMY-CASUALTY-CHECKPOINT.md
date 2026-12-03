# 山魈攀爬、金吾返姿與軍陣戰損

2026-12-03，上海時間。沿用原 `main` 與封存輸入。本批累計製作三份可重算收據和對應 Python 夾具。執行限離線，正式研究新增計數為 0。原生遊戲驗收與生產修復仍待完成。

## 山魈攀爬

發行方法 `TemplateMob.tickCombat` 在 PC 760 呼叫 `updateClimbContact`。用 12 條受控牆面探測重放，連續同面與轉角差距在 1/16 格內都保留原接觸刻。越過牆沿時，即使上一移動留下水平碰撞旗，探測無牆仍清空攀爬旗、面向與接觸刻。貼回同一牆或轉向有明顯距離優勢的新面會另記接觸刻。鄰區不可用時不執行射線，也不保留舊面。這些結果涵蓋接觸分支，場景的方塊形狀與移動由夾具提供。[原生接觸選擇](../../../../src/main/java/com/dynasty/blueprint/TemplateMob.java#L373) · [發行回放](cod1-shanxiao-climb-contact-release.json)

控制器真正輪詢第一段時會拿到轉場第 0 幀。連續貼牆越過 12 刻後，GeckoLib 用絕對貼牆年齡判定循環完結，連續三次把姿勢採回第 0 幀。此期間 `climbStartTime` 穩定，重建動畫佇列與 `forceAnimationReset` 呼叫均為 0。夾具執行了 `setAnimation`、轉場輪詢與循環分支，RawAnimation 舞台等價、建佇列及骨骼輔助由夾具提供。追趕受擊時，`hurt` 已完成轉場，卻仍收到 14.5 刻的貼牆年齡，跨過 10 刻的動作長度並停在末姿。正在使用技能的對照仍採技能時鐘。[選段與時計](../../../../src/main/java/com/dynasty/blueprint/TemplateMob.java#L789) · [發行回放](cod1-shanxiao-climb-contact-release.json)

脫牆時回到 `idle`，再次接觸時以新接觸刻進入下一段 `climb`。若脫牆和再攀爬都在兩次渲染取樣之間，控制器沿用已載入的剪輯，新牆齡仍可從 0 前進到 1。附牆、脫牆和再附牆各產生一份追蹤資料更新，同面且距離不變時未重送任何欄位。此對照使用原生追蹤差量和客戶端資料套用方法，資料槽編號、封包傳遞與接收時間由夾具控制。[同步資料與客戶端剪輯結果](cod1-shanxiao-climb-contact-release.json)

另有三條獨立的提前返回。玄鳥止戈、列隊或生態暫停任一條件成立時，清目標及取消動作後跳過攀爬更新。以剛貼過牆且碰撞消失為輸入，三個分支都保留舊攀爬資料，常規尾段恢復後才清除。這裡驗了條件為真時的程式分支。列隊是否可在自然生成的同一隻山魈上觸發，以及玄鳥止戈、深林嚎叫與實際脫牆如何同刻交會，仍缺實機。[提前返回與常規尾段](../../../../src/main/java/com/dynasty/blueprint/TemplateMob.java#L325) · [深林暫停條件](../../../../src/main/java/com/dynasty/blueprint/EcologyManager.java#L82)

下一次原生驗收取同一實體的循環前後 10–15 刻、長貼牆單次受擊、抬腳越沿、貼回同面與晚加入觀察。對照網路欄位、正在播放的剪輯與肩爪姿勢。舊雙端和單機已有伺服器跨界樣本，客戶端只留到牆齡 1 的畫面。[舊實錄取樣界限](shanxiao-climb-controller/readback.json)

## 金吾與兩項參考適用範圍

金吾上一批的發行包回放仍成立。舊雙人原件的 host 和 peer 共用伺服器第 2787 刻的快照，截止為 2589，兩個客戶端時間分別為 2790、2786。兩份原件各自驗到同一實體的渲染對象，`STUN` 值只算同一份伺服器證據。早前“主客兩端”的表述按此限縮。[原始採樣歸屬](jinwu-body-return/measure.json) · [固定發行類到期回放](cod1-jinwu-current-stun-expiry.json)

用同一個發行 `TimedAttack` 回放重錘守衛。第 190、191、192 刻依序發布 `STUN`、`IDLE`、`IDLE`。普通無目標和停用 AI 都一致，原冷卻 215、240 未移動。這條現有程式支援金吾在無現行技能時先發布伺服器階段，再走無目標或停用 AI 的返回。原版 Warden 結束 Emerging 時先檢查仍處於對應姿勢，再發布站立姿勢。Warden 與 Frog 的原版關鍵幀採樣器是相同字節，原生 Forge 方法對 12 刻循環在 12、12.5、13、37 刻取 0、0.5、1、1；一次性片段保留既有計齡。[重錘守衛階段同步](../../../../src/main/java/com/dynasty/blueprint/elite/HammerGuardian.java#L63) · [固定參考及去重](cod1-body-clock-reference-application.json)

循環時計可供山魈 `climb` 使用，受擊和技能必須各走自己的時間。當前各發行載體的攀爬資產都沒有聲效、粒子或指令時間標記。若往共用控制器擴大，GeckoLib 的每輪事件重置是新增驗收條件。遷移的 1000 個接受族屬於既有遷移工作，不能轉用；COD6 的 77 個歷史靜態案例與免疫回饋固定快照的 536 個案例只有相鄰支援。金吾和山魈的適用 1000 項仍未證實。[研究帳本基準及逐項範圍](cod1-body-clock-reference-application.json)

## 軍陣戰亡、暫失與雙人舊檔

發行版常規結算直接檢查附近的已加載兵員。唯一付費兵在查詢中不可見時，`settleOutcome` 報「全軍覆沒」，`finish` 將同一付費 ID 標為 `WOUNDED`、寫入 0 生命並清除載體 UUID。夾具中這個原載體仍有 321 生命。可見、活著的同一兵員讓戰局繼續。另一對照中，可見的 0 生命載體未經死亡回調，強制收陣仍可寫出對應的 0 生命快照。[常規結算與回撤](../../../../src/main/java/com/dynasty/army/ArmyEncounters.java#L161) · [發行路徑回放](cod6-army-casualty-attribution.json)

六組順序覆蓋首次出陣與同一付費兵再出陣。合格死亡回調若先到，留下本代載體的 `EntityData`，包括裝備和原攻擊冷卻 23。回調若晚於 `finish`，原身份驗證無法再通過。此時整份兵冊和根本沒有死亡回調時完全一致。兩種出陣深度保存的付費 ID、代次、陣位及銀幣驗證均通過。另兩版陣形類均在第 39 個實體刻略過、在第 40 刻刷新精確本代載體資料。隨後模擬不可見，兵冊仍被寫成 0 生命重傷，並保留那份 321 生命、同 UUID／同代次的快照。相同身份的舊快照只能證明取樣當時狀態。[兵員身份守衛](../../../../src/main/java/com/dynasty/army/ArmyRoster.java#L170) · [週期快照](../../../../src/main/java/com/dynasty/entity/ImperialSoldier.java#L204) · [保存對照](cod6-army-casualty-attribution.json)

Forge 實際死亡前段先呼叫事件匯流排，再寫入引擎死亡旗。注入“兵冊回調已處理，匯流排最後否決”的順序，兩條分支都能寫出重傷與快照，只有無否決分支會寫入引擎死亡旗。這是合成否決順序，目前沒有指認現用包裝有會在該順序否決的監聽者。固定 Recruits 版本在 `super.die` 後檢查 `dead` 才處理名冊，同一機制已由 COD6 F014 收錄。它支援區分通知與死亡接受，離線持久收據與一次性恢復仍缺不同機制的證據。[發行 Forge 前段與 F014 來源](cod6-army-casualty-attribution.json)

兩份舊雙人檔各核對兩位原生玩家 UUID、重連前後各五個實體 UUID、最後階段名單和世界實體區域。10 月 5 日留存的世界沒有重連或最後階段的精確實體 UUID。10 月 10 日對上最後階段四個演示實體，四個都沒有付款 ID、載體代次或主人標記。兩份雙人檔都沒有玩家付費兵冊條目。另六個生存付款快照的主人和付款 ID 也不與六個存世載體記錄對上。缺少可把付款、當代載體、死亡或卸載與重登串起來的同輪原件。[兩份歷史世界和精確 UUID 交叉核對](cod6-army-casualty-attribution.json)

後續原生收據需要綁定同一主人、付費兵 ID、載體 UUID、代次和維度。分別記錄可見存活、卸載後重見、已接受的死亡及重新登入，以及兵冊與世界各自落盤的原始順序。任何修復要讓未確認載體保留原身份，且任何補救操作只處理一次。已付款身份與裝備不得被另造載體覆蓋。

## 收據與重算

從專案根目錄執行對應 Python 入口即可重算。三份收據各重跑兩次，輸出逐字節一致。測得各次 Python 執行約 1.5–2.7 秒，這是單次回放耗時，另有讀碼、研究、實作及核對的工作。

| 入口 | 回執 | SHA-256 |
| --- | --- | --- |
| [山魈接觸與控制器](../../../../tools/cod4/program-release-regression/run_shanxiao_climb_contact.py) | [山魈發行回放](cod1-shanxiao-climb-contact-release.json) | `a2946598b13f543fc93fcb30e3f32d5b9b8b1b03f7449feece39a33ad6907720` |
| [固定參考複核](../../../../tools/cod4/program-release-regression/audit_body_clock_reference_application.py) | [金吾與山魈固定參考](cod1-body-clock-reference-application.json) | `825f473d8a6d2baa7fbb62f8dbb5769835d4e44e0395ec653c818a6e45775f63` |
| [軍陣歸因回放](../../../../tools/cod4/program-release-regression/run_army_casualty_attribution.py) | [軍陣戰損與雙人舊檔](cod6-army-casualty-attribution.json) | `fec755e29d20462ed040b7efe79fb8843e900d9a164700a849ce271a12f3710a` |

本批從 22:57 開始，未達三小時。收據保留當前可核的斷點、適用範圍和下一次原生回執所需資料。
