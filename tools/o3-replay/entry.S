# Copyright 2026 TOS Network
.text
.globl dispatch
.type dispatch, @function
dispatch:
.incbin "body.bin"
.size dispatch, .-dispatch
.section .note.GNU-stack,"",@progbits
