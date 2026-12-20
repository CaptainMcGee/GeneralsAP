#pragma once

// Decisions only. Native ownership/applicability checks precede these helpers.
// Once a vehicle consumes its one free addon (remembered != 0), never auto-grant or
// re-offer a second free addon if that addon/drone is destroyed; replacements use cash.
namespace APFreeAddonPolicy {
inline bool mayChoose(int installed, int remembered, int requested)
{ return requested > 0 && installed == 0 && remembered == 0; }
inline int automaticChoice(int installed, int remembered, int count, int sole)
{ return installed ? 0 : remembered ? 0 : count == 1 ? sole : 0; }
}
