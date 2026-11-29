package local.mcmacro;

import java.util.*;
import java.util.concurrent.Executor;
import java.nio.file.*;

/** Reflective reader contract tests: fake local world, no game attach or native input. */
public final class CompatAgentTest {
    static int checks;
    static void check(boolean ok,String why) {checks++;if(!ok)throw new AssertionError(why);}
    static final Map<Pos,State> blocks=new HashMap<Pos,State>();
    static final Client mc=new Client();
    public static class Client implements Executor {
        public Player player=new Player();public World level=new World();public Object screen;
        public Mouse mouseHandler=new Mouse();public Options options=new Options();public Hit hitResult=new BlockHit(new Pos(0,0,0));public int rightClickDelay;
        public static Client getInstance(){return mc;}public boolean isPaused(){return false;}
        public float getFrameTime(){return .5f;}
        public void execute(Runnable r){r.run();}
    }
    public static class Mouse {public boolean captured=true;public boolean isMouseGrabbed(){return captured;}}
    public static class Entity {
        public double xo=.5,yo=1,zo=.5;public int tickCount=5;
        public double getX(){return .5;}public double getY(){return 1;}public double getZ(){return .5;}
        public Vec getDeltaMovement(){return new Vec(.1,0,0);}public float getYRot(){return 90;}public float getXRot(){return 45;}
        public boolean onGround(){return true;}public boolean isSprinting(){return true;}public float getEyeHeight(){return 1.62f;}
        public Hit pick(double range,float partial,boolean liquid){return new BlockHit(new Pos(0,0,0));}
        public Pos blockPosition(){return new Pos(0,1,0);}
    }
    public static class Living extends Entity {public boolean isAlive(){return true;}}
    public static class Player extends Living {
        public Inv inventory=new Inv();public Inv getInventory(){return inventory;}public Abilities getAbilities(){return new Abilities();}
        public boolean isSpectator(){return false;}public boolean isCreative(){return false;}
    }
    public static class Abilities {public boolean flying;}
    public static class Inv {
        public int selected=0;public Stack[] slots=new Stack[9];public Inv(){Arrays.fill(slots,new Stack(null,0,""));}
        public Stack getItem(int i){return slots[i];}
    }
    public static class Key {public String text;public boolean down;public Key(String s){text=s;}public String saveString(){return text;}public boolean isDown(){return down;}}
    public static class Options {
        public Key keyUse=new Key("key.mouse.right");public Key[] keyHotbarSlots=new Key[9];public Key[] keyMappings;
        public Options(){for(int i=0;i<9;i++)keyHotbarSlots[i]=new Key("key.keyboard."+(i+1));keyMappings=new Key[10];System.arraycopy(keyHotbarSlots,0,keyMappings,0,9);keyMappings[9]=keyUse;}
    }
    public static class World {public State getBlockState(Pos p){return blocks.getOrDefault(p,new State(new Block("minecraft:air",false,0),0));}}
    public static class Pos {
        final int x,y,z;public Pos(int x,int y,int z){this.x=x;this.y=y;this.z=z;}
        public int getX(){return x;}public int getY(){return y;}public int getZ(){return z;}
        public boolean equals(Object x){return x instanceof Pos && ((Pos)x).x==this.x&&((Pos)x).y==y&&((Pos)x).z==z;}
        public int hashCode(){return Objects.hash(x,y,z);}
    }
    public static class Vec {public double x,y,z;public Vec(double x,double y,double z){this.x=x;this.y=y;this.z=z;}}
    public static class Box {public double minX=0,minY=0,minZ=0,maxX=1,maxY=1,maxZ=1;}
    public static class Shape {final boolean full,slab;public Shape(boolean full,boolean slab){this.full=full;this.slab=slab;}public List<Box> toAabbs(){if(!full&&!slab)return Collections.emptyList();Box b=new Box();if(slab)b.maxY=.5;return Arrays.asList(b);}}
    public static class Block {
        public String id;public boolean full;public int number;
        public Block(String id,boolean full,int number){this.id=id;this.full=full;this.number=number;}
        public State defaultBlockState(){return new State(this,1);}
    }
    public static class Context {
        public final Entity entity;Context(Entity e){entity=e;}public static Context of(Entity e){return new Context(e);}
    }
    public static class State {
        final Block block;final float hardness;public boolean slab;
        public State(Block b,float h){block=b;hardness=h;}
        public boolean isCollisionShapeFullBlock(World w,Pos p){return block.full;}
        public Shape getCollisionShape(World w,Pos p){return new Shape(false,false);}
        public Shape getCollisionShape(World w,Pos p,Context context){if(context.entity!=mc.player)throw new AssertionError("wrong entity collision context");return new Shape(block.full,slab);}
        public Block getBlock(){return block;}public float getDestroySpeed(World w,Pos p){return hardness;}
        public boolean requiresCorrectToolForDrops(){return block.id.equals("minecraft:obsidian");}
    }
    public static class Item {public String id;public int number;public Item(String id,int n){this.id=id;number=n;}}
    public static class BlockItem extends Item {
        final Block block;public BlockItem(Block b){super(b.id,b.number);block=b;}public Block getBlock(){return block;}
    }
    public static class Stack {
        final Item item;final int count;final String patch;public float speed=1;public boolean correct=true;public int efficiency;
        public Stack(Item i,int c,String patch){item=i;count=c;this.patch=patch;}
        public boolean isEmpty(){return item==null||count==0;}public Item getItem(){return item;}public int getCount(){return count;}
        public float getDestroySpeed(State s){return speed;}public boolean isCorrectToolForDrops(State s){return correct;}
        public Object getComponentsPatch(){return patch;}
        public Entries getEnchantments(){return new Entries(efficiency);}
    }
    public static class EnchantHelper {public static Map<Item,Integer> getEnchantments(Stack stack){return Collections.singletonMap(new Item("minecraft:efficiency",77),stack.efficiency);}}
    public static class Holder {final ResourceKey key=new ResourceKey();public Optional<ResourceKey> unwrapKey(){return Optional.of(key);}}
    public static class ResourceKey {public String identifier(){return "minecraft:efficiency";}public String location(){return identifier();}}
    public static class Entries {final int level;Entries(int level){this.level=level;}public Set<Map.Entry<Holder,Integer>> entrySet(){return Collections.singleton(new AbstractMap.SimpleEntry<Holder,Integer>(new Holder(),level));}}
    public static class Registry {
        public Object getKey(Object item){return item instanceof Item?((Item)item).id:((Block)item).id;}
        public int getId(Object item){return item instanceof Item?((Item)item).number:((Block)item).number;}
    }
    public static class Registries {public static Registry ITEM=new Registry(),BLOCK=new Registry(),ENCHANTMENT=new Registry();}
    public static class Hit {public String getType(){return "ENTITY";}}
    public static class BlockHit extends Hit {
        final Pos pos;public BlockHit(Pos p){pos=p;}public String getType(){return "BLOCK";}
        public Pos getBlockPos(){return pos;}public String getDirection(){return "UP";}
    }
    static CompatAgent.Access access() {
        CompatAgent.Names n=new CompatAgent.Names();
        Object[][] types={{CompatAgent.MC,Client.class},{CompatAgent.ENTITY,Entity.class},{"net.minecraft.world.entity.LivingEntity",Living.class},
            {CompatAgent.PLAYER,Player.class},{CompatAgent.INV,Inv.class},{"net.minecraft.client.MouseHandler",Mouse.class},
            {CompatAgent.STACK,Stack.class},{CompatAgent.STATE,State.class},{"net.minecraft.world.level.block.state.BlockState",State.class},
            {CompatAgent.POS,Pos.class},{CompatAgent.VECI,Pos.class},{CompatAgent.VEC,Vec.class},{CompatAgent.KEY,Key.class},
            {CompatAgent.OPTIONS,Options.class},{CompatAgent.BLOCK,Block.class},{CompatAgent.BLOCKITEM,BlockItem.class},
            {CompatAgent.REG,Registry.class},{CompatAgent.REGISTRIES,Registries.class},{CompatAgent.HIT,Hit.class},{CompatAgent.BLOCKHIT,BlockHit.class},
            {"net.minecraft.world.level.Level",World.class},{"net.minecraft.world.level.BlockGetter",World.class},
            {"net.minecraft.world.entity.player.Abilities",Abilities.class},{"net.minecraft.world.phys.AABB",Box.class},
            {"net.minecraft.world.phys.shapes.VoxelShape",Shape.class},{"net.minecraft.world.phys.shapes.CollisionContext",Context.class},
            {"net.minecraft.world.item.enchantment.EnchantmentHelper",EnchantHelper.class},{"net.minecraft.core.Holder",Holder.class},{"net.minecraft.resources.ResourceKey",ResourceKey.class}};
        for(Object[] row:types)n.classes.put((String)row[0],((Class<?>)row[1]).getName());
        return new CompatAgent.Access(n,CompatAgentTest.class.getClassLoader(),false);
    }
    @SuppressWarnings("unchecked")
    public static void main(String[] args)throws Exception {
        Block wool=new Block("minecraft:white_wool",true,26),bed=new Block("minecraft:red_bed",false,101);
        blocks.put(new Pos(0,0,0),new State(wool,.8f));
        State slab=new State(new Block("minecraft:stone_slab",false,102),2);slab.slab=true;blocks.put(new Pos(1,1,0),slab);
        mc.player.inventory.slots[0]=new Stack(new BlockItem(wool),4,"color:white");
        mc.player.inventory.slots[1]=new Stack(new Item("minecraft:diamond_pickaxe",201),1,"");mc.player.inventory.slots[1].speed=8;
        mc.player.inventory.slots[2]=new Stack(new Item("minecraft:diamond_sword",202),1,"");
        mc.player.inventory.slots[3]=new Stack(new BlockItem(wool),32,"color:white");
        mc.player.inventory.slots[4]=new Stack(new BlockItem(wool),64,"color:blue");
        mc.player.inventory.slots[5]=new Stack(new Item("minecraft:iron_pickaxe",203),1,"efficiency:5");mc.player.inventory.slots[5].speed=6;mc.player.inventory.slots[5].efficiency=5;
        CompatAgent.Session s=new CompatAgent.Session(access(),39021,"00000000-0000-0000-0000-000000000000");
        try {
            Map<String,Object> world=s.snapshot(true),bag=(Map<String,Object>)world.get("inventory");
            List<Map<String,Object>> slots=(List<Map<String,Object>>)bag.get("slots");
            check(Boolean.TRUE.equals(world.get("active")),"captured gameplay");check(Boolean.TRUE.equals(world.get("blocks")),"actual complete held block");
            check(((List<?>)world.get("solid")).size()==1,"only actual full support cubes");
            check(((List<?>)world.get("collisions")).size()==2,"support top and actual slab collision retained");
            check(bag.get("blockID").equals(26)&&bag.get("blockName").equals("minecraft:white_wool"),"modern ID26 is wool, not a bed");
            check(slots.get(0).get("identity").equals(slots.get(3).get("identity")),"count excluded from supply identity");
            check(!slots.get(0).get("identity").equals(slots.get(4).get("identity")),"components preserved in supply identity");
            check(slots.get(1).get("kind").equals("tool")&&slots.get(2).get("kind").equals("sword"),"hotbar discovery");
            check(((Number)slots.get(1).get("score")).doubleValue()==8,"actual base tool speed");
            check(((Number)slots.get(5).get("score")).doubleValue()==32,"Efficiency V iron outranks unenchanted diamond");
            check(CompatAgent.relativeScore(2,0,false,false)==2,"wooden pick without drops is faster than bare hand");
            check(Math.abs(CompatAgent.relativeScore(8,0,false,true)-8*100.0/30)<1e-9,"harvestability normalized to hand");
            CompatAgent.Access modern=access();modern.names.classes.put("net.minecraft.world.item.enchantment.ItemEnchantments",Entries.class.getName());
            CompatAgent.Session modernSession=new CompatAgent.Session(modern,39022,"00000000-0000-0000-0000-000000000000");
            try {check(modernSession.efficiency(mc.player.inventory.slots[5])==5,"component/holder enchantment branch");} finally{modernSession.close();}
            check(bag.get("keys").equals(Arrays.asList(2,3,4,5,6,7,8,9,10)),"modern number keys normalize");
            if(args.length>0)Files.write(Paths.get(args[0]),CompatAgent.json(world).getBytes("UTF-8"));
            mc.hitResult=new Hit();bag=(Map<String,Object>)s.snapshot(false).get("inventory");
            check(bag.get("hitKind").equals("entity")&&!bag.containsKey("target"),"entity never becomes mining target");
            check(((List<?>)s.snapshot(false).get("solid")).isEmpty(),"LIGHT snapshots omit geometry");
            blocks.put(new Pos(0,0,0),new State(bed,.2f));mc.hitResult=new BlockHit(new Pos(0,0,0));
            bag=(Map<String,Object>)s.snapshot(false).get("inventory");check(bag.get("blockName").equals("minecraft:red_bed"),"next target observed during same session");
            mc.screen=new Object();check(Boolean.FALSE.equals(s.snapshot(true).get("active")),"menu suspends");mc.screen=null;
            mc.mouseHandler.captured=false;check(Boolean.FALSE.equals(s.snapshot(true).get("active")),"uncaptured pointer suspends");mc.mouseHandler.captured=true;
            mc.player.inventory.selected=2;check(Boolean.FALSE.equals(s.snapshot(false).get("blocks")),"sword cannot be a bridge block");
            check(CompatAgent.legacyKey("key.mouse.left")==-1,"mouse hotbar rejected");check(CompatAgent.legacyKey("key.keyboard.r")==19,"physical R mapping");
            check(CompatAgent.json("\n\"\\").equals("\"\\u000a\\\"\\\\\""),"JSON escapes");
            try{CompatAgent.json(Double.NaN);throw new AssertionError("NaN accepted");}catch(IllegalArgumentException expected){checks++;}
            System.out.println("PASS "+checks+" compatibility snapshot checks; no game/native input");
        } finally {s.close();}
    }
}
