#define _WIN32_WINNT 0x0601
#include "GameLogic/APPrivateBridgeOwner.h"
#include <iostream>

static int child(int argc, wchar_t** argv)
{
    if (argc != 11 || std::wstring(argv[1]) != L"--private-mapping"
        || std::wstring(argv[3]) != L"--private-stop" || std::wstring(argv[5]) != L"--private-accepted"
        || std::wstring(argv[7]) != L"--private-profile"
        || std::wstring(argv[9]) != L"--private-instance") return 31;
    HANDLE mapping = reinterpret_cast<HANDLE>(_wcstoui64(argv[2], NULL, 10));
    HANDLE stop = reinterpret_cast<HANDLE>(_wcstoui64(argv[4], NULL, 10));
    HANDLE accepted = reinterpret_cast<HANDLE>(_wcstoui64(argv[6], NULL, 10));
    void* write = MapViewOfFile(mapping, FILE_MAP_WRITE, 0, 0, 16388);
    if (write) { UnmapViewOfFile(write); return 32; }
    const BYTE* data = static_cast<const BYTE*>(MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, 16388));
    if (!data) return 33;
    BYTE mode = data[4];
    bool ok = data[0] == 1 && data[1] == 0 && data[2] == 0 && data[3] == 0;
    UnmapViewOfFile(data); CloseHandle(mapping);
    if (ok && mode == 44) { Sleep(10000); return 36; }
    if (mode != 42) return 37;
    if (!ok || !SetEvent(accepted)) return 34;
    DWORD wait = WaitForSingleObject(stop, 10000);
    CloseHandle(accepted); CloseHandle(stop);
    return wait == WAIT_OBJECT_0 ? 0 : 35;
}

int wmain(int argc, wchar_t** argv)
{
    if (argc > 1 && std::wstring(argv[1]) == L"--private-mapping") return child(argc, argv);
    if (argc != 2) return 41;
    std::string hash;
    for (const wchar_t* c = argv[1]; *c; ++c) hash += static_cast<char>(*c);
    wchar_t exe[32768];
    if (!GetModuleFileNameW(NULL, exe, 32768)) return 42;
    std::wstring profile(exe); profile.resize(profile.find_last_of(L'\\'));
    std::vector<BYTE> frame(5, 0); frame[0] = 1; frame[4] = 42;
    const std::string id = "0123456789abcdef0123456789abcdef";
    APPrivateBridge::Owner rejected;
    if (rejected.prepare(exe, std::string(64, '0'), id, frame, profile) || rejected.running()) return 43;
    APPrivateBridge::Owner owner;
    if (!owner.prepare(exe, hash, id, frame, profile) || !owner.running()) return 44;
    if (owner.prepare(exe, hash, id, frame, profile) || !owner.running()) return 45;
    if (!owner.begin() || owner.begin() || !owner.running()) return 46;
    if (!owner.requestStop()) return 47;
    for (int i = 0; i < 200 && owner.running(); ++i) Sleep(10);
    if (!owner.settled() || owner.requestStop()) return 48;
    APPrivateBridge::Owner timeout;
    frame[4] = 44;
    if (!timeout.prepare(exe, hash, id, frame, profile)) return 49;
    ULONGLONG started = GetTickCount64();
    if (timeout.begin() || GetTickCount64() - started > 6500) return 50;
    for (int i = 0; i < 200 && timeout.running(); ++i) Sleep(10);
    if (!timeout.settled()) return 51;
    APPrivateBridge::Owner exited;
    frame[4] = 43;
    if (!exited.prepare(exe, hash, id, frame, profile) || exited.begin()) return 52;
    for (int i = 0; i < 200 && exited.running(); ++i) Sleep(10);
    if (!exited.settled()) return 53;
    std::cout << "Native private owner: hash rejection, read-only handoff, acknowledgment, duplicate refusal, owned stop, bounded timeout and early exit passed\n";
    return 0;
}
