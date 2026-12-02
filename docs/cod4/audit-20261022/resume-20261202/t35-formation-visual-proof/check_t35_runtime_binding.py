"""Pin the active GUARD renderer and check the retained packs for vanilla-item overrides."""
import hashlib
from io import BytesIO
import json
from struct import unpack_from
from zipfile import ZipFile

from local_t35 import HERE, PREV, ROOT, json_file, pin, source_members

CLASSES=(
    "com/dynasty/client/DynastyClientEvents.class",
    "com/dynasty/client/character/DynastyCharacterRenderer.class",
    "com/dynasty/client/character/DynastyCharacterRenderer$1.class",
    "com/dynasty/client/character/DynastyCharacterModel.class",
    "com/dynasty/client/character/DynastyCharacterModel$Joint.class",
    "com/dynasty/army/ArmyRoster.class",
    "com/dynasty/entity/ImperialSoldier.class",
    "com/dynasty/entity/ImperialSoldier$FormationGoal.class",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def role_factory(raw):
    """Read the specific entity registration and its lambda with constant-pool indices resolved."""
    assert raw[:4]==bytes.fromhex("cafebabe")
    i,pool,position=1,{},10
    size,=unpack_from(">H",raw,8)
    widths={3:4,4:4,5:8,6:8,7:2,8:2,9:4,10:4,11:4,12:4,15:3,16:2,17:4,18:4,19:2,20:2}
    while i<size:
        tag=raw[position]
        position+=1
        if tag==1:
            length,=unpack_from(">H",raw,position)
            position+=2
            value=raw[position:position+length].decode("utf8",errors="replace")
        else:
            length=widths[tag]
            value=raw[position:position+length]
        pool[i]=(tag,value)
        position+=length
        i+=2 if tag in (5,6) else 1

    def utf(index):
        tag,value=pool[index]
        assert tag==1
        return value

    def qualified(index,expected=(9,10,11)):
        tag,data=pool[index]
        assert tag in expected
        owner,field=unpack_from(">HH",data)
        _,owner_name=pool[owner]
        _,field_data=pool[field]
        name,descriptor=unpack_from(">HH",field_data)
        return (utf(unpack_from(">H",owner_name)[0]),utf(name),utf(descriptor))

    def read(fmt):
        nonlocal position
        value=unpack_from(">"+fmt,raw,position)
        position+=sum({"H":2,"I":4}[token] for token in fmt)
        return value

    def attrs():
        count,=read("H")
        fields={}
        nonlocal position
        for _ in range(count):
            index,length=read("HI")
            fields[utf(index)]=raw[position:position+length]
            position+=length
        return fields

    _,_,_,interfaces=read("HHHH")
    position+=2*interfaces
    methods={}
    for kind in ("field","method"):
        count,=read("H")
        for _ in range(count):
            _,name,desc=read("HHH")
            data=attrs()
            if kind=="method" and "Code" in data:
                stored=data["Code"]
                length,=unpack_from(">I",stored,4)
                methods[utf(name),utf(desc)]=stored[8:8+length]
    bootstrap=attrs()["BootstrapMethods"]
    count,=unpack_from(">H",bootstrap)
    offset,bodies=2,[]
    for _ in range(count):
        _,count=unpack_from(">HH",bootstrap,offset)
        offset+=4
        bodies.append(unpack_from(">"+"H"*count,bootstrap,offset))
        offset+=2*count
    register,=[v for (name,desc),v in methods.items() if name=="onRegisterRenderers"]
    reference,=[i for i,(tag,data) in pool.items() if tag==9 and qualified(i)[1]=="IMPERIAL_SOLDIER"]
    field_op=b"\xb2"+reference.to_bytes(2,"big")
    index=register.index(field_op)
    assert register.count(field_op)==1
    # getstatic; invokevirtual RegistryObject.get; checkcast; invokedynamic; invokevirtual register.
    assert list(register[index:index+15:3])[:4]==[0xb2,0xb6,0xc0,0xba]
    assert register[index+14]==0xb6
    factory_index,=unpack_from(">H",register,index+10)
    dynamic_tag,dynamic=pool[factory_index]
    assert dynamic_tag==18
    bootstrap_index,_=unpack_from(">HH",dynamic)
    handle,=[i for i in bodies[bootstrap_index] if pool[i][0]==15]
    kind,callee=unpack_from(">BH",pool[handle][1])
    assert kind==6
    owner,method,signature=qualified(callee)
    implementation=methods[method,signature]
    enum_ref,=[i for i,(tag,data) in pool.items() if tag==9 and qualified(i)[1]=="GUARD"]
    guard=b"\xb2"+enum_ref.to_bytes(2,"big")
    at=implementation.index(guard)
    assert implementation[at+3]==0xb7
    constructor_index,=unpack_from(">H",implementation,at+4)
    renderer,callee_name,descriptor=qualified(constructor_index)
    assert renderer.endswith("/DynastyCharacterRenderer") and callee_name=="<init>"
    assert qualified(enum_ref)[0].endswith("/DynastyCharacterModel$Role")
    return {"owner":owner,"factory":method,"registered_renderer":renderer,"role":"GUARD"}


def compare_content():
    previous=json_file(PREV/"bound-package-members.json")
    with ZipFile(ROOT/previous["baseline"]["path"]) as j:
        baseline={name:sha(j.read(name)) for name in CLASSES}
        registered=role_factory(j.read(CLASSES[0]))
    known_assets=json_file(PREV/"t35-guard-weapon-clearance.json")["resource_entries"]
    item_overrides=set(known_assets)
    item_overrides.update("assets/minecraft/"+path for path in (
        "models/item/shield_blocking.json","models/item/crossbow_pulling_0.json",
        "textures/entity/shield_base.png","textures/entity/shield_base_nopattern.png"))
    rows={}
    for label,data in previous["release_and_candidate"].items():
        path=ROOT/data["archive"]["path"]
        with ZipFile(path) as root:
            jar_raw=root.read(data["embedded_jar"]["path"])
            assert sha(jar_raw)==data["embedded_jar"]["sha256"]
            with ZipFile(BytesIO(jar_raw)) as component:
                binaries={name:sha(component.read(name)) for name in CLASSES}
                core_overrides=sorted(set(component.namelist())&item_overrides)
                factory=role_factory(component.read(CLASSES[0]))
            del jar_raw
            resource_packs={}
            for n in sorted(root.namelist()):
                if n.startswith("overrides/resourcepacks/") and n.endswith(".zip"):
                    archive=root.read(n)
                    with ZipFile(BytesIO(archive)) as res:
                        resource_packs[n]={"sha256":sha(archive),
                            "matching_vanilla_overrides":sorted(set(res.namelist())&item_overrides)}
        rows[label]={"classes_sha256":binaries,"changed_from_baseline":[name for name in CLASSES
                       if baseline[name]!=binaries[name]],"dynasty_jar_item_overrides":core_overrides,
                     "imperial_soldier_factory":factory,
                     "declared_override_resource_packs":resource_packs}
    return {"baseline":previous["baseline"],"baseline_factory":registered,"member_reference_sha256":baseline,
            "packages":rows,"inspected_asset_names":sorted(item_overrides)}


def main():
    folder=ROOT/"src/main/java/com/dynasty"
    registration=folder/"client/DynastyClientEvents.java"
    layer=folder/"client/character/DynastyCharacterRenderer.java"
    model=folder/"client/character/DynastyCharacterModel.java"
    equip=folder/"army/ArmyRoster.java"
    assert "event.registerEntityRenderer(DynastyEntities.IMPERIAL_SOLDIER.get(),\n" in registration.read_text()
    assert "DynastyCharacterModel.Role.GUARD" in registration.read_text()
    assert "ctx" in registration.read_text().split("event.registerEntityRenderer(DynastyEntities.IMPERIAL_SOLDIER.get(),",1)[1].splitlines()[1]
    assert "handTransform(pose,left)" in layer.read_text()
    assert "THIRD_PERSON_LEFT_HAND:ItemDisplayContext.THIRD_PERSON_RIGHT_HAND" in layer.read_text()
    assert 'n(left?"left_hand":"right_hand").path(p);p.translate(0,.8/16,-.12/16);' in model.read_text()
    assert "new ItemStack(role==1?Items.CROSSBOW:Items.IRON_SWORD)" in equip.read_text()
    assert "if(role==2)s.setItemSlot(EquipmentSlot.OFFHAND,new ItemStack(Items.SHIELD));" in equip.read_text()
    data={"status":"LOCAL_ASSET_AND_RENDERER_IDENTITY", "source_registration_and_equip":[pin(s) for s in (registration,layer,model,equip)],
          "vanilla_sources":source_members(),"retained_pack_bindings":compare_content(),
          "scope":"Inspected the Dynasty member and bundled override resource packs in both retained MRPACKs. "
                  "External dependencies, personal resource packs and the actual runtime instance are outside this evidence."}
    (HERE/"client-equipment-binding.json").write_text(json.dumps(data,indent=2)+"\n")
    for label,value in data["retained_pack_bindings"]["packages"].items():
        print(label,value["changed_from_baseline"],list(value["declared_override_resource_packs"]))


if __name__=="__main__":
    main()
