/*
**	Command & Conquer Generals Zero Hour(tm)
**	Copyright 2025 Electronic Arts Inc.
**
**	This program is free software: you can redistribute it and/or modify
**	it under the terms of the GNU General Public License as published by
**	the Free Software Foundation, either version 3 of the License, or
**	(at your option) any later version.
**
**	This program is distributed in the hope that it will be useful,
**	but WITHOUT ANY WARRANTY; without even the implied warranty of
**	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
**	GNU General Public License for more details.
**
**	You should have received a copy of the GNU General Public License
**	along with this program.  If not, see <http://www.gnu.org/licenses/>.
*/

////////////////////////////////////////////////////////////////////////////////
//																																						//
//  (c) 2001-2003 Electronic Arts Inc.																				//
//																																						//
////////////////////////////////////////////////////////////////////////////////

// FILE: ProductionPrerequisite.cpp /////////////////////////////////////////////////////////
//-----------------------------------------------------------------------------
//
//                       Westwood Studios Pacific.
//
//                       Confidential Information
//                Copyright (C) 2001 - All Rights Reserved
//
//-----------------------------------------------------------------------------
//
// Project:   RTS3
//
// File name: ProductionPrerequisite.cpp
//
// Created:   Steven Johnson, October 2001
//
// Desc:      @todo
//
//-----------------------------------------------------------------------------

#include "PreRTS.h"	// This must go first in EVERY cpp file in the GameEngine

#include "Common/ProductionPrerequisite.h"
#include "Common/Player.h"
#include "GameLogic/ArchipelagoState.h"
#include "Common/ThingFactory.h"
#include "Common/ThingTemplate.h"
#include "GameLogic/Object.h"
#include "GameClient/Drawable.h"
#include "GameClient/GameText.h"


//-----------------------------------------------------------------------------
ProductionPrerequisite::ProductionPrerequisite()
{
	init();
}

//-----------------------------------------------------------------------------
ProductionPrerequisite::~ProductionPrerequisite()
{
}

//-----------------------------------------------------------------------------
void ProductionPrerequisite::init()
{
	m_prereqUnits.clear();
	m_prereqSciences.clear();

}

//=============================================================================
void ProductionPrerequisite::resolveNames()
{
	for (size_t i = 0; i < m_prereqUnits.size(); i++)
	{

		//
		// note that this will find the template at the "top most" level (not override
		// sub-templates), which is what we want ... we conceptually only have one
		// template for any given thing, it's only the *data* that is overridden
		//
		if( m_prereqUnits[ i ].name.isNotEmpty() )
		{
			m_prereqUnits[i].unit = TheThingFactory->findTemplate(m_prereqUnits[i].name);	// might be null

 			/** @todo for now removing this assert until we can completely remove
 			the GDF stuff, the problem is that some INI files refer to GDF names, and they
 			aren't yet loaded in the world builder but will all go away later anyway etc */
			DEBUG_ASSERTCRASH(m_prereqUnits[i].unit,("could not find prereq %s",m_prereqUnits[i].name.str()));

			m_prereqUnits[i].name.clear(); // we're done with it
		}

	}

}

#if defined(RTS_ZEROHOUR)
static Bool matchesCoalitionBaseOrSubGeneral(const AsciiString& name, const char* base)
{
	if (name.compareNoCase(base) == 0)
		return true;
	static const char* const kPrefixes[] = {
		"SupW_", "Lazr_", "AirF_",
		"Nuke_", "Tank_", "Infa_",
		"Chem_", "Demo_", "Slth_",
		"Boss_",
	};
	for (size_t p = 0; p < sizeof(kPrefixes) / sizeof(kPrefixes[0]); ++p)
	{
		AsciiString prefixed(kPrefixes[p]);
		prefixed.concat(base);
		if (name.compareNoCase(prefixed) == 0)
			return true;
	}
	return false;
}
#endif

