#pragma once
#include "GameLogic/APPrivateBridgeWorker.h"
#include "GameLogic/APPrivateBridgePackage.h"
#ifdef _WIN32
#include <fstream>

namespace APPrivateBridgeMenu
{
    // Keep false until the combined callback->worker->managed lifecycle and
    // malformed-input checks pass, not merely a successful caller compile.
#ifdef GENERALS_AP_SYNTHETIC_CONNECTION_ACCEPTANCE
    const bool ACTIONS_VERIFIED = true; // Isolated acceptance binary, never release.
#else
    const bool ACTIONS_VERIFIED = false;
#endif
    inline bool read(const std::wstring& path, std::string& bytes)
    {
        std::ifstream input(path.c_str(), std::ios::binary);
        bytes.clear(); char chunk[1024];
        while (input && bytes.size() <= 8192)
        { input.read(chunk, sizeof(chunk)); bytes.append(chunk, static_cast<size_t>(input.gcount())); }
        return !input.bad() && !bytes.empty() && bytes.size() <= 8192;
    }
    inline bool utf8(const std::wstring& input, std::string& out)
    {
        if (input.size() > 4096) return false;
        if (input.empty()) { out.clear(); return true; }
        int count = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, input.c_str(), static_cast<int>(input.size()), NULL, 0, NULL, NULL);
        if (count <= 0) return false;
        out.resize(count);
        return WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, input.c_str(), static_cast<int>(input.size()), &out[0], count, NULL, NULL) == count;
    }
    inline bool quote(const std::string& value, std::string& out)
    {
        out += '"';
        for (size_t i = 0; i < value.size(); ++i)
        {
            unsigned char c = static_cast<unsigned char>(value[i]);
            if (c < 32 || c == 127) return false;
            if (c == '"' || c == '\\') out += '\\';
            out += value[i];
        }
        out += '"'; return true;
    }
    inline bool prepare(const std::wstring& activeProfile, const std::string& endpoint,
        const std::string& slot, const std::string& password, const std::map<std::string, std::string>& identity,
        APPrivateBridge::Worker::Task& task)
    {
        if (endpoint.empty() || endpoint.size() > 2048 || slot.empty() || slot.size() > 256 || password.size() > 1024) return false;
        if (endpoint.compare(0, 5, "ws://") != 0 && endpoint.compare(0, 6, "wss://") != 0) return false;
        wchar_t full[32768];
        DWORD count = GetFullPathNameW(activeProfile.c_str(), 32768, full, NULL);
        if (!count || count >= 32768) return false;
        std::wstring profile(full);
        while (!profile.empty() && profile[profile.size()-1] == L'\\') profile.resize(profile.size()-1);
        const std::wstring suffix = L"\\UserData\\Archipelago";
        if (profile.size() <= suffix.size() || _wcsicmp(profile.c_str() + profile.size() - suffix.size(), suffix.c_str())) return false;
        std::wstring root = profile.substr(0, profile.size() - suffix.size());
        std::string launch, package;
        APPrivateBridgePackage::Contract contract;
        if (!read(profile + L"\\Bridge-Launch.json", launch) || !read(root + L"\\Bridge\\Bridge-Package.json", package)
            || !APPrivateBridgePackage::parse(launch, package, contract,
#ifdef GENERALS_AP_SYNTHETIC_CONNECTION_ACCEPTANCE
                true
#else
                false
#endif
            )) return false;
        HCRYPTPROV provider = 0; BYTE random[16];
        if (!CryptAcquireContext(&provider, NULL, NULL, PROV_RSA_AES, CRYPT_VERIFYCONTEXT)) return false;
        bool generated = CryptGenRandom(provider, sizeof(random), random) != FALSE;
        CryptReleaseContext(provider, 0); if (!generated) return false;
        std::string instance; const char* hex = "0123456789abcdef";
        for (size_t i = 0; i < sizeof(random); ++i) { instance += hex[random[i] >> 4]; instance += hex[random[i] & 15]; }
        std::string path; if (!utf8(profile, path)) return false;
        std::map<std::string, std::string> fields = identity;
        if (fields.size() != 4 || !fields.count("seedId") || !fields.count("sessionNonce")
            || !fields.count("sourceHash") || !fields.count("combatProfileHash")) return false;
        fields["kind"] = "generalsap_private_connection"; fields["instanceId"] = instance;
        fields["profileDirectory"] = path; fields["endpoint"] = endpoint; fields["slotName"] = slot; fields["password"] = password;
        std::string json = "{\"schemaVersion\":1";
        bool encoded = true;
        for (std::map<std::string, std::string>::const_iterator it = fields.begin(); encoded && it != fields.end(); ++it)
        { json += ','; encoded = quote(it->first, json); json += ':'; encoded = encoded && quote(it->second, json); }
        json += '}';
        if (!fields["password"].empty()) SecureZeroMemory(&fields["password"][0], fields["password"].size());
        if (!encoded || json.size() > 16384)
        { if (!json.empty()) SecureZeroMemory(&json[0], json.size()); return false; }
        task.frame.resize(json.size() + 4);
        DWORD length = static_cast<DWORD>(json.size());
        for (int i = 0; i < 4; ++i) task.frame[i] = static_cast<BYTE>((length >> (8*i)) & 255);
        CopyMemory(&task.frame[4], json.data(), json.size()); SecureZeroMemory(&json[0], json.size());
        task.profile = profile; task.instance = instance;
        task.executable = root + L"\\Bridge\\GeneralsAPBridge.exe";
        task.executableHash = contract.hashes["GeneralsAPBridge.exe"];
        const char* dependencies[] = { "GeneralsAPBridge.dll", "GeneralsAPBridge.deps.json", "GeneralsAPBridge.runtimeconfig.json" };
        for (size_t i = 0; i < 3; ++i)
        {
            std::string name(dependencies[i]);
            task.dependencies.push_back(std::make_pair(root + L"\\Bridge\\" + std::wstring(name.begin(), name.end()), contract.hashes[name]));
        }
        return true;
    }
}
#endif
