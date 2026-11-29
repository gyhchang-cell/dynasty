package com.dynasty.sweepdriver;

import io.netty.channel.socket.ServerSocketChannel;
import io.netty.channel.socket.SocketChannel;
import net.minecraft.network.Connection;

import java.io.IOException;
import java.net.InetSocketAddress;

/** Detached type-checked adapter from the existing native transport to signed evidence. */
final class SweepNativeAttestation {
    static void hostListening(SweepLoopback.Bound bound, SweepProcessAttestation witness) throws IOException {
        ServerSocketChannel listener = currentListener(bound);
        witness.listening(listener.localAddress(), listener.id().asLongText());
    }

    /**
     * The caller obtains the accepted connection from the exact expected peer
     * ServerPlayer in the existing server-thread permission and identity check.
     */
    static void hostJoined(SweepLoopback.Bound bound, Connection peerAtHost, SweepProcessAttestation witness)
            throws IOException {
        ServerSocketChannel listener = currentListener(bound);
        if (!(peerAtHost.channel() instanceof SocketChannel accepted) || !accepted.isActive()
                || accepted.parent() != listener || !listener.localAddress().equals(accepted.localAddress())) {
            throw new IOException("Expected the peer socket accepted by the bound server channel");
        }
        witness.joined(accepted.localAddress(), accepted.remoteAddress(), listener.id().asLongText());
    }

    /** The caller obtains the connection from the authorised peer client session after login. */
    static void peerJoined(Connection peer, InetSocketAddress authorised, SweepProcessAttestation witness)
            throws IOException {
        if (!(peer.channel() instanceof SocketChannel outgoing) || !outgoing.isActive()
                || outgoing.parent() != null || !authorised.equals(outgoing.remoteAddress())) {
            throw new IOException("Peer channel does not match the authorised endpoint");
        }
        witness.joined(outgoing.remoteAddress(), outgoing.localAddress(), outgoing.id().asLongText());
    }

    private static ServerSocketChannel currentListener(SweepLoopback.Bound bound) throws IOException {
        if (!bound.listener().isSuccess() || !(bound.listener().channel() instanceof ServerSocketChannel listener)
                || !listener.isActive() || bound.server().isPublished()
                || !bound.address().equals(listener.localAddress())) {
            throw new IOException("Current private server listener is no longer proved");
        }
        return listener;
    }

    private SweepNativeAttestation() {}
}
