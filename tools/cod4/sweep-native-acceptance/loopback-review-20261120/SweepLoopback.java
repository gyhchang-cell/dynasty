package com.dynasty.sweepdriver;

import io.netty.channel.ChannelFuture;
import io.netty.channel.local.LocalAddress;
import net.minecraft.client.server.IntegratedServer;
import net.minecraft.server.network.ServerConnectionListener;
import net.minecraftforge.fml.util.ObfuscationReflectionHelper;

import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.util.ArrayList;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Set;

/** Private sweep QA transport. The integrated server retains ownership of the listener. */
final class SweepLoopback {
    record Bound(IntegratedServer server, InetSocketAddress address, ChannelFuture listener) {
        void close() {
            listener.channel().close();
        }
    }

    static Bound bind(IntegratedServer server) throws IOException, ReflectiveOperationException {
        if (!server.isSameThread() || server.isPublished()) {
            throw new IllegalStateException("Expected an unpublished server on its own thread");
        }
        ServerConnectionListener connection = server.getConnection();
        if (!connection.running) {
            throw new IllegalStateException("Server listener already stopped");
        }

        // Forge 47.4.10 SRG name for ServerConnectionListener.channels.
        var field = ObfuscationReflectionHelper.findField(ServerConnectionListener.class, "f_9703_");
        if (!(field.get(connection) instanceof List<?> channels)) {
            throw new IllegalStateException("Expected the native listener list");
        }
        InetAddress loopback = InetAddress.getByAddress(new byte[]{127, 0, 0, 1});
        synchronized (channels) {
            Set<ChannelFuture> before = Collections.newSetFromMap(new IdentityHashMap<>());
            for (Object entry : channels) {
                if (!(entry instanceof ChannelFuture future)
                        || !(future.channel().localAddress() instanceof LocalAddress)) {
                    throw new IllegalStateException("Unexpected preexisting listener in private server");
                }
                before.add(future);
            }

            try {
                connection.startTcpServerListener(loopback, 0);
                List<ChannelFuture> added = new ArrayList<>();
                for (Object entry : channels) {
                    if (!(entry instanceof ChannelFuture future)) {
                        throw new IllegalStateException("Unexpected native listener entry");
                    }
                    if (!before.contains(future)) added.add(future);
                }
                if (added.size() != 1) {
                    throw new IllegalStateException("Expected one new native listener");
                }
                ChannelFuture future = added.get(0);
                if (!future.isSuccess() || !future.channel().isActive()
                        || !(future.channel().localAddress() instanceof InetSocketAddress address)
                        || !loopback.equals(address.getAddress()) || address.getPort() == 0
                        || server.isPublished()) {
                    throw new IllegalStateException("Native listener did not bind an unpublished IPv4 loopback endpoint");
                }
                return new Bound(server, address, future);
            } catch (IOException | RuntimeException | Error failure) {
                // Native bind and the snapshot use the same monitor. Close only new channels.
                for (Object entry : channels) {
                    if (entry instanceof ChannelFuture future && !before.contains(future)) {
                        future.channel().close();
                    }
                }
                throw failure;
            }
        }
    }

    private SweepLoopback() {}
}
