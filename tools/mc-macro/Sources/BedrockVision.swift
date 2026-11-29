import Foundation
import CoreGraphics

enum BedrockHost {
    static func windowTitle(arguments: [String]) -> String? {
        guard let executable = arguments.first else { return nil }
        func value(_ option: String) -> String? {
            guard let index = arguments.firstIndex(of: option), index + 1 < arguments.count else { return nil }
            return arguments[index + 1]
        }
        switch URL(fileURLWithPath: executable).lastPathComponent {
        case "qemu-system-aarch64":
            guard value("-avd") == "BujiTest", value("-port") == "5562" else { return nil }
            return "Android Emulator - BujiTest:5562"
        case "scrcpy":
            let title = "网易基岩版 · 静音键鼠"
            guard value("--window-title") == title, arguments.contains("--mouse=uhid"),
                  arguments.contains("--keyboard=uhid") else { return nil }
            return title
        default:
            return nil
        }
    }
}

enum BedrockGuest: Equatable {
    case gameplay, menu, other

    init(inputStatus: String) {
        let lines = inputStatus.components(separatedBy: .newlines).map { $0.trimmingCharacters(in: .whitespaces) }
        let activity = " com.netease.x19/com.mojang.minecraftpe.MainActivity"
        guard lines.contains(where: { $0.hasPrefix("displayId=0, name=") && $0.contains(activity) }) else {
            self = .other
            return
        }
        self = lines.contains(where: { $0.hasPrefix("Current Window with Pointer Capture:") && $0.contains(activity) }) ? .gameplay : .menu
    }
}

enum BedrockTool: String, CaseIterable, Codable {
    case sword = "剑", pick = "镐", axe = "斧", shears = "剪刀", shovel = "锹"
}

struct BedrockPatch: Codable {
    let rect: CGRect
    let pixels: [UInt8]
}

struct BedrockProfile: Codable {
    var hud: BedrockPatch?
    var targetNameArea: CGRect?
    var bar: CGRect?
    var items: [String: [[UInt8]]] = [:]
    var faces: [String: [BedrockPatch]]?
    var targets: [String: [BedrockPatch]] = [:]
}

struct BedrockObservation: Equatable {
    let selected: Int
    let slots: [BedrockTool?]
    let target: BedrockTool?
    var sword: Bool { slots.indices.contains(selected) && slots[selected] == .sword }
    var switchTo: Int? {
        guard let target, slots.indices.contains(selected), slots[selected] != target else {return nil}
        return slots.firstIndex(of:target)
    }
}