//-----------------------------------------------------------------------------
Int ProductionPrerequisite::calcNumPrereqUnitsOwned(const Player *player, Int counts[MAX_PREREQ]) const
{
	const ThingTemplate *tmpls[MAX_PREREQ];
	Int cnt = m_prereqUnits.size();
	if (cnt > MAX_PREREQ)
		cnt = MAX_PREREQ;
	for (int i = 0; i < cnt; i++)
		tmpls[i] = m_prereqUnits[i].unit;
	player->countObjectsByThingTemplate(cnt, tmpls, false, counts);
#if defined(RTS_ZEROHOUR)
	if (TheArchipelagoState && TheArchipelagoState->isCoalitionPlayer(player))
	{
		const ThingTemplate* ccTmpl = TheThingFactory ? TheThingFactory->findTemplate("AP_CoalitionCommandCenter") : nullptr;
		Int ccOwned = 0;
		if (ccTmpl)
		{
			const ThingTemplate* ccArr[1] = { ccTmpl };
			player->countObjectsByThingTemplate(1, ccArr, false, &ccOwned);
		}
		static const char* const kUsaPower[]      = { "SupW_AmericaPowerPlant", "AmericaPowerPlant", "Lazr_AmericaPowerPlant", "AirF_AmericaPowerPlant", nullptr };
		static const char* const kUsaSupply[]     = { "AmericaSupplyCenter", "SupW_AmericaSupplyCenter", "Lazr_AmericaSupplyCenter", "AirF_AmericaSupplyCenter", nullptr };
		static const char* const kUsaBarracks[]   = { "AP_CoalitionUSABarracks", "AmericaBarracks", "SupW_AmericaBarracks", "Lazr_AmericaBarracks", "AirF_AmericaBarracks", nullptr };
		static const char* const kUsaWarFactory[] = { "AP_CoalitionUSAWarFactory", "AmericaWarFactory", "SupW_AmericaWarFactory", "Lazr_AmericaWarFactory", "AirF_AmericaWarFactory", nullptr };
		static const char* const kUsaAirfield[]   = { "AP_CoalitionUSAAirfield", "AmericaAirfield", "SupW_AmericaAirfield", "Lazr_AmericaAirfield", "AirF_AmericaAirfield", nullptr };
		static const char* const kUsaStrategy[]   = { "AmericaStrategyCenter", "SupW_AmericaStrategyCenter", "Lazr_AmericaStrategyCenter", "AirF_AmericaStrategyCenter", nullptr };
		static const char* const kChnPower[]      = { "Nuke_ChinaPowerPlant", "ChinaPowerPlant", "Tank_ChinaPowerPlant", "Infa_ChinaPowerPlant", nullptr };
		static const char* const kChnSupply[]     = { "ChinaSupplyCenter", "Nuke_ChinaSupplyCenter", "Tank_ChinaSupplyCenter", "Infa_ChinaSupplyCenter", nullptr };
		static const char* const kChnBarracks[]   = { "AP_CoalitionChinaBarracks", "ChinaBarracks", "Nuke_ChinaBarracks", "Tank_ChinaBarracks", "Infa_ChinaBarracks", nullptr };
		static const char* const kChnWarFactory[] = { "AP_CoalitionChinaWarFactory", "ChinaWarFactory", "Nuke_ChinaWarFactory", "Tank_ChinaWarFactory", "Infa_ChinaWarFactory", nullptr };
		static const char* const kChnAirfield[]   = { "AP_CoalitionChinaAirfield", "ChinaAirfield", "Nuke_ChinaAirfield", "Tank_ChinaAirfield", "Infa_ChinaAirfield", nullptr };
		static const char* const kChnPropaganda[] = { "ChinaPropagandaCenter", "Nuke_ChinaPropagandaCenter", "Tank_ChinaPropagandaCenter", "Infa_ChinaPropagandaCenter", nullptr };
		static const char* const kGlaSupply[]     = { "GLASupplyStash", "Chem_GLASupplyStash", "Demo_GLASupplyStash", "Slth_GLASupplyStash", nullptr };
		static const char* const kGlaBarracks[]   = { "AP_CoalitionGLABarracks", "GLABarracks", "Chem_GLABarracks", "Demo_GLABarracks", "Slth_GLABarracks", nullptr };
		static const char* const kGlaArmsDealer[] = { "AP_CoalitionGLAArmsDealer", "GLAArmsDealer", "Chem_GLAArmsDealer", "Demo_GLAArmsDealer", "Slth_GLAArmsDealer", nullptr };
		static const char* const kGlaPalace[]     = { "GLAPalace", "Chem_GLAPalace", "Demo_GLAPalace", "Slth_GLAPalace", nullptr };
		static const struct { const char* base; const char* const* equivalents; } kCoalitionFamilies[] = {
			{ "AmericaPowerPlant",     kUsaPower },
			{ "AmericaSupplyCenter",   kUsaSupply },
			{ "AmericaBarracks",       kUsaBarracks },
			{ "AmericaWarFactory",     kUsaWarFactory },
			{ "AmericaAirfield",       kUsaAirfield },
			{ "AmericaStrategyCenter", kUsaStrategy },
			{ "ChinaPowerPlant",       kChnPower },
			{ "ChinaSupplyCenter",     kChnSupply },
			{ "ChinaBarracks",         kChnBarracks },
			{ "ChinaWarFactory",       kChnWarFactory },
			{ "ChinaAirfield",         kChnAirfield },
			{ "ChinaPropagandaCenter", kChnPropaganda },
			{ "GLASupplyStash",        kGlaSupply },
			{ "GLABarracks",           kGlaBarracks },
			{ "GLAArmsDealer",         kGlaArmsDealer },
			{ "GLAPalace",             kGlaPalace },
		};
		for (int i = 0; i < cnt; i++)
		{
			if (counts[i] > 0 || !tmpls[i])
				continue;
			// Universal CC prerequisite satisfaction for AP_CoalitionCommandCenter.
			if (ccOwned > 0 && tmpls[i]->isKindOf(KINDOF_COMMANDCENTER))
			{
				counts[i] = ccOwned;
				continue;
			}
			// Bidirectional Coalition <-> base/sub-general prerequisite equivalences (never matches Fake* decoys).
			const AsciiString nm = tmpls[i]->getName();
			for (size_t f = 0; f < sizeof(kCoalitionFamilies) / sizeof(kCoalitionFamilies[0]); ++f)
			{
				if (!matchesCoalitionBaseOrSubGeneral(nm, kCoalitionFamilies[f].base))
					continue;
				Int totalOwned = 0;
				const char* const* eq = kCoalitionFamilies[f].equivalents;
				for (size_t e = 0; eq[e] != nullptr; ++e)
				{
					const ThingTemplate* eqTmpl = TheThingFactory ? TheThingFactory->findTemplate(eq[e]) : nullptr;
					if (!eqTmpl)
						continue;
					Int eqOwned = 0;
					const ThingTemplate* eqArr[1] = { eqTmpl };
					player->countObjectsByThingTemplate(1, eqArr, false, &eqOwned);
					totalOwned += eqOwned;
				}
				if (totalOwned > 0)
					counts[i] = totalOwned;
				break;
			}
		}
	}
#endif
	return cnt;
}

