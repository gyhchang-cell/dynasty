package local.mcmacro;

import java.io.*;
import java.lang.instrument.Instrumentation;
import java.lang.reflect.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.Executor;
import java.util.concurrent.atomic.AtomicBoolean;

/** Read-only snapshots on the client executor. No transformers or game writes. */
public final class CompatAgent {
    private static Session current;
    public static synchronized void agentmain(String args, Instrumentation instrumentation) throws Exception {
        String[] parts=args.split(",",-1);
        if(parts.length!=3 || !parts[1].matches("[A-Fa-f0-9-]{36}") || !parts[2].matches("(?:1\\.[0-9]+(?:\\.[0-9]+)?|26\\.[0-9]+(?:\\.[0-9]+)?)")) throw new IllegalArgumentException("session/version");
        Set<String> permitted=new HashSet<String>();
        try(BufferedReader r=new BufferedReader(new InputStreamReader(CompatAgent.class.getResourceAsStream("profiles/versions.txt"),StandardCharsets.UTF_8))) {
            String s;while((s=r.readLine())!=null) permitted.add(s);
        }
        if(!permitted.contains(parts[2])) throw new IllegalArgumentException("Unverified client version");
        int port=Integer.parseInt(parts[0]);
        if(port<1024 || port>65535) throw new IllegalArgumentException("port");
        Set<String> loaded=new HashSet<String>();ClassLoader loader=null;
        for(Class<?> c:instrumentation.getAllLoadedClasses()) {
            loaded.add(c.getName());
            if(c.getName().equals("net.minecraft.client.Minecraft")) loader=c.getClassLoader();
        }
        Exception failure=null;
        List<String> profiles=new ArrayList<String>();
        try(BufferedReader r=new BufferedReader(new InputStreamReader(CompatAgent.class.getResourceAsStream("profiles/index.txt"),StandardCharsets.UTF_8))) {
            String s;while((s=r.readLine())!=null) if(s.matches("[0-9.]+(?:-intermediary|-srg)?")) profiles.add(s);
        }
        boolean triedNamed=false;
        for(String version:profiles) {
            if(parts[2].startsWith("26.")) {if(!version.equals("1.21.4")) continue;}
            else if(!version.equals(parts[2]) && !version.startsWith(parts[2]+"-")) continue;
            Names names=Names.read(version);
            String client=names.classes.get("net.minecraft.client.Minecraft");
            for(boolean named:new boolean[]{true,false}) {
                if(named) {if(triedNamed || !loaded.contains("net.minecraft.client.Minecraft")) continue;triedNamed=true;}
                else if(parts[2].startsWith("26.") || !loaded.contains(client)) continue;
                try {
                    if(!named) for(Class<?> c:instrumentation.getAllLoadedClasses()) if(c.getName().equals(client)) {loader=c.getClassLoader();break;}
                    Access access=new Access(names,loader,named);
                    Session next=new Session(access,port,parts[1]);
                    if(current!=null) current.close();
                    current=next;next.start();return;
                } catch(Exception ex) {failure=ex;}
            }
        }
        throw new IllegalStateException("No matching read-only client profile",failure);
    }

    static final String MC="net.minecraft.client.Minecraft", ENTITY="net.minecraft.world.entity.Entity",
        PLAYER="net.minecraft.world.entity.player.Player", INV="net.minecraft.world.entity.player.Inventory",
        STACK="net.minecraft.world.item.ItemStack", STATE="net.minecraft.world.level.block.state.BlockBehaviour$BlockStateBase",
        POS="net.minecraft.core.BlockPos", VECI="net.minecraft.core.Vec3i", VEC="net.minecraft.world.phys.Vec3",
        KEY="net.minecraft.client.KeyMapping", BLOCK="net.minecraft.world.level.block.Block",
        BLOCKITEM="net.minecraft.world.item.BlockItem", REG="net.minecraft.core.Registry",
        REGISTRIES="net.minecraft.core.registries.BuiltInRegistries", HIT="net.minecraft.world.phys.HitResult",
        BLOCKHIT="net.minecraft.world.phys.BlockHitResult", OPTIONS="net.minecraft.client.Options";