// Coordinates use the captured window's top left. Reduce to RGB before comparing
// so screen scale and bitmap pixel format never enter the stored calibration.
struct BedrockFrame {
    let width: Int, height: Int
    let bytes: [UInt8]
    init?(_ image: CGImage) {
        width=image.width; height=image.height
        guard (100...1600).contains(width), (60...1600).contains(height) else {return nil}
        var storage=[UInt8](repeating:0,count:width*height*4)
        let w=width,h=height
        let ok=storage.withUnsafeMutableBytes { ptr -> Bool in
            guard let ctx=CGContext(data:ptr.baseAddress,width:w,height:h,bitsPerComponent:8,bytesPerRow:w*4,space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.noneSkipLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue) else {return false}
            ctx.draw(image,in:CGRect(x:0,y:0,width:w,height:h));return true
        }
        guard ok else {return nil}; bytes=storage
    }
    // The menu and inventory may show item slots. Require both the centered
    // crosshair and all ten rails of the in-world nine-slot bar.
    func hasClassicGameplayHUD() -> Bool {
        func light(_ x: Int, _ y: Int) -> Int {
            let i = (y * width + x) * 4
            return min(Int(bytes[i]), Int(bytes[i + 1]), Int(bytes[i + 2]))
        }
        let radius = max(2, width / 180)
        var crosshair = false
        for y in (height * 47 / 100)...(height * 56 / 100) {
            for x in (width / 2 - 2)...(width / 2 + 2) {
                let arms = [light(x-radius,y), light(x+radius,y), light(x,y-radius), light(x,y+radius)]
                let corners = [light(x-radius,y-radius), light(x+radius,y-radius),
                               light(x-radius,y+radius), light(x+radius,y+radius)]
                let bright = arms.filter { $0 >= 145 }.count >= 3 && corners.filter { $0 < 125 }.count >= 3
                let dark = arms.filter { $0 < 100 }.count >= 3 && corners.filter { $0 >= 150 }.count >= 3
                if bright || dark {
                    crosshair = true
                    break
                }
            }
            if crosshair { break }
        }
        guard crosshair else { return false }
        func rail(_ x: Int, _ y: Int) -> Bool {
            let i = (y * width + x) * 4
            let r = Int(bytes[i]), g = Int(bytes[i+1]), b = Int(bytes[i+2])
            return min(r,g,b) >= 74 && max(r,g,b) - min(r,g,b) < 28
        }
        let row = height * 95 / 100, other = height * 93 / 100
        var centers = [Int](), start: Int?
        for x in (width / 12)..<(width * 11 / 12) {
            if rail(x,row) && rail(x,other) {
                if start == nil { start = x }
            } else if let first = start {
                if x-first <= max(4,width/49) { centers.append((first+x-1)/2) }
                start = nil
            }
        }
        for first in centers where first < width * 39 / 100 {
            let step = (Double(width)/2 - Double(first))/4.5
            let tolerance = max(2,Int(step * 0.13))
            if (1...9).allSatisfy({ index in
                let expected = first + Int((Double(index)*step).rounded())
                return centers.contains { abs($0-expected) <= tolerance }
            }) { return true }
        }
        return false
    }
    func patch(_ rect:CGRect)->[UInt8] {
        guard !rect.isEmpty, rect.minX>=0,rect.minY>=0,rect.maxX<=1.00001,rect.maxY<=1.00001 else {return []}
        var out=[UInt8]();out.reserveCapacity(768)
        for y in 0..<16 {for x in 0..<16 {
            let cx=min(width-1,Int((rect.minX+(Double(x)+0.5)*rect.width/16)*Double(width)))
            let cy=min(height-1,Int((rect.minY+(Double(y)+0.5)*rect.height/16)*Double(height)))
            let index=(cy*width+cx)*4;out.append(contentsOf:bytes[index..<index+3])
        }}
        return out
    }
    static func distance(_ a:[UInt8],_ b:[UInt8])->Double {
        guard a.count==768,b.count==768 else {return .infinity}
        return Double(zip(a,b).reduce(0){$0+abs(Int($1.0)-Int($1.1))})/768
    }
    static func textured(_ a:[UInt8])->Bool {
        guard a.count==768 else {return false}
        let mean=Double(a.reduce(0){$0+Int($1)})/768
        return a.reduce(0.0){$0+abs(Double($1)-mean)}/768 > 14
    }
    static func slot(_ bar:CGRect,_ i:Int)->CGRect {
        let w=bar.width/9
        return CGRect(x:bar.minX+Double(i)*w,y:bar.minY,width:w,height:bar.height)
    }
    func icon(_ bar:CGRect,_ i:Int)->[UInt8] {
        let s=Self.slot(bar,i)
        return patch(s.insetBy(dx:s.width*0.16,dy:s.height*0.16))
    }
    // Each quarter of a learned face must match. A player crossing just one side
    // of the reticle should invalidate the target even if the background stays put.
    static func faceMatches(_ live:[UInt8],_ saved:[UInt8])->Bool {
        guard textured(saved),live.count==768 else{return false}
        for y in [0,8] {for x in [0,8] {
            var error=0
            for row in y..<(y+8) {for index in (row*16+x)*3..<(row*16+x+8)*3 {
                error+=abs(Int(live[index])-Int(saved[index]))
            }}
            if error>12*192 {return false}
        }}
        return true
    }
    func observation(_ p:BedrockProfile, namedTarget:BedrockTool?=nil)->BedrockObservation? {
        guard let hud=p.hud, let bar=p.bar,Self.distance(patch(hud.rect),hud.pixels)<15 else {return nil}
        var borders=[Double](), slots=[BedrockTool?]()
        for i in 0..<9 {
            let s=Self.slot(bar,i), edge=patch(s)
            guard edge.count==768 else{return nil}
            var sum=0
            for j in 2..<14 {for k in [j,15*16+j,j*16,j*16+15] {sum+=Int(edge[k*3])+Int(edge[k*3+1])+Int(edge[k*3+2])}}
            borders.append(Double(sum)/144)
            let item=icon(bar,i)
            let ranked=BedrockTool.allCases.map { tool in (tool,(p.items[tool.rawValue] ?? []).map{Self.distance(item,$0)}.min() ?? .infinity) }.sorted{$0.1<$1.1}
            slots.append(ranked[0].1<20 && ranked[1].1-ranked[0].1>5 ? ranked[0].0:nil)
        }
        let order=borders.indices.sorted{borders[$0]>borders[$1]}
        guard borders[order[0]]>92,borders[order[0]]-borders[order[1]]>18 else{return nil}
        let matches=BedrockTool.allCases.filter { tool in
            (p.targets[tool.rawValue] ?? []).contains{Self.distance(patch($0.rect),$0.pixels)<11}
        }
        let faces=BedrockTool.allCases.filter { tool in
            p.targetNameArea == nil && (p.faces?[tool.rawValue] ?? []).contains{Self.faceMatches(patch($0.rect),$0.pixels)}
        }
        let candidates=Set(matches+faces+[namedTarget].compactMap{$0})
        return BedrockObservation(selected:order[0],slots:slots,target:candidates.count==1 ? candidates.first:nil)
    }
}

