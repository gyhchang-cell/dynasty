import Foundation
import CoreGraphics
import ImageIO

func frame(_ path:String)->BedrockFrame {
    let source=CGImageSourceCreateWithURL(URL(fileURLWithPath:path) as CFURL,nil)!
    return BedrockFrame(CGImageSourceCreateImageAtIndex(source,0,nil)!)!
}
let sample=frame(CommandLine.arguments[1])
let bar=CGRect(x:149.0/600,y:336.0/375,width:301.0/600,height:35.0/375)
let hud=CGRect(x:4.0/600,y:3.0/375,width:38.0/600,height:15.0/375)
var p=BedrockProfile()
p.hud=BedrockPatch(rect:hud,pixels:sample.patch(hud));p.bar=bar
let base=sample.observation(p)
precondition(base?.selected==0 && base?.sword==false,"saved gameplay: first hotbar cell, empty hand")
let menu=frame(CommandLine.arguments[2])
precondition(menu.observation(p)==nil,"menu must preserve native clicks")
let tool=BedrockObservation(selected:0,slots:[.sword,.axe,.pick],target:.pick)
precondition(tool.sword && tool.switchTo==2)
precondition(BedrockObservation(selected:2,slots:tool.slots,target:.pick).switchTo==nil)
precondition(BedrockObservation(selected:0,slots:tool.slots,target:nil).switchTo==nil)
precondition(BedrockObservation(selected:0,slots:tool.slots,target:.shears).switchTo==nil)
print("PASS saved gameplay and non-game UI, selection and missing tools")
precondition(BedrockBlockNames.tool("红色床") == .sword)
precondition(BedrockBlockNames.tool(" Light Blue Wool ") == .shears)
precondition(BedrockBlockNames.tool("end_stone") == .pick)
precondition(BedrockBlockNames.tool("深色橡木木板") == .axe)
precondition(BedrockBlockNames.tool("沙砾") == .shovel)
precondition(BedrockBlockNames.tool("石头人") == nil)
precondition(BedrockBlockNames.tool("Player123") == nil)
precondition(BedrockBlockNames.tool("背包") == nil)
let namePatch=BedrockPatch(rect:hud,pixels:sample.patch(hud))
p.targets[BedrockTool.pick.rawValue]=[namePatch]
precondition(sample.observation(p,namedTarget:.axe)?.target==nil)
precondition(sample.observation(p,namedTarget:.pick)?.target == .pick)
print("PASS tool names, ambiguous overlays, wrong target rejection")
let leaf=CGRect(x:284.0/600,y:173.0/375,width:32.0/600,height:32.0/375)
let patch=sample.patch(leaf)
p.targets=[:];p.faces=[BedrockTool.shears.rawValue:[BedrockPatch(rect:leaf,pixels:patch)]]
precondition(sample.observation(p)?.target == .shears)
var occluded=patch
for row in 0..<8 {for i in row*48..<(row*48+24){occluded[i]=255}}
precondition(!BedrockFrame.faceMatches(occluded,patch))
let duplicate=p.faces?[BedrockTool.shears.rawValue];p.faces?[BedrockTool.pick.rawValue]=duplicate
precondition(sample.observation(p)?.target==nil)
print("PASS real reticle texture, partial occlusion and ambiguous block samples")

let nativeArguments = ["/android/qemu-system-aarch64", "-avd", "BujiTest", "-port", "5562"]
precondition(BedrockHost.windowTitle(arguments:nativeArguments) == "Android Emulator - BujiTest:5562")
precondition(BedrockHost.windowTitle(arguments:["qemu-system-aarch64","-avd","Other","-port","5562"]) == nil)
precondition(BedrockHost.windowTitle(arguments:["qemu-system-aarch64","-avd","BujiTest","-port","5554"]) == nil)
precondition(BedrockHost.windowTitle(arguments:["scrcpy","--window-title","网易基岩版 · 静音键鼠","--mouse=uhid","--keyboard=uhid"]) != nil)
precondition(!menu.hasClassicGameplayHUD())
precondition(sample.hasClassicGameplayHUD(), "scrcpy gameplay without calibration")
if CommandLine.arguments.count > 3 {
    let native = frame(CommandLine.arguments[3])
    precondition(native.hasClassicGameplayHUD(), "native emulator empty hand without calibration")
}
for path in CommandLine.arguments.dropFirst(4) {
    precondition(!frame(path).hasClassicGameplayHUD(), "incomplete HUD must pass native input")
}
print("PASS BujiTest identity and classic gameplay detection")

let activity = "abc123 com.netease.x19/com.mojang.minecraftpe.MainActivity"
let focus = "displayId=0, name='" + activity + "'\n"
precondition(BedrockGuest(inputStatus:focus+"Current Window with Pointer Capture: "+activity) == .gameplay)
precondition(BedrockGuest(inputStatus:focus+"Current Window with Pointer Capture: None") == .menu)
precondition(BedrockGuest(inputStatus:"displayId=0, name='Settings'\nCurrent Window with Pointer Capture: "+activity) == .other)
precondition(BedrockGuest(inputStatus:"") == .other)
print("PASS guest focus, pause menu, capture change and empty output")
