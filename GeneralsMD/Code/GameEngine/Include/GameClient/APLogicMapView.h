/*
**	Command & Conquer Generals Zero Hour(tm) — GeneralsAP
**	In-game PopTracker-style Archipelago Logic Map (Shell + F9 Mid-Mission Overlay)
*/
#pragma once

#include "Lib/BaseType.h"
#include "Common/AsciiString.h"
#include "GameClient/Color.h"
#include "GameClient/GameWindow.h"

class WindowLayout;
class WinInstanceData;

// Shell mode hooks (attached inside APMissionIntel.wnd)
void APLogicMapAttachShell(WindowLayout* layout);
void APLogicMapUpdateShell();
void APLogicMapDetachShell();
WindowMsgHandledType APLogicMapHandleShellInput(
	GameWindow* window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2);
Bool APLogicMapIsShellActive();

// Launch handoff to ChallengeMenu.wnd (optional pre-selected general index 0..8, or -1)
Int APLogicMapConsumePreferredGeneralIndex();

// Mid-mission pauseable modal overlay API (F9 hotkey & ESC handling)
void ToggleAPLogicMapOverlay();
// Opens the overlay from the ESC pause menu "AP Logic Map (F9)" button (single-player only).
// The pause menu keeps owning the pause: closing the overlay returns to the pause menu and never unpauses.
void OpenAPLogicMapOverlayFromPauseMenu();
void CloseAPLogicMapOverlay();
void DestroyAPLogicMapOverlay();
Bool IsAPLogicMapOverlayVisible();

// Optional live HUD minimap logic-color tinting toggle (off by default -> preserves rainbow cycle)
Bool IsAPLogicMapRadarColorsEnabled();
void SetAPLogicMapRadarColorsEnabled(Bool enabled);
Bool APLogicMapLookupCampRadarColor(const AsciiString& clusterKey, Color* outColor);

// Registered WND layout & canvas callbacks (FunctionLexicon)
void APLogicMapOverlayInit(WindowLayout* layout, void* userData);
void APLogicMapOverlayUpdate(WindowLayout* layout, void* userData);
void APLogicMapOverlayShutdown(WindowLayout* layout, void* userData);
WindowMsgHandledType APLogicMapOverlayInput(
	GameWindow* window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2);
WindowMsgHandledType APLogicMapOverlaySystem(
	GameWindow* window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2);
void APLogicMapCanvasDraw(GameWindow* window, WinInstanceData* instData);
WindowMsgHandledType APLogicMapCanvasInput(
	GameWindow* window, UnsignedInt msg, WindowMsgData mData1, WindowMsgData mData2);
