package com.dynasty.sweepdriver;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.Objects;
import java.util.UUID;

/**
 * Detached, JDK-only writer for a future audited sweep driver.
 * The integration supplies dedicated inherited streams and native channel fields.
 */
final class SweepProcessAttestation {
    static final String LOOPBACK = "127.0.0.1";
    private final String role;
    private final String binding;
    private final Mac authenticator;
    private final OutputStream evidence;
    private int sequence;
    private int listenerPort;
    private String listenerId;
    private boolean failed;

    private SweepProcessAttestation(String run, String planSha, String driverSha,
                                    String role, String session, byte[] key,
                                    OutputStream evidence) throws GeneralSecurityException {
        UUID uuid = UUID.fromString(session);
        require(uuid.version() == 4 && uuid.toString().equals(session), "Invalid process session");
        require(run.matches("sweeplb[0-9]{2,25}") && planSha.matches("[0-9a-f]{64}")
                && driverSha.matches("[0-9a-f]{64}"), "Invalid attempt or artifact identity");
        require("host".equals(role) || "peer".equals(role), "Invalid role");
        long pid = ProcessHandle.current().pid();
        require(pid > 0 && pid <= Integer.MAX_VALUE, "Invalid process ID");
        this.role = role;
        this.binding = String.join("\t", "DSWEEP1", run, planSha, driverSha, role, Long.toString(pid), session);
        this.authenticator = Mac.getInstance("HmacSHA256");
        this.authenticator.init(new SecretKeySpec(key, "HmacSHA256"));
        this.evidence = Objects.requireNonNull(evidence);
    }

    static SweepProcessAttestation attach(String run, String planSha, String driverSha,
                                          String role, String session, InputStream challenge,
                                          OutputStream evidence)
            throws IOException, GeneralSecurityException {
        byte[] key = challenge.readNBytes(32);
        try {
            require(key.length == 32 && challenge.read() == -1, "Expected exactly one challenge");
            var writer = new SweepProcessAttestation(run, planSha, driverSha, role, session, key, evidence);
            writer.emit("hello", "-", 0, "-", 0, "-");
            return writer;
        } finally {
            Arrays.fill(key, (byte) 0);
        }
    }

    synchronized void listening(InetSocketAddress boundChannelAddress, String boundChannelId) throws IOException {
        require(role.equals("host") && sequence == 1, "Invalid listener sequence");
        int port = loopbackPort(boundChannelAddress);
        checkChannel(boundChannelId);
        emit("listen", LOOPBACK, port, "-", 0, boundChannelId);
        listenerPort = port;
        listenerId = boundChannelId;
    }

    synchronized void joined(InetSocketAddress serverEndpoint, InetSocketAddress clientEndpoint,
                             String channelId) throws IOException {
        boolean host = role.equals("host");
        require(sequence == (host ? 2 : 1), "Invalid join sequence");
        int serverPort = loopbackPort(serverEndpoint);
        int sourcePort = loopbackPort(clientEndpoint);
        checkChannel(channelId);
        require(serverPort != sourcePort, "Invalid reciprocal TCP tuple");
        require(!host || (listenerPort == serverPort && listenerId.equals(channelId)),
                "Host listener changed before peer join");
        emit("join", LOOPBACK, serverPort, LOOPBACK, sourcePort, channelId);
    }

    private void emit(String stage, String listenerAddress, int listener, String peerAddress, int peer,
                      String channel) throws IOException {
        require(!failed, "Attestation stream already failed");
        String body = String.join("\t", binding, Integer.toString(sequence), stage,
                listenerAddress, Integer.toString(listener), peerAddress, Integer.toString(peer), channel);
        String tag = HexFormat.of().formatHex(authenticator.doFinal(body.getBytes(StandardCharsets.US_ASCII)));
        byte[] frame = (body + "\t" + tag + "\n").getBytes(StandardCharsets.US_ASCII);
        require(frame.length <= 768, "Attestation frame exceeds limit");
        try {
            evidence.write(frame);
            evidence.flush();
            sequence++;
        } catch (IOException failure) {
            failed = true;
            throw failure;
        }
    }

    private static int loopbackPort(InetSocketAddress endpoint) {
        require(endpoint.getAddress() != null && LOOPBACK.equals(endpoint.getAddress().getHostAddress())
                && endpoint.getPort() > 0, "Expected numeric IPv4 loopback with an assigned port");
        return endpoint.getPort();
    }

    private static void checkChannel(String value) {
        require(value.matches("[0-9a-f][0-9a-f-]{0,127}"), "Invalid native channel identity");
    }

    private static void require(boolean condition, String message) {
        if (!condition) throw new IllegalStateException(message);
    }
}
