import Foundation

struct F3Block: Hashable { let x: Int; let y: Int; let z: Int }

struct F3Pose {
    let x: Double
    let y: Double
    let z: Double
    let yaw: Double
    let pitch: Double
    let time: TimeInterval // Capture start, not OCR completion.
    var looking: F3Block? = nil

    static func parse(_ text: String, time: TimeInterval) -> F3Pose? {
        let text = text.replacingOccurrences(of: "−", with: "-").replacingOccurrences(of: "，", with: ",")
        let lower = text.lowercased()
        guard !["you died", "respawn", "game menu", "back to game", "返回游戏", "重新生成", "你死了"].contains(where: lower.contains) else { return nil }
        let number = #"(-?\d{1,9}(?:[.,]\d{1,6})?)"#
        func values(_ pattern: String) -> [Double]? {
            guard let regex = try? NSRegularExpression(pattern: pattern, options: [.caseInsensitive]),
                  let match = regex.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) else { return nil }
            var result: [Double] = []
            for i in 1..<match.numberOfRanges {
                guard let range = Range(match.range(at: i), in: text),
                      let value = Double(text[range].replacingOccurrences(of: ",", with: ".")), value.isFinite else { return nil }
                result.append(value)
            }
            return result
        }
        guard let xyz = values(#"\bX\s*Y\s*Z\s*:\s*"# + number + #"\s*/\s*"# + number + #"\s*/\s*"# + number),
              let angle = values(#"(?:Facing|朝向)[^\n]*?\(\s*"# + number + #"\s*/\s*"# + number + #"\s*\)"#),
              abs(xyz[0]) <= 30_000_000, (-128...4096).contains(xyz[1]), abs(xyz[2]) <= 30_000_000,
              abs(angle[0]) <= 360, abs(angle[1]) <= 90 else { return nil }
        var pose = F3Pose(x: xyz[0], y: xyz[1], z: xyz[2], yaw: angle[0], pitch: angle[1], time: time)
        if let target = values(#"Looking\s+at\s*:\s*(-?\d{1,8})\s+(-?\d{1,5})\s+(-?\d{1,8})"#),
           abs(target[0]) <= 30_000_000, (-128...4096).contains(target[1]), abs(target[2]) <= 30_000_000 {
            pose.looking = F3Block(x:Int(target[0]),y:Int(target[1]),z:Int(target[2]))
        }
        return pose
    }

    static func angle(_ value: Double) -> Double {
        var value = value.truncatingRemainder(dividingBy: 360)
        if value > 180 { value -= 360 }
        if value < -180 { value += 360 }
        return value
    }
}

struct TellyGameConfig {
    let sensitivity: Double
    let invertY: Bool
    let forward: UInt16
    let left: UInt16
    let right: UInt16
    let back: UInt16
    let sneak: UInt16
    let jump: UInt16
    let sprint: UInt16
    let path: String
    var degreesPerCount: Double { pow(sensitivity * 0.6 + 0.2, 3) * 8 * 0.15 }

    static func gameDirectory(command: String) -> String? {
        let pattern = #"(?:^|\s)--gameDir\s+(.+?)(?=\s+--[a-zA-Z]|$)"#
        guard let regex = try? NSRegularExpression(pattern: pattern),
              let match = regex.firstMatch(in: command, range: NSRange(command.startIndex..., in: command)),
              let range = Range(match.range(at: 1), in: command) else { return nil }
        let raw = String(command[range]).trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "\"'"))
            .replacingOccurrences(of: #"\ "#, with: " ")
        return raw.hasPrefix("/") ? raw : nil
    }

    static func gameDirectory(arguments:[String])->String? {
        var values:[String]=[]
        for (index,value) in arguments.enumerated() {
            if value=="--gameDir",index+1<arguments.count {values.append(arguments[index+1])}
            if value.hasPrefix("--gameDir=") {values.append(String(value.dropFirst("--gameDir=".count)))}
        }
        guard values.count==1,let path=values.first,path.hasPrefix("/"),!path.contains("\u{0}") else{return nil}
        return path
    }

    static func parse(_ text: String, path: String) -> TellyGameConfig? {
        var fields: [String:String] = [:]
        let actions = ["forward", "back", "left", "right", "sneak", "jump", "sprint"]
        let checked = Set(actions.map { "key_key." + $0 } +
            ["mouseSensitivity", "invertYMouse", "smoothCamera", "toggleSprint", "toggleCrouch"])
        for line in text.split(whereSeparator: \.isNewline) {
            let parts = line.split(separator: ":", maxSplits: 1, omittingEmptySubsequences: false)
            let name = String(parts[0]).trimmingCharacters(in: .whitespaces)
            guard parts.count == 2 else {
                if checked.contains(name) { return nil }
                continue
            }
            let value = String(parts[1]).trimmingCharacters(in: .whitespaces)
            // A partially written/merged options file must not select an
            // arbitrary binding. Identical repeated lines are harmless.
            if checked.contains(name), let previous = fields[name], previous != value { return nil }
            fields[name] = value
        }
        guard let sensitivity = Double(fields["mouseSensitivity"] ?? ""), sensitivity.isFinite,
              (0...1).contains(sensitivity) else { return nil }
        for name in ["invertYMouse", "smoothCamera", "toggleSprint", "toggleCrouch"] {
            if let raw = fields[name], raw != "true" && raw != "false" { return nil }
        }
        // The bridge emits held keys and calibrated mouse counts. Native
        // toggle modes and cinematic smoothing do not have those semantics.
        guard !["smoothCamera", "toggleSprint", "toggleCrouch"].contains(where: { fields[$0] == "true" }) else { return nil }
        let modern = actions.contains { fields["key_key." + $0]?.hasPrefix("key.") == true }
        func binding(_ name: String, legacyDefault: UInt16? = nil) -> UInt16? {
            guard let raw = fields["key_key." + name] else { return modern ? nil : legacyDefault }
            return keyBinding(raw)
        }
        guard let forward = binding("forward"), let back = binding("back"),
              let jump = binding("jump"), let sprint = binding("sprint"),
              let left = binding("left", legacyDefault: 0), let right = binding("right", legacyDefault: 2),
              let sneak = binding("sneak", legacyDefault: 56) else { return nil }
        let keys = [forward, back, left, right, sneak, jump, sprint]
        guard !keys.contains(where: { [15,17].contains($0) }), Set(keys).count == keys.count else { return nil }
        return TellyGameConfig(sensitivity: sensitivity, invertY: fields["invertYMouse"] == "true", forward: forward, left:left, right:right, back: back, sneak:sneak, jump: jump, sprint: sprint, path: path)
    }

    // Keep this Foundation-only file independently compilable by the legacy
    // core harness (which does not link Sprint.swift). These physical mappings
    // agree with SprintGameConfig.binding for the supported movement keys;
    // menu/function/scancode/mouse bindings deliberately fail closed.
    private static func keyBinding(_ raw: String) -> UInt16? {
        let legacy: [Int:UInt16] = [16:12,17:13,18:14,19:15,20:17,21:16,22:32,23:34,24:31,25:35,
            30:0,31:1,32:2,33:3,34:5,35:4,36:38,37:40,38:37,44:6,45:7,46:8,47:9,48:11,49:45,50:46,
            57:49,29:59,157:62,42:56,54:60,56:58,184:61,
            2:18,3:19,4:20,5:21,6:23,7:22,8:26,9:28,10:25,11:29,
            200:126,203:123,205:124,208:125]
        if raw.hasPrefix("key.keyboard.") {
            let name = String(raw.dropFirst("key.keyboard.".count))
            let letters = Array("qwertyuiopasdfghjklzxcvbnm").map(String.init)
            let codes = [16,17,18,19,20,21,22,23,24,25,30,31,32,33,34,35,36,37,38,44,45,46,47,48,49,50]
            if let index = letters.firstIndex(of: name) { return legacy[codes[index]] }
            let named: [String:Int] = ["space":57,"left.control":29,"right.control":157,
                "left.shift":42,"right.shift":54,"left.alt":56,"right.alt":184,
                "0":11,"1":2,"2":3,"3":4,"4":5,"5":6,"6":7,"7":8,"8":9,"9":10,
                "up":200,"left":203,"right":205,"down":208]
            return named[name].flatMap { legacy[$0] }
        }
        guard let code = Int(raw) else { return nil }
        return legacy[code]
    }
}

// Pure launch-evidence resolver. No process, file, archive or network access.
// Callers may supply embedded version.json bytes keyed by classpath jar path,
// or launcher metadata keyed by the adjacent .json path. Only entries on the
// actual classpath are consulted. A profile label is never substring-matched.
enum MinecraftVersionResolver {
    enum Resolution: Equatable {
        case legacy189
        // Identification only: the caller must still require an available
        // telemetry profile for this exact version. No generic fallback.
        case version(String)
        case unsupported
    }

