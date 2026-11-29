import Foundation
import Darwin

// Read-only kernel argv, never a display command line or shell-tokenized ps text.
enum ProcessArguments {
    private static let maximumBytes = 2 * 1024 * 1024

    static func read(pid:pid_t)->[String]? {
        guard pid>0,ownUser(pid) else{return nil}
        var limit:Int32=0
        var size=MemoryLayout<Int32>.size
        var limitMIB:[Int32]=[CTL_KERN,KERN_ARGMAX]
        guard sysctl(&limitMIB,2,&limit,&size,nil,0)==0,
              size==MemoryLayout<Int32>.size,limit>0,
              Int(limit)<=maximumBytes-MemoryLayout<Int32>.size else{return nil}
        // KERN_PROCARGS2 reserves an additional native int for argc. Supply the
        // whole kernel argument limit, not a small guess that could be truncated.
        var bytes=[UInt8](repeating:0,count:Int(limit)+MemoryLayout<Int32>.size)
        var mib:[Int32]=[CTL_KERN,KERN_PROCARGS2,pid]
        size=bytes.count
        let result=bytes.withUnsafeMutableBytes {raw in
            sysctl(&mib,3,raw.baseAddress,&size,nil,0)
        }
        guard result==0,size>MemoryLayout<Int32>.size,size<=bytes.count,
              ownUser(pid) else{return nil}
        bytes.removeSubrange(size..<bytes.count)
        return decode(bytes)
    }

    private static func ownUser(_ pid:pid_t)->Bool {
        let uid=getuid()
        guard geteuid()==uid else{return false}
        var info=kinfo_proc()
        var size=MemoryLayout<kinfo_proc>.size
        var mib:[Int32]=[CTL_KERN,KERN_PROC,KERN_PROC_PID,pid]
        return sysctl(&mib,4,&info,&size,nil,0)==0 && size==MemoryLayout<kinfo_proc>.size &&
            info.kp_proc.p_pid==pid && info.kp_eproc.e_pcred.p_ruid==uid && info.kp_eproc.e_ucred.cr_uid==uid
    }

    // Darwin layout: native int argc, saved executable path + NUL padding,
    // then argc NUL-terminated argv strings. Environment/apple strings follow
    // and must never become arguments. Interior/trailing empty args are real.
    static func decode(_ bytes:[UInt8])->[String]? {
        let header=MemoryLayout<Int32>.size
        guard bytes.count>header,bytes.count<=maximumBytes else{return nil}
        var argc:Int32=0
        withUnsafeMutableBytes(of:&argc) {raw in
            for i in 0..<header {raw[i]=bytes[i]}
        }
        guard argc>0,Int(argc)<=bytes.count-header else{return nil}
        var cursor=header
        func string()->String? {
            let start=cursor
            while cursor<bytes.count,bytes[cursor] != 0 {cursor+=1}
            guard cursor<bytes.count,let value=String(bytes:bytes[start..<cursor],encoding:.utf8) else{return nil}
            cursor+=1
            return value
        }
        guard let executable=string(),!executable.isEmpty else{return nil}
        // Skip padding ONLY here. Once argv begins, each NUL ends one argument.
        while cursor<bytes.count,bytes[cursor]==0 {cursor+=1}
        guard cursor<bytes.count,Int(argc)<=bytes.count-cursor else{return nil}
        var arguments:[String]=[]
        for _ in 0..<Int(argc) {
            guard let value=string() else{return nil}
            arguments.append(value)
        }
        return arguments
    }
}
