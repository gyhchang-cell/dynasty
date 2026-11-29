// Actual app handler; no launch, tap, posted events, game process or preference writes.
var checks=0
func check(_ b:Bool,_ why:String){checks+=1;if !b{fatalError("FAIL "+why)}}
_ = NSApplication.shared
let front=NSWorkspace.shared.frontmostApplication?.processIdentifier
for version:String? in [nil,"1.20.1","1.20.3","1.21.3","1.21.4","26.1","26.2"] {
    let owner=MacroApp();owner.manualPID=front;owner.bridgeEnabled.state = .on;owner.sprint.state = .on
    owner.modernVersion=version;owner.bridgeConfigPID=front;owner.policy.enabled=false
    var sprintEdges:[Bool]=[],bridgeWrites=0
    owner.forceSprint.key={_,down in sprintEdges.append(down)}
    owner.telly.key={_,_ in bridgeWrites+=1};owner.telly.move={_,_ in bridgeWrites+=1};owner.telly.mouse={_ in bridgeWrites+=1}
    let now=ProcessInfo.processInfo.systemUptime
    let observation=SprintObservation(time:now,world:1,key:"key.keyboard.left.control",toggle:false,down:false,sprinting:false)
    owner.forceSprint.tick(observation,now:now,enabled:true,allowed:true,physicalDown:false)
    check(owner.forceSprint.ownedKey==59 && sprintEdges==[false,true],"test owns sprint before R")
    func event(_ down:Bool,_ repeatCount:Int64=0)->CGEvent {
        let e=CGEvent(keyboardEventSource:nil,virtualKey:15,keyDown:down)!
        e.flags=[];e.setIntegerValueField(.eventSourceUnixProcessID,value:0)
        e.setIntegerValueField(.keyboardEventAutorepeat,value:repeatCount);return e
    }
    check(owner.handle(.keyDown,event(true))==nil,"R recognized on \(version ?? "1.8.9")")
    check(owner.telly.held && owner.telly.phase == .preparing,"same controller preparation")
    check(owner.forceSprint.ownedKey==nil && sprintEdges==[false,true,false],"independent sprint hands key over once")
    check(owner.sprint.state == .on,"sprint switch preserved")
    check(owner.handle(.keyDown,event(true,1))==nil && owner.telly.held,"autorepeat cannot spawn another task")
    check(sprintEdges==[false,true,false],"repeat has no competing sprint writer")
    check(owner.handle(.keyUp,event(false))==nil && !owner.telly.held,"R release routed on modern and legacy")
    check(bridgeWrites==0,"no geometry means no movement or placement")
}
print("PASS \(checks) actual cross-version R entry/sprint handoff checks; no native posting/game")
