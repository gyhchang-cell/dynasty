package com.dynasty.sweepdriver;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HexFormat;

/** Detached parser for an inherited supervisor-to-peer pipe. It opens no socket. */
final class SweepPeerEndpoint {
    private static final String SCHEMA = "DSWEEP1-PEER-ENDPOINT";
    private static final int MAX_OFFER = 384;

    // Invoke off the client tick thread. The supervisor closes this pipe after
    // one frame and the surrounding owned process deadline bounds the read.
    static InetSocketAddress read(InputStream control, byte[] peerKey, String run, String planSha, String driverSha)
            throws IOException, GeneralSecurityException {
        require(peerKey.length == 32, "Expected the private peer key");
        byte[] raw = control.readNBytes(MAX_OFFER + 1);
        require(raw.length > 0 && raw.length <= MAX_OFFER && raw[raw.length - 1] == '\n',
                "Malformed endpoint offer");
        for (byte value : raw) {
            require(value >= 0, "Non-ASCII endpoint offer");
        }
        String record = new String(raw, 0, raw.length - 1, StandardCharsets.US_ASCII);
        int tab = record.lastIndexOf('\t');
        require(tab >= 0, "Malformed endpoint offer");
        String body = record.substring(0, tab);
        String tag = record.substring(tab + 1);
        require(tag.matches("[0-9a-f]{64}"), "Invalid endpoint authenticator");
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(peerKey, "HmacSHA256"));
        byte[] derive = mac.doFinal(SCHEMA.getBytes(StandardCharsets.US_ASCII));
        try {
            mac.init(new SecretKeySpec(derive, "HmacSHA256"));
        } finally {
            Arrays.fill(derive, (byte) 0);
        }
        byte[] expected = mac.doFinal(body.getBytes(StandardCharsets.US_ASCII));
        require(MessageDigest.isEqual(expected, HexFormat.of().parseHex(tag)), "Endpoint authentication failed");
        String[] fields = body.split("\t", -1);
        require(fields.length == 7 && SCHEMA.equals(fields[0]) && run.equals(fields[1])
                && planSha.equals(fields[2]) && driverSha.equals(fields[3])
                && Long.toString(ProcessHandle.current().pid()).equals(fields[4])
                && "127.0.0.1".equals(fields[5]), "Endpoint offer differs from owned peer attempt");
        require(fields[6].matches("[1-9][0-9]{0,4}"), "Invalid endpoint port");
        int port = Integer.parseInt(fields[6]);
        require(port <= 65535, "Invalid endpoint port");
        return new InetSocketAddress(InetAddress.getByAddress(new byte[]{127, 0, 0, 1}), port);
    }

    private static void require(boolean condition, String message) throws IOException {
        if (!condition) throw new IOException(message);
    }

    private SweepPeerEndpoint() {}
}
