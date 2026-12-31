-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0
import X86User.Linux.External.Marshal

namespace X86.User.Linux

-- The address and count swap roles for iovcnt. Use distinct values and slots.
private def probes (n : U64) (expected : Nat) : Bool :=
  let words := [3#64, 4096#64, n]
  let ranges := [Param.inIovec 2, .outIovec 2, .outIovecPartial 2]
  let buffers := (Param.iovcnt 1).buffer words n :: ranges.map (·.buffer words 4096#64)
  buffers.all fun b => b.start == 4096#64 && b.size == expected

#guard probes 0#64 0
#guard probes 1#64 16
#guard probes 1024#64 16
#guard probes 1025#64 0

end X86.User.Linux
