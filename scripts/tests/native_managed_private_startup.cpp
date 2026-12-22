#define _WIN32_WINNT 0x0601
#include "GameLogic/APPrivateBridgeOwner.h"
#include <fstream>
#include <iterator>
#include <iostream>

int wmain(int argc, wchar_t** argv)
{
    if (argc != 5) return 1;
    std::string hash; for (const wchar_t* c = argv[2]; *c; ++c) hash += static_cast<char>(*c);
    std::ifstream input(argv[3], std::ios::binary);
    std::vector<BYTE> frame((std::istreambuf_iterator<char>(input)), std::istreambuf_iterator<char>());
    if (frame.empty()) return 2;
    APPrivateBridge::Owner owner;
    if (!owner.prepare(argv[1], hash, "0123456789abcdef0123456789abcdef", frame, argv[4])) return 3;
    // Caller input also contains the secret; clear it immediately after handoff.
    SecureZeroMemory(&frame[0], frame.size()); frame.clear();
    if (!owner.begin()) return 4;
    std::wstring status = std::wstring(argv[4]) + L"\\Bridge-Status.json";
    bool written = false;
    for (int i = 0; i < 200 && owner.running(); ++i)
    {
        if (GetFileAttributesW(status.c_str()) != INVALID_FILE_ATTRIBUTES) { written = true; break; }
        Sleep(10);
    }
    if (!written || !owner.requestStop()) return 5;
    for (int i = 0; i < 200 && owner.running(); ++i) Sleep(10);
    if (!owner.settled()) return 6;
    std::cout << "Native-to-managed inherited handoff, admitted private profile, synthetic session and owned cancellation passed\n";
    return 0;
}
