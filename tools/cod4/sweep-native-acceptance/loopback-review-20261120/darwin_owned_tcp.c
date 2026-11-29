/* Compile-only candidate for the supervisor's independent socket observation.
 * This has no CLI or launch path. Only an owned, live session leader is eligible.
 */
#include <arpa/inet.h>
#include <errno.h>
#include <inttypes.h>
#include <libproc.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/proc_info.h>
#include <unistd.h>

#define SWEEP_MAX_FDS 4096

struct sweep_tcp {
    char id[33];
    int family;
    int state;
    char local[INET6_ADDRSTRLEN];
    char remote[INET6_ADDRSTRLEN];
    uint16_t local_port;
    uint16_t remote_port;
};

static int fail(int error) {
    errno = error;
    return -1;
}

static int owned_leader(pid_t pid, uint64_t birth_seconds, uint64_t birth_micros) {
    struct proc_bsdinfo info = {0};
    if (pid <= 1 || birth_seconds == 0 || birth_micros >= 1000000 ||
        proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, sizeof(info)) != sizeof(info)) {
        return 0;
    }
    return info.pbi_pid == (uint32_t)pid && info.pbi_ppid == (uint32_t)getpid() &&
        info.pbi_uid == geteuid() && info.pbi_pgid == (uint32_t)pid &&
        info.pbi_start_tvsec == birth_seconds && info.pbi_start_tvusec == birth_micros &&
        getpgid(pid) == pid && getsid(pid) == pid;
}

static int compare_fd(const void *lhs, const void *rhs) {
    const struct proc_fdinfo *a = lhs, *b = rhs;
    return (a->proc_fd > b->proc_fd) - (a->proc_fd < b->proc_fd);
}

static int fd_list(pid_t pid, struct proc_fdinfo *out) {
    const int capacity = SWEEP_MAX_FDS * sizeof(*out);
    int bytes = proc_pidinfo(pid, PROC_PIDLISTFDS, 0, out, capacity);
    if (bytes <= 0 || bytes >= capacity || bytes % (int)sizeof(*out) != 0) {
        return fail(EAGAIN);
    }
    int count = bytes / (int)sizeof(*out);
    qsort(out, (size_t)count, sizeof(*out), compare_fd);
    for (int index = 1; index < count; index++) {
        if (out[index - 1].proc_fd >= out[index].proc_fd) {
            return fail(EAGAIN);
        }
    }
    return count;
}

static int describe_tcp(const struct socket_info *socket, struct sweep_tcp *output) {
    if ((socket->soi_family != AF_INET && socket->soi_family != AF_INET6) ||
        socket->soi_type != SOCK_STREAM ||
        (socket->soi_protocol != IPPROTO_TCP && socket->soi_protocol != 0)) {
        return 0;
    }
    if (socket->soi_kind != SOCKINFO_TCP || socket->soi_so == 0) {
        return fail(EAGAIN);
    }
    const struct tcp_sockinfo *tcp = &socket->soi_proto.pri_tcp;
    const struct in_sockinfo *endpoint = &tcp->tcpsi_ini;
    if (endpoint->insi_gencnt == 0 || endpoint->insi_lport < 0 ||
        endpoint->insi_lport > UINT16_MAX || endpoint->insi_fport < 0 ||
        endpoint->insi_fport > UINT16_MAX || tcp->tcpsi_state < TSI_S_CLOSED ||
        tcp->tcpsi_state > TSI_S_TIME_WAIT) {
        return fail(EAGAIN);
    }
    // Match only native IPv4. Preserve IPv6 and dual-stack listings so that an
    // accidental wildcard or mapped listener cannot vanish from the inventory.
    int family = socket->soi_family;
    if (family == AF_INET && endpoint->insi_vflag != INI_IPV4) {
        return fail(EAGAIN);
    }
    const void *local = family == AF_INET ? (const void *)&endpoint->insi_laddr.ina_46.i46a_addr4
                                         : (const void *)&endpoint->insi_laddr.ina_6;
    const void *remote = family == AF_INET ? (const void *)&endpoint->insi_faddr.ina_46.i46a_addr4
                                          : (const void *)&endpoint->insi_faddr.ina_6;
    if (inet_ntop(family, local, output->local, sizeof(output->local)) == NULL ||
        inet_ntop(family, remote, output->remote, sizeof(output->remote)) == NULL) {
        return -1;
    }
    output->family = family;
    output->state = tcp->tcpsi_state;
    output->local_port = ntohs((uint16_t)endpoint->insi_lport);
    output->remote_port = ntohs((uint16_t)endpoint->insi_fport);
    snprintf(output->id, sizeof(output->id), "%" PRIx64 "%016" PRIx64,
             endpoint->insi_gencnt, socket->soi_so);
    return 1;
}

