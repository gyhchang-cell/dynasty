import AppKit
import ApplicationServices

extension MacroApp {
    @objc func showBridgeSettings() { showSettings() }

    func setBridgeMode(_ mode:BridgeMode) {
        bridgeMode=mode;telly.risePerJump=mode.rise
        UserDefaults.standard.set(mode.rawValue,forKey:"bridgeMode")
        bridgeModePicker.selectItem(at:mode == .level ? 0:1)
        traceBridge("MODE "+mode.rawValue+" nextJump="+String(telly.active))
        updateBridgeUI()
    }
    @objc func bridgeModeChanged() {setBridgeMode(bridgeModePicker.indexOfSelectedItem==0 ? .level:.rising)}

    @objc func bridgeChanged() {
        UserDefaults.standard.set(bridgeEnabled.state == .on, forKey: "bridgeEnabled")
        telly.stop("搭路设置已更新，松开 R 后重新开始。")
        gameTelemetry.stop(); f3Capture.reset(); updateBridgeUI()
    }
    @objc func stopBridge() { telly.stop("已手动停止搭路，松开 R 后重新开始。"); gameTelemetry.stop(); updateBridgeUI() }
    @objc func testBridgeReading() {
        if bedrock.dashboardPID != nil {showDiagnostics();return}
        stop("只读检测：请在 15 秒内切回游戏，不会自动移动或点击。")
        forceSprint.pause()
        bridgeDiagnosticUntil = ProcessInfo.processInfo.systemUptime + 15
        bridgePreview = nil; bridgeWorldPreview=nil;gameTelemetry.stop();modernTelemetry.stop();anchorState=nil
        anchorError="正在重新连接游戏数据";anchorAttachAt = -.infinity
        lastHandReport="尚未取得主手读数";lastHandReportAt=nil
        f3Capture.reset();showDiagnostics();updateBridgeUI()
    }
    @objc func requestScreenPermission() {
        _ = CGRequestScreenCaptureAccess()
        updateBridgeUI()
    }
    @objc func openScreenPermission() { openPrivacy("Privacy_ScreenCapture") }

    func updateBridgeUI() { updateBridgeDashboard() }

    func serviceBridge() {
        let now=ProcessInfo.processInfo.systemUptime
        if (telly.held || telly.restartRequiresRelease) && bridgeHoldReconciler.released(hardwareDown:CGEventSource.keyState(.hidSystemState,key:15),now:now) {
            traceBridge("R release fallback: confirmed HID release")
            telly.release()
        }
        if bridgeTraceMessage != telly.message {bridgeTraceMessage=telly.message;traceBridge("STATE "+telly.message)}
        if bridgeDiagnosticUntil>0 && now>bridgeDiagnosticUntil {
            bridgeDiagnosticUntil=0;telly.stop("状态读取超时，未开始移动；请检查当前实例的读数支持。");gameTelemetry.stop();updateBridgeUI()
        }
        let diagnostic=bridgeDiagnosticUntil>0
        let bridging=telly.active && telly.phase != .idle
        let tooling=wantsToolObservation
        let clicking=wantsClickObservation
        gameTelemetry.needsGeometry=diagnostic || bridging
        guard diagnostic || bridging || tooling || clicking || wantsSprintObservation else {
            if gameTelemetry.pid != nil {gameTelemetry.stop()}
            if f3Capture.running {f3Capture.reset()}
            return
        }
        if now-bridgeAccessCheckedAt>0.5 {
            let began=ProcessInfo.processInfo.systemUptime
            bridgeAccessAllowed=AXIsProcessTrusted();bridgeAccessCheckedAt=now
            let elapsed=ProcessInfo.processInfo.systemUptime-began
            if elapsed>0.003 {traceBridge("LOOP ax_ms=\(elapsed*1000)")}
        }
        let active=isTargetFront() && !sessionSuspended && bridgeAccessAllowed
            && !CGEventSource.flagsState(.combinedSessionState).contains(.maskCommand)
            && (tap.map{CGEvent.tapIsEnabled(tap:$0)} ?? false)
        guard active,let pid=NSWorkspace.shared.frontmostApplication?.processIdentifier else {
            cancelInventoryActions()
            if !diagnostic {telly.stop("游戏不在前台或输入权限未就绪，已停止搭路。");gameTelemetry.stop()}
            return
        }
        prepareBridgeConfig(pid:pid,now:now)
        guard bridgeConfigPID==pid else{return} // Never attach the old profile while a new instance is being identified.
        let runtime=bridgeRuntime.flatMap {base in
            Bundle.main.resourceURL.flatMap{base.adapted(version:modernVersion,resources:$0)}
        }
        if let runtime {
            if gameTelemetry.pid != pid {
                do {try gameTelemetry.start(pid:pid,java:runtime.java,classes:runtime.classes,jar:runtime.jar,version:modernVersion)}
                catch {telly.stop("无法启动本地状态读取，未开始移动。");bridgeDiagnosticUntil=0;updateBridgeUI();return}
            }
        } else if bridgeRuntimeChecked && !bridgeConfigPending {
            telly.stop("当前版本缺少完整读数适配，未开始移动。");bridgeDiagnosticUntil=0;updateBridgeUI();return
        }
        if telly.active {telly.tick(now:now,active:active && bridgeEnabled.state == .on,minimum:cpsMax,maximum:cpsMax)}
        if now-bridgeUIAt>0.25 {bridgeUIAt=now;updateBridgeUI()}
    }

