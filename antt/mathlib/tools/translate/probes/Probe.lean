-- Copyright 2026 TOS Network
import Lean
theorem fourByte : "🌿".length = 1 := by decide
theorem viaList : (String.ofList ['🌿']).length = 1 := by decide
theorem threeByte : "海".length = 1 := by decide
theorem twoByte : "ö".length = 1 := by decide
mutual
inductive Marker where
  | build (enabled : Bool)
inductive Route where
  | empty
  | step (key : Marker) (next : Route)
end
def Marker.flag (m : Marker) : Bool := m.1
theorem markerFlag (b : Bool) : (Marker.build b).flag = b := rfl
theorem hugeLeft : Nat.shiftLeft (nat_lit 0) (nat_lit 18446744073709551616) = nat_lit 0 := rfl
theorem hugeRight : Nat.shiftRight (nat_lit 17) (nat_lit 18446744073709551616) = nat_lit 0 := rfl