    static final class Names {
        final Map<String,String> classes=new HashMap<String,String>(),fields=new HashMap<String,String>(),methods=new HashMap<String,String>();
        static Names read(String version) throws IOException {
            InputStream stream=CompatAgent.class.getResourceAsStream("profiles/"+version+".map");
            if(stream==null) throw new IOException("Missing profile "+version);
            Names n=new Names();
            try(BufferedReader reader=new BufferedReader(new InputStreamReader(stream,StandardCharsets.UTF_8))) {
                String line;
                while((line=reader.readLine())!=null) {
                    String[] p=line.split("\t",-1);
                    if(p.length==3 && p[0].equals("c")) n.classes.put(p[1],p[2]);
                    if(p.length==4 && p[0].equals("f")) n.fields.put(p[1]+"#"+p[2],p[3]);
                    if(p.length==5 && p[0].equals("m")) n.methods.put(p[1]+"#"+p[2]+"("+p[3]+")",p[4]);
                }
            }
            return n;
        }
    }
    /** Exact owner + parameter signature. Never select an arbitrary same-name overload. */
    static final class Access {
        final Names names;final ClassLoader loader;final boolean named;
        final Map<String,Class<?>> types=new HashMap<String,Class<?>>();
        final Map<String,Method> methods=new HashMap<String,Method>();
        final Map<String,Field> fields=new HashMap<String,Field>();
        Access(Names names,ClassLoader loader,boolean named) {this.names=names;this.loader=loader;this.named=named;}
        Class<?> type(String name) throws Exception {
            if(types.containsKey(name)) return types.get(name);
            Class<?> c;
            if(name.equals("int")) c=int.class;else if(name.equals("float")) c=float.class;
            else if(name.equals("double")) c=double.class;else if(name.equals("boolean")) c=boolean.class;
            else c=Class.forName(named?name:names.classes.getOrDefault(name,name),false,loader);
            types.put(name,c);return c;
        }
        Field field(String owner,String name) throws Exception {
            String id=owner+"#"+name;if(fields.containsKey(id)) return fields.get(id);
            Field f=type(owner).getDeclaredField(named?name:names.fields.getOrDefault(id,name));f.setAccessible(true);fields.put(id,f);return f;
        }
        Object get(String owner,String name,Object object) throws Exception {return field(owner,name).get(object);}
        Method method(String owner,String name,String params) throws Exception {
            String id=owner+"#"+name+"("+params+")";if(methods.containsKey(id)) return methods.get(id);
            String[] names=params.isEmpty()?new String[0]:params.split(",");Class<?>[] types=new Class<?>[names.length];
            for(int i=0;i<names.length;i++) types[i]=type(names[i]);
            Method m=type(owner).getDeclaredMethod(named?name:this.names.methods.getOrDefault(id,name),types);
            m.setAccessible(true);methods.put(id,m);return m;
        }
        Object call(String owner,String name,String params,Object object,Object... args) throws Exception {return method(owner,name,params).invoke(object,args);}
        Object optional(String owner,String name,Object object) {try{return call(owner,name,"",object);}catch(Exception ex){return null;}}
    }