static int same_tcp(const struct sweep_tcp *lhs, const struct sweep_tcp *rhs) {
    return lhs->family == rhs->family && lhs->state == rhs->state &&
        lhs->local_port == rhs->local_port && lhs->remote_port == rhs->remote_port &&
        strcmp(lhs->id, rhs->id) == 0 &&
        strcmp(lhs->local, rhs->local) == 0 && strcmp(lhs->remote, rhs->remote) == 0;
}

static int collect_tcp(pid_t pid, const struct proc_fdinfo *files, int fds,
                       struct sweep_tcp *rows, size_t capacity, size_t *count, int confirm) {
    size_t used = 0;
    for (int index = 0; index < fds; index++) {
        if (files[index].proc_fdtype != PROX_FDTYPE_SOCKET) {
            continue;
        }
        struct socket_fdinfo info = {0};
        if (proc_pidfdinfo(pid, files[index].proc_fd, PROC_PIDFDSOCKETINFO, &info, sizeof(info)) != sizeof(info)) {
            return fail(EAGAIN);
        }
        struct sweep_tcp row = {0};
        int observed = describe_tcp(&info.psi, &row);
        if (observed < 0) {
            return -1;
        }
        if (observed > 0) {
            if (used == capacity) {
                return fail(ENOSPC);
            }
            if (confirm) {
                if (used >= *count || !same_tcp(&rows[used], &row)) {
                    return fail(EAGAIN);
                }
            } else {
                rows[used] = row;
            }
            used++;
        }
    }
    if (confirm && used != *count) {
        return fail(EAGAIN);
    }
    *count = used;
    return 0;
}

/* On failure the caller must discard every row. Timestamp the successful
 * bracket in the supervisor, validate ownership before and after every call,
 * and never accept a PID obtained from an exported driver record.
 */
int sweep_observe_owned_tcp(pid_t pid, uint64_t birth_seconds, uint64_t birth_micros,
                            struct sweep_tcp *rows, size_t capacity, size_t *written);

int sweep_observe_owned_tcp(pid_t pid, uint64_t birth_seconds, uint64_t birth_micros,
                            struct sweep_tcp *rows, size_t capacity, size_t *written) {
    struct proc_fdinfo before[SWEEP_MAX_FDS], after[SWEEP_MAX_FDS];
    if (written == NULL) {
        return fail(EINVAL);
    }
    *written = 0;
    if (rows == NULL || capacity == 0 || !owned_leader(pid, birth_seconds, birth_micros)) {
        return fail(EPERM);
    }
    int fds = fd_list(pid, before);
    if (fds < 0) {
        return -1;
    }
    size_t used = 0;
    if (collect_tcp(pid, before, fds, rows, capacity, &used, 0) != 0 ||
        collect_tcp(pid, before, fds, rows, capacity, &used, 1) != 0) {
        return -1;
    }
    if (fd_list(pid, after) != fds || !owned_leader(pid, birth_seconds, birth_micros)) {
        return fail(EAGAIN);
    }
    for (int index = 0; index < fds; index++) {
        if (before[index].proc_fd != after[index].proc_fd || before[index].proc_fdtype != after[index].proc_fdtype) {
            return fail(EAGAIN);
        }
    }
    *written = used;
    return 0;
}
