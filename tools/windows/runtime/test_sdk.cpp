// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Adapt the ABI checks in OpenRattle 5d5a6c028b windows-sdk/check.py to
// emu.c's indirect calls. The x64 SDK supplies the reference declarations.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <cstdio>
#include <type_traits>

static_assert(sizeof(void *) == 8);

template <class Local, class Sdk> constexpr bool compatible() {
  if constexpr (std::is_void_v<Local> || std::is_void_v<Sdk>) {
    return std::is_same_v<Local, Sdk>;
  } else if constexpr (std::is_pointer_v<Local> && std::is_pointer_v<Sdk>) {
    using P = std::remove_pointer_t<Local>;
    using Q = std::remove_pointer_t<Sdk>;
    if constexpr (std::is_void_v<P> || std::is_void_v<Q>)
      return true;
    else
      return sizeof(P) == sizeof(Q);
  } else if constexpr (std::is_same_v<Sdk, LARGE_INTEGER>) {
    return std::is_integral_v<Local> && std::is_signed_v<Local> &&
           sizeof(Local) == sizeof(Sdk);
  } else {
    return std::is_integral_v<Local> &&
           (std::is_integral_v<Sdk> || std::is_enum_v<Sdk>) &&
           sizeof(Local) == sizeof(Sdk) &&
           (std::is_enum_v<Sdk> ||
            std::is_signed_v<Local> == std::is_signed_v<Sdk>);
  }
}

template <class R, class... A, class S, class... B>
constexpr bool matches(R(WINAPI *)(A...), S(WINAPI *)(B...)) {
  if constexpr (sizeof...(A) != sizeof...(B))
    return false;
  else
    return compatible<R, S>() && (compatible<A, B>() && ...);
}

// Guard against silently accepting different scalar widths, signedness,
// pointer outputs or argument counts when changing the comparison rules.
static_assert(!compatible<unsigned int, WORD>());
static_assert(!compatible<int, DWORD>());
static_assert(!compatible<double, LARGE_INTEGER>());
static_assert(!compatible<unsigned short *, LPDWORD>());
static_assert(!matches(static_cast<BOOL(WINAPI *)()>(nullptr), &::CloseHandle));

static bool exported(const char *dll, const char *name) {
  HMODULE module = LoadLibraryExA(dll, nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
  bool found = module && GetProcAddress(module, name);
  if (module)
    FreeLibrary(module);
  if (!found)
    std::fprintf(stderr, "Missing %s!%s\n", dll, name);
  return found;
}

#define API WINAPI
#include "sdk.inc"
