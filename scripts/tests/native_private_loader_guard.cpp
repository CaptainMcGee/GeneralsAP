#define _WIN32_WINNT 0x0601
#include "GameLogic/APPrivateBridgeOwner.h"
#include "GameLogic/APBridgeStatus.h"
#include <iostream>
int main()
{
    if (!APPrivateBridge::loaderEnvironmentAllowed()) return 1;
    const wchar_t* names[] = { L"DOTNET_STARTUP_HOOKS", L"DOTNET_ADDITIONAL_DEPS", L"DOTNET_ROOT_X64", L"CORECLR_ENABLE_PROFILING" };
    for (int i = 0; i < 4; ++i)
    {
        if (!SetEnvironmentVariableW(names[i], L"SYNTHETIC-OVERRIDE")) return 2;
        bool refused = !APPrivateBridge::loaderEnvironmentAllowed();
        SetEnvironmentVariableW(names[i], NULL);
        if (!refused || !APPrivateBridge::loaderEnvironmentAllowed()) return 3;
    }
    APBridgeStatus::Snapshot online;
    online.state = "connected"; online.acknowledged.insert(123);
    if (APBridgeStatus::requireOwnedState(online, false, false, false).state == "connected"
        || !APBridgeStatus::requireOwnedState(online, false, false, false).acknowledged.empty()) return 4;
    if (APBridgeStatus::requireOwnedState(online, false, true, false).state != "connecting"
        || APBridgeStatus::requireOwnedState(online, true, false, false).state != "connected") return 5;
    std::cout << "Loader override refusal and owned-liveness status checks passed; no child or socket\n";
    return 0;
}
