import AppKit
import ScreenCaptureKit
import Vision

final class BedrockCanvas: NSView {
    let picture:NSImage
    let action:(CGRect)->Void
    var start=CGPoint.zero, box=CGRect.zero
    override var isFlipped:Bool {true}
    init(image:CGImage, size:NSSize, action:@escaping (CGRect)->Void) {
        picture=NSImage(cgImage:image,size:size);self.action=action
        super.init(frame:CGRect(origin:.zero,size:size))
    }
    required init?(coder:NSCoder){nil}
    override func draw(_ dirtyRect:NSRect) {
        picture.draw(in:bounds,from:.zero,operation:.copy,fraction:1,respectFlipped:true,hints:nil)
        NSColor.systemYellow.setStroke(); NSBezierPath(rect:box).stroke()
    }
    override func mouseDown(with event:NSEvent){start=convert(event.locationInWindow,from:nil);box = .zero}
    override func mouseDragged(with event:NSEvent){
        let end=convert(event.locationInWindow,from:nil)
        box=CGRect(x:min(start.x,end.x),y:min(start.y,end.y),width:abs(start.x-end.x),height:abs(start.y-end.y)).intersection(bounds)
        needsDisplay=true
    }
    override func mouseUp(with event:NSEvent){
        mouseDragged(with:event)
        guard !box.isNull else{return}
        action(CGRect(x:box.minX/bounds.width,y:box.minY/bounds.height,width:box.width/bounds.width,height:box.height/bounds.height))
    }
}

final class BedrockControls:NSObject {
    weak var owner:MacroApp?
    let menu=NSMenu()
    private var profile = BedrockProfile()
    private var profileKey = ""
    private var targetTitle: String?
    private var windowBounds = CGRect.zero
    private enum Scene: Equatable {
        case gameplay
        case inventoryReadout(BedrockObservation)
    }
    var click=false, mining=false
    private var held=false,swallowed=false
    private var hotkeys=Set<Int>()
    private var timer:Timer?, busy=false, calibration=false
    private var prior:Scene?, confirmed:Scene?
    private var sampleTime = -Double.infinity,lastRequest = -Double.infinity,nextClick=0.0
    private var pid:pid_t?, lastSlot:Int?, issuedAt=0.0, editor:NSWindow?
    private var filter:SCContentFilter?,windowID:CGWindowID?,filterTime=0.0
    private var cachedApp:NSRunningApplication?
    private var focusObserver:NSObjectProtocol?
    private var epoch=0
    private var timerPeriod=0.0
    private let status=NSMenuItem(title:"等待游戏画面",action:nil,keyEquivalent:"")
    private let clickItem=NSMenuItem(title:"左键连点   `",action:nil,keyEquivalent:"")
    private let mineItem=NSMenuItem(title:"自动工具",action:nil,keyEquivalent:"")
    var now:Double {ProcessInfo.processInfo.systemUptime}
    private(set) var hosts: [pid_t:String] = [:]
    private var selectedHost: pid_t?
    private var adb: URL?
    private var diagnosticSample: (pid: pid_t, state: BedrockGuest, time: Double)?
    private var guest: BedrockGuest?
    private var guestAt = -Double.infinity
    private var queriedAt = -Double.infinity
    private var query: Process?
    private var sprintPID: pid_t?
    private var forwardHeld = false
    private var forwardGap = false
    private var sprintSequence = 0
    private var controlDown = false
    private var clickUp: (() -> Void)?

