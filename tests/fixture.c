/* Create an offline test fixture with the Linux UAPI layout of this machine. */
#include <arpa/inet.h>
#include <linux/inet_diag.h>
#include <linux/netlink.h>
#include <linux/sock_diag.h>
#include <linux/tcp.h>
#include <stdio.h>

int main(void) {
    struct nlmsghdr header = {
        .nlmsg_type = SOCK_DIAG_BY_FAMILY, .nlmsg_seq = 1,
        .nlmsg_len = NLMSG_LENGTH(sizeof(struct inet_diag_msg)
                    + NLA_HDRLEN + sizeof(struct tcp_info))
    };
    struct inet_diag_msg msg = {
        .idiag_family = AF_INET, .idiag_state = 1,
        .idiag_uid = 111, .idiag_inode = 101
    };
    msg.id.idiag_sport = htons(5190);
    msg.id.idiag_dport = htons(443);
    inet_pton(AF_INET, "203.0.113.10", &msg.id.idiag_dst[0]);
    struct nlattr attr = {
        .nla_len = NLA_HDRLEN + sizeof(struct tcp_info),
        .nla_type = INET_DIAG_INFO
    };
    struct tcp_info info = { .tcpi_bytes_acked = 12345, .tcpi_bytes_received = 54321 };
    struct nlmsghdr end = { .nlmsg_type = NLMSG_DONE, .nlmsg_len = NLMSG_HDRLEN, .nlmsg_seq = 1 };
    fwrite(&header, sizeof(header), 1, stdout);
    fwrite(&msg, sizeof(msg), 1, stdout);
    fwrite(&attr, sizeof(attr), 1, stdout);
    fwrite(&info, sizeof(info), 1, stdout);
    fwrite(&end, sizeof(end), 1, stdout);
    return ferror(stdout);
}