    static func resolve(command: String, versionJSON: [String:Data] = [:]) -> Resolution {
        guard let version = inferredVersion(command: command, versionJSON: versionJSON) else { return .unsupported }
        return version == "1.8.9" ? .legacy189 : .version(version)
    }

    static func resolve(arguments:[String],versionJSON:[String:Data]=[:])->Resolution {
        guard let version=inferredVersion(arguments:arguments,versionJSON:versionJSON) else{return .unsupported}
        return version=="1.8.9" ? .legacy189:.version(version)
    }

    // Only candidate client archives, never every dependency on the classpath.
    static func metadataCandidates(command:String)->[String] {
        guard let args=arguments(command) else{return []}
        return metadataCandidates(arguments:args)
    }
    static func metadataCandidates(arguments args:[String])->[String] {
        var paths:[String]=[]
        for (i,arg) in args.enumerated() {
            let value:String?
            if ["-cp","-classpath","--class-path"].contains(arg),i+1<args.count {value=args[i+1]}
            else if arg.hasPrefix("--class-path=") {value=String(arg.dropFirst("--class-path=".count))}
            else {value=nil}
            if let value {paths += value.split(separator:":").map(String.init).filter {
                $0.hasPrefix("/") && $0.hasSuffix(".jar") && ($0.contains("/versions/") || $0.contains("/net/minecraft/client/"))
            }}
        }
        return Array(Set(paths)).sorted()
    }