//-----------------------------------------------------------------------------
Int ProductionPrerequisite::getAllPossibleBuildFacilityTemplates(const ThingTemplate* tmpls[], Int maxtmpls) const
{
	Int count = 0;
	for (size_t i = 0; i < m_prereqUnits.size(); i++)
	{
		if (i > 0 && !(m_prereqUnits[i].flags & UNIT_OR_WITH_PREV))
			break;
		if (count >= maxtmpls)
			break;
		tmpls[count++] = m_prereqUnits[i].unit;
	}
	return count;
}

//-----------------------------------------------------------------------------
const ThingTemplate *ProductionPrerequisite::getExistingBuildFacilityTemplate( const Player *player ) const
{
	DEBUG_ASSERTCRASH(player, ("player may not be null"));
	if (!m_prereqUnits.empty())
	{
		Int ownCount[MAX_PREREQ];
		Int cnt = calcNumPrereqUnitsOwned(player, ownCount);
		for (int i = 0; i < cnt; i++)
		{
			if (i > 0 && !(m_prereqUnits[i].flags & UNIT_OR_WITH_PREV))
				break;
			if (ownCount[i])
				return m_prereqUnits[i].unit;
		}
	}
	return nullptr;
}

//-----------------------------------------------------------------------------
Bool ProductionPrerequisite::isSatisfied(const Player *player) const
{
	Int i;

	if (!player)
		return false;

	// gotta have all the prereq sciences.
	for (i = 0; i < m_prereqSciences.size(); i++)
	{
		if (!player->hasScience(m_prereqSciences[i]))
			return false;
	}

	// the player must have at least one instance of each prereq unit.
	Int ownCount[MAX_PREREQ];
	Int cnt = calcNumPrereqUnitsOwned(player, ownCount);

	// fix up the "or" cases. (start at 1!)
	for (i = 1; i < cnt; i++)
	{
		if (m_prereqUnits[i].flags & UNIT_OR_WITH_PREV)
		{
			ownCount[i] += ownCount[i-1];	// lump 'em together for prereq purposes
			ownCount[i-1] = -1;						// flag for "ignore me"
		}
	}

	for (i = 0; i < cnt; i++)
	{
		if (ownCount[i] == -1)	// the magic "ignore me" flag
			continue;
		if (ownCount[i] == 0)		// everything not ignored, is required
			return false;
	}

	return true;
}

