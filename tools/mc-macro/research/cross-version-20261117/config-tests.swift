import Foundation

// Standalone: compile this file with Sources/F3Model.swift only. No AppKit,
// Sprint.swift, game process, options-file writes, or external fixtures.
@main
struct ConfigTests {
    static var checks = 0
    static func check(_ condition: @autoclosure () -> Bool, _ message: String) {
        checks += 1
        if !condition() { fatalError("FAILED: \(message)") }
    }

    static func main() {
        // The keys/values use actual options.txt serialization in LWJGL2
        // 1.8.9 and modern GLFW versions. Unrelated fields are intentional.
        let legacy = """
        version:1343
        mouseSensitivity:0.74647886
        invertYMouse:false
        smoothCamera:false
        key_key.forward:17
        key_key.back:31
        key_key.left:30
        key_key.right:32
        key_key.sneak:42
        key_key.jump:57
        key_key.sprint:29
        key_key.attack:-100
        key_key.use:-99
        lang:en_US
        resourcePacks:["vanilla"]
        """
        let modern = """
        version:3955
        mouseSensitivity:0.5
        invertYMouse:false
        smoothCamera:false
        toggleCrouch:false
        toggleSprint:false
        rawMouseInput:true
        key_key.forward:key.keyboard.w
        key_key.back:key.keyboard.s
        key_key.left:key.keyboard.a
        key_key.right:key.keyboard.d
        key_key.sneak:key.keyboard.left.shift
        key_key.jump:key.keyboard.space
        key_key.sprint:key.keyboard.left.control
        key_key.attack:key.mouse.left
        key_key.use:key.mouse.right
        soundCategory_master:0.0
        """
        func parse(_ text: String) -> TellyGameConfig? { TellyGameConfig.parse(text, path: "/fixture/options.txt") }
        func keys(_ config: TellyGameConfig) -> [UInt16] {
            [config.forward, config.back, config.left, config.right, config.sneak, config.jump, config.sprint]
        }
        let expected: [UInt16] = [13,1,0,2,56,49,59]
        check(parse(legacy).map(keys) == expected, "1.8.9 physical keys")
        check(parse(modern).map(keys) == expected, "modern physical keys, unrelated mouse actions allowed")
        check(parse(legacy)?.sensitivity == 0.74647886, "legacy sensitivity unchanged")
        check(parse(modern)?.path == "/fixture/options.txt", "instance path retained")
        check(abs((parse(modern)?.degreesPerCount ?? 0) - 0.15) < 1e-12, "modern mouse-count calibration")
        check(parse(modern.replacingOccurrences(of: "invertYMouse:false", with: "invertYMouse:true"))?.invertY == true, "invert-Y parsed")
        check(parse(modern.replacingOccurrences(of: "\n", with: "\r\n")) != nil, "CRLF options")
        check(parse(modern.replacingOccurrences(of: "mouseSensitivity:0.5", with: " mouseSensitivity : 0.5 ")) != nil, "trim field boundaries")

        let minimal = "mouseSensitivity:0.74647886\ninvertYMouse:false\nkey_key.forward:17\nkey_key.back:31\nkey_key.jump:57\nkey_key.sprint:29"
        check(parse(minimal).map(keys) == expected, "legacy harness's absent optional keys retain defaults")
        for name in ["left", "right", "sneak"] {
            for value in ["-100", "key.mouse.left", "key.keyboard.unknown", "0", "", "999"] {
                check(parse(minimal + "\nkey_key.\(name):\(value)") == nil, "explicit bad legacy \(name) never falls back: \(value)")
            }
            let without = modern.split(separator: "\n").filter { !$0.hasPrefix("key_key.\(name):") }.joined(separator: "\n")
            check(parse(without) == nil, "modern missing \(name) rejected")
        }
        let actions = ["forward", "back", "left", "right", "sneak", "jump", "sprint"]
        let old = ["17", "31", "30", "32", "42", "57", "29"]
        let new = ["key.keyboard.w", "key.keyboard.s", "key.keyboard.a", "key.keyboard.d", "key.keyboard.left.shift", "key.keyboard.space", "key.keyboard.left.control"]
        for (text, bindings) in [(legacy, old), (modern, new)] {
            for i in actions.indices {
                let field = "key_key.\(actions[i]):\(bindings[i])"
                for bad in ["-100", "-99", "0", "key.mouse.left", "key.mouse.4", "key.keyboard.unknown", "scancode.17", "key.keyboard.f25", "key.keyboard.enter", "not-a-key", ""] {
                    check(parse(text.replacingOccurrences(of: field, with: "key_key.\(actions[i]):\(bad)")) == nil, "unsupported \(actions[i]) \(bad)")
                }
                for reserved in ["19", "20", "key.keyboard.r", "key.keyboard.t"] {
                    check(parse(text.replacingOccurrences(of: field, with: "key_key.\(actions[i]):\(reserved)")) == nil, "R/T conflict \(actions[i]) \(reserved)")
                }
                for j in actions.indices where i != j {
                    check(parse(text.replacingOccurrences(of: field, with: "key_key.\(actions[i]):\(bindings[j])")) == nil, "duplicate physical keys \(actions[i])/\(actions[j])")
                }
                check(parse(text + "\n" + field) != nil, "identical duplicate option harmless")
                check(parse(text + "\nkey_key.\(actions[i]):key.keyboard.q") == nil, "conflicting duplicate option rejected")
            }
        }
        for (oldKey, newKey, expectedKey) in [("157", "right.control", UInt16(62)), ("54", "right.shift", 60),
            ("56", "left.alt", 58), ("184", "right.alt", 61), ("2", "1", 18), ("200", "up", 126)] {
            check(parse(legacy.replacingOccurrences(of: "key_key.sprint:29", with: "key_key.sprint:\(oldKey)"))?.sprint == expectedKey, "legacy remap \(oldKey)")
            check(parse(modern.replacingOccurrences(of: "key.keyboard.left.control", with: "key.keyboard.\(newKey)"))?.sprint == expectedKey, "modern remap \(newKey)")
        }
        for value in ["0", "1", "0.74647886", "1e-3"] {
            check(parse(modern.replacingOccurrences(of: "mouseSensitivity:0.5", with: "mouseSensitivity:\(value)"))?.sensitivity == Double(value), "valid sensitivity \(value)")
        }
        for value in ["-0.001", "1.0001", "nan", "NaN", "inf", "-inf", "Infinity", "1e309", "", "\"0.5\"", "0,5", "true"] {
            check(parse(modern.replacingOccurrences(of: "mouseSensitivity:0.5", with: "mouseSensitivity:\(value)")) == nil, "unsafe modern sensitivity \(value)")
        }
        check(parse(modern + "\nmouseSensitivity:0.25") == nil, "conflicting sensitivity lines")
        check(parse(modern + "\nmouseSensitivity") == nil, "truncated calibration line")
        for option in ["invertYMouse", "smoothCamera", "toggleSprint", "toggleCrouch"] {
            check(parse(modern.replacingOccurrences(of: "\(option):false", with: "\(option):1")) == nil, "malformed \(option)")
        }
        for option in ["smoothCamera", "toggleSprint", "toggleCrouch"] {
            check(parse(modern.replacingOccurrences(of: "\(option):false", with: "\(option):true")) == nil, "unsupported held-input mode \(option)")
        }

        func version(_ command: String, _ metadata: [String:Data] = [:]) -> String? {
            switch MinecraftVersionResolver.resolve(command: command, versionJSON: metadata) {
            case .legacy189: return "1.8.9"
            case .version(let value): return value
            case .unsupported: return nil
            }
        }
        func json(_ text: String) -> Data { Data(text.utf8) }
        check(MinecraftVersionResolver.resolve(command: "java Main --version old1.8.9") == .unsupported, "unknown label explicitly unsupported, never implicit legacy")
        check(MinecraftVersionResolver.resolve(command: "java Main --version 1.8.9") == .legacy189, "only verified 1.8.9 selects legacy")
        check(MinecraftVersionResolver.resolve(command: "java Main --version 1.20.1") == .version("1.20.1"), "identified version still needs caller profile")
        check(MinecraftVersionResolver.resolve(command: "java Main") == .unsupported, "missing version explicitly unsupported")
        for value in ["1.8.9", "1.12.2", "1.20.1", "1.20.3", "1.21.1", "1.21.3", "1.21.4", "1.21.11-pre1", "1.21-rc1", "26.1", "26.2", "26.1.2", "26.1-snapshot-1", "24w14a"] {
            check(version("java Main --version \(value) --gameDir /fixture") == value, "exact version \(value)")
            check(version("java Main --version=\(value)") == value, "equals version \(value)")
        }
        for label in ["old1.8.9", "MyPack", "forge-1.20.1", "1.20.1-forge-47.2.0", "fabric-loader-0.16.0-1.21.1", "Minecraft 1.8.9", "../1.8.9", "1.8.9extra"] {
            check(version("java Main --version '\(label)'") == nil, "profile label not a game version: \(label)")
        }
        let jar = "/fixture/My Minecraft/versions/1.8.9/1.8.9.jar"
        let customJar = "/fixture/My Minecraft/versions/old1.8.9/old1.8.9.jar"
        let dependency = "/fixture/libraries/org/lwjgl/lwjgl/3.3.3/lwjgl-3.3.3.jar"
        for flag in ["-cp", "-classpath", "--class-path"] {
            check(version("java \(flag) '\(dependency):\(jar)' Main --version old1.8.9") == "1.8.9", "vanilla jar wins custom old1.8.9 label, \(flag)")
        }
        check(version("java --class-path='\(jar)' Main --version MyPack") == "1.8.9", "equals classpath")
        check(version("java -cp \(jar.replacingOccurrences(of: " ", with: "\\ ")) Main --version MyPack") == "1.8.9", "escaped spaces")
        check(version("java -cp '\(jar)' Main --version 26.1") == "1.8.9", "actual classpath overrides numeric profile label")
        check(version("java -cp '\(customJar)' Main --version old1.8.9", [customJar: json(#"{"id":"1.8.9","name":"1.8.9"}"#)]) == "1.8.9", "custom-named jar embedded vanilla metadata")
        let adjacentJSON = String(customJar.dropLast(4)) + ".json"
        check(version("java -cp '\(customJar)' Main --version old1.8.9", [adjacentJSON: json(#"{"id":"old1.8.9","inheritsFrom":"1.8.9"}"#)]) == "1.8.9", "launcher inheritance preserves old1.8.9")
        check(version("java -cp '\(customJar)' Main --version MyPack", [customJar: json(#"{"id":"26.1","name":"26.1"}"#)]) == "26.1", "modern embedded version.json")
        check(version("java -cp /cache/minecraft-1.20.1-client.jar Main --version MyPack") == "1.20.1", "vanilla named client artifact")
        check(version("java -cp /libraries/net/minecraft/client/1.20.1/client-1.20.1.jar Main --version MyPack") == "1.20.1", "Mojang Maven client artifact")
        check(version("java -cp /libraries/client/1.20.1/client-1.20.1.jar Main --version MyPack") == nil, "generic client dependency ignored")
        check(version("java -cp /libraries/unrelated/1.8.9/1.8.9.jar Main --version MyPack") == nil, "numeric dependency ignored")
        check(version("java -cp versions/1.8.9/1.8.9.jar Main --version MyPack") == "1.8.9", "relative classpath is pure path evidence")
        check(version("java Main --version '1.8.9\n'") == nil, "version must match entire token")
        check(version("java -cp '\(dependency)' Main --version MyPack") == nil, "dependency version not game version")
        check(version("java Main --version MyPack", [customJar: json(#"{"id":"26.1"}"#)]) == nil, "metadata outside actual classpath ignored")
        check(version("java -cp '\(jar):/fixture/versions/26.1/26.1.jar' Main --version 1.8.9") == nil, "conflicting vanilla jars fail closed")
        check(version("java -cp '\(jar)' Main --version 1.8.9", [jar: json(#"{"id":"26.1"}"#)]) == nil, "jar/metadata conflict")
        check(version("java -cp '\(customJar)' Main --version MyPack", [customJar: json(#"{"id":"1.8.9","name":"26.1"}"#)]) == nil, "metadata identity conflict")
        check(version("java -cp '\(customJar)' Main --version 1.8.9", [customJar: json("broken")]) == nil, "malformed supplied metadata fails closed")
        check(version("java -cp '\(customJar)' Main --version MyPack", [adjacentJSON: json(#"{"id":"MyPack","inheritsFrom":"OtherProfile"}"#)]) == nil, "unresolved custom inheritance")
        check(version("java -cp '\(customJar)' Main --version 1.8.9", [adjacentJSON: json(#"{"id":"MyPack","inheritsFrom":42}"#)]) == nil, "malformed inheritance rejected")
        check(version("java -cp '\(customJar)' Main --version 1.8.9", [customJar: json(#"{"id":"MyPack","name":"Custom"}"#)]) == nil, "unresolved supplied metadata never replaced by label")
        for command in ["java Main", "java Main --version", "java Main --version --gameDir /fixture", "java Main --version '1.8.9", "java Main --version 1.8.9\\", "java Main --version 1.8.9 --version 26.1"] {
            check(version(command) == nil, "incomplete/ambiguous command: \(command)")
        }
        let actualArgs=["/Library/Java/Home/bin/java","-cp","/Users/test/Library/Application Support/minecraft/versions/My Pack/My Pack.jar","Main","--gameDir","/Users/test/Library/Application Support/minecraft/instances/My Pack","--version","My Pack"]
        let clientPath=actualArgs[2]
        check(TellyGameConfig.gameDirectory(arguments:actualArgs)==actualArgs[5],"actual argv preserves gameDir spaces")
        check(MinecraftVersionResolver.metadataCandidates(arguments:actualArgs)==[clientPath],"actual argv preserves client archive spaces")
        check(MinecraftVersionResolver.resolve(arguments:actualArgs,versionJSON:[clientPath:json(#"{"id":"1.20.1"}"#)]) == .version("1.20.1"),"embedded metadata with native argv boundaries")
        print("PASS: \(checks) offline config/version checks; F3Model.swift only; no game or UI")
    }
}
