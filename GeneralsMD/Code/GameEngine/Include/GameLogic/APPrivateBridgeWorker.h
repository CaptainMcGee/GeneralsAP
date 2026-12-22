#pragma once
#include "GameLogic/APPrivateBridgeOwner.h"
#ifdef _WIN32
#include <atomic>
#include <thread>
#include <utility>

namespace APPrivateBridge
{
    // No window pointers, credentials in status, or callbacks into the UI.
    // UI polls phase; Ready means private admission, never AP authentication.
    class Worker
    {
    public:
        enum Phase { Idle, Starting, Ready, Stopping, Exited, Failed };
        struct Task
        {
            std::wstring executable, profile;
            std::string executableHash, instance;
            std::vector<BYTE> frame;
            std::vector<std::pair<std::wstring, std::string> > dependencies;
        };
    private:
        std::atomic<int> current;
        std::atomic<bool> stop, active;
        std::thread thread;
        Worker(const Worker&);
        Worker& operator=(const Worker&);
        static void clear(Task& task)
        { if (!task.frame.empty()) SecureZeroMemory(&task.frame[0], task.frame.size()); task.frame.clear(); }
        void run(Task task)
        {
            try
            {
                Owner owner;
                bool prepared = true;
                for (size_t i = 0; prepared && i < task.dependencies.size(); ++i)
                    prepared = owner.pinDependency(task.dependencies[i].first, task.dependencies[i].second);
                prepared = prepared && !stop.load() && owner.prepare(task.executable, task.executableHash,
                    task.instance, task.frame, task.profile);
                clear(task);
                if (!prepared) { current = stop.load() ? Exited : Failed; active = false; return; }
                if (stop.load()) { owner.terminateOwned(); current = Exited; active = false; return; }
                if (!owner.begin()) { current = Failed; active = false; return; }
                current = Ready;
                ULONGLONG deadline = 0;
                while (owner.running())
                {
                    if (stop.load() && !deadline)
                    { current = Stopping; owner.requestStop(); deadline = GetTickCount64() + 2000; }
                    if (deadline && GetTickCount64() >= deadline) break;
                    Sleep(10);
                }
                if (owner.running())
                {
                    owner.terminateOwned();
                    ULONGLONG end = GetTickCount64() + 2000;
                    while (owner.running() && GetTickCount64() < end) Sleep(10);
                }
                current = owner.settled() ? Exited : Failed;
            }
            catch (...) { clear(task); current = Failed; }
            active = false;
        }
    public:
        Worker() : current(Idle), stop(false), active(false) {}
        // Lifecycle owner only: do not destroy this object when merely leaving
        // the connection screen. Keep it alive for the application lifetime.
        ~Worker() { requestStop(); if (thread.joinable()) thread.join(); }
        Phase phase() const { return static_cast<Phase>(current.load()); }
        bool start(Task&& task)
        {
            if (active.exchange(true)) { clear(task); return false; }
            if (thread.joinable()) thread.join(); // Previous worker already ended.
            stop = false; current = Starting;
            try { thread = std::thread(&Worker::run, this, std::move(task)); }
            catch (...) { clear(task); current = Failed; active = false; return false; }
            return true;
        }
        void requestStop() { stop = true; }
    };
}
#endif
