import Foundation

let resources=URL(fileURLWithPath:CommandLine.arguments[1],isDirectory:true)
let legacy=GameTelemetry.Runtime(java:"unused-java",classes:"unused-classes",jar:"legacy-reader.jar")
var checks=0
func check(_ condition:Bool,_ reason:String) {
    checks+=1
    guard condition else {fatalError(reason)}
}
let expectedVersions=["1.14.4","1.15","1.15.1","1.15.2","1.16","1.16.1","1.16.2","1.16.3","1.16.4","1.16.5","1.17","1.17.1","1.18","1.18.1","1.18.2","1.19","1.19.1","1.19.2","1.19.3","1.19.4","1.20","1.20.1","1.20.2","1.20.3","1.20.4","1.20.5","1.20.6","1.21","1.21.1","1.21.2","1.21.3","1.21.4","1.21.5","1.21.6","1.21.7","1.21.8","1.21.9","1.21.10","1.21.11","26.1","26.1.1","26.1.2","26.2","26.3"]
for version in expectedVersions {
    let adapted=legacy.adapted(version:version,resources:resources)
    check(adapted != nil,"packaged exact version missing: \(version)")
    check(adapted?.java==legacy.java && adapted?.classes==legacy.classes,"attach runtime changed")
    check(adapted?.jar.contains("/compat/compat-agent-")==true,"wrong reader route")
}
check(legacy.adapted(version:nil,resources:resources)?.jar==legacy.jar,"legacy reader must retain its route")
for unknown in ["1.12.2","1.13.2","1.14.3","1.21.12","26.4","未知","../1.21.1"] {
    check(legacy.adapted(version:unknown,resources:resources)==nil,"unverified version was admitted: \(unknown)")
}
check(legacy.adapted(version:"1.21.1",resources:resources.appendingPathComponent("missing"))==nil,"missing bundle must not attach")
print("PASS \(checks) packaged runtime route checks; no attach/game/input")
