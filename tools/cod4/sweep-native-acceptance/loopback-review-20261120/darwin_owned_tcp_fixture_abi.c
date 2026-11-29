/* Offline ABI shim. Loading this inside the spawning supervisor preserves parent identity. */
#include <stddef.h>
#include <sys/wait.h>

#include "darwin_owned_tcp.c"

_Static_assert(sizeof(pid_t) == 4 && sizeof(int) == 4, "unexpected Darwin integer layout");
_Static_assert(sizeof(struct sweep_tcp) == 140 && offsetof(struct sweep_tcp, family) == 36 &&
               offsetof(struct sweep_tcp, state) == 40 && offsetof(struct sweep_tcp, local) == 44 &&
               offsetof(struct sweep_tcp, remote) == 90 && offsetof(struct sweep_tcp, local_port) == 136 &&
               offsetof(struct sweep_tcp, remote_port) == 138, "unexpected Darwin socket row layout");
_Static_assert(AF_INET == 2 && AF_INET6 == 30 && TSI_S_LISTEN == 1 && TSI_S_ESTABLISHED == 4 &&
               TSI_S_CLOSED == 0 && TSI_S_TIME_WAIT == 10, "unexpected Darwin socket tags");

int sweep_fixture_capture_birth(pid_t pid, uint64_t birth[2]);

int sweep_fixture_capture_birth(pid_t pid, uint64_t birth[2]) {
    if (birth == NULL || pid <= 1) {
        return fail(EINVAL);
    }
    birth[0] = 0;
    birth[1] = 0;
    siginfo_t info = {0};
    if (waitid(P_PID, (id_t)pid, &info, WEXITED | WNOWAIT | WNOHANG) != 0 || info.si_pid != 0) {
        return fail(EPERM);
    }
    struct proc_bsdinfo data = {0};
    if (proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &data, sizeof(data)) != sizeof(data) ||
        !owned_leader(pid, data.pbi_start_tvsec, data.pbi_start_tvusec)) {
        return fail(EPERM);
    }
    birth[0] = data.pbi_start_tvsec;
    birth[1] = data.pbi_start_tvusec;
    return 0;
}
