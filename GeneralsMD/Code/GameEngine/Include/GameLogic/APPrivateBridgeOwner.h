#pragma once

// Windows-only dormant connection owner. No menu caller until inert-child
// qualification. Never use process enumeration, PID lookup or kill-by-name.
#ifdef _WIN32
#include <windows.h>
#include <wincrypt.h>
#include <string>
#include <vector>
#include <sstream>
#include <memory>
#pragma comment(lib, "advapi32.lib")

namespace APPrivateBridge
{
    // Reject ambient loader injection rather than changing machine/user
    // settings or silently launching different managed code than the package.
    inline bool loaderEnvironmentAllowed()
    {
        const wchar_t* names[] = {
            L"DOTNET_STARTUP_HOOKS", L"DOTNET_ADDITIONAL_DEPS", L"DOTNET_SHARED_STORE",
            L"DOTNET_ROOT", L"DOTNET_ROOT_X86", L"DOTNET_ROOT_X64", L"DOTNET_ROOT_ARM64", L"DOTNET_ROOT(x86)",
            L"DOTNET_ROLL_FORWARD", L"DOTNET_ROLL_FORWARD_TO_PRERELEASE",
            L"CORECLR_ENABLE_PROFILING", L"CORECLR_PROFILER", L"CORECLR_PROFILER_PATH",
            L"CORECLR_PROFILER_PATH_32", L"CORECLR_PROFILER_PATH_64",
            L"COR_ENABLE_PROFILING", L"COR_PROFILER", L"COR_PROFILER_PATH"
        };
        for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); ++i)
        {
            SetLastError(ERROR_SUCCESS);
            if (GetEnvironmentVariableW(names[i], NULL, 0) != 0) return false;
            DWORD error = GetLastError();
            if (error != ERROR_SUCCESS && error != ERROR_ENVVAR_NOT_FOUND) return false;
        }
        return true;
    }
    class Handle
    {
        HANDLE value;
        Handle(const Handle&);
        Handle& operator=(const Handle&);
    public:
        Handle() : value(NULL) {}
        ~Handle() { reset(); }
        HANDLE get() const { return value; }
        void reset(HANDLE next = NULL)
        {
            if (value && value != INVALID_HANDLE_VALUE) CloseHandle(value);
            value = next;
        }
    };

    inline bool matchesHash(HANDLE file, const std::string& expected)
    {
        if (expected.size() != 64) return false;
        HCRYPTPROV provider = 0;
        HCRYPTHASH hash = 0;
        if (!CryptAcquireContext(&provider, NULL, NULL, PROV_RSA_AES, CRYPT_VERIFYCONTEXT)) return false;
        bool ok = CryptCreateHash(provider, CALG_SHA_256, 0, 0, &hash) != FALSE;
        BYTE bytes[8192];
        DWORD count = 0;
        while (ok)
        {
            if (!ReadFile(file, bytes, sizeof(bytes), &count, NULL)) { ok = false; break; }
            if (!count) break;
            if (!CryptHashData(hash, bytes, count, 0)) ok = false;
        }
        BYTE digest[32]; DWORD size = sizeof(digest);
        if (ok) ok = CryptGetHashParam(hash, HP_HASHVAL, digest, &size, 0) != FALSE && size == 32;
        std::string actual;
        if (ok)
        {
            const char* hex = "0123456789abcdef";
            for (unsigned int i = 0; i < 32; ++i)
            { actual += hex[digest[i] >> 4]; actual += hex[digest[i] & 15]; }
        }
        if (hash) CryptDestroyHash(hash);
        CryptReleaseContext(provider, 0);
        return ok && actual == expected;
    }

    class Owner
    {
        Handle executable, job, process, stopSignal, startupThread, mapping, accepted, profileDirectory;
        std::vector<std::unique_ptr<Handle> > dependencies;
        void* secretView;
        void clearHandoff()
        {
            if (secretView)
            {
                SecureZeroMemory(secretView, 16388);
                UnmapViewOfFile(secretView); secretView = NULL;
            }
            mapping.reset();
        }
        Owner(const Owner&);
        Owner& operator=(const Owner&);
    public:
        Owner() : secretView(NULL) {}
        ~Owner()
        {
            // Closing the private kill-on-close job prevents an orphan on owner
            // destruction. Normal explicit stop should settle before this point.
            job.reset();
            clearHandoff();
        }
        bool running() const
        { return process.get() && WaitForSingleObject(process.get(), 0) == WAIT_TIMEOUT; }
        bool requestStop()
        { return running() && stopSignal.get() && SetEvent(stopSignal.get()) != FALSE; }
        bool settled() const
        { return process.get() && WaitForSingleObject(process.get(), 0) == WAIT_OBJECT_0; }
        bool terminateOwned()
        { return running() && job.get() && TerminateJobObject(job.get(), 1) != FALSE; }
        bool pinDependency(const std::wstring& path, const std::string& hash)
        {
            if (process.get()) return false;
            std::unique_ptr<Handle> file(new Handle());
            file->reset(CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ,
                NULL, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, NULL));
            BY_HANDLE_FILE_INFORMATION info = {};
            if (file->get() == INVALID_HANDLE_VALUE || !GetFileInformationByHandle(file->get(), &info)
                || (info.dwFileAttributes & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY))
                || !matchesHash(file->get(), hash)) return false;
            dependencies.push_back(std::move(file));
            return true;
        }

        // Caller must use trusted package metadata and an admitted isolated
        // profile. No production caller exists until fixture qualification.
        bool prepare(const std::wstring& exe, const std::string& sha256,
            const std::string& instance, const std::vector<BYTE>& frame, const std::wstring& profile)
        {
            if (process.get()) return false;
            bool ok = prepareInternal(exe, sha256, instance, frame, profile);
            if (!ok) { terminateOwned(); clearHandoff(); }
            return ok;
        }
    private:
        bool prepareInternal(const std::wstring& exe, const std::string& sha256,
            const std::string& instance, const std::vector<BYTE>& frame, const std::wstring& profile)
        {
            if (!loaderEnvironmentAllowed()) return false;
            if (process.get() || exe.empty() || exe.find(L'"') != std::wstring::npos
                || instance.size() != 32 || frame.size() < 4 || frame.size() > 16388) return false;
            DWORD payload = static_cast<DWORD>(frame[0]) | (static_cast<DWORD>(frame[1]) << 8)
                | (static_cast<DWORD>(frame[2]) << 16) | (static_cast<DWORD>(frame[3]) << 24);
            if (payload != frame.size() - 4) return false;
            for (size_t i = 0; i < instance.size(); ++i)
                if (!((instance[i] >= '0' && instance[i] <= '9') || (instance[i] >= 'a' && instance[i] <= 'f'))) return false;
            if (exe.size() < 3 || exe[1] != L':' || exe[2] != L'\\') return false;
            // Deny write/delete while verifying and for the child's lifetime.
            executable.reset(CreateFileW(exe.c_str(), GENERIC_READ, FILE_SHARE_READ,
                NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL));
            if (executable.get() == INVALID_HANDLE_VALUE || !matchesHash(executable.get(), sha256)) return false;
            wchar_t actualPath[32768];
            DWORD pathSize = GetFinalPathNameByHandleW(executable.get(), actualPath, 32768, FILE_NAME_NORMALIZED);
            if (!pathSize || pathSize >= 32768) return false;
            std::wstring canonical(actualPath);
            if (canonical.compare(0, 4, L"\\\\?\\") == 0) canonical.erase(0, 4);
            if (_wcsicmp(canonical.c_str(), exe.c_str()) != 0) return false;
            SECURITY_ATTRIBUTES inherit = { sizeof(SECURITY_ATTRIBUTES), NULL, TRUE };
            if (profile.size() < 3 || profile[1] != L':' || profile[2] != L'\\') return false;
            profileDirectory.reset(CreateFileW(profile.c_str(), 0, FILE_SHARE_READ | FILE_SHARE_WRITE,
                &inherit, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, NULL));
            BY_HANDLE_FILE_INFORMATION directoryInfo = {};
            if (profileDirectory.get() == INVALID_HANDLE_VALUE
                || !GetFileInformationByHandle(profileDirectory.get(), &directoryInfo)
                || !(directoryInfo.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)
                || (directoryInfo.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT)) return false;
            Handle read, nullOutput;
            mapping.reset(CreateFileMappingW(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, 16388, NULL));
            if (!mapping.get()) return false;
            secretView = MapViewOfFile(mapping.get(), FILE_MAP_WRITE, 0, 0, 16388);
            if (!secretView) return false;
            SecureZeroMemory(secretView, 16388);
            CopyMemory(secretView, &frame[0], frame.size());
            HANDLE readable = NULL;
            if (!DuplicateHandle(GetCurrentProcess(), mapping.get(), GetCurrentProcess(),
                &readable, FILE_MAP_READ, TRUE, 0)) { clearHandoff(); return false; }
            read.reset(readable);
            stopSignal.reset(CreateEventW(&inherit, TRUE, FALSE, NULL));
            accepted.reset(CreateEventW(&inherit, TRUE, FALSE, NULL));
            nullOutput.reset(CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                &inherit, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL));
            if (!stopSignal.get() || !accepted.get() || nullOutput.get() == INVALID_HANDLE_VALUE) return false;
            job.reset(CreateJobObjectW(NULL, NULL));
            JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits = {};
            limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            if (!job.get() || !SetInformationJobObject(job.get(), JobObjectExtendedLimitInformation,
                &limits, sizeof(limits))) return false;
            SIZE_T size = 0;
            InitializeProcThreadAttributeList(NULL, 1, 0, &size);
            std::vector<BYTE> attributes(size);
            STARTUPINFOEXW startup = {};
            startup.StartupInfo.cb = sizeof(startup);
            startup.lpAttributeList = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(&attributes[0]);
            if (!InitializeProcThreadAttributeList(startup.lpAttributeList, 1, 0, &size)) return false;
            HANDLE handles[] = { read.get(), stopSignal.get(), accepted.get(), nullOutput.get(), profileDirectory.get() };
            bool configured = UpdateProcThreadAttribute(startup.lpAttributeList, 0,
                PROC_THREAD_ATTRIBUTE_HANDLE_LIST, handles, sizeof(handles), NULL, NULL) != FALSE;
            startup.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
            startup.StartupInfo.hStdInput = nullOutput.get();
            startup.StartupInfo.hStdOutput = startup.StartupInfo.hStdError = nullOutput.get();
            std::wostringstream command;
            command << L'"' << exe << L"\" --private-mapping " << reinterpret_cast<ULONG_PTR>(read.get())
                << L" --private-stop " << reinterpret_cast<ULONG_PTR>(stopSignal.get())
                << L" --private-accepted " << reinterpret_cast<ULONG_PTR>(accepted.get())
                << L" --private-profile " << reinterpret_cast<ULONG_PTR>(profileDirectory.get())
                << L" --private-instance " << std::wstring(instance.begin(), instance.end());
            std::wstring text = command.str();
            std::vector<wchar_t> mutableCommand(text.begin(), text.end()); mutableCommand.push_back(0);
            PROCESS_INFORMATION child = {};
            bool created = configured && CreateProcessW(exe.c_str(), &mutableCommand[0], NULL, NULL,
                TRUE, CREATE_SUSPENDED | CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT,
                NULL, NULL, &startup.StartupInfo, &child) != FALSE;
            DeleteProcThreadAttributeList(startup.lpAttributeList);
            if (!created) return false;
            process.reset(child.hProcess); startupThread.reset(child.hThread);
            if (!AssignProcessToJobObject(job.get(), process.get()))
            { TerminateProcess(process.get(), 1); return false; }
            return true;
        }

    public:
        // Bounded admission wait, not a network/authentication acknowledgment.
        // Do not call on the GUI thread. A failed attempt cannot be resumed again.
        bool begin()
        {
            if (!startupThread.get() || !secretView) return false;
            DWORD resumed = ResumeThread(startupThread.get());
            startupThread.reset();
            if (resumed == static_cast<DWORD>(-1))
            { terminateOwned(); clearHandoff(); return false; }
            HANDLE wait[] = { process.get(), accepted.get() };
            DWORD result = WaitForMultipleObjects(2, wait, FALSE, 5000);
            bool admitted = result == WAIT_OBJECT_0 + 1 && running();
            if (!admitted) terminateOwned();
            clearHandoff();
            return admitted;
        }
    };
}
#endif