//-------------------------------------------------------------------------------------------------
/** Add a unit prerequisite, if 'orWithPrevious' is set then this unit is said
	* to be an alternate prereq to the previously added unit, otherwise this becomes
	* a new 'block' and is required in ADDITION to other entries.
	* Return FALSE if no space left to add unit */
//-------------------------------------------------------------------------------------------------
void ProductionPrerequisite::addUnitPrereq( AsciiString unit, Bool orUnitWithPrevious )
{
	PrereqUnitRec info;
	info.name = unit;
	info.flags = orUnitWithPrevious ? UNIT_OR_WITH_PREV : 0;
	info.unit = nullptr;
	m_prereqUnits.push_back(info);

}

//-------------------------------------------------------------------------------------------------
/** Add a unit prerequisite, if 'orWithPrevious' is set then this unit is said
	* to be an alternate prereq to the previously added unit, otherwise this becomes
	* a new 'block' and is required in ADDITION to other entries.
	* Return FALSE if no space left to add unit */
//-------------------------------------------------------------------------------------------------
void ProductionPrerequisite::addUnitPrereq( const std::vector<AsciiString>& units )
{
	Bool orWithPrevious = false;
	for (size_t i = 0; i < units.size(); ++i)
	{
		addUnitPrereq(units[i], orWithPrevious);
		orWithPrevious = true;
	}

}

//-------------------------------------------------------------------------------------------------
// returns an asciistring which is a list of all the prerequisites
// not satisfied yet
UnicodeString ProductionPrerequisite::getRequiresList(const Player *player) const
{

	// if player is invalid, return empty string
	if (!player)
		return UnicodeString::TheEmptyString;

	UnicodeString requiresList = UnicodeString::TheEmptyString;

	// check the prerequired units
	Int ownCount[MAX_PREREQ];
	Int cnt = calcNumPrereqUnitsOwned(player, ownCount);
	Int i;

	Bool orRequirements[MAX_PREREQ];
	for (i = 0; i < MAX_PREREQ; i++)
	{
		orRequirements[i] = FALSE;
	}
	// account for the "or" unit cases, start for loop at 1
	for (i = 1; i < cnt; i++)
	{
		if (m_prereqUnits[i].flags & UNIT_OR_WITH_PREV)
		{
			orRequirements[i] = TRUE;     // set the flag for this unit to be "ored" with previous
			ownCount[i] += ownCount[i-1];	// lump 'em together for prereq purposes
			ownCount[i-1] = -1;						// flag for "ignore me"
		}
	}

	// check to see if anything is required
	const ThingTemplate *unit;
	UnicodeString unitName;
	Bool firstRequirement = true;
	for (i = 0; i < cnt; i++)
	{
		// we have an unfulfilled requirement
		if (ownCount[i] == 0) {

			if(orRequirements[i])
			{
				unit = m_prereqUnits[i-1].unit;
				unitName = unit->getDisplayName();
				unitName.concat( L" " );
				unitName.concat(TheGameText->fetch("CONTROLBAR:OrRequirement", nullptr));
				unitName.concat( L" " );
				requiresList.concat(unitName);
			}

			// get the requirement and then its name
			unit = m_prereqUnits[i].unit;
			unitName = unit->getDisplayName();

			// gets command button, and then modifies unitName
			//CommandButton *cmdButton = TheControlBar->findCommandButton(unit->getName());
			//if (cmdButton)
				//unitName.translate(TheGameText->fetch(cmdButton->m_textLabel.str()));

			// format name appropriately with 'returns' if necessary
			if (firstRequirement)
				firstRequirement = false;
			else
				unitName.concat(L"\n");

			// add it to the list
			requiresList.concat(unitName);
		}
	}

	Bool hasSciences = TRUE;
	// gotta have all the prereq sciences.
	for (i = 0; i < m_prereqSciences.size(); i++)
	{
		if (!player->hasScience(m_prereqSciences[i]))
			hasSciences = FALSE;
	}

	if (hasSciences == FALSE) {
		if (firstRequirement) {
			firstRequirement = false;
		} else {
			unitName.concat(L"\n");
		}
		requiresList.concat(TheGameText->fetch("CONTROLBAR:GeneralsPromotion", nullptr));
	}

	// return final list
	return requiresList;
}