enum BedrockBlockNames {
    private static let names:[String:BedrockTool] = {
        var result=[String:BedrockTool]()
        func add(_ tool:BedrockTool,_ text:String){for word in text.components(separatedBy:"|"){result[word]=tool}}
        add(.pick,"stone|cobblestone|end stone|obsidian|crying obsidian|sandstone|smooth sandstone|terracotta|hardened clay|bricks|stone bricks|iron block|gold block|石头|圆石|末地石|末地岩|黑曜石|哭泣的黑曜石|砂岩|平滑砂岩|陶瓦|硬化黏土|硬化粘土|砖块|石砖|铁块|金块")
        add(.axe,"wood|planks|ladder|chest|bookshelf|木板|木头|梯子|箱子|书架")
        add(.sword,"bed|床|蛛网|蜘蛛网|cobweb")
        add(.shears,"wool|羊毛")
        add(.shovel,"sand|dirt|clay|gravel|snow block|沙子|泥土|黏土|粘土|砂砾|沙砾|雪块")
        let colors=["white","orange","magenta","light blue","yellow","lime","pink","gray","light gray","cyan","purple","blue","brown","green","red","black"]
        for color in colors {
            result[color+" wool"] = .shears;result[color+" bed"] = .sword
            result[color+" terracotta"] = .pick;result[color+" concrete"] = .pick
        }
        for color in ["白","橙","品红","淡蓝","浅蓝","黄","黄绿","粉红","粉","灰","淡灰","浅灰","青","紫","蓝","棕","褐","绿","红","黑"] {
            for prefix in [color,color+"色"] {
                result[prefix+"羊毛"] = .shears;result[prefix+"床"] = .sword
                result[prefix+"陶瓦"] = .pick;result[prefix+"混凝土"] = .pick
            }
        }
        for wood in ["oak","birch","spruce","jungle","acacia","dark oak","cherry","mangrove","bamboo","crimson","warped","pale oak"] {
            result[wood+" planks"] = .axe;result[wood+" log"] = .axe
        }
        for wood in ["橡木","白桦木","桦木","云杉木","金合欢木","深色橡木","丛林木","樱花木","红树木","苍白橡木","竹"] {
            result[wood+"木板"] = .axe;result[wood+"板"] = .axe;result[wood+"原木"] = .axe
        }
        return result
    }()
    static func tool(_ text:String)->BedrockTool? {
        let normalized=text.trimmingCharacters(in:.whitespacesAndNewlines).lowercased().replacingOccurrences(of:"_",with:" ")
        return names[normalized] ?? names[normalized.replacingOccurrences(of:" ",with:"")]
    }
}
