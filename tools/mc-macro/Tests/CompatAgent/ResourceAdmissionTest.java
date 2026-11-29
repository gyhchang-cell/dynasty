package local.mcmacro;

import java.io.*;
import java.lang.instrument.Instrumentation;
import java.lang.reflect.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.jar.JarFile;

/** Real old/new jars, no Minecraft classes, attach, sockets or native input. */
public final class ResourceAdmissionTest {
    static int checks,inspections;
    static void check(boolean value,String why){checks++;if(!value)throw new AssertionError(why);}
    static List<String> lines(InputStream stream)throws Exception {
        if(stream==null)throw new AssertionError("resource missing");
        List<String> result=new ArrayList<String>();
        try(BufferedReader r=new BufferedReader(new InputStreamReader(stream,StandardCharsets.UTF_8))){String l;while((l=r.readLine())!=null)result.add(l);}
        return result;
    }
    public static void main(String[] args)throws Exception {
        String agentName;
        try(JarFile jar=new JarFile(args[1])){agentName=jar.getManifest().getMainAttributes().getValue("Agent-Class");}
        try(URLClassLoader loader=new URLClassLoader(new URL[]{new File(args[0]).toURI().toURL(),new File(args[1]).toURI().toURL()},ResourceAdmissionTest.class.getClassLoader())) {
            Class<?> agent=Class.forName(agentName,true,loader);
            check(!lines(agent.getResourceAsStream("/profiles/index.txt")).contains("1.14.4"),"control: old jar really shadows the global resource");
            List<String> index=lines(agent.getResourceAsStream("profiles/index.txt"));
            check(index.contains("1.14.4"),"new namespace reads new profiles despite old jar first");
            List<String> versions=lines(agent.getResourceAsStream("profiles/versions.txt"));
            check(versions.size()==44&&versions.contains("26.3")&&versions.contains("26.1.2"),"new exact admission list isolated from old jar");
            Class<?> names=Class.forName(agentName+"$Names",true,loader);
            Method read=names.getDeclaredMethod("read",String.class);read.setAccessible(true);
            Object profile=read.invoke(null,"1.14.4");Field classes=names.getDeclaredField("classes");classes.setAccessible(true);
            check(args[2].equals(((Map<?,?>)classes.get(profile)).get("net.minecraft.client.Minecraft")),"exact new mapping read under overlapping jars");
            Instrumentation instrumentation=(Instrumentation)java.lang.reflect.Proxy.newProxyInstance(ResourceAdmissionTest.class.getClassLoader(),new Class<?>[]{Instrumentation.class},(proxy,m,a)->{
                if(m.getName().equals("getAllLoadedClasses")){inspections++;return new Class<?>[0];}
                throw new AssertionError("unexpected instrumentation call "+m.getName());
            });
            Method entry=agent.getMethod("agentmain",String.class,Instrumentation.class);
            String prefix="39021,00000000-0000-0000-0000-000000000000,";
            for(String version:versions) {
                try{entry.invoke(null,prefix+version,instrumentation);throw new AssertionError("unexpected game session");}
                catch(InvocationTargetException e){check(e.getCause() instanceof IllegalStateException,"known version reaches empty loaded-class scan: "+version);}
            }
            for(String version:new String[]{"26.4","26.1.9","1.12.2","1.14.3","1.20.1-srg","../1.14.4"}) {
                int before=inspections;
                try{entry.invoke(null,prefix+version,instrumentation);throw new AssertionError("unknown admitted");}
                catch(InvocationTargetException e){check(e.getCause() instanceof IllegalArgumentException&&before==inspections,"unknown rejected before inspecting JVM: "+version);}
            }
            System.out.println("PASS "+checks+" real dual-jar resources/admission checks; no game/attach/input");
        }
    }
}
