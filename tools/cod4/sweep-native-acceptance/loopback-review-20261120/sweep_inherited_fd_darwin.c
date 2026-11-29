/* Compile-only JNI transport. No descriptor path is opened by this code. */
#include "com_dynasty_sweepdriver_SweepInheritedFd.h"

#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

enum { CHUNK_BYTES = 4096 };

static void io_error(JNIEnv *env, const char *message) {
    jclass cls = (*env)->FindClass(env, "java/io/IOException");
    if (cls != NULL) {
        (*env)->ThrowNew(env, cls, message);
    }
}

static int valid_range(JNIEnv *env, jint fd, jbyteArray bytes, jint offset, jint length) {
    if (fd < 3 || bytes == NULL) {
        io_error(env, "Invalid inherited pipe or buffer");
        return 0;
    }
    jsize size = (*env)->GetArrayLength(env, bytes);
    if (offset < 0 || length < 0 || offset > size || length > size - offset) {
        io_error(env, "Invalid inherited pipe buffer range");
        return 0;
    }
    return 1;
}

JNIEXPORT void JNICALL Java_com_dynasty_sweepdriver_SweepInheritedFd_prepare(
    JNIEnv *env, jclass cls, jint fd, jboolean output) {
    (void)cls;
    struct stat info;
    if (fd < 3 || fstat(fd, &info) != 0 || !S_ISFIFO(info.st_mode)) {
        io_error(env, "Expected an inherited pipe descriptor");
        return;
    }
    int flags = fcntl(fd, F_GETFD);
    int mode = fcntl(fd, F_GETFL);
    if (flags < 0 || mode < 0 || (mode & O_ACCMODE) != (output ? O_WRONLY : O_RDONLY) ||
        (mode & O_NONBLOCK) != 0 || fcntl(fd, F_SETFD, flags | FD_CLOEXEC) != 0 ||
        (output && fcntl(fd, F_SETNOSIGPIPE, 1) != 0)) {
        io_error(env, "Cannot adopt the inherited pipe in the required mode");
    }
}

JNIEXPORT jint JNICALL Java_com_dynasty_sweepdriver_SweepInheritedFd_readFrom(
    JNIEnv *env, jclass cls, jint fd, jbyteArray bytes, jint offset, jint length) {
    (void)cls;
    if (!valid_range(env, fd, bytes, offset, length)) {
        return -1;
    }
    if (length == 0) {
        return 0;
    }
    jbyte buffer[CHUNK_BYTES];
    size_t request = (size_t)(length < CHUNK_BYTES ? length : CHUNK_BYTES);
    ssize_t got;
    do {
        got = read(fd, buffer, request);
    } while (got < 0 && errno == EINTR);
    if (got < 0) {
        io_error(env, "Inherited pipe read failed");
        return -1;
    }
    if (got == 0) {
        return -1;
    }
    (*env)->SetByteArrayRegion(env, bytes, offset, (jsize)got, buffer);
    return (jint)got;
}

JNIEXPORT void JNICALL Java_com_dynasty_sweepdriver_SweepInheritedFd_writeTo(
    JNIEnv *env, jclass cls, jint fd, jbyteArray bytes, jint offset, jint length) {
    (void)cls;
    if (!valid_range(env, fd, bytes, offset, length)) {
        return;
    }
    jbyte buffer[CHUNK_BYTES];
    while (length > 0) {
        jint chunk = length < CHUNK_BYTES ? length : CHUNK_BYTES;
        (*env)->GetByteArrayRegion(env, bytes, offset, chunk, buffer);
        if ((*env)->ExceptionCheck(env)) {
            return;
        }
        jint sent = 0;
        while (sent < chunk) {
            ssize_t wrote = write(fd, buffer + sent, (size_t)(chunk - sent));
            if (wrote < 0 && errno == EINTR) {
                continue;
            }
            if (wrote <= 0) {
                io_error(env, "Inherited pipe write failed");
                return;
            }
            sent += (jint)wrote;
        }
        offset += chunk;
        length -= chunk;
    }
}

JNIEXPORT void JNICALL Java_com_dynasty_sweepdriver_SweepInheritedFd_closeFd(
    JNIEnv *env, jclass cls, jint fd) {
    (void)cls;
    if (fd < 3 || close(fd) != 0) {
        // Do not retry a close on a potentially reused descriptor.
        io_error(env, "Inherited pipe close failed");
    }
}
