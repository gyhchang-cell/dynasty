package com.dynasty.sweepdriver;

import io.netty.channel.socket.nio.NioServerSocketChannel;
import io.netty.channel.socket.nio.NioSocketChannel;

import java.io.IOException;
import java.net.StandardProtocolFamily;
import java.nio.channels.Channel;
import java.nio.channels.ServerSocketChannel;
import java.nio.channels.SocketChannel;

/** Detached, compile-only check for an explicit INET socket family on both roles. */
final class SweepIpv4Channels {
    static NioServerSocketChannel server() throws IOException {
        var channel = ServerSocketChannel.open(StandardProtocolFamily.INET);
        try {
            return new NioServerSocketChannel(channel);
        } catch (RuntimeException | Error failure) {
            closeAfterFailure(channel, failure);
            throw failure;
        }
    }

    static NioSocketChannel peer() throws IOException {
        var channel = SocketChannel.open(StandardProtocolFamily.INET);
        try {
            return new NioSocketChannel(channel);
        } catch (RuntimeException | Error failure) {
            closeAfterFailure(channel, failure);
            throw failure;
        }
    }

    private static void closeAfterFailure(Channel channel, Throwable failure) {
        try {
            channel.close();
        } catch (IOException closeFailure) {
            failure.addSuppressed(closeFailure);
        }
    }

    private SweepIpv4Channels() {}
}