    private static func inferredVersion(command: String, versionJSON: [String:Data]) -> String? {
        guard let args = arguments(command) else { return nil }
        return inferredVersion(arguments:args,versionJSON:versionJSON)
    }
    private static func inferredVersion(arguments args:[String],versionJSON:[String:Data])->String? {
        var labels: [String] = [], classpaths: [String] = []
        var index = 0
        while index < args.count {
            let arg = args[index]
            if ["--version", "-cp", "-classpath", "--class-path"].contains(arg) {
                guard index + 1 < args.count, !args[index + 1].hasPrefix("-") else { return nil }
                index += 1
                if arg == "--version" { labels.append(args[index]) }
                else { classpaths.append(args[index]) }
            } else if arg.hasPrefix("--version=") {
                labels.append(String(arg.dropFirst("--version=".count)))
            } else if arg.hasPrefix("--class-path=") {
                classpaths.append(String(arg.dropFirst("--class-path=".count)))
            }
            index += 1
        }
        var evidence = Set<String>(), suppliedMetadata = false
        for entry in classpaths.flatMap({ $0.split(separator: ":").map(String.init) }) {
            let jar = entry as NSString
            guard jar.pathExtension == "jar" else { continue }
            let stemPath = jar.deletingPathExtension as NSString
            let stem = stemPath.lastPathComponent
            let directory = jar.deletingLastPathComponent as NSString
            let parent = directory.lastPathComponent
            let container = (directory.deletingLastPathComponent as NSString).lastPathComponent
            if container == "versions", stem == parent, let version = canonical(stem) { evidence.insert(version) }
            // A generic dependency named client-X.jar is not game evidence.
            let minecraftClient = directory.deletingLastPathComponent.hasSuffix("/net/minecraft/client")
            let prefixes = minecraftClient ? ["minecraft-", "client-"] : ["minecraft-"]
            for prefix in prefixes where stem.hasPrefix(prefix) {
                var candidate = String(stem.dropFirst(prefix.count))
                if candidate.hasSuffix("-client") { candidate = String(candidate.dropLast("-client".count)) }
                if let version = canonical(candidate) { evidence.insert(version) }
            }
            for key in [entry, (stemPath as String) + ".json"] {
                guard let bytes = versionJSON[key] else { continue }
                suppliedMetadata = true
                guard let json = (try? JSONSerialization.jsonObject(with: bytes)) as? [String:Any] else { return nil }
                // inheritsFrom is the game version when id is a custom
                // launcher profile. Embedded vanilla metadata uses id/name.
                if let inherited = json["inheritsFrom"] {
                    guard let raw = inherited as? String, let version = canonical(raw) else { return nil }
                    evidence.insert(version)
                } else {
                    let versions = ["id", "name"].compactMap { json[$0] as? String }.compactMap(canonical)
                    evidence.formUnion(versions)
                }
            }
        }
        // Classpath/metadata evidence takes precedence even over a profile
        // label that happens to look like a different vanilla version.
        if !evidence.isEmpty { return evidence.count == 1 ? evidence.first : nil }
        guard !suppliedMetadata, labels.count == 1 else { return nil }
        return canonical(labels[0])
    }

