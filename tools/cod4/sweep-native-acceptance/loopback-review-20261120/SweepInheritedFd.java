package com.dynasty.sweepdriver;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Objects;

/** Direct pipe adoption candidate. The caller supplies already verified inherited descriptors. */
final class SweepInheritedFd {
    static InputStream input(int descriptor) throws IOException {
        prepare(descriptor, false);
        return new InputStream() {
            private int fd = descriptor;

            @Override
            public synchronized int read() throws IOException {
                byte[] one = new byte[1];
                return read(one, 0, 1) < 0 ? -1 : Byte.toUnsignedInt(one[0]);
            }

            @Override
            public synchronized int read(byte[] bytes, int offset, int length) throws IOException {
                Objects.checkFromIndexSize(offset, length, bytes.length);
                return readFrom(openDescriptor(fd), bytes, offset, length);
            }

            @Override
            public synchronized void close() throws IOException {
                int original = fd;
                fd = -1;
                if (original >= 0) closeFd(original);
            }
        };
    }

    static OutputStream output(int descriptor) throws IOException {
        prepare(descriptor, true);
        return new OutputStream() {
            private int fd = descriptor;

            @Override
            public synchronized void write(int value) throws IOException {
                write(new byte[]{(byte) value}, 0, 1);
            }

            @Override
            public synchronized void write(byte[] bytes, int offset, int length) throws IOException {
                Objects.checkFromIndexSize(offset, length, bytes.length);
                writeTo(openDescriptor(fd), bytes, offset, length);
            }

            @Override
            public synchronized void close() throws IOException {
                int original = fd;
                fd = -1;
                if (original >= 0) closeFd(original);
            }
        };
    }

    private static int openDescriptor(int fd) throws IOException {
        if (fd < 0) throw new IOException("Inherited pipe closed");
        return fd;
    }

    private static native void prepare(int fd, boolean output) throws IOException;
    private static native int readFrom(int fd, byte[] bytes, int offset, int length) throws IOException;
    private static native void writeTo(int fd, byte[] bytes, int offset, int length) throws IOException;
    private static native void closeFd(int fd) throws IOException;

    private SweepInheritedFd() {}
}
