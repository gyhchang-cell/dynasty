import Foundation
import Darwin

var checks=0,failures=0
func check(_ ok:Bool,_ label:String) {checks+=1;if !ok {failures+=1;print("FAIL "+label)}}
func header(_ n:Int32)->[UInt8] {var n=n;return withUnsafeBytes(of:&n){Array($0)}}
func buffer(_ args:[String],path:String="/Applications/Java Home/bin/java",padding:Int=3,tail:[UInt8]=[])->[UInt8] {
    var bytes=header(Int32(args.count))
    bytes.append(contentsOf:path.utf8);bytes.append(0)
    bytes.append(contentsOf:[UInt8](repeating:0,count:padding))
    for arg in args {bytes.append(contentsOf:arg.utf8);bytes.append(0)}
    bytes.append(contentsOf:tail)
    return bytes
}

let exact=["/Applications/Java Home/bin/java","-cp","/Users/me/My Pack/client.jar:/Users/me/Other Pack/lib.jar","--gameDir","/Users/me/My Pack","", "literal 'quotes' and \"quotes\"", "a\\b", "$(never executed); *", "汉字🙂", "\tline\nfeed", ""]
for padding in [0,1,3,7,32] {
    check(ProcessArguments.decode(buffer(exact,padding:padding))==exact,"exact boundaries with padding \(padding)")
}
check(ProcessArguments.decode(buffer(["java"]))==["java"],"single argument")
check(ProcessArguments.decode(buffer(["custom argv0","", "", "x", ""]))==["custom argv0","", "", "x", ""],"empty args and custom argv0 preserved")
check(ProcessArguments.decode(buffer(["java","A=B"],tail:Array("JAVA_HOME=/do not return\0PATH=/bin\0".utf8)))==["java","A=B"],"argc excludes environment without guessing from equals")
check(ProcessArguments.decode(buffer(["java"],tail:[255,254]))==["java"],"irrelevant trailing bytes are not decoded as argv")
for length in 0...3 {check(ProcessArguments.decode(Array(header(1).prefix(length)))==nil,"short argc header \(length)")}
for count:Int32 in [0,-1,Int32.min,Int32.max] {check(ProcessArguments.decode(header(count)+Array("/bin/java\0java\0".utf8))==nil,"invalid argc \(count)")}
check(ProcessArguments.decode(header(1)+Array("/unterminated".utf8))==nil,"unterminated exec path")
check(ProcessArguments.decode(header(1)+[0]+Array("java\0".utf8))==nil,"empty exec path")
check(ProcessArguments.decode(header(1)+Array("/java\0".utf8)+[0,0])==nil,"missing argv after padding")
check(ProcessArguments.decode(header(1)+Array("/java\0java".utf8))==nil,"unterminated argv")
check(ProcessArguments.decode(header(3)+Array("/java\0java\0one\0".utf8))==nil,"argc exceeds complete argument count")
check(ProcessArguments.decode(header(1)+[255,0]+Array("java\0".utf8))==nil,"invalid UTF8 exec path")
check(ProcessArguments.decode(header(2)+Array("/java\0java\0".utf8)+[255,0])==nil,"invalid UTF8 argv")
check(ProcessArguments.decode([UInt8](repeating:0,count:2*1024*1024+1))==nil,"oversized input rejected")
let complete=buffer(["java","/space path/end"],padding:0)
for length in 0..<complete.count {check(ProcessArguments.decode(Array(complete.prefix(length)))==nil,"every truncated prefix fails closed \(length)")}

check(ProcessArguments.read(pid:0)==nil,"pid zero rejected")
check(ProcessArguments.read(pid:-1)==nil,"negative pid rejected")
check(ProcessArguments.read(pid:pid_t.max)==nil,"missing process rejected")
check(ProcessArguments.read(pid:getpid())==CommandLine.arguments,"actual own-process argv equals native Swift argv including space arguments")
print("ProcessArguments checks \(checks), passed \(checks-failures), failed \(failures)")
exit(failures==0 ? 0:1)
