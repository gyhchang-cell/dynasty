// Concatenated with the real GameTelemetry.swift to exercise its private wire decoder.
var checks=0
func check(_ b:Bool,_ why:String){checks+=1;if !b {fatalError("FAIL "+why)}}
let path=CommandLine.arguments[1]
var packet=try JSONSerialization.jsonObject(with:Data(contentsOf:URL(fileURLWithPath:path))) as! [String:Any]
packet["token"]="00000000-0000-0000-0000-000000000000";packet["seq"]=1;packet["age"]=0.002
func decode(_ p:[String:Any])->BridgeWorldState? {
    (try? JSONDecoder().decode(TelemetryPacket.self,from:JSONSerialization.data(withJSONObject:p))).flatMap{$0.state(received:10)}
}
let world=decode(packet)!
let bag=world.inventory!
check(world.onGround && world.hasBlocks && world.sprinting==true,"native bridge state")
check(world.solid==[F3Block(x:0,y:0,z:0)],"observed support")
check(world.collisionBoxes?.count==2,"support and slab shapes")
check(world.useHit==F3Block(x:0,y:0,z:0) && world.useFace=="UP","logical place ray")
check(abs(world.pose.time-9.998)<1e-9,"sampling age")
check(bag.valid && bag.blockName=="minecraft:white_wool" && bag.blockID==26,"modern registry ID and name")
check(AutoToolPolicy.choose(bag)?.slot==5,"modern numeric ID26 is not a bed")
var bed=bag;bed.blockName="minecraft:red_bed"
check(AutoToolPolicy.choose(bed)?.slot==2,"modern colored beds use a sword")
bed.blockName=nil
check(AutoToolPolicy.choose(bed)?.slot==2,"legacy bed26 preference preserved")
for slot in 0..<9 {check(HotbarKeys.selection(slot,in:bag,reserved:[]) != nil,"modern hotbar key \(slot)")}
var press=AutoToolPress();press.begin(now:9.998,world:world.world,inventory:bag)
check(press.update(now:10.01,sampledAt:10.008,world:world.world,inventory:bag,enabled:true,clicking:false,bridging:false,physicalDown:true)?.slot==5,"physical held mining chooses first tool")
var next=bag;next.blockName="minecraft:red_bed"
var raw=packet["inventory"] as! [String:Any];raw["blockID"]=101;raw["blockName"]="minecraft:red_bed";raw["target"]=[1,0,0]
next=try JSONDecoder().decode(HotbarSnapshot.self,from:JSONSerialization.data(withJSONObject:raw))
check(press.update(now:10.03,sampledAt:10.028,world:world.world,inventory:next,enabled:true,clicking:false,bridging:false,physicalDown:true)==nil,"new block requires confirmation")
check(press.update(now:10.05,sampledAt:10.048,world:world.world,inventory:next,enabled:true,clicking:false,bridging:false,physicalDown:true)?.slot==2,"same physical hold follows next block")
var supply=BridgeSupplyPolicy()
if case .select(let slot)=supply.evaluate(bag,grounded:true,selectable:Set(0..<9)) {check(slot==3,"same material, count-independent identity")}
else {fatalError("FAIL supply selection")}
var bad=packet;bad["active"]=false;check(decode(bad)==nil,"menu packet cannot drive macros")
bad=packet;bad["age"]=0.11;check(decode(bad)==nil,"stale packet rejected")
bad=packet;bad["collisions"]=[[Double](repeating:0,count:5)];check(decode(bad)==nil,"invalid shape rejected")
bad=packet;bad.removeValue(forKey:"collisions");check(decode(bad)==nil,"missing geometry cannot drive bridge")
bad=packet;bad["inventory"]=["selected":"bad"]
check(decode(bad) != nil && decode(bad)?.inventory==nil,"bad optional inventory does not destroy bridge geometry")
bad=packet;bad["geometry"]=false;bad["solid"]=[] as [[Int]];bad["collisions"]=[] as [[Double]]
check(decode(bad)?.hasGeometry==false,"LIGHT packet cannot claim geometry")
print("PASS \(checks) Java snapshot → real Swift decoder/policy checks; no game/native input")