    private static func canonical(_ value: String) -> String? {
        let pattern = #"\A(?:(?:1\.\d{1,2}(?:\.\d{1,2})?|(?:2[6-9]|[3-9]\d)\.\d{1,2}(?:\.\d{1,2})?)(?:-(?:pre|rc)\d{1,2})?|(?:2[6-9]|[3-9]\d)\.\d{1,2}(?:\.\d{1,2})?-snapshot-\d{1,3}|\d{2}w\d{2}[a-z])\z"#
        return value.range(of: pattern, options: .regularExpression) == nil ? nil : value
    }

    // Shell-style quoting/escaping as found in launcher command strings.
    // This tokenizes only; it never executes or expands the command.
    private static func arguments(_ command: String) -> [String]? {
        var result: [String] = [], token = ""
        var quote: Character?, escaped = false, started = false
        for char in command {
            if escaped { token.append(char); escaped = false; started = true; continue }
            if char == "\\", quote != "'" { escaped = true; started = true; continue }
            if let current = quote {
                if char == current { quote = nil } else { token.append(char) }
            } else if char == "\"" || char == "'" { quote = char; started = true }
            else if char.isWhitespace {
                if started { result.append(token); token = ""; started = false }
            } else { token.append(char); started = true }
        }
        guard quote == nil, !escaped else { return nil }
        if started { result.append(token) }
        return result
    }
}

struct F3Track {
    private(set) var latest: F3Pose?
    private(set) var stable = 0
    mutating func accept(_ pose: F3Pose, now: TimeInterval) -> Bool {
        guard now - pose.time >= 0, now - pose.time < 0.25 else { return false }
        if let previous = latest {
            let dt = pose.time - previous.time
            guard dt > 0, hypot(pose.x - previous.x, pose.z - previous.z) <= max(0.7, (dt+0.05) * 12), abs(pose.y - previous.y) <= max(0.5, dt * 14) else {
                latest = nil; stable = 0; return false
            }
            stable = abs(pose.y - previous.y) < 0.015 && hypot(pose.x - previous.x, pose.z - previous.z) < 0.025 ? stable + 1 : 0
        }
        latest = pose
        return true
    }
    func fresh(now: TimeInterval) -> F3Pose? {
        guard let latest, now - latest.time <= 0.25 else { return nil }
        return latest
    }
}

// A fixed ray through the actual start position. DDA chooses connected grid
// cells for diagonal headings; face points stay inside the chosen face.
struct TellyRoute {
    let x: Double, z: Double, yaw: Double
    var ux: Double { -sin(yaw * .pi/180) }
    var uz: Double { cos(yaw * .pi/180) }
    func along(_ bx: Double, _ bz: Double) -> Double { (bx-x)*ux+(bz-z)*uz }
    func cross(_ bx: Double, _ bz: Double) -> Double { (bx-x)*uz-(bz-z)*ux }
    func runway(on block:F3Block,minimumLength:Double=0.45) -> ClosedRange<Double>? {
        var entry = -Double.infinity, exit = Double.infinity
        for (origin,direction,lower) in [(x,ux,Double(block.x)),(z,uz,Double(block.z))] {
            if abs(direction)<1e-8 {
                guard origin>=lower-0.20 && origin<=lower+1.20 else {return nil}
            } else {
                let a=(lower-origin)/direction,b=(lower+1-origin)/direction
                entry=max(entry,min(a,b));exit=min(exit,max(a,b))
            }
        }
        guard entry.isFinite,exit.isFinite,exit-entry>minimumLength else {return nil}
        return entry...exit
    }
    func next(after block: F3Block) -> TellyPlacement {
        let tx = abs(ux)<1e-8 ? Double.infinity : (Double(block.x)+(ux>0 ? 1:0)-x)/ux
        let tz = abs(uz)<1e-8 ? Double.infinity : (Double(block.z)+(uz>0 ? 1:0)-z)/uz
        if tx <= tz {
            let direction = ux>0 ? 1 : -1
            return TellyPlacement(support:block,result:F3Block(x:block.x+direction,y:block.y,z:block.z),axis:0,sign:direction,
                x:Double(block.x)+(direction>0 ? 1:0),y:Double(block.y)+0.65,
                z:max(Double(block.z)+0.12,min(Double(block.z)+0.88,z+uz*tx)))
        }
        let direction = uz>0 ? 1 : -1
        return TellyPlacement(support:block,result:F3Block(x:block.x,y:block.y,z:block.z+direction),axis:2,sign:direction,
            x:max(Double(block.x)+0.12,min(Double(block.x)+0.88,x+ux*tz)),y:Double(block.y)+0.65,
            z:Double(block.z)+(direction>0 ? 1:0))
    }
    func candidates(after block:F3Block)->[TellyPlacement] {
        let preferred=next(after:block)
        var choices=[preferred]
        let axis=preferred.axis==0 ? 2:0,component=axis==0 ? ux:uz
        guard abs(component)>0.001 else{return choices}
        let sign=component>0 ? 1:-1
        let result=F3Block(x:block.x+(axis==0 ? sign:0),y:block.y,z:block.z+(axis==2 ? sign:0))
        guard abs(cross(Double(result.x)+0.5,Double(result.z)+0.5))<=0.9 else{return choices}
        choices.append(TellyPlacement(support:block,result:result,axis:axis,sign:sign,
            x:Double(block.x)+(axis==0 ? (sign>0 ? 1:0):0.5),y:Double(block.y)+0.65,
            z:Double(block.z)+(axis==2 ? (sign>0 ? 1:0):0.5)))
        return choices
    }
    func exposedCandidates(after block:F3Block,from pose:F3Pose)->[TellyPlacement] {
        // A small deviation from a cardinal heading adds a lateral DDA
        // candidate. That face cannot be targeted from inside its half-space,
        // even when its apparent yaw requires a shorter camera turn.
        candidates(after:block).filter { $0.isExposed(from:pose) }
    }
    func frontSupport(from block:F3Block,solid:Set<F3Block>)->F3Block {
        var front=block
        for _ in 0..<16 {
            let next=next(after:front).result
            guard solid.contains(next) else {break}
            front=next
        }
        return front
    }
}
struct TellyPlacement {
    let support: F3Block, result: F3Block
    let axis: Int, sign: Int
    let x: Double, y: Double, z: Double
    func isExposed(from pose:F3Pose)->Bool {
        if axis==1 {return pose.y+1.62>y+0.03}
        return ((axis==0 ? pose.x-x:pose.z-z)*Double(sign))>0.03
    }
    func horizontalPoint(from pose:F3Pose,inset:Double=0.01)->(x:Double,z:Double) {
        guard axis != 1 else{return (x,z)}
        let r=pose.yaw * .pi/180,dx = -sin(r),dz=cos(r)
        let component=axis==0 ? dx:dz
        let t=abs(component)>0.001 ? ((axis==0 ? x-pose.x:z-pose.z)/component) : -1
        let px=t>0 ? pose.x+dx*t:pose.x,pz=t>0 ? pose.z+dz*t:pose.z
        return (axis==0 ? x:max(Double(support.x)+inset,min(Double(support.x)+1-inset,px)),
                axis==2 ? z:max(Double(support.z)+inset,min(Double(support.z)+1-inset,pz)))
    }
    // Vanilla runTick refreshes objectMouseOver with partial=1 before
    // handling Mouse.next and rightClickMouse. A prior rendered ray may differ.
    func isVisibleFace(from pose: F3Pose, eyeHeight:Double=1.62) -> Bool {
        guard let hit=BridgeRay.intersection(block:support,pose:pose,eyeHeight:eyeHeight) else{return false}
        return hit.axis==axis && hit.sign==sign
    }
}
struct BridgeRay {
    struct Hit { let block:F3Block;let axis:Int;let sign:Int;let distance:Double }
    static func intersection(block:F3Block,pose:F3Pose,eyeHeight:Double=1.62) -> Hit? {
        let yaw=pose.yaw * .pi/180, pitch=pose.pitch * .pi/180
        let origin=[pose.x,pose.y+eyeHeight,pose.z]
        let ray=[-sin(yaw)*cos(pitch),-sin(pitch),cos(yaw)*cos(pitch)]
        let lower=[Double(block.x),Double(block.y),Double(block.z)]
        var enter = -Double.infinity, leave = Double.infinity, faceAxis = -1, faceSign = 0
        for i in 0..<3 {
            if abs(ray[i]) < 1e-9 {
                if origin[i]<lower[i] || origin[i]>lower[i]+1 { return nil }
                continue
            }
            let a=(lower[i]-origin[i])/ray[i], b=(lower[i]+1-origin[i])/ray[i]
            let near=min(a,b), far=max(a,b)
            if near>enter { enter=near; faceAxis=i; faceSign=ray[i]>0 ? -1:1 }
            leave=min(leave,far)
        }
        guard enter>=0,enter<=leave,enter<4.5 else{return nil}
        return Hit(block:block,axis:faceAxis,sign:faceSign,distance:enter)
    }
    static func first(in blocks:Set<F3Block>,pose:F3Pose)->Hit? {
        blocks.compactMap{intersection(block:$0,pose:pose)}.min{$0.distance<$1.distance}
    }
}

// Test the player's actual parallel path, without changing bridge heading or
// the movement correction line. No expansion of the solid top face is used.
extension TellyRoute {
    func landingRunway(on block:F3Block,from pose:F3Pose)->ClosedRange<Double>? {
        guard abs(ux*uz)>0.2 else{return runway(on:block)}
        let local=TellyRoute(x:pose.x,z:pose.z,yaw:yaw)
        guard let span=local.runway(on:block,minimumLength:0.01) else{return nil}
        let origin=along(pose.x,pose.z)
        return (span.lowerBound+origin)...(span.upperBound+origin)
    }
}

// The click is consumed at a later game tick. Find a top-face direction
// inside the common visible rectangle at the current and next logical eyes.
// Retain a geometric margin; never randomize or write game angles directly.
enum TopFaceCone {
    static func aim(target:TellyPlacement,eyes:[F3Pose],eyeHeight:Double,desiredYaw:Double,desiredPitch:Double)->(yaw:Double,pitch:Double)? {
        guard target.axis==1,!eyes.isEmpty else{return nil}
        var best:(yaw:Double,pitch:Double,cost:Double)?
        for step in -40...40 {
            let yaw=desiredYaw+Double(step)*0.5,angle=yaw * .pi/180
            let dx = -sin(angle),dz=cos(angle)
            var lower=0.0,upper=88.0
            for eye in eyes {
                let height=eye.y+eyeHeight-target.y
                if height<=0 {lower=100;break}
                var near=0.0,far=Double.infinity
                for (p,d,b) in [(eye.x,dx,Double(target.support.x)),(eye.z,dz,Double(target.support.z))] {
                    if abs(d)<1e-9 {
                        if p<b+0.10 || p>b+0.90 {near=1;far=0;break}
                    } else {
                        let a=(b+0.10-p)/d,c=(b+0.90-p)/d
                        near=max(near,min(a,c));far=min(far,max(a,c))
                    }
                }
                if far<=max(0,near) {lower=100;break}
                lower=max(lower,atan2(height,far)*180 / .pi)
                upper=min(upper,atan2(height,max(0,near))*180 / .pi)
            }
            guard upper-lower>0.25 else {continue}
            let margin=min(1.0,(upper-lower)*0.25)
            let pitch=max(lower+margin,min(upper-margin,desiredPitch))
            let cost=pow(Double(step)*0.5,2)+pow(pitch-desiredPitch,2)
            if best==nil || cost<best!.cost {best=(yaw,pitch,cost)}
        }
        return best.map{($0.yaw,$0.pitch)}
    }
}