    static final class Session {
        final Access a;final Object mc;final Executor executor;final DatagramSocket socket;final String token;
        final String registryOwner,groundMethod,trackerMethod,stateOwner,positionMethod,harvestMethod;
        final boolean inventoryField,abilitiesField,rotationFields,positionFields;
        final Map<String,String> identities=new HashMap<String,String>();
        final AtomicBoolean queued=new AtomicBoolean();
        volatile boolean closed,geometry=true;volatile long heartbeat=System.nanoTime();long sequence;
        Session(Access a,int port,String token) throws Exception {
            this.a=a;this.token=token;mc=a.call(MC,"getInstance","",null);
            if(!(mc instanceof Executor)) throw new IllegalStateException("Client executor unavailable");executor=(Executor)mc;
            // Resolve mandatory structure before connecting, without sampling or mutating the client.
            for(String f:new String[]{"player","level","mouseHandler","options","hitResult","rightClickDelay"}) a.field(MC,f);
            try {a.field(MC,"screen");} catch(NoSuchFieldException ex) {
                a.field(MC,"gui");a.method("net.minecraft.client.gui.Gui","screen","");
            }
            positionFields=useField(ENTITY,"getX","x");
            if(positionFields) {a.field(ENTITY,"y");a.field(ENTITY,"z");}
            else {a.method(ENTITY,"getY","");a.method(ENTITY,"getZ","");}
            inventoryField=useField(PLAYER,"getInventory","inventory");
            abilitiesField=useField(PLAYER,"getAbilities","abilities");
            rotationFields=useField(ENTITY,"getYRot","yRot");
            if(rotationFields) a.field(ENTITY,"xRot");else a.method(ENTITY,"getXRot","");
            a.method("net.minecraft.client.MouseHandler","isMouseGrabbed","");
            stateOwner=a.names.classes.containsKey(STATE)?STATE:"net.minecraft.world.level.block.state.BlockState";
            a.method(stateOwner,"getCollisionShape","net.minecraft.world.level.BlockGetter,"+POS+",net.minecraft.world.phys.shapes.CollisionContext");
            registryOwner=a.names.classes.containsKey(REGISTRIES)?REGISTRIES:REG;
            a.field(registryOwner,"ITEM");a.field(registryOwner,"BLOCK");
            String ground="onGround";
            try {a.method(ENTITY,ground,"");} catch(NoSuchMethodException ex) {
                ground="isOnGround";
                try {a.method(ENTITY,ground,"");} catch(NoSuchMethodException oldField) {ground=null;a.field(ENTITY,"onGround");}
            }
            groundMethod=ground;
            String position="blockPosition";
            try {a.method(ENTITY,position,"");} catch(NoSuchMethodException ex) {position="getCommandSenderBlockPosition";a.method(ENTITY,position,"");}
            positionMethod=position;
            String harvest="isCorrectToolForDrops";
            try {a.method(STACK,harvest,"net.minecraft.world.level.block.state.BlockState");} catch(NoSuchMethodException ex) {
                harvest="canDestroySpecial";a.method(STACK,harvest,"net.minecraft.world.level.block.state.BlockState");
            }
            harvestMethod=harvest;
            String tracker=null;
            try {a.method(MC,"getFrameTime","");} catch(NoSuchMethodException ex) {
                tracker="getDeltaTracker";
                try {a.method(MC,tracker,"");} catch(NoSuchMethodException oldName) {tracker="getTimer";a.method(MC,tracker,"");}
                a.method("net.minecraft.client.DeltaTracker","getGameTimeDeltaPartialTick","boolean");
            }
            trackerMethod=tracker;
            socket=new DatagramSocket(new InetSocketAddress("127.0.0.1",0));socket.connect(InetAddress.getByName("127.0.0.1"),port);socket.setSoTimeout(200);
        }
        void start() {
            Thread receive=new Thread(()->{
                byte[] bytes=new byte[128];
                while(!closed) try {
                    DatagramPacket packet=new DatagramPacket(bytes,bytes.length);socket.receive(packet);
                    String s=new String(bytes,0,packet.getLength(),StandardCharsets.UTF_8);
                    if(s.equals(token+" FULL") || s.equals(token+" LIGHT") || s.equals(token)) {
                        geometry=!s.endsWith(" LIGHT");heartbeat=System.nanoTime();
                    } else if(s.equals("STOP "+token)) close();
                } catch(SocketTimeoutException ex) {} catch(Exception ex) {close();}
            },"mcPvPmax compatibility heartbeat");receive.setDaemon(true);receive.start();
            Thread poll=new Thread(()->{
                while(!closed && System.nanoTime()-heartbeat<3_000_000_000L) {
                    if(queued.compareAndSet(false,true)) try {executor.execute(()->{
                        long began=System.nanoTime();
                        try {
                            Map<String,Object> out=snapshot(geometry);out.put("token",token);out.put("seq",++sequence);
                            out.put("age",(System.nanoTime()-began)/1e9);
                            byte[] bytes=json(out).getBytes(StandardCharsets.UTF_8);
                            if(!closed && bytes.length<64000) socket.send(new DatagramPacket(bytes,bytes.length));
                        } catch(Throwable ex) {close();} finally {queued.set(false);}
                    });} catch(Exception ex) {close();}
                    try {Thread.sleep(6);} catch(InterruptedException ex) {break;}
                }
                close();
            },"mcPvPmax compatibility snapshots");poll.setDaemon(true);poll.start();
        }
        void close() {closed=true;socket.close();}
        boolean useField(String owner,String getter,String field) throws Exception {
            try {a.method(owner,getter,"");return false;} catch(NoSuchMethodException ex) {a.field(owner,field);return true;}
        }
        Object call(String owner,String name,Object target) throws Exception {return a.call(owner,name,"",target);}
        double number(Object value) {return ((Number)value).doubleValue();}
        int integer(Object value) {return ((Number)value).intValue();}
        boolean bool(Object value) {return Boolean.TRUE.equals(value);}
        Object screen() throws Exception {
            try {return a.get(MC,"screen",mc);} catch(NoSuchFieldException ex) {
                return call("net.minecraft.client.gui.Gui","screen",a.get(MC,"gui",mc));
            }
        }
        Object pos(int x,int y,int z) throws Exception {return a.type(POS).getConstructor(int.class,int.class,int.class).newInstance(x,y,z);}
        Object state(Object world,Object pos) throws Exception {return a.call("net.minecraft.world.level.Level","getBlockState",POS,world,pos);}
        boolean full(Object state,Object world,Object at) throws Exception {return bool(a.call(stateOwner,"isCollisionShapeFullBlock","net.minecraft.world.level.BlockGetter,"+POS,state,world,at));}
        List<Integer> position(Object at) throws Exception {return Arrays.asList(integer(call(VECI,"getX",at)),integer(call(VECI,"getY",at)),integer(call(VECI,"getZ",at)));}
        List<Double> vector(Object v) throws Exception {return Arrays.asList(number(a.get(VEC,"x",v)),number(a.get(VEC,"y",v)),number(a.get(VEC,"z",v)));}
        String key(Object options,String field) throws Exception {return String.valueOf(call(KEY,"saveString",a.get(OPTIONS,field,options)));}
        String registryName(String registry,Object value) throws Exception {
            return String.valueOf(a.call(REG,"getKey","java.lang.Object",a.get(registryOwner,registry,null),value));
        }
        Map<String,Object> snapshot(boolean geometry) throws Exception {
            Map<String,Object> out=new LinkedHashMap<String,Object>();
            Object p=a.get(MC,"player",mc),w=a.get(MC,"level",mc),mouse=a.get(MC,"mouseHandler",mc);
            boolean active=p!=null && w!=null && screen()==null && !bool(call(MC,"isPaused",mc)) &&
                bool(call("net.minecraft.client.MouseHandler","isMouseGrabbed",mouse));
            if(active) active=bool(call("net.minecraft.world.entity.LivingEntity","isAlive",p)) && !bool(call(PLAYER,"isSpectator",p));
            out.put("active",active);out.put("geometry",geometry);
            if(!active) return out;
            Object options=a.get(MC,"options",mc),inventory=inventoryField?a.get(PLAYER,"inventory",p):call(PLAYER,"getInventory",p);
            double x=number(positionFields?a.get(ENTITY,"x",p):call(ENTITY,"getX",p));
            double y=number(positionFields?a.get(ENTITY,"y",p):call(ENTITY,"getY",p));
            double z=number(positionFields?a.get(ENTITY,"z",p):call(ENTITY,"getZ",p));
            List<Double> velocity=vector(call(ENTITY,"getDeltaMovement",p));
            double yaw=number(rotationFields?a.get(ENTITY,"yRot",p):call(ENTITY,"getYRot",p));
            double pitch=number(rotationFields?a.get(ENTITY,"xRot",p):call(ENTITY,"getXRot",p));
            // Old tick positions, not a guessed integration of the current velocity.
            double px=number(a.get(ENTITY,"xo",p)),py=number(a.get(ENTITY,"yo",p)),pz=number(a.get(ENTITY,"zo",p));
            out.put("v",Arrays.asList(x,y,z,velocity.get(0),velocity.get(1),velocity.get(2),yaw,pitch,px,py,pz));
            Object partial;
            if(trackerMethod==null) partial=call(MC,"getFrameTime",mc);
            else {
                Object tracker=call(MC,trackerMethod,mc);
                partial=a.call("net.minecraft.client.DeltaTracker","getGameTimeDeltaPartialTick","boolean",tracker,false);
            }
            out.put("partial",partial);out.put("world",System.identityHashCode(w));out.put("tick",a.get(ENTITY,"tickCount",p));
            out.put("ground",groundMethod==null?a.get(ENTITY,"onGround",p):call(ENTITY,groundMethod,p));out.put("sprinting",call(ENTITY,"isSprinting",p));
            out.put("flying",a.get("net.minecraft.world.entity.player.Abilities","flying",abilitiesField?a.get(PLAYER,"abilities",p):call(PLAYER,"getAbilities",p)));
            out.put("eyeHeight",call(ENTITY,"getEyeHeight",p));out.put("clickDelay",a.get(MC,"rightClickDelay",mc));
            out.put("useDown",call(KEY,"isDown",a.get(OPTIONS,"keyUse",options)));
            Object hit=a.get(MC,"hitResult",mc);appendHit(out,hit,"hit","face");
            Object reach=a.optional(PLAYER,"blockInteractionRange",p);
            if(reach==null) reach=bool(call(PLAYER,"isCreative",p))?5.0:4.5;
            Object logical=a.call(ENTITY,"pick","double,float,boolean",p,number(reach),1.0f,false);
            appendHit(out,logical,"useHit","useFace");
            Map<String,Object> bag=inventory(p,w,inventory,options,hit);out.put("inventory",bag);
            boolean heldBlock=false;
            for(Object row:(List<?>)bag.get("slots")) {Map<?,?> item=(Map<?,?>)row;if(item.get("slot").equals(bag.get("selected"))) heldBlock=Boolean.TRUE.equals(item.get("fullBlock"));}
            out.put("blocks",heldBlock);
            List<Object> solids=new ArrayList<Object>(),boxes=new ArrayList<Object>();
            if(geometry) {
                int bx=(int)Math.floor(x),by=(int)Math.floor(y),bz=(int)Math.floor(z);
                Object context=a.call("net.minecraft.world.phys.shapes.CollisionContext","of",ENTITY,null,p);
                for(int ix=bx-4;ix<=bx+4;ix++) for(int iz=bz-4;iz<=bz+4;iz++) for(int iy=by-3;iy<=by+4;iy++) {
                    Object at=pos(ix,iy,iz),s=state(w,at);
                    if(full(s,w,at)) solids.add(Arrays.asList(ix,iy,iz));
                    Object shape=a.call(stateOwner,"getCollisionShape","net.minecraft.world.level.BlockGetter,"+POS+",net.minecraft.world.phys.shapes.CollisionContext",s,w,at,context);
                    for(Object box:(List<?>)call("net.minecraft.world.phys.shapes.VoxelShape","toAabbs",shape)) {
                        List<Double> b=new ArrayList<Double>();String owner="net.minecraft.world.phys.AABB";
                        String[] fields={"minX","minY","minZ","maxX","maxY","maxZ"};
                        for(int j=0;j<6;j++) b.add(number(a.get(owner,fields[j],box))+(j%3==0?ix:j%3==1?iy:iz));
                        if(b.get(4)>y-0.1 && b.get(1)<y+4.1) boxes.add(b);
                        if(boxes.size()>2048) throw new IllegalStateException("Collision volume exceeds protocol");
                    }
                }
            }
            out.put("solid",solids);out.put("collisions",boxes);return out;
        }
        void appendHit(Map<String,Object> out,Object hit,String posKey,String faceKey) throws Exception {
            if(hit!=null && a.type(BLOCKHIT).isInstance(hit) && "BLOCK".equals(String.valueOf(call(HIT,"getType",hit)))) {
                out.put(posKey,position(call(BLOCKHIT,"getBlockPos",hit)));out.put(faceKey,String.valueOf(call(BLOCKHIT,"getDirection",hit)));
            }
        }
        Map<String,Object> inventory(Object p,Object world,Object inventory,Object options,Object hit) throws Exception {
            Map<String,Object> out=new LinkedHashMap<String,Object>();
            Object selected=a.optional(INV,"getSelectedSlot",inventory);
            if(selected==null) selected=a.get(INV,"selected",inventory);
            out.put("selected",selected);out.put("age",0);
            Object target=null,at=null;
            String hitKind=hit==null?"miss":String.valueOf(call(HIT,"getType",hit)).toLowerCase(Locale.ROOT);
            out.put("hitKind",hitKind);
            if(hitKind.equals("block")) {
                at=call(BLOCKHIT,"getBlockPos",hit);target=state(world,at);
                Object block=call(stateOwner,"getBlock",target),registry=a.get(registryOwner,"BLOCK",null);
                out.put("blockID",a.call(REG,"getId","java.lang.Object",registry,block));
                out.put("blockName",registryName("BLOCK",block));out.put("target",position(at));
                out.put("hardness",a.call(stateOwner,"getDestroySpeed","net.minecraft.world.level.BlockGetter,"+POS,target,world,at));
            }
            List<Object> slots=new ArrayList<Object>(),keys=new ArrayList<Object>(),blocked=new ArrayList<Object>();
            Object hotkeys=a.get(OPTIONS,"keyHotbarSlots",options),all=a.get(OPTIONS,"keyMappings",options);
            Set<Object> hotbar=new HashSet<Object>();
            for(int i=0;i<9;i++) {Object key=Array.get(hotkeys,i);hotbar.add(key);keys.add(legacyKey(String.valueOf(call(KEY,"saveString",key))));}
            for(int i=0;i<Array.getLength(all);i++) {Object key=Array.get(all,i);if(!hotbar.contains(key)) blocked.add(legacyKey(String.valueOf(call(KEY,"saveString",key))));}
            // Unknown/unbound keys are not permitted hotbar shortcuts.
            out.put("keys",keys);out.put("blockedKeys",new ArrayList<Object>(new LinkedHashSet<Object>(blocked)));
            for(int i=0;i<9;i++) {
                Object stack=a.call(INV,"getItem","int",inventory,i);
                if(bool(call(STACK,"isEmpty",stack))) continue;
                Object item=call(STACK,"getItem",stack);String id=registryName("ITEM",item);
                int count=integer(call(STACK,"getCount",stack));
                double score=1;
                if(target!=null) {
                    double base=number(a.call(STACK,"getDestroySpeed","net.minecraft.world.level.block.state.BlockState",stack,target));
                    boolean emptyHarvest;
                    if(stateOwner.equals(STATE)) emptyHarvest=!bool(call(stateOwner,"requiresCorrectToolForDrops",target));
                    else emptyHarvest=bool(call("net.minecraft.world.level.material.Material","isAlwaysDestroyable",call(stateOwner,"getMaterial",target)));
                    boolean harvest=emptyHarvest || bool(a.call(STACK,harvestMethod,"net.minecraft.world.level.block.state.BlockState",stack,target));
                    score=relativeScore(base,base>1?efficiency(stack):0,emptyHarvest,harvest);
                }
                boolean full=false,isBlock=a.type(BLOCKITEM).isInstance(item);
                if(isBlock) {
                    Object block=call(BLOCKITEM,"getBlock",item),s=call(BLOCK,"defaultBlockState",block);
                    full=full(s,world,call(ENTITY,positionMethod,p));
                }
                String kind=isBlock?"block":id.endsWith("_sword")?"sword":
                    (id.endsWith("_axe") || id.endsWith("_pickaxe") || id.endsWith("_shovel") || id.endsWith("_hoe") || id.equals("minecraft:shears") || score>1)?"tool":"other";
                // Read components/NBT excluding stack count; exact materials are never substituted.
                Object components;
                try {components=call(STACK,"getComponentsPatch",stack);} catch(NoSuchMethodException ex) {components=call(STACK,"getTag",stack);}
                String material=id+"\u0000"+String.valueOf(components),identity=identities.get(material);
                if(identity==null) {
                    identity=id+"|"+digest(String.valueOf(components));
                    if(identities.size()>=64) identities.clear();
                    identities.put(material,identity);
                }
                Map<String,Object> row=new LinkedHashMap<String,Object>();row.put("slot",i);
                row.put("itemID",a.call(REG,"getId","java.lang.Object",a.get(registryOwner,"ITEM",null),item));
                row.put("metadata",0);row.put("count",count);row.put("identity",identity);row.put("kind",kind);
                row.put("fullBlock",full);row.put("score",score);slots.add(row);
            }
            out.put("slots",slots);return out;
        }
        int efficiency(Object stack) throws Exception {
            final String entries="net.minecraft.world.item.enchantment.ItemEnchantments";
            if(a.names.classes.containsKey(entries)) {
                Object enchantments=call(STACK,"getEnchantments",stack);
                for(Object entry:(Set<?>)call(entries,"entrySet",enchantments)) {
                    Map.Entry<?,?> e=(Map.Entry<?,?>)entry;
                    if(a.names.methods.containsKey(entries+"#getLevel(net.minecraft.world.item.enchantment.Enchantment)")) {
                        if("minecraft:efficiency".equals(registryName("ENCHANTMENT",e.getKey()))) return integer(e.getValue());
                        continue;
                    }
                    Optional<?> key=(Optional<?>)call("net.minecraft.core.Holder","unwrapKey",e.getKey());
                    if(!key.isPresent()) continue;
                    Object id=a.optional("net.minecraft.resources.ResourceKey","identifier",key.get());
                    if(id==null) id=call("net.minecraft.resources.ResourceKey","location",key.get());
                    if("minecraft:efficiency".equals(String.valueOf(id))) return integer(e.getValue());
                }
            } else {
                Map<?,?> values=(Map<?,?>)a.call("net.minecraft.world.item.enchantment.EnchantmentHelper","getEnchantments",STACK,null,stack);
                for(Map.Entry<?,?> e:values.entrySet()) if("minecraft:efficiency".equals(registryName("ENCHANTMENT",e.getKey()))) return integer(e.getValue());
            }
            return 0;
        }
    }
    static double relativeScore(double base,int efficiency,boolean emptyHarvest,boolean harvest) {
        if(efficiency<0 || efficiency>255) throw new IllegalArgumentException("enchantment level");
        if(base>1 && efficiency>0) base+=(double)efficiency*efficiency+1;
        // Normalize against actual empty-hand progress, whose policy score is 1.
        return base*(emptyHarvest?30.0:100.0)/(harvest?30.0:100.0);
    }
    static int legacyKey(String key) {
        String prefix="key.keyboard.";if(!key.startsWith(prefix)) return -1;
        String name=key.substring(prefix.length());
        String[] rows={"qwertyuiop","asdfghjkl","zxcvbnm"};int[] starts={16,30,44};
        if(name.length()==1) {
            for(int i=0;i<3;i++) {int at=rows[i].indexOf(name);if(at>=0) return starts[i]+at;}
            int digit="1234567890".indexOf(name);if(digit>=0) return digit+2;
        }
        return -1;
    }
    static String digest(String text) throws Exception {
        StringBuilder out=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8))) out.append(String.format(Locale.ROOT,"%02x",b&255));return out.toString();
    }
    static String json(Object object) {
        if(object==null) return "null";
        if(object instanceof Number) {double d=((Number)object).doubleValue();if(!Double.isFinite(d)) throw new IllegalArgumentException("Non-finite snapshot");return object.toString();}
        if(object instanceof Boolean) return object.toString();
        if(object instanceof Map) {StringBuilder b=new StringBuilder("{");for(Map.Entry<?,?> e:((Map<?,?>)object).entrySet()) {if(b.length()>1)b.append(',');b.append(json(e.getKey().toString())).append(':').append(json(e.getValue()));}return b.append('}').toString();}
        if(object instanceof Iterable) {StringBuilder b=new StringBuilder("[");for(Object v:(Iterable<?>)object) {if(b.length()>1)b.append(',');b.append(json(v));}return b.append(']').toString();}
        StringBuilder b=new StringBuilder("\"");for(char c:object.toString().toCharArray()) {
            if(c=='"' || c=='\\') b.append('\\').append(c);else if(c<32) b.append(String.format(Locale.ROOT,"\\u%04x",(int)c));else b.append(c);
        }return b.append('"').toString();
    }
}
