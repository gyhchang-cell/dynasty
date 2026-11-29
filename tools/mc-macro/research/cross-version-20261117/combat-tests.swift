// Prepended by combat-validate.py with the existing CombatAdaptation harness.
// All inputs are fixture-derived synthetic observations; callbacks record only.
let falling:[String:Any] = ["ground":false,"velocity":[0.0,-0.15,0.0]]
func pendingCritical()->(SwordController,()->Int,()->Int,()->[Bool]) {
    let (c,n,j,m)=rig()
    let prep=state(falling,combat:["fallDistance":0.4,"cooldown":0.84])
    c.begin(prep,now:10);c.tick(prep,now:10,allowed:true)
    var stopped=falling;stopped["sprinting"]=false
    c.tick(state(stopped,combat:["fallDistance":0.5,"cooldown":0.92],at:10.04,tick:101),now:10.04,allowed:true)
    check(n()==1 && m()==[true] && c.suppressSprint,"setup: falling critical emitted with W temporarily released")
    return(c,n,j,m)
}

// A pending click must still be acknowledged after movement is restored. A
// target transition is NOT permission for a second click or an implicit ACK.
for (label,changes) in [
    ("different target",["id":43]),
    ("aim at air",nil),
    ("occluded target",["valid":false]),
    ("out of reach",["distance":3.1])
] as [(String,[String:Any]?)] {
    let(c,n,_,m)=pendingCritical()
    c.tick(state(targetChanges:changes,at:10.06,tick:102),now:10.06,allowed:true)
    check(m()==[true,false] && !c.suppressSprint,"pending click restores movement immediately: "+label)
    c.tick(state(targetChanges:["id":43],at:10.08,tick:102),now:10.08,allowed:true)
    check(n()==1 && c.held && !c.requiresRearm,"changed target cannot acknowledge or repeat pending click: "+label)
    c.tick(state(combat:["cooldown":0.3],targetChanges:["id":43],at:10.09,tick:103),now:10.09,allowed:true)
    check(n()==1 && c.held,"real cooldown reset acknowledges without an extra click: "+label)
    c.tick(state(combat:["cooldown":0.6],targetChanges:["id":43],at:10.2,tick:105),now:10.2,allowed:true)
    check(n()==1,"movement recovery preserves ordinary cooldown threshold: "+label)
    c.tick(state(targetChanges:["id":43],at:10.65,tick:114),now:10.65,allowed:true)
    check(n()==2 && m()==[true,false],"fully charged manually aimed new target attacks normally: "+label)
}

do {
    let(c,n,_,m)=pendingCritical()
    let observed=state(at:10.06,tick:102)
    c.noteMotion(observed,now:10.065)
    c.tick(observed,now:10.065,allowed:true)
    check(m()==[true,false] && !c.suppressSprint,"manual mouse motion restores movement before a fresh ray is available")
    c.tick(observed,now:10.07,allowed:true)
    check(n()==1 && m()==[true,false],"repeated invalidated sample neither re-suppresses nor clicks")
    c.tick(state(at:10.08,tick:102),now:10.08,allowed:true)
    check(n()==1,"fresh post-motion ray cannot bypass pending acknowledgement")
}
do {
    let(c,n,_,m)=pendingCritical()
    c.tick(state(at:10.06,tick:102),now:10.06,allowed:true,aimAfter:10.065)
    check(m()==[true,false] && !c.suppressSprint && n()==1,"external aim freshness barrier also restores pending movement")
}
do {
    let(c,n,_,m)=pendingCritical();c.preserveSprint=true
    c.tick(state(at:10.06,tick:102),now:10.06,allowed:true)
    check(m()==[true,false] && !c.suppressSprint && n()==1,"enabling independent sprint takes effect during pending click")
}
do {
    let(c,n,_,m)=pendingCritical()
    c.tick(state(targetChanges:["id":43],at:10.06,tick:102),now:10.06,allowed:true)
    c.tick(state(at:10.50,tick:110),now:10.50,allowed:true)
    check(!c.held && c.requiresRearm && n()==1,"target transition preserves missing-ACK timeout and explicit rearm")
    check(m()==[true,false],"missing-ACK cancellation cannot restore W twice")
}
do {
    let(c,n,_,m)=pendingCritical()
    c.tick(state(targetChanges:["hurtTime":10],at:10.06,tick:102),now:10.06,allowed:true)
    check(m()==[true] && c.suppressSprint && n()==1,"same reachable target retains original bounded post-click hold")
    c.tick(state(at:10.15,tick:104),now:10.15,allowed:true)
    check(m()==[true,false] && !c.suppressSprint && n()==1,"original 100ms release still bounds unchanged-target acknowledgement wait")
}
do {
    let(c,n,_,m)=pendingCritical()
    c.tick(state(combat:["cooldown":0.2],at:10.06,tick:101),now:10.06,allowed:true)
    c.tick(state(at:10.08,tick:102),now:10.08,allowed:true)
    check(n()==1 && c.held,"same-tick low cooldown is still not an acknowledgement")
    c.tick(state(at:10.50,tick:110),now:10.50,allowed:true)
    check(!c.held && c.requiresRearm && m()==[true,false],"same-tick reset alone still times out")
}
do {
    let(c,n,j,m)=pendingCritical();c.preserveSprint=true
    c.tick(state(combat:["hurtTime":10],at:10.08,tick:102),now:10.08,allowed:true)
    check(j()==1 && n()==1 && m()==[true,false],"pending click permits jump-reset and respects newly enabled independent sprint")
    c.tick(state(combat:["hurtTime":10],at:10.09,tick:102),now:10.09,allowed:true)
    check(j()==1 && n()==1,"duplicate damage observation cannot repeat jump-reset or attack")
}
print("Combat pending-movement checks \(passed+failed), passed \(passed), failed \(failed)")
exit(failed==0 ? 0:1)
