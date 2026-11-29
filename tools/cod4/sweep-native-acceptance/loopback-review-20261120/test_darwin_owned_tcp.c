/* Exercise the observer using synthetic kernel replies only. */
#include <arpa/inet.h>
#include <assert.h>
#include <libproc.h>
#include <sys/proc_info.h>
#include <unistd.h>

enum scenario {
    GOOD, FOREIGN_PARENT, WRONG_BIRTH, TRUNCATED_LIST, GROWING_LIST,
    SHORT_SOCKET, RECYCLED_SOCKET, V6_LISTENER, CHANGED_STATE
};

static enum scenario mode;
static int lists, socket_reads;
static int fake_pidinfo(int, int, uint64_t, void *, int);
static int fake_pidfdinfo(int, int, int, void *, int);
static pid_t fake_getpid(void) { return 400; }
static uid_t fake_geteuid(void) { return 501; }
static pid_t fake_group(pid_t pid) { return pid; }

#define proc_pidinfo fake_pidinfo
#define proc_pidfdinfo fake_pidfdinfo
#define getpid fake_getpid
#define geteuid fake_geteuid
#define getpgid fake_group
#define getsid fake_group
#include "darwin_owned_tcp.c"
#undef proc_pidinfo
#undef proc_pidfdinfo
#undef getpid
#undef geteuid
#undef getpgid
#undef getsid

static int fake_pidinfo(int pid, int flavor, uint64_t unused, void *out, int capacity) {
    (void)unused;
    assert(pid == 800);
    if (flavor == PROC_PIDTBSDINFO) {
        assert(capacity == sizeof(struct proc_bsdinfo));
        *(struct proc_bsdinfo *)out = (struct proc_bsdinfo){
            .pbi_pid = (uint32_t)pid, .pbi_ppid = mode == FOREIGN_PARENT ? 399 : 400,
            .pbi_uid = 501, .pbi_pgid = (uint32_t)pid,
            .pbi_start_tvsec = 1760000000, .pbi_start_tvusec = mode == WRONG_BIRTH ? 2 : 1,
        };
        return capacity;
    }
    assert(flavor == PROC_PIDLISTFDS);
    struct proc_fdinfo *table = out;
    lists++;
    if (mode == TRUNCATED_LIST) {
        return capacity;
    }
    table[0] = (struct proc_fdinfo){.proc_fd = 7, .proc_fdtype = PROX_FDTYPE_SOCKET};
    table[1] = (struct proc_fdinfo){.proc_fd = 8, .proc_fdtype = PROX_FDTYPE_PIPE};
    return (mode == GROWING_LIST && lists == 2 ? 2 : 1) * sizeof(*table);
}

static int fake_pidfdinfo(int pid, int fd, int flavor, void *out, int capacity) {
    assert(pid == 800 && fd == 7 && flavor == PROC_PIDFDSOCKETINFO);
    assert(capacity == sizeof(struct socket_fdinfo));
    if (mode == SHORT_SOCKET) {
        return capacity - 1;
    }
    socket_reads++;
    struct socket_fdinfo *sample = out;
    *sample = (struct socket_fdinfo){0};
    sample->psi.soi_family = mode == V6_LISTENER ? AF_INET6 : AF_INET;
    sample->psi.soi_type = SOCK_STREAM;
    sample->psi.soi_protocol = IPPROTO_TCP;
    sample->psi.soi_kind = SOCKINFO_TCP;
    sample->psi.soi_so = 0x108;
    struct tcp_sockinfo *tcp = &sample->psi.soi_proto.pri_tcp;
    tcp->tcpsi_state = mode == CHANGED_STATE && socket_reads == 2 ? TSI_S_ESTABLISHED : TSI_S_LISTEN;
    tcp->tcpsi_ini.insi_gencnt = mode == RECYCLED_SOCKET && socket_reads == 2 ? 26 : 25;
    tcp->tcpsi_ini.insi_lport = htons(43175);
    tcp->tcpsi_ini.insi_vflag = INI_IPV4;
    if (mode == V6_LISTENER) {
        tcp->tcpsi_ini.insi_vflag |= INI_IPV6;
        assert(inet_pton(AF_INET6, "::ffff:127.0.0.1", &tcp->tcpsi_ini.insi_laddr.ina_6) == 1);
    } else {
        assert(inet_pton(AF_INET, "127.0.0.1", &tcp->tcpsi_ini.insi_laddr.ina_46.i46a_addr4) == 1);
    }
    return capacity;
}

int main(void) {
    struct sweep_tcp row[1];
    const enum scenario rejected[] = {
        FOREIGN_PARENT, WRONG_BIRTH, TRUNCATED_LIST, GROWING_LIST,
        SHORT_SOCKET, RECYCLED_SOCKET, CHANGED_STATE,
    };
    for (size_t index = 0; index < sizeof(rejected) / sizeof(rejected[0]); index++) {
        lists = socket_reads = 0;
        mode = rejected[index];
        size_t written = 99;
        assert(sweep_observe_owned_tcp(800, 1760000000, 1, row, 1, &written) == -1);
        assert(written == 0);
    }
    size_t written;
    mode = GOOD;
    assert(sweep_observe_owned_tcp(800, 1760000000, 1, row, 1, &written) == 0);
    assert(written == 1 && row[0].family == AF_INET && row[0].state == TSI_S_LISTEN);
    assert(row[0].local_port == 43175 && row[0].remote_port == 0);
    assert(strcmp(row[0].local, "127.0.0.1") == 0);
    assert(strcmp(row[0].id, "190000000000000108") == 0);
    mode = V6_LISTENER;
    assert(sweep_observe_owned_tcp(800, 1760000000, 1, row, 1, &written) == 0);
    assert(written == 1 && row[0].family == AF_INET6);
    puts("9 synthetic Darwin sampler cases passed");
    return 0;
}
