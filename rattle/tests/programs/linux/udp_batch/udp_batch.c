// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

// A Linux oracle for the proposed effects. No Rattle syscall wrapper is
// assumed.
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <arpa/inet.h>
#include <errno.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#define CHECK(condition)                                                       \
  do {                                                                         \
    if (!(condition)) {                                                        \
      fprintf(stderr, "line %d: %s failed\n", __LINE__, #condition);           \
      return 1;                                                                \
    }                                                                          \
  } while (0)

static int receive_one(int fd, char expected) {
  struct pollfd event = {.fd = fd, .events = POLLIN};
  CHECK(poll(&event, 1, 1000) == 1 && event.revents == POLLIN);
  char bytes[2] = {0};
  struct iovec buffers[2] = {{bytes, 1}, {bytes + 1, 1}};
  union {
    struct cmsghdr alignment;
    unsigned char data[CMSG_SPACE(sizeof(struct in_pktinfo))];
  } control;
  struct mmsghdr slots[2] = {0};
  for (int i = 0; i < 2; i++) {
    slots[i].msg_hdr.msg_iov = &buffers[i];
    slots[i].msg_hdr.msg_iovlen = 1;
  }
  struct msghdr *first = &slots[0].msg_hdr;
  first->msg_control = control.data;
  first->msg_controllen = sizeof(control.data);
  CHECK(recvmmsg(fd, slots, 2, MSG_DONTWAIT, NULL) == 1);
  CHECK(slots[0].msg_len == 1 && bytes[0] == expected);
  CHECK(!(first->msg_flags & (MSG_CTRUNC | MSG_TRUNC)));
  struct cmsghdr *header = CMSG_FIRSTHDR(first);
  CHECK(header && header->cmsg_level == IPPROTO_IP &&
        header->cmsg_type == IP_PKTINFO);
  struct in_pktinfo info;
  CHECK(header->cmsg_len == CMSG_LEN(sizeof(info)));
  memcpy(&info, CMSG_DATA(header), sizeof(info));
  CHECK(info.ipi_ifindex > 0 && info.ipi_addr.s_addr == htonl(INADDR_LOOPBACK));
  CHECK(poll(&event, 1, 5) == 0);
  return 0;
}

int main(void) {
  int receiver = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
  int sender = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
  CHECK(receiver >= 0 && sender >= 0);
  struct sockaddr_in local = {.sin_family = AF_INET,
                              .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
  socklen_t size = sizeof(local);
  CHECK(bind(receiver, (struct sockaddr *)&local, size) == 0);
  CHECK(getsockname(receiver, (struct sockaddr *)&local, &size) == 0);
  int enable = 1;
  CHECK(setsockopt(receiver, IPPROTO_IP, IP_PKTINFO, &enable, sizeof(enable)) ==
        0);

  char data[] = "ab";
  struct iovec payloads[2] = {{data, 1}, {data + 1, 1}};
  struct mmsghdr batch[2] = {0};
  for (int i = 0; i < 2; i++) {
    batch[i].msg_hdr.msg_iov = &payloads[i];
    batch[i].msg_hdr.msg_iovlen = 1;
  }
  // Leave the second destination unset on an unconnected socket.
  batch[0].msg_hdr.msg_name = &local;
  batch[0].msg_hdr.msg_namelen = size;
  CHECK(sendmmsg(sender, batch, 2, MSG_DONTWAIT) == 1);
  CHECK(batch[0].msg_len == 1);
  CHECK(receive_one(receiver, 'a') == 0);
  CHECK(sendmmsg(sender, batch + 1, 1, MSG_DONTWAIT) == -1 &&
        errno == EDESTADDRREQ);
  batch[1].msg_hdr.msg_name = &local;
  batch[1].msg_hdr.msg_namelen = size;
  CHECK(sendmmsg(sender, batch + 1, 1, MSG_DONTWAIT) == 1);
  CHECK(batch[1].msg_len == 1);
  CHECK(receive_one(receiver, 'b') == 0);
  CHECK(close(sender) == 0);
  CHECK(close(receiver) == 0);
  return 0;
}
