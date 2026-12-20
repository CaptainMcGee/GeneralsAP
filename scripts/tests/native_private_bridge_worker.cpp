#define _WIN32_WINNT 0x0601
#include "GameLogic/APPrivateBridgeWorker.h"
#include <iostream>
int wmain(int argc, wchar_t** argv)
{
    if (argc == 11 && std::wstring(argv[1]) == L"--private-mapping")
    {
        HANDLE mapping = reinterpret_cast<HANDLE>(_wcstoui64(argv[2], NULL, 10));
        HANDLE stop = reinterpret_cast<HANDLE>(_wcstoui64(argv[4], NULL, 10));
        HANDLE accepted = reinterpret_cast<HANDLE>(_wcstoui64(argv[6], NULL, 10));
        const BYTE* bytes = static_cast<const BYTE*>(MapViewOfFile(mapping, FILE_MAP_READ, 0, 0, 16388));
        if (!bytes || bytes[4] != 42) return 10;
        UnmapViewOfFile(bytes); CloseHandle(mapping);
        if (!SetEvent(accepted)) return 11;
        return WaitForSingleObject(stop, 10000) == WAIT_OBJECT_0 ? 0 : 12;
    }
    if (argc != 4) return 1;
    wchar_t exe[32768]; if (!GetModuleFileNameW(NULL, exe, 32768)) return 2;
    std::string hash; for (const wchar_t* c = argv[1]; *c; ++c) hash += static_cast<char>(*c);
    std::string dependencyHash; for (const wchar_t* c = argv[3]; *c; ++c) dependencyHash += static_cast<char>(*c);
    HANDLE baseline = CreateFileW(argv[2], GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (baseline == INVALID_HANDLE_VALUE) return 13;
    CloseHandle(baseline);
    std::wstring profile(exe); profile.resize(profile.find_last_of(L'\\'));
    APPrivateBridge::Worker worker;
    APPrivateBridge::Worker::Task task;
    task.executable = exe; task.profile = profile; task.executableHash = hash;
    task.instance = "0123456789abcdef0123456789abcdef";
    task.frame.assign(5, 0); task.frame[0] = 1; task.frame[4] = 42;
    task.dependencies.push_back(std::make_pair(std::wstring(argv[2]), dependencyHash));
    if (!worker.start(std::move(task))) return 3;
    for (int i = 0; i < 600 && worker.phase() == APPrivateBridge::Worker::Starting; ++i) Sleep(10);
    if (worker.phase() != APPrivateBridge::Worker::Ready) return 4;
    HANDLE mutation = CreateFileW(argv[2], GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (mutation != INVALID_HANDLE_VALUE) { CloseHandle(mutation); return 5; }
    APPrivateBridge::Worker::Task duplicate;
    duplicate.frame.assign(5, 42);
    if (worker.start(std::move(duplicate)) || !duplicate.frame.empty()) return 6;
    worker.requestStop();
    for (int i = 0; i < 500 && worker.phase() != APPrivateBridge::Worker::Exited; ++i) Sleep(10);
    if (worker.phase() != APPrivateBridge::Worker::Exited) return 7;
    std::cout << "Private worker: asynchronous admission, dependency pin, duplicate refusal and owned stop passed\n";
    return 0;
}
