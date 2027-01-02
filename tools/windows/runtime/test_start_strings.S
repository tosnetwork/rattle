# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
# Execute the production entry point and inspect the initial Rattle stack.
        .include "prestart.S"
        mov rcx, rsp
        sub rsp, 32
        call inspect_stack
        ud2
