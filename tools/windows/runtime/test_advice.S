# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
        .include "dispatch.S"
        .globl advise
# Windows x64 arguments are cell, base, length and advice. Use the
# test's own TLS slot and leave W below the dispatch return address.
advise:
        push rdi
        push rsi
        sub rsp, 104
        mov rax, [rcx+8]
        lea r11, [rsp-16]
        mov gs:[rax*8+0x1480], r11
        mov rdi, rdx
        mov rsi, r8
        mov rdx, r9
        mov eax, 28
        call dispatch
        add rsp, 104
        pop rsi
        pop rdi
        ret
