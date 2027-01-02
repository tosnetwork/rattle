// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0
// Drive the queue through a native message-only window without a desktop.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

extern long long forward_message(void *, unsigned long long);
extern void use_native(void *, void *, void *, void *);
extern int read_message(void *, unsigned long long);

static LRESULT CALLBACK dispatch(HWND window, UINT msg, WPARAM w, LPARAM l) {
  if (msg == WM_APP)
    return forward_message(window, w);
  return DefWindowProcW(window, msg, w, l);
}

int message_window(void) {
  use_native(VirtualAlloc, VirtualFree, AcquireSRWLockExclusive,
             ReleaseSRWLockExclusive);
  WNDCLASSW wc = {0};
  wc.lpfnWndProc = dispatch;
  wc.hInstance = GetModuleHandleW(0);
  wc.lpszClassName = L"RattleEventTest";
  if (!RegisterClassW(&wc))
    return 0;
  HWND h = CreateWindowExW(0, wc.lpszClassName, L"", 0, 0, 0, 0, 0,
                           HWND_MESSAGE, 0, wc.hInstance, 0);
  int ok = !!h;
  for (unsigned i = 0; ok && i < 5000; ++i)
    ok = SendMessageW(h, WM_APP, i, 0) == 7;
  for (unsigned i = 0; ok && i < 5000; ++i)
    ok = read_message(h, i);
  if (h)
    DestroyWindow(h);
  UnregisterClassW(wc.lpszClassName, wc.hInstance);
  return ok;
}
