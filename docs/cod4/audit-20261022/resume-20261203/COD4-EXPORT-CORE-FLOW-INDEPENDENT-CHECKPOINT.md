# COD4 發行本體選擇與中途失敗

獨立讀取 `c8c43edf112c97368320b4a10fc14fb72463ff38` 的 Gradle 和 Python Git blob。提交中的修正檔 SHA 與主協調回執一致。使用 Python AST 核對完整包呼叫，並比較各檔最終路徑。兩次靜態重算逐字節一致，回執 SHA-256 為 `5e42fd5b253c89f2358edaf19aecc7dd264cfa77c82c22fef1cf7fcdb769d85d`。[獨立回執](cod4-export-core-flow-independent.json) · [主協調回執](coordinator-release-core-selection.json)

## 各入口實際讀取的本體

| 入口 | 本體來源與同名處理 |
| --- | --- |
| Gradle `exportMod`、`syncHmcl` | 跟隨 `jar.archiveFile`。HMCL 同步排除 staging 中等於當前本體檔名的項，再另外複製本次本體。 |
| Gradle `exportModpack` | `build` 依賴完成後，將 `jar.archiveFile` 絕對路徑傳給 staging。單次串行執行時，完整遊玩、CurseForge 和帶 FTB 的 Modrinth 都使用這份 staging 本體。Gradle 的 `jar` 宣告 `finalizedBy reobfJar`，此處只檢查靜態接線。 |
| Gradle `dynastyModpack` 組實例 | 先 staging，再從本體輸出目錄與 staging 複製其他 JAR，跳過相同檔名，最後寫入本次本體。掃描只排除當前本體檔名與 sources／javadoc，舊版本或其他 classifier 命名仍可進入實例。 |
| `dynastyModpack` 產生本地手動及完整包 | **仍有舊路徑。** 腳本呼叫 `export(ROOT)`，會取預設 `build/libs/dynasty-1.4.0.jar`。當本次本體改到隔離建置目錄，三份文件會取預設目錄的舊本體。預設檔不存在時會報錯，staging 及實例可能已更新。 |
| 獨立 `make_modpack.py`、`export_ftb_complete.py` | 都接受明確的 `--core-jar`，先查檔名與檔案存在。未傳參數時從預設 `build/libs` 取。完整包另外過濾 staging 中所有 `dynasty-` 開頭的 JAR，避免其他同前綴本體覆蓋。 |
| 獨立 CurseForge、Modrinth 平台包 | 直接讀 staging。CurseForge 使用鎖表的同名項和依賴驗證，Modrinth 明確把 `OURS` 寫入對應成員。平台入口本身不跑 Gradle，也不刷新 staging。 |

另有**同名成品覆蓋**。`dynastyModpack` 用平台腳本預設參數，把公開版 Modrinth 輸出到 `dist/dynasty-1.4.0.mrpack`。該路徑同時是 `exportModpack` 的完整遊玩包。後續若成功執行 `dynastyModpack`，會用預設不內嵌 FTB 的公開包取代同名檔。專案發行本體、staging 與封存隔離本體的三份固定記錄確有不同 SHA，足以構成選錯路徑的反例輸入。[Gradle 實例入口](../../../../build.gradle#L434) · [手動包呼叫](../../../../tools/art/make_manual_and_guide.py#L30) · [平台包檔名](../../../../tools/art/make_uploadable_packs.py#L155)

## 失敗保護的範圍

- **單一本體。** staging 及 Gradle 複製各把本體先寫入目標目錄的臨時檔。寫臨時檔失敗會清理臨時檔。Gradle 在不支援原子移動時使用普通替換，能保證原子切換的範圍限於支援原子移動的路徑。staging 的依賴檔先直接複製，部分清單在本體替換後才寫，整個 staging 可以停在混合狀態。[本體複製](../../../../build.gradle#L74) · [staging](../../../../tools/art/make_modpack.py#L57)
- **單一壓縮包。** 完整包和兩個平台包各先建暫存、驗證，再替換各自成品。CurseForge 的驗證 JSON 在 ZIP 替換後另寫，該步失敗會留下新 ZIP 與舊或不完整的驗證檔。`--bundle-ftb` 先提交完整包，接著發布 CurseForge，最後才替換 Modrinth。後一步失敗可讓 `dist` 留有不同批次的包。平台版還會在完整包完成後再次從 staging 讀本體，兩次讀取之間的並發替換未被固定雜湊約束。[完整包替換](../../../../tools/art/export_ftb_complete.py#L138) · [平台順序](../../../../tools/art/make_uploadable_packs.py#L93) · [CurseForge 驗證檔](../../../../tools/art/curseforge_export.py#L229)
- **桌面與實例。** Gradle 自檢失敗會在寫桌面成品前中止，但此時 `dist` 已經有輸出。自檢通過後，桌面歷史搬移及三份成品覆蓋逐檔執行，直接寫入最終檔名。中途錯誤可留下部分更新。實例依賴同樣逐檔覆蓋。[桌面發布](../../../../build.gradle#L399) · [實例寫入](../../../../build.gradle#L444)

恢復命令為 `python3 -B tools/cod4/legacy-native-acceptance/audit_release_export_core_flow.py`。本回執是固定提交的靜態資料流核對。匯出工具、Java、Gradle、共享包與實際發布載體均未執行或寫入，第一輪 42 個既有測試沒有重跑。修正入口仍由主協調處理。
