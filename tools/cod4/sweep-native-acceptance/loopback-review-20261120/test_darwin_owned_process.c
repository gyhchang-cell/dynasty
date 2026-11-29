/* Exercise libproc against one inert child with only inherited pipes. */
#include <assert.h>
#include <poll.h>
#include <sys/wait.h>

#include "darwin_owned_tcp.c"

int main(void) {
    int ready[2], hold[2];
    assert(pipe(ready) == 0 && pipe(hold) == 0);
    pid_t child = fork();
    assert(child >= 0);
    if (child == 0) {
        close(ready[0]);
        close(hold[1]);
        if (setsid() != getpid() || write(ready[1], "+", 1) != 1) {
            _exit(1);
        }
        close(ready[1]);
        char unused;
        while (read(hold[0], &unused, 1) < 0 && errno == EINTR) {
        }
        _exit(0);
    }
    close(ready[1]);
    close(hold[0]);
    struct pollfd notify = {.fd = ready[0], .events = POLLIN};
    char byte;
    assert(poll(&notify, 1, 3000) == 1 && read(ready[0], &byte, 1) == 1 && byte == '+');
    close(ready[0]);

    struct proc_bsdinfo identity = {0};
    assert(proc_pidinfo(child, PROC_PIDTBSDINFO, 0, &identity, sizeof(identity)) == sizeof(identity));
    assert(identity.pbi_ppid == (uint32_t)getpid() && identity.pbi_pgid == (uint32_t)child);
    struct sweep_tcp row;
    size_t count = 91;
    int result = sweep_observe_owned_tcp(child, identity.pbi_start_tvsec, identity.pbi_start_tvusec, &row, 1, &count);
    assert(result == 0 && count == 0);
    assert(sweep_observe_owned_tcp(child, identity.pbi_start_tvsec ^ 1, identity.pbi_start_tvusec,
                                   &row, 1, &count) == -1 && count == 0 && errno == EPERM);
    close(hold[1]);
    siginfo_t exited = {0};
    assert(waitid(P_PID, (id_t)child, &exited, WEXITED | WNOWAIT) == 0 && exited.si_pid == child);
    assert(sweep_observe_owned_tcp(child, identity.pbi_start_tvsec, identity.pbi_start_tvusec,
                                   &row, 1, &count) == -1 && count == 0 && errno == EPERM);
    int status = 0;
    assert(waitpid(child, &status, 0) == child && WIFEXITED(status) && WEXITSTATUS(status) == 0);
    puts("Owned child birth and empty TCP inventory proved. Changed birth and exited child rejected.");
    return 0;
}