    func prepareBridgeConfig(pid: pid_t, now: TimeInterval) {
        if bridgeConfigPID != pid {
            telly.config=nil;sprintGameConfig=nil;bridgeWorldPreview=nil;bridgePreview=nil
            cancelInventoryActions()
            if gameTelemetry.pid != nil {gameTelemetry.stop()}
        }
        if !bridgeConfigPending && (bridgeConfigPID != pid || now - bridgeConfigAt > 2) {
            bridgeConfigPending = true
            let findRuntime = !bridgeRuntimeChecked
            bridgeRuntimeChecked=true
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                guard let self else { return }
                let arguments=ProcessArguments.read(pid:pid)
                let directory=arguments.flatMap{TellyGameConfig.gameDirectory(arguments:$0)}
                var metadata:[String:Data]=[:]
                for jar in (arguments.map{MinecraftVersionResolver.metadataCandidates(arguments:$0)} ?? []).prefix(16) {
                    let task=Process(),pipe=Pipe()
                    task.executableURL=URL(fileURLWithPath:"/usr/bin/unzip");task.arguments=["-p",jar,"version.json"]
                    task.standardOutput=pipe;task.standardError=FileHandle.nullDevice
                    if (try? task.run()) != nil {
                        let bytes=pipe.fileHandleForReading.readDataToEndOfFile();task.waitUntilExit()
                        if task.terminationStatus==0,!bytes.isEmpty,bytes.count<65536 {metadata[jar]=bytes}
                    }
                    if metadata[jar]==nil {
                        let json=String(jar.dropLast(4))+".json"
                        if let bytes=FileManager.default.contents(atPath:json),bytes.count<2_000_000 {metadata[json]=bytes}
                    }
                }
                let modern:String?
                switch arguments.map({MinecraftVersionResolver.resolve(arguments:$0,versionJSON:metadata)}) ?? .unsupported {
                case .legacy189:modern=nil
                case .version(let version):modern=version
                case .unsupported:modern="未识别"
                }
                let runtime=findRuntime ? Bundle.main.resourceURL.flatMap{GameTelemetry.Runtime.locate(resources:$0)} : nil
                let path = directory.map { URL(fileURLWithPath: $0).appendingPathComponent("options.txt").path }
                let sprintConfig=path.flatMap{FileManager.default.contents(atPath:$0)}.map{SprintGameConfig.parse(String(decoding:$0,as:UTF8.self))}
                let config = path.flatMap { path -> TellyGameConfig? in
                    guard let data = FileManager.default.contents(atPath: path) else { return nil }
                    return TellyGameConfig.parse(String(decoding: data, as: UTF8.self), path: path)
                }
                DispatchQueue.main.async {
                    self.bridgeConfigPending = false
                    if findRuntime {self.bridgeRuntime=runtime}
                    guard NSWorkspace.shared.frontmostApplication?.processIdentifier==pid else{return}
                    self.bridgeConfigAt = now
                    self.bridgeConfigPID = pid; self.telly.config = config;self.modernVersion=modern;self.sprintGameConfig=sprintConfig
                }
            }
        }
    }

    // Keep the established Java-targeted motion path. Session-tap mouse
    // motion changed camera delivery latency relative to the game tick.
    // Every queued input remains gated by the active game and input epoch.
    private func postBridgeEvent(_ event: CGEvent, release: Bool = false, session:Bool=false) {
        guard let pid=bridgeConfigPID else { return }
        let gate=bridgeInputEpoch, token=gate.snapshot()
        let queuedAt=ProcessInfo.processInfo.systemUptime
        bridgeInputQueue.async { [weak self] in
            guard release || (gate.accepts(token) && NSWorkspace.shared.frontmostApplication?.processIdentifier == pid) else { return }
            if !release {
                switch gate.authorize(token,queuedAt:queuedAt,now:ProcessInfo.processInfo.systemUptime) {
                case .send:break
                case .cancelled:return
                case .expired:
                    DispatchQueue.main.async {self?.telly.stop("系统输入排队超过安全时间，已取消剩余动作；恢复后重新按 R。");self?.gameTelemetry.stop()}
                    return
                }
            }
            if session {event.post(tap:.cgSessionEventTap)} else {event.postToPid(pid)}
        }
    }

    func postBridgeMouse(down: Bool) {
        guard !down || (isTargetFront() && !sessionSuspended) else { return }
        guard let event=CGEvent(mouseEventSource:source,mouseType:down ? .rightMouseDown:.rightMouseUp,
            mouseCursorPosition:CGEvent(source:nil)?.location ?? .zero,mouseButton:.right) else { return }
        event.flags=CGEventFlags(rawValue:bridgeModifiers.flags)
        event.setIntegerValueField(.mouseEventDeltaX,value:0)
        event.setIntegerValueField(.mouseEventDeltaY,value:0)
        event.setIntegerValueField(.mouseEventClickState,value:1)
        event.setDoubleValueField(.mouseEventPressure,value:down ? 1:0)
        event.setIntegerValueField(.eventSourceUserData,value:eventMarker)
        guard let pid=bridgeConfigPID else { return }
        let gate=bridgeInputEpoch, token=gate.snapshot()
        let requested=ProcessInfo.processInfo.systemUptime
        bridgeInputQueue.async { [weak self] in
            guard !down || (gate.accepts(token) && NSWorkspace.shared.frontmostApplication?.processIdentifier == pid) else { return }
            if down {
                switch gate.authorize(token,queuedAt:requested,now:ProcessInfo.processInfo.systemUptime) {
                case .send:break
                case .cancelled:return
                case .expired:
                    DispatchQueue.main.async {self?.telly.stop("系统输入排队超过安全时间，已取消剩余动作；恢复后重新按 R。");self?.gameTelemetry.stop()}
                    return
                }
            }
            event.post(tap:.cgSessionEventTap)
            self?.traceBridge("POST mouse=\(down) queued_ms=\((ProcessInfo.processInfo.systemUptime-requested)*1000)")
        }
    }

    func postBridgeMove(x: Int64, y: Int64) {
        guard isTargetFront(), !sessionSuspended else { return }
        let position = CGEvent(source: nil)?.location ?? .zero
        guard let event = CGEvent(mouseEventSource: source, mouseType: .mouseMoved, mouseCursorPosition: position, mouseButton: .left) else { return }
        event.flags = CGEventFlags(rawValue:bridgeModifiers.flags).union(.maskNonCoalesced)
        event.setIntegerValueField(.mouseEventDeltaX, value: x)
        event.setIntegerValueField(.mouseEventDeltaY, value: y)
        event.setIntegerValueField(.eventSourceUserData, value: eventMarker)
        postBridgeEvent(event)
    }

    func postBridgeKey(_ code: UInt16, down: Bool) {
        guard !down || (isTargetFront() && !sessionSuspended) else { return }
        guard let event = CGEvent(keyboardEventSource: source, virtualKey: code, keyDown: down) else { return }
        if bridgeModifiers.update(code:code,down:down) {event.type = .flagsChanged}
        event.flags=CGEventFlags(rawValue:bridgeModifiers.flags)
        event.setIntegerValueField(.eventSourceUserData, value: eventMarker)
        postBridgeEvent(event, release: !down)
    }
}