    func discover(_ apps: [NSRunningApplication]) {
        var found = [pid_t:String]()
        for app in apps {
            let name = app.executableURL?.lastPathComponent ?? app.localizedName ?? ""
            guard ["qemu-system-aarch64", "scrcpy"].contains(name),
                  let args = ProcessArguments.read(pid:app.processIdentifier),
                  let title = BedrockHost.windowTitle(arguments:args) else { continue }
            found[app.processIdentifier] = title
            if title.hasPrefix("Android Emulator"), let executable = args.first {
                var root = URL(fileURLWithPath:executable)
                for _ in 0..<4 { root.deleteLastPathComponent() }
                let candidate = root.appendingPathComponent("platform-tools/adb")
                adb = FileManager.default.isExecutableFile(atPath:candidate.path) ? candidate : nil
            }
        }
        hosts = found
        if let selectedHost, found[selectedHost] == nil { self.selectedHost = nil }
        if let target = dashboardPID, NSWorkspace.shared.frontmostApplication?.processIdentifier != target {
            pollGuest(target)
        }
        update()
    }
    var dashboardPID: pid_t? {
        if let manual = owner?.manualPID { return hosts[manual] == nil ? nil : manual }
        if let front = NSWorkspace.shared.frontmostApplication?.processIdentifier, hosts[front] != nil { return front }
        if owner?.isTargetFront() == true { return nil }
        return selectedHost ?? (owner?.targetPIDs.isEmpty == true ? hosts.keys.sorted().first : nil)
    }
    var connectionText: String {
        guard let target = dashboardPID, let title = hosts[target] else { return "等待模拟器" }
        if title.hasPrefix("Android Emulator"), adb != nil {
            guard let sample = diagnosticSample, sample.pid == target, now-sample.time < 4 else { return "已识别模拟器 · 等待游戏状态" }
            switch sample.state {
            case .gameplay: return "已连接 · 游戏中"
            case .menu: return "已连接 · 游戏菜单"
            case .other: return "已连接模拟器 · 等待网易游戏"
            }
        }
        return confirmed == nil ? "已识别窗口 · 等待游戏画面" : "已连接 · 游戏中"
    }
    private var usesGuest: Bool { targetTitle?.hasPrefix("Android Emulator") == true && adb != nil }
    private var gameplay: Bool {
        usesGuest ? (guest == .gameplay && now-guestAt < 0.35) : (confirmed != nil && now-sampleTime < 0.20)
    }
    private func pollGuest(_ active: pid_t) {
        guard hosts[active]?.hasPrefix("Android Emulator") == true, let adb, query == nil, now-queriedAt >= 0.12 else { return }
        let task = Process(), pipe = Pipe()
        task.executableURL = adb
        task.arguments = ["-s","emulator-5562","shell","dumpsys input | awk '/^  FocusedWindows:/{getline;print} /Current Window with Pointer Capture:/{print}'"]
        task.standardOutput = pipe
        task.standardError = FileHandle.nullDevice
        let started = now
        queriedAt = started
        query = task
        task.terminationHandler = { [weak self] process in
            let data = pipe.fileHandleForReading.readDataToEndOfFile()
            DispatchQueue.main.async {
                guard let self, self.query === process else { return }
                self.query = nil
                guard self.hosts[active] != nil, process.terminationStatus == 0,
                      self.now-started < 0.35, let output = String(data:data,encoding:.utf8) else { return }
                let state = BedrockGuest(inputStatus:output)
                self.diagnosticSample = (active,state,started)
                guard self.pid == active, self.front() == active else { return }
                self.guest = state
                self.guestAt = started
                if self.guest != .gameplay { self.forwardHeld = false; self.held = false; self.releaseOwnedInputs() }
                self.status.title = self.connectionText
            }
        }
        do { try task.run() } catch { query = nil; return }
        DispatchQueue.main.asyncAfter(deadline:.now()+0.7) {
            if task.isRunning { task.terminate() }
        }
    }
    private func pointerInside(_ point: CGPoint, pid: pid_t) -> Bool {
        guard usesGuest else { return windowBounds.contains(point) }
        let rows = CGWindowListCopyWindowInfo([.optionOnScreenOnly,.excludeDesktopElements],kCGNullWindowID) as? [[String:Any]] ?? []
        for row in rows where row[kCGWindowOwnerPID as String] as? Int32 == pid && row[kCGWindowLayer as String] as? Int == 0 {
            guard let bounds = row[kCGWindowBounds as String] as? NSDictionary,
                  let rect = CGRect(dictionaryRepresentation:bounds),
                  rect.contains(point) else { continue }
            let title = row[kCGWindowName as String] as? String ?? ""
            return (title.isEmpty || title == targetTitle) && rect.width > 200 && rect.height > 160 && point.y > rect.minY + 26
        }
        return false
    }
    private func postForward(_ target: pid_t, down: Bool) {
        guard let event = CGEvent(keyboardEventSource:owner?.source,virtualKey:13,keyDown:down) else { return }
        event.flags = []
        event.setIntegerValueField(.eventSourceUserData,value:eventMarker)
        event.postToPid(target)
    }
    private func canResumeForward(_ target: pid_t) -> Bool {
        forwardHeld && front() == target && gameplay && owner?.sessionSuspended == false
    }
    // The first W is the player's own event. Add exactly one gap and let
    // the player's physical key-up end the second press.
    private func doubleTapForward(_ target: pid_t, starting: Bool) {
        sprintSequence += 1
        let sequence = sprintSequence
        if !starting {
            if forwardGap && canResumeForward(target) { postForward(target,down:true) }
            forwardGap = false
            return
        }
        DispatchQueue.main.asyncAfter(deadline:.now()+0.055) { [weak self] in
            guard let self, self.sprintSequence == sequence, self.canResumeForward(target) else { return }
            self.postForward(target,down:false)
            self.forwardGap = true
            DispatchQueue.main.asyncAfter(deadline:.now()+0.070) { [weak self] in
                guard let self, self.sprintSequence == sequence else { return }
                self.forwardGap = false
                if self.canResumeForward(target) { self.postForward(target,down:true) }
            }
        }
    }
    private func sendSprint(_ target: pid_t, down: Bool) {
        if hosts[target]?.hasPrefix("Android Emulator") == true {
            doubleTapForward(target,starting:down)
            return
        }
        guard let event = CGEvent(keyboardEventSource:owner?.source,virtualKey:59,keyDown:down) else { return }
        event.type = .flagsChanged
        event.flags = down ? [.maskControl, CGEventFlags(rawValue:1)] : []
        event.setIntegerValueField(.eventSourceUserData,value:eventMarker)
        event.postToPid(target)
    }
    private func releaseOwnedInputs() {
        clickUp?()
        clickUp = nil
        if let target = sprintPID { sendSprint(target,down:false); sprintPID = nil }
    }
    func physicalLeftReleased() {
        guard held else { return }
        held = false
        lastSlot = nil
        clickUp?()
        clickUp = nil
        // The matching Quartz up still belongs to the original press.
        update()
    }
    func sprintChanged() {
        if owner?.sprint.state != .on { releaseOwnedInputs() }
        update()
    }
    func install(_ app:MacroApp,in parent:NSMenu){
        owner=app
        focusObserver=NSWorkspace.shared.notificationCenter.addObserver(forName:NSWorkspace.didActivateApplicationNotification,object:nil,queue:.main){[weak self] _ in
            self?.guestAt = -.infinity;self?.cancel();self?.forwardHeld=false;self?.filter=nil;self?.cachedApp=nil;self?.swallowed=false;self?.update()
        }
        let entry=NSMenuItem(title:"网易基岩版",action:nil,keyEquivalent:"");entry.submenu=menu;parent.addItem(entry)
        for (item,selector) in [(clickItem,#selector(toggleClick)),(mineItem,#selector(toggleMine))] {
            item.target=self;item.action=selector;menu.addItem(item)
        }
        menu.addItem(.separator());menu.addItem(status)
        let edit=menu.addItem(withTitle:"校准画面（3 秒后取样）",action:#selector(calibrate),keyEquivalent:"");edit.target=self
    }
    func cancel(){releaseOwnedInputs();epoch+=1;held=false;confirmed=nil;prior=nil;lastSlot=nil;sampleTime = -.infinity}
    func stop(){click=false;mining=false;calibration=false;cancel();update()}
    private func update(){
        clickItem.title = "左键连点   " + (owner?.hotkeyTitle() ?? "`")
        clickItem.state=click ? .on:.off;mineItem.state=mining ? .on:.off
        let period=(click || mining || !hosts.isEmpty) ? (held && swallowed ? 0.006:0.08):0
        guard timerPeriod != period else{return};timerPeriod=period
        timer?.invalidate();timer=nil
        if period>0 {
            timer=Timer.scheduledTimer(withTimeInterval:period,repeats:true){[weak self] _ in self?.tick()}
        }
    }
    @objc func toggleClick(){cancel();click.toggle();update();owner?.updateUI()}
    @objc func toggleMine(){
        guard let owner else { return }
        owner.autoToolEnabled.state = mining ? .off : .on
        owner.inventorySettingsChanged()
    }
    func setMining(_ enabled: Bool) {
        guard mining != enabled else { return }
        cancel()
        mining = enabled
        update()
    }
    func front()->pid_t? {
        guard let app=NSWorkspace.shared.frontmostApplication else{return nil}
        if cachedApp != app {
            cachedApp = app
            targetTitle = ProcessArguments.read(pid:app.processIdentifier).flatMap(BedrockHost.windowTitle)
            if let title = targetTitle {
                selectedHost = app.processIdentifier
                let key = title.hasPrefix("Android Emulator") ? "bedrock.visual.bujitest" : "bedrock.visual.v1"
                if profileKey != key {
                    profileKey = key
                    profile = UserDefaults.standard.data(forKey:key).flatMap { try? JSONDecoder().decode(BedrockProfile.self,from:$0) } ?? BedrockProfile()
                }
            }
        }
        if let manual = owner?.manualPID, manual != app.processIdentifier { return nil }
        return targetTitle == nil ? nil : app.processIdentifier
    }
    // nil delegates to Java handling; true consumes the event, false passes it unchanged.
    func handle(_ type:CGEventType,_ event:CGEvent)->Bool? {
        let code=Int(event.getIntegerValueField(.keyboardEventKeycode))
        if type == .keyUp,hotkeys.remove(code) != nil{return true}
        if owner?.sprintShortcutDown(type,event) == false, controlDown {
            controlDown = false
            return true
        }
        guard let active=front() else {if held || sprintPID != nil {cancel()};swallowed=false;return nil}
        if pid != active {cancel();pid=active;guestAt = -.infinity;filter=nil}
        if owner?.sprintShortcutDown(type,event) == true,
           event.flags.intersection([.maskCommand,.maskAlternate]).isEmpty, gameplay, let owner {
            if !controlDown, event.getIntegerValueField(.keyboardEventAutorepeat) == 0 {
                controlDown = true
                owner.sprint.state = owner.sprint.state == .on ? .off : .on
                owner.sprintChanged()
            }
            return true
        }
        if code == 13 {
            if type == .keyDown && event.getIntegerValueField(.keyboardEventAutorepeat) == 0 { forwardHeld = gameplay }
            if type == .keyUp { forwardHeld = false }
        }
        if type == .keyUp, code == 13, let target = sprintPID {
            sendSprint(target,down:false); sprintPID = nil
        }
        if type == .keyDown {
            if hotkeys.contains(code){return true}
            if ![0,1,2,13,49].contains(code) && code != Int(owner?.boundHotkey ?? 50) {cancel()}
            if code==Int(owner?.boundHotkey ?? 50),event.flags.intersection([.maskCommand,.maskControl,.maskAlternate,.maskShift]).isEmpty {
                if event.getIntegerValueField(.keyboardEventAutorepeat)==0 {
                    hotkeys.insert(code);toggleClick()
                };return true
            }
        }
        if type == .leftMouseUp {clickUp?();clickUp=nil;let consumed=swallowed;held=false;lastSlot=nil;swallowed=false;update();return consumed}
        if type == .leftMouseDragged {
            // The guest receives paired clicks. Preserve relative camera motion while the physical button stays down.
            if swallowed { event.type = .mouseMoved }
            return false
        }
        if type == .leftMouseDown {
            held=false;swallowed=false;lastSlot=nil
            guard gameplay, pointerInside(event.location,pid:active) else{return false}
            guard event.flags.intersection([.maskCommand,.maskAlternate]).isEmpty else{return false}
            held=click || mining
            swallowed=click
            if swallowed {nextClick=0;update();tick()}
            return swallowed
        }
        if type == .rightMouseDown || type == .scrollWheel {cancel()}
        return false
    }
    private func tick(){
        guard let active=front(), owner?.sessionSuspended != true else {
            if held || sprintPID != nil || confirmed != nil || prior != nil {cancel();update()}
            return
        }
        if active != pid {cancel();pid=active;guest=nil;guestAt = -.infinity;filter=nil}
        pollGuest(active)
        let needsVision = !usesGuest || (mining && !click && profile.bar != nil && profile.hud != nil)
        if needsVision && now-lastRequest>=0.070 && !busy {capture(active,editing:false)}
        let ready = gameplay && owner?.tap.map { CGEvent.tapIsEnabled(tap:$0) } == true
        let walking = usesGuest ? forwardHeld : CGEventSource.keyState(.hidSystemState,key:13)
        let sprintWanted = ready && owner?.sprint.state == .on && walking
        if sprintWanted && sprintPID == nil { sendSprint(active,down:true); sprintPID = active }
        if !sprintWanted, let target = sprintPID { sendSprint(target,down:false); sprintPID = nil }
        guard held, ready else{held=false;update();return}
        if click && swallowed && now>=nextClick {
            let lower=max(1,min(20,owner?.cpsMin ?? 15)),upper=max(lower,min(20,owner?.cpsMax ?? 18))
            nextClick=now+1/Double.random(in:lower...upper)
            guard clickUp == nil, let point = CGEvent(source:nil)?.location,
                  let down = CGEvent(mouseEventSource:owner?.source,mouseType:.leftMouseDown,mouseCursorPosition:point,mouseButton:.left),
                  let up = CGEvent(mouseEventSource:owner?.source,mouseType:.leftMouseUp,mouseCursorPosition:point,mouseButton:.left) else { return }
            for e in [down,up] {
                e.setIntegerValueField(.eventSourceUserData,value:eventMarker)
                e.setIntegerValueField(.mouseEventClickState,value:1)
                e.flags=[]
            }
            let nativeWindow = usesGuest
            if nativeWindow {
                guard pointerInside(point,pid:active), front() == active else { held=false;update();return }
                down.post(tap:.cgSessionEventTap)
            } else { down.postToPid(active) }
            var released = false
            let release = {
                guard !released else { return }
                released = true
                if nativeWindow && NSWorkspace.shared.frontmostApplication?.processIdentifier == active {
                    up.post(tap:.cgSessionEventTap)
                } else { up.postToPid(active) }
            }
            clickUp = release
            DispatchQueue.main.asyncAfter(deadline:.now()+0.018) { [weak self] in
                guard !released else { return }
                release()
                self?.clickUp = nil
            }
        } else if !click && mining, now-sampleTime < 0.20, case let .inventoryReadout(readout)? = confirmed {
            guard let slot=readout.switchTo else{lastSlot=nil;return}
            guard now-issuedAt > (lastSlot == slot ? 0.40 : 0.12) else{return}
            lastSlot=slot;issuedAt=now
            let keys:[CGKeyCode]=[18,19,20,21,23,22,26,28,25]
            for down in [true,false] {
                let e=CGEvent(keyboardEventSource:owner?.source,virtualKey:keys[slot],keyDown:down)
                e?.flags=[];e?.setIntegerValueField(.eventSourceUserData,value:eventMarker);e?.postToPid(active)
            }
        }
    }
    private func readTarget(_ image:CGImage,area:CGRect) async -> BedrockTool? {
        await Task.detached(priority:.utility) {
            let pixels=CGRect(x:area.minX*Double(image.width),y:area.minY*Double(image.height),width:area.width*Double(image.width),height:area.height*Double(image.height))
            guard let region=image.cropping(to:pixels.integral) else{return nil}
            let request=VNRecognizeTextRequest()
            request.recognitionLanguages=["zh-Hans","en-US"];request.usesLanguageCorrection=false
            do {try VNImageRequestHandler(cgImage:region).perform([request])}catch{return nil}
            let lines=(request.results ?? []).compactMap{$0.topCandidates(1).first}
            guard lines.count==1,lines[0].confidence>=0.80 else{return nil}
            return BedrockBlockNames.tool(lines[0].string)
        }.value
    }
    @objc func calibrate(){
        guard !calibration else{return};calibration=true;cancel();status.title="请切回游戏，3 秒后取样"
        DispatchQueue.main.asyncAfter(deadline:.now()+3){[weak self] in
            guard let self,self.calibration else{return}
            guard let pid=self.front() else{self.calibration=false;self.status.title="取样时请让网易基岩窗口位于前台";return}
            self.capture(pid,editing:true)
        }
    }
    private func capture(_ active:pid_t,editing:Bool) {
        if !editing && calibration{return}
        guard #available(macOS 14.0,*),CGPreflightScreenCaptureAccess() else {
            calibration=false;status.title="画面识别需要 macOS 14 和屏幕录制权限";lastRequest=now;return
        }
        let generation=epoch
        busy=true;lastRequest=now
        let started=now
        Task { @MainActor in
            defer{busy=false;if editing{calibration=false}}
            do {
                if filter==nil || now-filterTime>0.8 || editing {
                    let content=try await SCShareableContent.excludingDesktopWindows(true,onScreenWindowsOnly:true)
                    guard let w=content.windows.first(where:{$0.owningApplication?.processID==active && $0.title==targetTitle && $0.windowLayer==0}) else{filter=nil;cancel();return}
                    if w.windowID != windowID {prior=nil;confirmed=nil;held=false}
                    windowBounds = w.frame.insetBy(dx:1,dy:1)
                    windowBounds.origin.y += 26; windowBounds.size.height -= 26
                    windowID=w.windowID;filter=SCContentFilter(desktopIndependentWindow:w);filterTime=now
                }
                guard let filter else{return}
                let config=SCStreamConfiguration()
                config.width=960;config.height=max(1,Int(960*filter.contentRect.height/max(1,filter.contentRect.width)))
                config.showsCursor=false;config.ignoreShadowsSingleWindow=true
                let img=try await SCScreenshotManager.captureImage(contentFilter:filter,configuration:config)
                guard generation==epoch, front()==active else{return}
                guard let frame=BedrockFrame(img) else{cancel();return}
                if editing {edit(img,frame);return}
                guard now-started<0.18 else{prior=nil;confirmed=nil;return}
                var named:BedrockTool?
                if held && mining && !click,let area=profile.targetNameArea {named=await readTarget(img,area:area)}
                guard generation==epoch,front()==active,now-started<0.18 else{return}
                let observation: Scene?
                if click || profile.bar == nil {
                    let inGame = frame.hasClassicGameplayHUD() || frame.observation(profile) != nil
                    observation = inGame ? .gameplay : nil
                } else {
                    observation = frame.observation(profile,namedTarget:named).map(Scene.inventoryReadout) ?? (frame.hasClassicGameplayHUD() ? .gameplay : nil)
                }
                confirmed=observation==prior ? observation:nil;prior=observation;sampleTime=started
                // A changed mining target needs two matching frames while the native hold continues.
                if observation==nil {held=false}
                status.title=confirmed==nil ? "等待游戏画面":"游戏画面已识别"
            } catch {filter=nil;cancel();status.title="投屏画面暂时不可读"}
        }
    }
    private func edit(_ img:CGImage,_ frame:BedrockFrame){
        let size=CGSize(width:800,height:800*Double(img.height)/Double(img.width))
        let panel=NSWindow(contentRect:CGRect(x:0,y:0,width:size.width,height:size.height+48),styleMask:[.titled,.closable],backing:.buffered,defer:false)
        panel.isReleasedWhenClosed=false;panel.title="网易基岩校准"
        let picker=NSPopUpButton(frame:CGRect(x:8,y:size.height+8,width:240,height:30))
        picker.addItems(withTitles:["框选游戏内 HUD 图标","框选完整九格快捷栏"]+BedrockTool.allCases.map{"点击快捷栏中的"+$0.rawValue}+BedrockTool.allCases.map{"框选方块名称 → "+$0.rawValue})
        picker.addItem(withTitle:"框选准星目标名称（中英文）")
        picker.addItems(withTitles:BedrockTool.allCases.map{"框选准星周围方块纹理 → "+$0.rawValue})
        let label=NSTextField(labelWithString:"选择项目，在取样画面上框选。");label.frame=CGRect(x:260,y:size.height+10,width:530,height:24)
        let canvas=BedrockCanvas(image:img,size:size){[weak self] rect in
            guard let self else{return};let choice=picker.indexOfSelectedItem
            let kinds=BedrockTool.allCases
            if choice==1 {
                let aspect=rect.width*size.width/max(0.001,rect.height*size.height)
                guard (7...11).contains(aspect) else{label.stringValue="请从第一格左上框到第九格右下";return}
                self.profile.bar=rect
            } else if (2..<(2+kinds.count)).contains(choice) {
                guard let bar=self.profile.bar,bar.contains(CGPoint(x:rect.midX,y:rect.midY)) else{label.stringValue="请先框选九格，再点击工具所在格";return}
                let i=min(8,Int((rect.midX-bar.minX)/bar.width*9)),tool=kinds[choice-2].rawValue
                let pixels=frame.icon(bar,i)
                guard BedrockFrame.textured(pixels) else{label.stringValue="工具图标不清晰";return}
                self.profile.items[tool]=Array(((self.profile.items[tool] ?? [])+[pixels]).suffix(16))
            } else if choice==2+2*kinds.count {
                guard rect.width*size.width>=12,rect.height*size.height>=6 else{label.stringValue="请框选显示准星所指方块名称的一行";return}
                self.profile.targetNameArea=rect
            } else if choice>2+2*kinds.count {
                let w=rect.width*size.width,h=rect.height*size.height
                let pixels=frame.patch(rect)
                guard (12...100).contains(w),(12...100).contains(h), (0.6...1.65).contains(w/h),
                      abs(rect.midX-0.5)<0.012,(0.48...0.56).contains(rect.midY),
                      BedrockFrame.textured(pixels) else{label.stringValue="以准星为中心框选一小片清晰的方块表面";return}
                let key=kinds[choice-3-2*kinds.count].rawValue
                var faces=self.profile.faces ?? [:]
                faces[key]=Array(((faces[key] ?? [])+[BedrockPatch(rect:rect,pixels:pixels)]).suffix(24))
                self.profile.faces=faces;self.profile.targetNameArea=nil
            } else {
                let pixels=frame.patch(rect)
                guard rect.width*size.width>=6, rect.height*size.height>=5,BedrockFrame.textured(pixels) else{label.stringValue="请框选有清晰细节的图标或完整名称";return}
                let sample=BedrockPatch(rect:rect,pixels:pixels)
                if choice==0 {self.profile.hud=sample}
                else {let key=kinds[choice-2-kinds.count].rawValue;self.profile.targets[key]=Array(((self.profile.targets[key] ?? [])+[sample]).suffix(32))}
            }
            if let data=try? JSONEncoder().encode(self.profile){UserDefaults.standard.set(data,forKey:self.profileKey)}
            self.cancel();label.stringValue="已保存 · "+(picker.titleOfSelectedItem ?? "")
        }
        panel.contentView?.addSubview(canvas);panel.contentView?.addSubview(picker);panel.contentView?.addSubview(label)
        editor?.close();editor=panel;panel.center();NSApp.activate(ignoringOtherApps:true);panel.makeKeyAndOrderFront(nil)
    }
}
