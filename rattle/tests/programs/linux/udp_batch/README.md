# Linux socket effects and batch boundaries

Copyright 2026 TOS Network

Run these explicit loopback targets from the Rattle module on x86-64 Linux.

```sh
bazel test //tests/programs/linux/udp_batch:udp_batch \
  //tests/programs/linux/backlog:backlog_test //tests/programs/linux/backlog:backlog.baseline_test
```

## Current surface

The [Rattle TCP test](../backlog/src/main.rt) exercises
`TcpListener::bind_with_backlog(addresses, backlog)`. The public function
rejects a backlog above 2147483647 before resolving addresses. Otherwise it
can perform name resolution, create sockets, set reuse options, bind and
listen, closing failed attempts. It returns the first listener or an error.
The operation remains partial and unconfined. Linux can cap the request.
The test accepts 0 and the signed maximum, connects and accepts at 4096 and
expects InvalidInput just above the maximum. Ordinary bind still requests 128.

Rattle has [scalar datagrams](../../../../library/third_party/rust/std/src/net/udp.rt),
[vectored messages without control data](../../../../library/std/src/io/messages.rt)
and [poll and epoll wrappers](../../../../library/std/src/os/linux.rt).
The batch calls and ancillary data below are an API proposal. The C test
exercises Linux directly. It does not prove a Rattle wrapper.

## Initial UDP scope

Start with bounded, nonempty IPv4 batches, one owned socket per operation,
independent buffers and nonblocking calls. The observable effects are
restricted to the selected descriptor and its batch.

| Proposed operation | Result and effects |
| --- | --- |
| Send a batch | Read payloads and destinations. Return the number accepted locally. Only that prefix may be counted as sent. Retry the suffix only. No remote delivery guarantee. |
| Receive a batch | Dequeue at most the number of slots. Only the returned prefix has valid lengths, payload and metadata. Distinguish a zero-byte datagram from no messages. Report payload and control truncation separately. |
| Enable packet info | Set IP_PKTINFO on the receiving socket. Decode the destination and interface only from a complete, correctly typed control record. |
| Wait for readability | Observe readiness without consuming input. Distinguish timeout from error. A later receive can still report WouldBlock. |

If no entry completes, report the OS error. A positive count cannot tell a
caller why the suffix stopped. The test leaves the second destination out
on an unconnected socket. Linux accepts the first message. Retrying just
the second exposes EDESTADDRREQ. Supplying the address then sends the
remaining byte. Each receive has two slots and one queued datagram.
The test checks the loopback destination and interface, then observes an
empty queue with a five-millisecond poll. The socket calls use MSG_DONTWAIT
so a readiness race cannot turn either batch into an unbounded wait.

This proposal leaves IPv6, segmentation, coalescing, congestion markings,
descriptor passing and a general asynchronous runtime for separate designs.
