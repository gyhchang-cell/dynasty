/* Run the POSIX transport against real private pipes and a synthetic JNI table. */
#include "com_dynasty_sweepdriver_SweepInheritedFd.h"

#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

struct fixture_array {
    jbyte bytes[32];
    jsize length;
};

static int java_error;

static jclass find_class(JNIEnv *env, const char *name) {
    (void)env;
    assert(strcmp(name, "java/io/IOException") == 0);
    return (jclass)&java_error;
}

static jint throw_new(JNIEnv *env, jclass cls, const char *message) {
    (void)env;
    assert(cls == (jclass)&java_error && message[0] != '\0');
    java_error++;
    return 0;
}

static jsize array_length(JNIEnv *env, jarray array) {
    (void)env;
    return ((struct fixture_array *)array)->length;
}

static void get_region(JNIEnv *env, jbyteArray array, jsize offset, jsize count, jbyte *out) {
    (void)env;
    struct fixture_array *fixture = (struct fixture_array *)array;
    assert(offset >= 0 && count >= 0 && offset + count <= fixture->length);
    memcpy(out, fixture->bytes + offset, (size_t)count);
}

static void set_region(JNIEnv *env, jbyteArray array, jsize offset, jsize count, const jbyte *in) {
    (void)env;
    struct fixture_array *fixture = (struct fixture_array *)array;
    assert(offset >= 0 && count >= 0 && offset + count <= fixture->length);
    memcpy(fixture->bytes + offset, in, (size_t)count);
}

static jboolean exception_check(JNIEnv *env) {
    (void)env;
    return java_error ? JNI_TRUE : JNI_FALSE;
}

int main(void) {
    const struct JNINativeInterface_ calls = {
        .FindClass = find_class, .ThrowNew = throw_new, .GetArrayLength = array_length,
        .GetByteArrayRegion = get_region, .SetByteArrayRegion = set_region, .ExceptionCheck = exception_check
    };
    JNIEnv env = &calls;
    int ends[2];
    assert(pipe(ends) == 0);
    Java_com_dynasty_sweepdriver_SweepInheritedFd_prepare(&env, NULL, ends[0], JNI_TRUE);
    assert(java_error == 1);
    java_error = 0;
    Java_com_dynasty_sweepdriver_SweepInheritedFd_prepare(&env, NULL, ends[0], JNI_FALSE);
    Java_com_dynasty_sweepdriver_SweepInheritedFd_prepare(&env, NULL, ends[1], JNI_TRUE);
    assert(java_error == 0);
    assert((fcntl(ends[0], F_GETFD) & FD_CLOEXEC) != 0);
    assert((fcntl(ends[1], F_GETFD) & FD_CLOEXEC) != 0);

    struct fixture_array source = {.bytes = {0, 'a', 'b', 'c'}, .length = 32}, dest = {.length = 32};
    Java_com_dynasty_sweepdriver_SweepInheritedFd_writeTo(&env, NULL, ends[1], (jbyteArray)&source, 1, 3);
    jint count = Java_com_dynasty_sweepdriver_SweepInheritedFd_readFrom(&env, NULL, ends[0], (jbyteArray)&dest, 2, 7);
    assert(java_error == 0 && count == 3 && memcmp(dest.bytes + 2, "abc", 3) == 0);
    assert(Java_com_dynasty_sweepdriver_SweepInheritedFd_readFrom(&env, NULL, ends[0], (jbyteArray)&dest, 32, 1) == -1);
    assert(java_error == 1);
    java_error = 0;
    Java_com_dynasty_sweepdriver_SweepInheritedFd_closeFd(&env, NULL, ends[1]);
    assert(Java_com_dynasty_sweepdriver_SweepInheritedFd_readFrom(&env, NULL, ends[0], (jbyteArray)&dest, 0, 1) == -1);
    assert(java_error == 0);
    Java_com_dynasty_sweepdriver_SweepInheritedFd_closeFd(&env, NULL, ends[0]);
    assert(java_error == 0);

    assert(pipe(ends) == 0);
    Java_com_dynasty_sweepdriver_SweepInheritedFd_prepare(&env, NULL, ends[1], JNI_TRUE);
    assert(java_error == 0 && close(ends[0]) == 0);
    Java_com_dynasty_sweepdriver_SweepInheritedFd_writeTo(&env, NULL, ends[1], (jbyteArray)&source, 1, 3);
    assert(java_error == 1);
    assert(close(ends[1]) == 0);
    puts("Inherited-pipe mode, CLOEXEC, data, bounds, EOF and EPIPE verified with synthetic JNI.");
    return 0;
}
