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

#include "PreRTS.h"

#include <algorithm>
#include <ctype.h>
#include <fstream>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "Common/Dict.h"
#include "Common/FileSystem.h"
#include "Common/GlobalData.h"
#include "Common/NameKeyGenerator.h"
#include "Common/GameMemory.h"
#include "Common/GameState.h"
#include "Common/Player.h"
#include "Common/RandomValue.h"
#include "Common/PlayerList.h"
#include "Common/PlayerTemplate.h"
#include "Common/SpecialPower.h"
#include "Common/UnicodeString.h"
#include "Common/Team.h"
#include "Common/ThingFactory.h"
#include "Common/ThingTemplate.h"
#include "Common/Upgrade.h"
#include "Common/Xfer.h"

#include "GameClient/CampaignManager.h"
#include "GameClient/InGameUI.h"
#include "GameClient/APLogicMapView.h"

#include "Common/Radar.h"

#include "GameLogic/AI.h"
#include "GameLogic/AIPathfind.h"
#include "GameLogic/Module/AIUpdate.h"
#include "GameLogic/Locomotor.h"
#include "GameLogic/GameLogic.h"
#include "GameLogic/Object.h"
#include "GameLogic/Module/BehaviorModule.h"
#include "GameLogic/Module/CreateModule.h"
#include "GameLogic/PartitionManager.h"
#include "GameLogic/UnlockRegistry.h"
#include "GameLogic/UnlockableCheckSpawner.h"
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
#include "GameLogic/APTestFixture.h"
#endif
#include "GameLogic/ArchipelagoState.h"
#include "GameLogic/ArchipelagoSlotData.h"
#include "GameLogic/APCombatBehavior.h"
#include "GameLogic/APCampSetup.h"
#include "GameLogic/APCampProfile.h"
#include "GameLogic/APMapNames.h"
#include "GameLogic/TerrainLogic.h"
#include "GameLogic/Module/BodyModule.h"
#include "GameLogic/ExperienceTracker.h"
#include "GameLogic/Weapon.h"
#include "GameLogic/Module/StealthUpdate.h"

#include "GameClient/Drawable.h"

// ------------------------------------------------------------------------------------------------
UnlockableCheckSpawner* TheUnlockableCheckSpawner = nullptr;

// Spawned unit sight/leash tuning for demo validation. Units keep their vanilla vision, but
// briefly get a larger acquisition window after actually taking damage so long-range potshots
// still provoke a reaction without letting the unit wander indefinitely.
static const Real kSpawnedUnitThreatResponseVisionRange = 500.0f;
static const UnsignedInt kSpawnedUnitThreatResponseFrames = (UnsignedInt)( LOGICFRAMES_PER_SECOND / 2 );
static UnsignedInt getSpawnedUnitThreatResponseFrames(const Object* obj)
{
	return TheAPCombatBehavior->isCampUnit(obj)
		? APCombatPolicy::assistanceFrames(true, TheAI ? TheAI->getAiData()->m_guardEnemyScanRate : 0u)
		: kSpawnedUnitThreatResponseFrames;
}
static const Real kSpawnedInfernoCannonFriendlySafetyRadius = 90.0f;
static const Real kSpawnedNukeCannonFriendlySafetyRadius = 150.0f;
static const Real kSpawnedUnitBaseSpeedScalar = 1.5f;
static const Real kSpawnedUnitRetreatSpeedScalar = 2.5f;
static const Real kSpawnedUnitRetreatRepairPercentPerSecond = 0.10f;
static const Real kSpawnedUnitRetreatRadius = 200.0f;
static const Real kSpawnedUnitRetreatDamageMultiplier = 0.33f;
static const Real kSpawnedArtilleryVisionRange = 500.0f;  // Fixed detection range for artillery spawned units
static const char* kNoUpgradeRewardGroupId = "__no_upgrade__";
static const Int kProtectionMaxRecentEvents = 48;
static const Int kSpawnedDamageMaxRecentEvents = 64;
static const Real kSpawnedUnitSpawnSearchStep = 35.0f;
static const Int kSpawnedUnitSpawnSearchRings = 14;
static const Int kSpawnedUnitSpawnSearchSamples = 20;
static const Real kSpawnedClusterLocalMinRadiusScalar = 0.12f;
static const Real kSpawnedClusterLocalMaxRadiusScalar = 0.70f;
static const Real kSpawnedClusterLocalAngleJitter = 0.22f;
static const Real kSpawnedClusterGoldenAngle = 2.39996322973f;
static const Real kSpawnedUnitPlacementZBias = 1.50f;
static const Real kSpawnedUnitPlacementTerrainDeltaTolerance = 6.0f;
static const Real kClusterCenterSearchStep = 18.0f;
static const Int kClusterCenterSearchRings = 5;
static const Int kClusterCenterSearchSamples = 12;
static const Real kClusterFallbackMinSeparationScalar = 0.75f;
static const Real kClusterCenterTerrainFlatnessTolerance = 10.0f;
static const Real kClusterCenterSampleRadiusScalar = 0.55f;
static const UnsignedInt kSpawnedUnitRerollRespawnDelayFrames = LOGICFRAMES_PER_SECOND / 2;
static const UnsignedInt kSpawnedUnitAggroCommandThrottleFrames = LOGICFRAMES_PER_SECOND * 3;
static const UnsignedInt kSpawnedUnitRetaliationThrottleFrames = LOGICFRAMES_PER_SECOND;  // Shorter throttle during retaliation so attack commands re-issue quickly
static const UnsignedInt kSpawnedUnitPostRetreatCooldownFrames = LOGICFRAMES_PER_SECOND * 5;  // After retreat, ignore cluster retaliation targets for 5 seconds to prevent loops
static const Real kSpawnedUnitBaseVisionRange = 250.0f;  // Base detection range for non-artillery spawned units

static Bool hasRuntimeSmokeSpawnedDumpRequest( void )
{
	if ( TheArchipelagoState == NULL )
		return FALSE;

	AsciiString bridgeDirectory = TheArchipelagoState->getBridgeDirectoryPath();
	if ( bridgeDirectory.isEmpty() )
		return FALSE;

	AsciiString flagPath = bridgeDirectory;
	flagPath.concat( "Enable-Runtime-Smoke.flag" );
	std::ifstream flagFile( flagPath.str() );
	if ( !flagFile.is_open() )
		return FALSE;
	flagFile.close();

	AsciiString dumpPath = bridgeDirectory;
	dumpPath.concat( "Runtime-Smoke-DumpSpawned.flag" );
	std::ifstream dumpFile( dumpPath.str() );
	if ( !dumpFile.is_open() )
		return FALSE;

	return TRUE;
}

static Bool readNextLineFromContent( const std::string& content, size_t& pos, std::string& line )
{
	if ( pos >= content.size() )
		return FALSE;

	size_t lineEnd = content.find( '\n', pos );
	if ( lineEnd == std::string::npos )
	{
		line = content.substr( pos );
		pos = content.size();
	}
	else
	{
		line = content.substr( pos, lineEnd - pos );
		pos = lineEnd + 1;
	}

	if ( !line.empty() && line[line.size() - 1] == '\r' )
		line.erase( line.size() - 1 );
	return TRUE;
}

static std::string readTextFile( std::ifstream& file )
{
	std::string content;
	char buffer[4096];
	while ( file.read( buffer, sizeof( buffer ) ) )
		content.append( buffer, static_cast<size_t>( file.gcount() ) );
	size_t remaining = static_cast<size_t>( file.gcount() );
	if ( remaining > 0 )
		content.append( buffer, remaining );
	return content;
}

static AsciiString buildSpawnedClusterTeamName( const AsciiString& clusterId )
{
	AsciiString teamName( "ArchipelagoCluster_" );
	const char* cursor = clusterId.str();
	while ( cursor != nullptr && *cursor != '\0' )
	{
		char buffer[2] = { '\0', '\0' };
		const unsigned char ch = (unsigned char)*cursor++;
		if ( isalnum( ch ) || ch == '_' )
			buffer[0] = (char)ch;
		else
			buffer[0] = '_';
		teamName.concat( buffer );
	}
	return teamName;
}

// Spawned unit AI (future): Reduce exploitable behavior (pathing, idle, kiting). Use
// TheUnlockableCheckSpawner->isSpawnedUnit(obj) in AIUpdate or behavior modules to apply
// dedicated rules (e.g. defend radius, chase limits already exist here; consider tighter
// leash, no idle wander, or attack-move toward last known threat).

static void appendUniqueAsciiStrings( std::vector<AsciiString>& out, const std::vector<AsciiString>& in )
{
	for ( size_t i = 0; i < in.size(); ++i )
	{
		if ( std::find( out.begin(), out.end(), in[i] ) == out.end() )
			out.push_back( in[i] );
	}
}

static AsciiString getMapLeafName( const AsciiString& mapName )
{
	return AsciiString( APMapNames::leafFromPath( mapName.str() ).c_str() );
}

static void writeEscapedJsonString( std::ofstream& file, const char* text )
{
	if ( text == NULL )
		return;

	for ( const char* cur = text; *cur != '\0'; ++cur )
	{
		switch ( *cur )
		{
			case '\\':
				file << "\\\\";
				break;
			case '"':
				file << "\\\"";
				break;
			case '\n':
				file << "\\n";
				break;
			case '\r':
				file << "\\r";
				break;
			case '\t':
				file << "\\t";
				break;
			default:
				file << *cur;
				break;
		}
	}
}

static Bool isValidEnemyCombatTargetForSpawnedUnit( const Object* source, const Object* target )
{
	if ( source == NULL || target == NULL || source == target )
		return FALSE;
	if ( target->isEffectivelyDead() || target->isDestroyed() )
		return FALSE;
	if ( TheUnlockableCheckSpawner != NULL && TheUnlockableCheckSpawner->isSpawnedUnit( target ) )
		return FALSE;
	return source->getRelationship( target ) == ENEMIES;
}

// ------------------------------------------------------------------------------------------------
UnlockableCheckSpawner::UnlockableCheckSpawner()
	: m_enabled( FALSE )
	, m_initialized( FALSE )
	, m_debugScriptActions( FALSE )
	, m_protectionRegistryLoaded( FALSE )
	, m_protectionRegistryValid( FALSE )
	, m_pendingTraceActive( FALSE )
	, m_spawnerCommandInProgress( FALSE )
	, m_repeatLocalRewardsForCompletedChecks( FALSE )
	, m_currentMapUsesSlotData( FALSE )
	, m_hasCurrentMapConfig( FALSE )
	, m_currentMapRerollCount( 0u )
	, m_hasPendingReroll( FALSE )
	, m_pendingRerollSpawnFrame( 0u )
{
}

// ------------------------------------------------------------------------------------------------
UnlockableCheckSpawner::~UnlockableCheckSpawner()
{
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::init()
{
	if ( m_initialized )
		return;
	m_initialized = TRUE;
	loadConfig();
	loadProtectionConfig();
}

// ------------------------------------------------------------------------------------------------
static void trimString( std::string& s )
{
	size_t start = s.find_first_not_of( " \t\r\n" );
	if ( start == std::string::npos )
	{
		s.clear();
		return;
	}
	size_t end = s.find_last_not_of( " \t\r\n" );
	s = s.substr( start, end - start + 1 );
}

static void parseCommaList( const std::string& value, std::vector<AsciiString>& out )
{
	out.clear();
	std::string s = value;
	size_t pos = 0;
	while ( pos < s.length() )
	{
		size_t comma = s.find( ',', pos );
		std::string token = ( comma == std::string::npos ) ? s.substr( pos ) : s.substr( pos, comma - pos );
		trimString( token );
		if ( !token.empty() )
			out.push_back( AsciiString( token.c_str() ) );
		if ( comma == std::string::npos )
			break;
		pos = comma + 1;
	}
}

static void parseCommaRealList( const std::string& value, std::vector<Real>& out )
{
	out.clear();
	std::string s = value;
	size_t pos = 0;
	while ( pos < s.length() )
	{
		size_t comma = s.find( ',', pos );
		std::string token = ( comma == std::string::npos ) ? s.substr( pos ) : s.substr( pos, comma - pos );
		trimString( token );
		if ( !token.empty() )
			out.push_back( (Real)atof( token.c_str() ) );
		if ( comma == std::string::npos )
			break;
		pos = comma + 1;
	}
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::loadConfigFromContent( const std::string& content )
{
	AsciiString currentMap;
	MapConfig currentConfig;
	currentConfig.configSeed = 42;
	currentConfig.enemyTeamName = "teamplayer1";
	currentConfig.spawnOffset = 600.0f;
	currentConfig.spawnOffsetSpread = 200.0f;
	currentConfig.spawnCount = 0;  // 0 = use unitCheckIds.size()
	currentConfig.damageOutputScalar = 1.0f;
	currentConfig.defendRadius = 300.0f;
	currentConfig.maxChaseRadius = 500.0f;

	std::string line;
	size_t linePos = 0;
	while ( readNextLineFromContent( content, linePos, line ) )
	{
		size_t hashPos = line.find( '#' );
		if ( hashPos != std::string::npos )
			line = line.substr( 0, hashPos );
		trimString( line );
		if ( line.empty() )
			continue;

		if ( line.length() >= 2 && line[0] == '[' && line[line.length() - 1] == ']' )
		{
			if ( !currentMap.isEmpty() && ( !currentConfig.unitWaypoints.empty() || !currentConfig.buildingTemplates.empty() ) )
				m_mapConfigs[currentMap] = currentConfig;
			std::string mapNameStr = line.substr( 1, line.length() - 2 );
			trimString( mapNameStr );
			currentMap = AsciiString( mapNameStr.c_str() );
			currentConfig = MapConfig();
			if ( currentMap == AsciiString( "Debug" ) )
				currentMap = AsciiString( "_debug" );  // Don't add as real map
			currentConfig.configSeed = 42;
			currentConfig.enemyTeamName = "teamplayer1";
			currentConfig.spawnOffset = 600.0f;
			currentConfig.spawnOffsetSpread = 200.0f;
			currentConfig.spawnCount = 0;
			currentConfig.damageOutputScalar = 1.0f;
	currentConfig.defendRadius = 300.0f;
	currentConfig.maxChaseRadius = 500.0f;
			continue;
		}

		size_t eq = line.find( '=' );
		if ( eq == std::string::npos )
			continue;

		std::string key = line.substr( 0, eq );
		std::string value = line.substr( eq + 1 );
		trimString( key );
		trimString( value );

		if ( key == "Seed" )
		{
			currentConfig.configSeed = (UnsignedInt)atoi( value.c_str() );
			if ( currentConfig.configSeed == 0 && value != "0" )
				currentConfig.configSeed = 42;
		}
		else if ( key == "UnitWaypoints" )
			parseCommaList( value, currentConfig.unitWaypoints );
		else if ( key == "UnitTemplates" )
			parseCommaList( value, currentConfig.unitTemplates );
		else if ( key == "UnitCheckIds" )
			parseCommaList( value, currentConfig.unitCheckIds );
		else if ( key == "UnitRewardGroups" )
			parseCommaList( value, currentConfig.unitRewardGroupIds );
		else if ( key == "UnitClusterIds" )
			parseCommaList( value, currentConfig.unitClusterIds );
		else if ( key == "ClusterIds" )
			parseCommaList( value, currentConfig.clusterIds );
		else if ( key == "ClusterTiers" )
			parseCommaList( value, currentConfig.clusterTiers );
		else if ( key == "ClusterWaypoints" )
			parseCommaList( value, currentConfig.clusterWaypoints );
		else if ( key == "ClusterAngles" )
			parseCommaRealList( value, currentConfig.clusterAngles );
		else if ( key == "ClusterRadii" )
			parseCommaRealList( value, currentConfig.clusterRadii );
		else if ( key == "ClusterSpreads" )
			parseCommaRealList( value, currentConfig.clusterSpreads );
		else if ( key == "ClusterCenterReservedRadii" )
			parseCommaRealList( value, currentConfig.clusterCenterReservedRadii );
		else if ( key == "EasyUnitTemplates" )
			parseCommaList( value, currentConfig.easyUnitTemplates );
		else if ( key == "MediumUnitTemplates" )
			parseCommaList( value, currentConfig.mediumUnitTemplates );
		else if ( key == "HardUnitTemplates" )
			parseCommaList( value, currentConfig.hardUnitTemplates );
		else if ( key == "EasyUnitWeights" )
			parseCommaRealList( value, currentConfig.easyUnitWeights );
		else if ( key == "MediumUnitWeights" )
			parseCommaRealList( value, currentConfig.mediumUnitWeights );
		else if ( key == "HardUnitWeights" )
			parseCommaRealList( value, currentConfig.hardUnitWeights );
		else if ( key == "BuildingTemplates" )
			parseCommaList( value, currentConfig.buildingTemplates );
		else if ( key == "BuildingCheckIds" )
			parseCommaList( value, currentConfig.buildingCheckIds );
		else if ( key == "BuildingRewardGroups" )
			parseCommaList( value, currentConfig.buildingRewardGroupIds );
		else if ( key == "EnemyTeam" )
			currentConfig.enemyTeamName = AsciiString( value.c_str() );
		else if ( key == "SpawnOffset" )
			currentConfig.spawnOffset = (Real)atof( value.c_str() );
		else if ( key == "SpawnOffsetSpread" )
			currentConfig.spawnOffsetSpread = (Real)atof( value.c_str() );
		else if ( key == "SpawnCount" )
			currentConfig.spawnCount = (Int)atoi( value.c_str() );
		else if ( key == "DamageOutputScalar" )
			currentConfig.damageOutputScalar = (Real)atof( value.c_str() );
		else if ( key == "DefendRadius" )
			currentConfig.defendRadius = (Real)atof( value.c_str() );
		else if ( key == "MaxChaseRadius" )
			currentConfig.maxChaseRadius = (Real)atof( value.c_str() );
		else if ( key == "UnitMarkerFX" )
			currentConfig.unitMarkerFX = AsciiString( value.c_str() );
		else if ( key == "RepeatLocalRewardsForCompletedChecks" )
			currentConfig.repeatLocalRewardsForCompletedChecks = ( value == "Yes" || value == "yes" || value == "1" || value == "true" );
		else if ( currentMap == AsciiString( "_debug" ) && key == "DebugScriptActions" )
			m_debugScriptActions = ( value == "Yes" || value == "yes" || value == "1" || value == "true" );
	}

	if ( !currentMap.isEmpty() && ( !currentConfig.unitWaypoints.empty() || !currentConfig.buildingTemplates.empty() ) )
		m_mapConfigs[currentMap] = currentConfig;

	return !m_mapConfigs.empty();
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::loadConfig()
{
	m_mapConfigs.clear();
	m_enabled = FALSE;

	// Try FileSystem first (resolves via game data root / BIG files)
	if ( TheFileSystem )
	{
		File* fp = TheFileSystem->openFile( "Data\\INI\\UnlockableChecksDemo.ini", File::READ | File::TEXT );
		if ( fp )
		{
			Int fileSize = static_cast<Int>( fp->size() );
			if ( fileSize > 0 )
			{
				char* buf = fp->readEntireAndClose();
				if ( buf )
				{
					std::string content( buf, static_cast<size_t>( fileSize ) );
					delete[] buf;
					if ( loadConfigFromContent( content ) )
					{
						m_enabled = TRUE;
						DEBUG_LOG( ( "UnlockableCheckSpawner: loaded config for %d maps (via FileSystem)", (Int)m_mapConfigs.size() ) );
						return;
					}
				}
			}
		}
	}

	// Fallback: try UserData and paths relative to working directory (like UnlockRegistry)
	if ( !m_enabled && TheGlobalData )
	{
		AsciiString userIni = TheGlobalData->getPath_UserData();
		userIni.concat( "INI\\UnlockableChecksDemo.ini" );
		std::ifstream file( userIni.str() );
		if ( file.is_open() )
		{
			std::string content = readTextFile( file );
			file.close();
			if ( !content.empty() && loadConfigFromContent( content ) )
			{
				m_enabled = TRUE;
				DEBUG_LOG( ( "UnlockableCheckSpawner: loaded config from %s", userIni.str() ) );
				return;
			}
		}
	}

	static const char* kCandidates[] = {
		"Data\\INI\\UnlockableChecksDemo.ini",
		"Data/INI/UnlockableChecksDemo.ini",
		".\\Data\\INI\\UnlockableChecksDemo.ini",
		"..\\Data\\INI\\UnlockableChecksDemo.ini",
		"..\\..\\Data\\INI\\UnlockableChecksDemo.ini",
		"..\\..\\..\\Data\\INI\\UnlockableChecksDemo.ini",
		"Debug\\Data\\INI\\UnlockableChecksDemo.ini",
		".\\Debug\\Data\\INI\\UnlockableChecksDemo.ini",
		nullptr
	};
	for ( Int i = 0; kCandidates[i] != nullptr && !m_enabled; ++i )
	{
		std::ifstream file( kCandidates[i] );
		if ( file.is_open() )
		{
			std::string content = readTextFile( file );
			file.close();
			if ( !content.empty() && loadConfigFromContent( content ) )
			{
				m_enabled = TRUE;
				DEBUG_LOG( ( "UnlockableCheckSpawner: loaded config for %d maps from %s", (Int)m_mapConfigs.size(), kCandidates[i] ) );
				return;
			}
		}
	}

	DEBUG_LOG( ( "UnlockableCheckSpawner: UnlockableChecksDemo.ini not found" ) );
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::buildSlotDataConfigForMap( const AsciiString& mapLeafName, MapConfig& outConfig ) const
{
	if ( TheArchipelagoState == NULL || !TheArchipelagoState->hasVerifiedSlotData() )
		return FALSE;

	const ArchipelagoSlotData* slotData = TheArchipelagoState->getSlotData();
	const ArchipelagoSlotMap* slotMap = slotData != NULL ? slotData->findMapByLeafName( mapLeafName ) : NULL;
	if ( slotMap == NULL )
		return FALSE;

	AsciiString playingGeneralKey;
	if ( ThePlayerList && ThePlayerList->getLocalPlayer() && ThePlayerList->getLocalPlayer()->getPlayerTemplate() )
	{
		const Int genIdx = APMissionEntry::templateGeneral( ThePlayerList->getLocalPlayer()->getPlayerTemplate()->getName().str() );
		if ( genIdx >= 0 )
			playingGeneralKey = AsciiString( APMissionEntry::generalKey( genIdx ) );
	}
	if ( playingGeneralKey.isEmpty() && TheCampaignManager && TheCampaignManager->getCurrentCampaign() )
	{
		const Int genIdx = APMissionEntry::campaignGeneral( TheCampaignManager->getCurrentCampaign()->m_name.str() );
		if ( genIdx >= 0 )
			playingGeneralKey = AsciiString( APMissionEntry::generalKey( genIdx ) );
	}

	if (slotData->isFoundry() && (!TheAPCampSetup->configure(*slotMap, playingGeneralKey, slotData->isPairSpecificCamps())
		|| !const_cast<UnlockableCheckSpawner*>(this)->loadFoundryProtection()))
	{
		DEBUG_LOG(("[UnlockableCheckSpawner] ERROR: Foundry camp setup or protection load failed for map %s", mapLeafName.str()));
		if (TheInGameUI)
		{
			UnicodeString errMsg;
			errMsg.translate(AsciiString("Archipelago: Failed to configure checks for this map."));
			TheInGameUI->messageNoFormat(errMsg);
		}
		TheAPCampSetup->reset(); return FALSE;
	}

	outConfig = MapConfig();
	outConfig.usesSlotData = TRUE;
	outConfig.configSeed = 77u;
	outConfig.enemyTeamName = "teamplayer1";
	outConfig.unitWaypoints.push_back( AsciiString( "Player_1_Start" ) );
	outConfig.spawnOffset = 700.0f;
	outConfig.spawnOffsetSpread = 225.0f;
	outConfig.spawnCount = 0;
	outConfig.damageOutputScalar = 1.0f;
	outConfig.defendRadius = 375.0f;
	outConfig.maxChaseRadius = 500.0f;
	outConfig.repeatLocalRewardsForCompletedChecks = FALSE;

	const Bool isPairMap = slotData->isPairSpecificCamps() && slotMap->mapKey.compareNoCase( "boss" ) != 0;
	for ( size_t clusterIndex = 0; clusterIndex < slotMap->clusters.size(); ++clusterIndex )
	{
		const ArchipelagoSlotCluster& cluster = slotMap->clusters[clusterIndex];
		const Bool isPerCamp = cluster.checkMode.compareNoCase( "per_camp" ) == 0;
		outConfig.clusterIds.push_back( cluster.clusterKey );
		outConfig.clusterTiers.push_back( cluster.tier );
		outConfig.clusterWaypoints.push_back( AsciiString( "Player_1_Start" ) );
		outConfig.clusterAngles.push_back( 0.0f );
		outConfig.clusterRadii.push_back( 0.0f );
		outConfig.clusterSpreads.push_back( slotData->isFoundry() ? cluster.radius : std::max( 90.0f, cluster.radius ) );
		outConfig.clusterCenterReservedRadii.push_back( 0.0f );
		outConfig.clusterCenters.push_back( cluster.center );
		outConfig.clusterHasAbsoluteCenters.push_back( TRUE );
		outConfig.clusterPerCamp[cluster.clusterKey] = isPerCamp;
		outConfig.clusterTotalUnitCounts[cluster.clusterKey] = static_cast<Int>( cluster.units.size() );

		std::map<AsciiString, ArchipelagoSlotPairChecks>::const_iterator pcIt = isPairMap
			? cluster.pairChecks.find( playingGeneralKey ) : cluster.pairChecks.end();
		if ( isPerCamp )
		{
			AsciiString clearKey = cluster.clearRuntimeKey;
			if ( isPairMap && pcIt != cluster.pairChecks.end() )
				clearKey = pcIt->second.clearRuntimeKey;
			outConfig.clusterClearCheckIds[cluster.clusterKey] = clearKey;
		}

		for ( size_t unitIndex = 0; unitIndex < cluster.units.size(); ++unitIndex )
		{
			const ArchipelagoSlotUnit& unit = cluster.units[unitIndex];
			AsciiString unitRuntimeKey = unit.runtimeKey;
			if ( isPairMap && pcIt != cluster.pairChecks.end() )
			{
				if ( !isPerCamp && unitIndex < pcIt->second.units.size() )
					unitRuntimeKey = pcIt->second.units[unitIndex].runtimeKey;
				else if ( isPerCamp )
					unitRuntimeKey.format( "cluster.%s.g%s.%s.%s",
						slotMap->mapKey.str(), playingGeneralKey.str(), cluster.clusterKey.str(), unit.unitKey.str() );
			}
			outConfig.unitTemplates.push_back( unit.defenderTemplate );
			outConfig.unitCheckIds.push_back( unitRuntimeKey );
			outConfig.unitClusterIds.push_back( cluster.clusterKey );
		}
	}

	DEBUG_LOG( ( "[Archipelago] Built seeded slot-data spawn config for %s: clusters=%d units=%d",
		mapLeafName.str(),
		(Int)outConfig.clusterIds.size(),
		(Int)outConfig.unitCheckIds.size() ) );
	return !outConfig.unitCheckIds.empty();
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::resetProtectionRegistry()
{
	m_protectionRegistryLoaded = FALSE;
	m_protectionRegistryValid = FALSE;
	m_protectionRules.clear();
	m_protectionUnresolvedLabels.clear();
	m_recentProtectionEvents.clear();
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::resolveProtectionInternalLabel( ProtectionMatchKind matchKind, const AsciiString& label ) const
{
	if ( label.isEmpty() )
		return FALSE;

	switch ( matchKind )
	{
		case PROTECTION_MATCH_OBJECT:
			return TheThingFactory != nullptr && TheThingFactory->findTemplate( label ) != nullptr;

		case PROTECTION_MATCH_WEAPON:
			return TheWeaponStore != nullptr
				&& TheNameKeyGenerator != nullptr
				&& TheWeaponStore->findWeaponTemplateByNameKey( NAMEKEY( label ) ) != nullptr;

		case PROTECTION_MATCH_SPECIAL_POWER:
			if ( TheSpecialPowerStore != nullptr && TheSpecialPowerStore->findSpecialPowerTemplate( label ) != nullptr )
				return TRUE;
			return SpecialPowerMaskType::getSingleBitFromName( label.str() ) >= 0;

		case PROTECTION_MATCH_DAMAGE_TYPE:
			return DamageTypeFlags::getSingleBitFromName( label.str() ) >= 0;

		case PROTECTION_MATCH_DISABLED_TYPE:
			return DisabledMaskType::getSingleBitFromName( label.str() ) >= 0;

		case PROTECTION_MATCH_ACTION_TYPE:
			return label.compareNoCase( "ACTION_HIJACK" ) == 0
				|| label.compareNoCase( "ACTION_PILOT_SNIPE" ) == 0
				|| label.compareNoCase( "ACTION_NEUTRON_CREW_KILL" ) == 0
				|| label.compareNoCase( "ACTION_EMP_DISABLE" ) == 0
				|| label.compareNoCase( "ACTION_LEAFLET_DROP" ) == 0
				|| label.compareNoCase( "ACTION_DISABLE_HACK" ) == 0
				|| label.compareNoCase( "ACTION_DEFECTOR" ) == 0;
	}

	return FALSE;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::resolveProtectionRule( const ProtectionRule& rule, std::vector<AsciiString>& unresolved ) const
{
	Bool valid = TRUE;
	for ( size_t i = 0; i < rule.internalLabels.size(); ++i )
	{
		if ( resolveProtectionInternalLabel( rule.matchKind, rule.internalLabels[i] ) )
			continue;

		AsciiString message;
		message.format(
			"%s [%s] %s -> unresolved %s",
			rule.playerName.str(),
			rule.playerCategory.str(),
			rule.notes.isNotEmpty() ? rule.notes.str() : "no-notes",
			rule.internalLabels[i].str() );
		unresolved.push_back( message );
		valid = FALSE;
	}
	return valid;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::flushProtectionRule( ProtectionRule& currentRule, Bool& inRule, const std::string& currentSection, Bool& parseFailed )
{
	if ( !inRule )
		return;

	if ( currentRule.bucket.isEmpty()
		|| currentRule.playerName.isEmpty()
		|| currentRule.playerCategory.isEmpty()
		|| currentRule.internalLabels.empty() )
	{
		AsciiString message;
		message.format( "%s missing required fields", currentSection.c_str() );
		m_protectionUnresolvedLabels.push_back( message );
		parseFailed = TRUE;
	}
	else
	{
		m_protectionRules.push_back( currentRule );
	}

	currentRule = ProtectionRule();
	inRule = FALSE;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::loadProtectionConfigFromContent( const std::string& content )
{
	resetProtectionRegistry();

	ProtectionRule currentRule;
	Bool inRule = FALSE;
	std::string currentSection;
	Bool parseFailed = FALSE;

	std::string line;
	size_t linePos = 0;
	while ( readNextLineFromContent( content, linePos, line ) )
	{
		size_t semicolonPos = line.find( ';' );
		if ( semicolonPos != std::string::npos )
			line = line.substr( 0, semicolonPos );
		size_t hashPos = line.find( '#' );
		if ( hashPos != std::string::npos )
			line = line.substr( 0, hashPos );
		trimString( line );
		if ( line.empty() )
			continue;

		if ( line.length() >= 2 && line[0] == '[' && line[line.length() - 1] == ']' )
		{
			flushProtectionRule( currentRule, inRule, currentSection, parseFailed );
			currentSection.clear();

			currentSection = line.substr( 1, line.length() - 2 );
			trimString( currentSection );
			if ( currentSection.compare( 0, 14, "ProtectionRule" ) == 0 )
			{
				inRule = TRUE;
			}
			continue;
		}

		size_t eq = line.find( '=' );
		if ( eq == std::string::npos )
			continue;

		std::string key = line.substr( 0, eq );
		std::string value = line.substr( eq + 1 );
		trimString( key );
		trimString( value );

		if ( !inRule )
			continue;

		if ( key == "Bucket" )
		{
			currentRule.bucket = AsciiString( value.c_str() );
		}
		else if ( key == "PlayerName" )
		{
			currentRule.playerName = AsciiString( value.c_str() );
		}
		else if ( key == "PlayerCategory" )
		{
			currentRule.playerCategory = AsciiString( value.c_str() );
		}
		else if ( key == "MatchKind" )
		{
			if ( value == "special_power" )
				currentRule.matchKind = PROTECTION_MATCH_SPECIAL_POWER;
			else if ( value == "weapon" )
				currentRule.matchKind = PROTECTION_MATCH_WEAPON;
			else if ( value == "object" )
				currentRule.matchKind = PROTECTION_MATCH_OBJECT;
			else if ( value == "damage_type" )
				currentRule.matchKind = PROTECTION_MATCH_DAMAGE_TYPE;
			else if ( value == "disabled_type" )
				currentRule.matchKind = PROTECTION_MATCH_DISABLED_TYPE;
			else if ( value == "action_type" )
				currentRule.matchKind = PROTECTION_MATCH_ACTION_TYPE;
			else
			{
				AsciiString message;
				message.format( "%s invalid MatchKind=%s", currentSection.c_str(), value.c_str() );
				m_protectionUnresolvedLabels.push_back( message );
				parseFailed = TRUE;
			}
		}
		else if ( key == "InternalLabels" )
		{
			parseCommaList( value, currentRule.internalLabels );
		}
		else if ( key == "EffectKind" )
		{
			if ( value == "damage_multiplier" )
				currentRule.effectKind = PROTECTION_EFFECT_DAMAGE_MULTIPLIER;
			else if ( value == "immunity" )
				currentRule.effectKind = PROTECTION_EFFECT_IMMUNITY;
			else
			{
				AsciiString message;
				message.format( "%s invalid EffectKind=%s", currentSection.c_str(), value.c_str() );
				m_protectionUnresolvedLabels.push_back( message );
				parseFailed = TRUE;
			}
		}
		else if ( key == "DamageMultiplier" )
		{
			currentRule.damageMultiplier = (Real)atof( value.c_str() );
		}
		else if ( key == "Notes" )
		{
			currentRule.notes = AsciiString( value.c_str() );
		}
	}

	flushProtectionRule( currentRule, inRule, currentSection, parseFailed );
	m_protectionRegistryLoaded = !m_protectionRules.empty();

	if ( !m_protectionRegistryLoaded )
	{
		DEBUG_LOG( ( "UnlockableCheckSpawner: ArchipelagoChallengeUnitProtection.ini had no rules" ) );
		return FALSE;
	}

	std::vector<AsciiString> unresolved;
	for ( size_t protectionRuleIndex = 0; protectionRuleIndex < m_protectionRules.size(); ++protectionRuleIndex )
		resolveProtectionRule( m_protectionRules[protectionRuleIndex], unresolved );

	if ( !unresolved.empty() )
		appendUniqueAsciiStrings( m_protectionUnresolvedLabels, unresolved );

	m_protectionRegistryValid = ( parseFailed == FALSE );
	if ( !m_protectionUnresolvedLabels.empty() )
	{
		DEBUG_LOG( ( "UnlockableCheckSpawner: protection registry has %d unresolved labels (rules still active)", (Int)m_protectionUnresolvedLabels.size() ) );
		for ( size_t unresolvedLabelIndex = 0; unresolvedLabelIndex < m_protectionUnresolvedLabels.size(); ++unresolvedLabelIndex )
			DEBUG_LOG( ( "UnlockableCheckSpawner: protection unresolved: %s", m_protectionUnresolvedLabels[unresolvedLabelIndex].str() ) );
	}
	if ( m_protectionRegistryValid )
	{
		DEBUG_LOG( ( "UnlockableCheckSpawner: loaded protection registry with %d rules (VALID)", (Int)m_protectionRules.size() ) );
	}
	else
	{
		DEBUG_LOG( ( "UnlockableCheckSpawner: protection registry INVALID (parseFailed=%d, %d rules loaded, %d unresolved)", (Int)parseFailed, (Int)m_protectionRules.size(), (Int)m_protectionUnresolvedLabels.size() ) );
		// Force valid even if parseFailed — individual bad rules should not
		// disable the entire protection system.  Rules that parsed correctly
		// will still match and apply their damage reduction.
		if ( !m_protectionRules.empty() )
		{
			m_protectionRegistryValid = TRUE;
			DEBUG_LOG( ( "UnlockableCheckSpawner: overriding to VALID — %d usable rules", (Int)m_protectionRules.size() ) );
		}
	}

	return TRUE;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::loadProtectionConfig()
{
	resetProtectionRegistry();

	if ( TheFileSystem )
	{
		File* fp = TheFileSystem->openFile( "Data\\INI\\ArchipelagoChallengeUnitProtection.ini", File::READ | File::TEXT );
		if ( fp )
		{
			Int fileSize = static_cast<Int>( fp->size() );
			if ( fileSize > 0 )
			{
				char* buf = fp->readEntireAndClose();
				if ( buf )
				{
					std::string content( buf, static_cast<size_t>( fileSize ) );
					delete[] buf;
					if ( loadProtectionConfigFromContent( content ) )
					{
						DEBUG_LOG( ( "UnlockableCheckSpawner: loaded ArchipelagoChallengeUnitProtection.ini via FileSystem" ) );
						return;
					}
				}
			}
		}
	}

	if ( TheGlobalData )
	{
		AsciiString userIni = TheGlobalData->getPath_UserData();
		userIni.concat( "INI\\ArchipelagoChallengeUnitProtection.ini" );
		std::ifstream file( userIni.str() );
		if ( file.is_open() )
		{
			std::string content = readTextFile( file );
			file.close();
			if ( !content.empty() && loadProtectionConfigFromContent( content ) )
			{
				DEBUG_LOG( ( "UnlockableCheckSpawner: loaded protection registry from %s", userIni.str() ) );
				return;
			}
		}
	}

	static const char* kCandidates[] = {
		"Data\\INI\\ArchipelagoChallengeUnitProtection.ini",
		"Data/INI/ArchipelagoChallengeUnitProtection.ini",
		".\\Data\\INI\\ArchipelagoChallengeUnitProtection.ini",
		"..\\Data\\INI\\ArchipelagoChallengeUnitProtection.ini",
		"..\\..\\Data\\INI\\ArchipelagoChallengeUnitProtection.ini",
		"..\\..\\..\\Data\\INI\\ArchipelagoChallengeUnitProtection.ini",
		"Debug\\Data\\INI\\ArchipelagoChallengeUnitProtection.ini",
		".\\Debug\\Data\\INI\\ArchipelagoChallengeUnitProtection.ini",
		nullptr
	};

	for ( Int i = 0; kCandidates[i] != nullptr; ++i )
	{
		std::ifstream file( kCandidates[i] );
		if ( !file.is_open() )
			continue;

		std::string content = readTextFile( file );
		file.close();
		if ( !content.empty() && loadProtectionConfigFromContent( content ) )
		{
			DEBUG_LOG( ( "UnlockableCheckSpawner: loaded protection registry from %s", kCandidates[i] ) );
			return;
		}
	}

	DEBUG_LOG( ( "UnlockableCheckSpawner: ArchipelagoChallengeUnitProtection.ini not found" ) );
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSpawnedUnitProtectionTarget( const Object* obj ) const
{
	return TheAPCampSetup->owns(obj) || isSpawnedUnit( obj );
}

Bool UnlockableCheckSpawner::loadFoundryProtection()
{
	ArchipelagoJson::JsonValue profile; std::string error, ini;
	if (!ArchipelagoJson::JsonParser(FoundryCombatProfile::Json).parse(profile, error)
		|| !APCampProfile::protectionIni(profile, ini)) return FALSE;
	return loadProtectionConfigFromContent(ini);
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::appendDerivedSpecialPowerLabels( const AsciiString& label, std::vector<AsciiString>& labels ) const
{
	if ( label.isEmpty() )
		return;

	if ( std::find( labels.begin(), labels.end(), label ) == labels.end() )
		labels.push_back( label );

	Int enumIndex = SpecialPowerMaskType::getSingleBitFromName( label.str() );
	if ( enumIndex >= 0 )
	{
		AsciiString enumName = SpecialPowerMaskType::getNameFromSingleBit( enumIndex );
		if ( std::find( labels.begin(), labels.end(), enumName ) == labels.end() )
			labels.push_back( enumName );
		return;
	}

	if ( TheSpecialPowerStore == nullptr )
		return;

	const SpecialPowerTemplate* spTemplate = TheSpecialPowerStore->findSpecialPowerTemplate( label );
	if ( spTemplate == nullptr )
		return;

	AsciiString enumName = SpecialPowerMaskType::getNameFromSingleBit( spTemplate->getSpecialPowerType() );
	if ( enumName.isNotEmpty() && std::find( labels.begin(), labels.end(), enumName ) == labels.end() )
		labels.push_back( enumName );
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::appendDerivedSourceLabels( const Object* source, std::vector<AsciiString>& objectLabels, std::vector<AsciiString>& specialPowerLabels ) const
{
	const Object* current = source;
	for ( Int depth = 0; current != nullptr && depth < 4; ++depth )
	{
		if ( current->getTemplate() != nullptr )
		{
			const AsciiString& templateName = current->getTemplate()->getName();
			if ( std::find( objectLabels.begin(), objectLabels.end(), templateName ) == objectLabels.end() )
				objectLabels.push_back( templateName );
		}

		appendDerivedSpecialPowerLabels( current->getArchipelagoSpecialPowerContext(), specialPowerLabels );

		if ( TheGameLogic == nullptr )
			break;

		ObjectID producerId = current->getProducerID();
		if ( producerId == INVALID_ID || producerId == current->getID() )
			break;

		current = TheGameLogic->findObjectByID( producerId );
	}
}

// ------------------------------------------------------------------------------------------------
AsciiString UnlockableCheckSpawner::getDamageTypeLabel( DamageType type ) const
{
	const char* name = DamageTypeFlags::getNameFromSingleBit( (Int)type );
	return name != nullptr ? AsciiString( name ) : AsciiString::TheEmptyString;
}

// ------------------------------------------------------------------------------------------------
AsciiString UnlockableCheckSpawner::getDisabledTypeLabel( DisabledType type ) const
{
	const char* name = DisabledMaskType::getNameFromSingleBit( (Int)type );
	return name != nullptr ? AsciiString( name ) : AsciiString::TheEmptyString;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::evaluateProtectionRuleMatch(
	const ProtectionRule& rule,
	const std::vector<AsciiString>& objectLabels,
	const std::vector<AsciiString>& weaponLabels,
	const std::vector<AsciiString>& specialPowerLabels,
	const AsciiString& damageTypeLabel,
	const AsciiString& disabledTypeLabel,
	const AsciiString& actionTypeLabel,
	AsciiString& matchedLabel ) const
{
	const std::vector<AsciiString>* candidates = nullptr;
	std::vector<AsciiString> singleLabel;

	switch ( rule.matchKind )
	{
		case PROTECTION_MATCH_OBJECT:
			candidates = &objectLabels;
			break;

		case PROTECTION_MATCH_WEAPON:
			candidates = &weaponLabels;
			break;

		case PROTECTION_MATCH_SPECIAL_POWER:
			candidates = &specialPowerLabels;
			break;

		case PROTECTION_MATCH_DAMAGE_TYPE:
			if ( damageTypeLabel.isEmpty() )
				return FALSE;
			singleLabel.push_back( damageTypeLabel );
			candidates = &singleLabel;
			break;

		case PROTECTION_MATCH_DISABLED_TYPE:
			if ( disabledTypeLabel.isEmpty() )
				return FALSE;
			singleLabel.push_back( disabledTypeLabel );
			candidates = &singleLabel;
			break;

		case PROTECTION_MATCH_ACTION_TYPE:
			if ( actionTypeLabel.isEmpty() )
				return FALSE;
			singleLabel.push_back( actionTypeLabel );
			candidates = &singleLabel;
			break;
	}

	if ( candidates == nullptr || candidates->empty() )
		return FALSE;

	for ( size_t i = 0; i < rule.internalLabels.size(); ++i )
	{
		for ( size_t j = 0; j < candidates->size(); ++j )
		{
			if ( rule.internalLabels[i].compareNoCase( (*candidates)[j] ) == 0 )
			{
				matchedLabel = rule.internalLabels[i];
				return TRUE;
			}
		}
	}

	return FALSE;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::trimProtectionEvents()
{
	while ( (Int)m_recentProtectionEvents.size() > kProtectionMaxRecentEvents )
		m_recentProtectionEvents.erase( m_recentProtectionEvents.begin() );
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::trimSpawnedDamageEvents()
{
	while ( (Int)m_recentSpawnedDamageEvents.size() > kSpawnedDamageMaxRecentEvents )
		m_recentSpawnedDamageEvents.erase( m_recentSpawnedDamageEvents.begin() );
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::recordSpawnedDamageEvent( const SpawnedDamageTraceEvent& evt )
{
	m_recentSpawnedDamageEvents.push_back( evt );
	trimSpawnedDamageEvents();

	DEBUG_LOG(( "[Archipelago][SpawnedDamage] frame=%u target=%s(%u) check=%s cluster=%s "
		"src=%s weapon=%s power=%s chain=%s "
		"dmgType=%s incoming=%.1f postProt=%.1f actual=%.1f "
		"hp=%.0f->%.0f max=%.0f baseline=%.0f "
		"protection=%s label=%s mult=%.3f "
		"bypass=%s objectGate=%s\n",
		evt.frame,
		evt.targetTemplate.str(), evt.targetId,
		evt.targetCheckId.str(), evt.targetClusterId.str(),
		evt.sourceTemplate.str(), evt.sourceWeaponName.str(),
		evt.sourceSpecialPowerName.str(), evt.producerChainSummary.str(),
		evt.damageTypeLabel.str(),
		evt.incomingDamageBeforeProtection, evt.damageAfterProtectionScaling, evt.actualDamageDealt,
		evt.hpBefore, evt.hpAfter, evt.currentMaxHP, evt.baselineMaxHP,
		evt.protectionRuleMatched ? "MATCHED" : "UNMATCHED",
		evt.protectionMatchedLabel.str(), evt.protectionMultiplierApplied,
		evt.bypassedObjectFilter ? "YES" : "NO",
		evt.enteredThroughObjectAttemptDamage ? "YES" : "NO" ));
}

// ------------------------------------------------------------------------------------------------
Real UnlockableCheckSpawner::getBaselineMaxHPForUnit( const Object* obj ) const
{
	Int index = findSpawnedUnitIndex( obj );
	if ( index < 0 || index >= (Int)m_spawnedUnits.size() )
		return 0.0f;
	return m_spawnedUnits[(size_t)index].baselineMaxHP;
}

// ------------------------------------------------------------------------------------------------
AsciiString UnlockableCheckSpawner::buildProducerChainSummary( const Object* source ) const
{
	if ( source == nullptr )
		return AsciiString( "(null)" );

	AsciiString result;
	const Object* current = source;
	for ( Int depth = 0; current != nullptr && depth < 4; ++depth )
	{
		if ( depth > 0 )
			result.concat( " -> " );
		if ( current->getTemplate() != nullptr )
			result.concat( current->getTemplate()->getName().str() );
		else
			result.concat( "(unknown)" );

		if ( TheGameLogic == nullptr )
			break;
		ObjectID producerId = current->getProducerID();
		if ( producerId == INVALID_ID || producerId == current->getID() )
			break;
		current = TheGameLogic->findObjectByID( producerId );
	}
	return result;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::beginSpawnedDamageTrace( const Object* target, const Object* source, const DamageInfo* damageInfo )
{
	m_pendingTraceActive = TRUE;
	SpawnedDamageTraceEvent& evt = m_pendingTraceEvent;
	evt = SpawnedDamageTraceEvent();  // reset

	evt.frame = TheGameLogic ? TheGameLogic->getFrame() : 0u;
	evt.targetId = target ? target->getID() : INVALID_ID;
	evt.targetTemplate = target && target->getTemplate() ? target->getTemplate()->getName() : AsciiString::TheEmptyString;
	evt.targetCheckId = target ? target->getArchipelagoCheckId() : AsciiString::TheEmptyString;

	Int index = findSpawnedUnitIndex( target );
	if ( index >= 0 && index < (Int)m_spawnedUnits.size() )
	{
		evt.targetClusterId = m_spawnedUnits[(size_t)index].clusterId;
		evt.baselineMaxHP = m_spawnedUnits[(size_t)index].baselineMaxHP;
	}

	evt.sourceTemplate = damageInfo && damageInfo->in.m_sourceTemplate ? damageInfo->in.m_sourceTemplate->getName() : AsciiString::TheEmptyString;
	evt.sourceWeaponName = damageInfo ? damageInfo->in.m_sourceWeaponName : AsciiString::TheEmptyString;
	evt.sourceSpecialPowerName = damageInfo ? damageInfo->in.m_sourceSpecialPowerName : AsciiString::TheEmptyString;
	evt.producerChainSummary = buildProducerChainSummary( source );
	evt.damageTypeLabel = damageInfo ? getDamageTypeLabel( damageInfo->in.m_damageType ) : AsciiString::TheEmptyString;
	evt.incomingDamageBeforeProtection = damageInfo ? damageInfo->in.m_amount : 0.0f;
	evt.enteredThroughObjectAttemptDamage = TRUE;
	evt.bypassedObjectFilter = FALSE;

	// Track enemy damage sources for retaliation immediately.
	// This runs inside Object::attemptDamage BEFORE ActiveBody overwrites
	// getLastDamageInfo(), so it reliably captures enemy hits even when
	// ally splash damage arrives in the same or adjacent frames and
	// overwrites m_lastDamageInfo with an allied source.
	if ( source != NULL && target != NULL
		&& !source->isEffectivelyDead()
		&& !isSpawnedUnit( source )
		&& target->getRelationship( source ) == ENEMIES )
	{
		if ( index >= 0 && (size_t)index < m_spawnedUnits.size() )
		{
			SpawnedUnitRuntimeEntry& entry = m_spawnedUnits[(size_t)index];

			// Set per-unit retaliation target.
			entry.retaliationTargetId = source->getID();

			// Set cluster-wide retaliation target.
			if ( entry.clusterId.isNotEmpty() )
			{
				m_clusterRetaliationTargetIds[entry.clusterId] = source->getID();
			}
		}
	}
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::recordPendingTraceProtectionResult( Bool matched, const AsciiString& matchedLabel, Real multiplier, Real damageAfterProtection )
{
	if ( !m_pendingTraceActive )
		return;
	m_pendingTraceEvent.protectionRuleMatched = matched;
	m_pendingTraceEvent.protectionMatchedLabel = matchedLabel;
	m_pendingTraceEvent.protectionMultiplierApplied = multiplier;
	m_pendingTraceEvent.damageAfterProtectionScaling = damageAfterProtection;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::finalizeSpawnedDamageTrace( Real actualDamageDealt, Real hpBefore, Real hpAfter, Real currentMaxHP )
{
	if ( !m_pendingTraceActive )
		return;
	m_pendingTraceEvent.actualDamageDealt = actualDamageDealt;
	m_pendingTraceEvent.hpBefore = hpBefore;
	m_pendingTraceEvent.hpAfter = hpAfter;
	m_pendingTraceEvent.currentMaxHP = currentMaxHP;
	recordSpawnedDamageEvent( m_pendingTraceEvent );
	m_pendingTraceActive = FALSE;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::recordBypassedSpawnedDamageTrace( const Object* target, const DamageInfo* damageInfo,
	Real actualDamageDealt, Real hpBefore, Real hpAfter, Real currentMaxHP )
{
	SpawnedDamageTraceEvent evt;
	evt.frame = TheGameLogic ? TheGameLogic->getFrame() : 0u;
	evt.targetId = target ? target->getID() : INVALID_ID;
	evt.targetTemplate = target && target->getTemplate() ? target->getTemplate()->getName() : AsciiString::TheEmptyString;
	evt.targetCheckId = target ? target->getArchipelagoCheckId() : AsciiString::TheEmptyString;

	Int index = findSpawnedUnitIndex( target );
	if ( index >= 0 && index < (Int)m_spawnedUnits.size() )
	{
		evt.targetClusterId = m_spawnedUnits[(size_t)index].clusterId;
		evt.baselineMaxHP = m_spawnedUnits[(size_t)index].baselineMaxHP;
	}

	Object* source = damageInfo && damageInfo->in.m_sourceID != INVALID_ID && TheGameLogic
		? TheGameLogic->findObjectByID( damageInfo->in.m_sourceID ) : nullptr;
	evt.sourceTemplate = damageInfo && damageInfo->in.m_sourceTemplate ? damageInfo->in.m_sourceTemplate->getName() : AsciiString::TheEmptyString;
	evt.sourceWeaponName = damageInfo ? damageInfo->in.m_sourceWeaponName : AsciiString::TheEmptyString;
	evt.sourceSpecialPowerName = damageInfo ? damageInfo->in.m_sourceSpecialPowerName : AsciiString::TheEmptyString;
	evt.producerChainSummary = buildProducerChainSummary( source );
	evt.damageTypeLabel = damageInfo ? getDamageTypeLabel( damageInfo->in.m_damageType ) : AsciiString::TheEmptyString;
	evt.incomingDamageBeforeProtection = damageInfo ? damageInfo->in.m_amount : 0.0f;
	evt.damageAfterProtectionScaling = damageInfo ? damageInfo->in.m_amount : 0.0f;
	evt.actualDamageDealt = actualDamageDealt;
	evt.hpBefore = hpBefore;
	evt.hpAfter = hpAfter;
	evt.currentMaxHP = currentMaxHP;
	evt.enteredThroughObjectAttemptDamage = FALSE;
	evt.bypassedObjectFilter = TRUE;
	evt.protectionRuleMatched = FALSE;
	evt.protectionMultiplierApplied = 1.0f;

	recordSpawnedDamageEvent( evt );
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::cancelPendingTrace()
{
	m_pendingTraceActive = FALSE;
}

// ------------------------------------------------------------------------------------------------
// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::markSpawnedUnitProvoked( const Object* obj, UnsignedInt durationFrames )
{
	if ( obj == NULL || !TheGameLogic )
		return;
	const ArchipelagoSlotCluster* camp = TheAPCampSetup->cluster(obj);
	if (camp)
	{
		const UnsignedInt until = TheGameLogic->getFrame() + (durationFrames ? durationFrames : getSpawnedUnitThreatResponseFrames(obj));
		m_clusterAlertUntilFrames[camp->clusterKey] = std::max(m_clusterAlertUntilFrames[camp->clusterKey], until);
		m_clusterAlertThreatPositions[camp->clusterKey] = *obj->getPosition();
	}

	Int index = findSpawnedUnitIndex( obj );
	if ( index < 0 )
		return;

	const size_t vectorIndex = (size_t)index;
	if ( vectorIndex >= m_spawnedUnits.size() )
	{
		return;
	}

	SpawnedUnitRuntimeEntry& entry = m_spawnedUnits[vectorIndex];
	const UnsignedInt now = TheGameLogic->getFrame();
	const UnsignedInt frames = durationFrames > 0u ? durationFrames : getSpawnedUnitThreatResponseFrames(obj);
	const UnsignedInt alertUntil = now + frames;
	if ( alertUntil > entry.alertUntilFrame )
		entry.alertUntilFrame = alertUntil;

	if ( BodyModuleInterface* body = obj->getBodyModule() )
	{
		const UnsignedInt* lastDamageTs = body->getLastDamageTimestamp();
		const UnsignedInt lastDamageFrame = lastDamageTs != NULL ? *lastDamageTs : 0u;
		if ( lastDamageFrame > entry.lastObservedDamageFrame )
			entry.lastObservedDamageFrame = lastDamageFrame;
	}
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::recordLocalPlayerDamageOnSpawnedUnit( const Object* obj )
{
	if ( obj == NULL || !TheGameLogic )
		return;
	Int index = findSpawnedUnitIndex( obj );
	if ( index < 0 || (size_t)index >= m_spawnedUnits.size() )
		return;
	const UnsignedInt now = TheGameLogic->getFrame();
	m_spawnedUnits[(size_t)index].lastLocalPlayerDamageFrame = now;
	const AsciiString& checkId = obj->getArchipelagoCheckId();
	if ( checkId.isNotEmpty() )
	{
		std::map<AsciiString, AsciiString>::const_iterator clusterIt = m_perCampUnitToCluster.find( checkId );
		if ( clusterIt != m_perCampUnitToCluster.end() )
			m_perCampClusterLastLocalEngageFrame[clusterIt->second] = now;
	}
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::wasRecentlyDamagedByLocalPlayer( const Object* obj, UnsignedInt windowFrames ) const
{
	if ( obj == NULL || !TheGameLogic )
		return FALSE;
	Int index = findSpawnedUnitIndex( obj );
	if ( index < 0 || (size_t)index >= m_spawnedUnits.size() )
		return FALSE;
	const UnsignedInt lastFrame = m_spawnedUnits[(size_t)index].lastLocalPlayerDamageFrame;
	if ( lastFrame == 0u )
		return FALSE;
	const UnsignedInt now = TheGameLogic->getFrame();
	return ( now >= lastFrame && ( now - lastFrame ) <= windowFrames ) ? TRUE : FALSE;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::recordProtectionEvent(
	const Object* target,
	const Object* source,
	const ProtectionRule& rule,
	const AsciiString& matchedLabel,
	const char* effectLabel,
	Real damageMultiplier,
	const AsciiString& damageTypeLabel,
	Real incomingDamageAmount,
	Real appliedDamageAmount,
	const AsciiString& sourceWeaponName,
	const AsciiString& sourceSpecialPowerName )
{
	ProtectionEvent event;
	event.frame = TheGameLogic ? TheGameLogic->getFrame() : 0u;
	event.targetId = target ? target->getID() : 0u;
	if ( target && target->getTemplate() )
		event.targetTemplate = target->getTemplate()->getName();
	if ( source && source->getTemplate() )
		event.sourceTemplate = source->getTemplate()->getName();
	event.sourceWeaponName = sourceWeaponName;
	event.sourceSpecialPowerName = sourceSpecialPowerName;
	event.damageTypeLabel = damageTypeLabel;
	event.playerName = rule.playerName;
	event.matchedLabel = matchedLabel;
	event.effectLabel = effectLabel != nullptr ? AsciiString( effectLabel ) : AsciiString::TheEmptyString;
	event.damageMultiplier = damageMultiplier;
	event.incomingDamageAmount = incomingDamageAmount;
	event.appliedDamageAmount = appliedDamageAmount;
	m_recentProtectionEvents.push_back( event );
	trimProtectionEvents();

	DEBUG_LOG( ( "[Archipelago] Protection fired target=%s(%u) player=%s label=%s effect=%s mult=%.2f source=%s weapon=%s special=%s damageType=%s incoming=%.2f applied=%.2f",
		event.targetTemplate.str(),
		event.targetId,
		event.playerName.str(),
		event.matchedLabel.str(),
		event.effectLabel.str(),
		event.damageMultiplier,
		event.sourceTemplate.str(),
		event.sourceWeaponName.str(),
		event.sourceSpecialPowerName.str(),
		event.damageTypeLabel.str(),
		event.incomingDamageAmount,
		event.appliedDamageAmount ) );
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::recordUnmatchedProtectionEvent(
	const Object* target,
	const Object* source,
	const AsciiString& damageTypeLabel,
	Real incomingDamageAmount,
	const AsciiString& sourceWeaponName,
	const AsciiString& sourceSpecialPowerName )
{
	ProtectionEvent event;
	event.frame = TheGameLogic ? TheGameLogic->getFrame() : 0u;
	event.targetId = target ? target->getID() : 0u;
	if ( target && target->getTemplate() )
		event.targetTemplate = target->getTemplate()->getName();
	if ( source && source->getTemplate() )
		event.sourceTemplate = source->getTemplate()->getName();
	event.sourceWeaponName = sourceWeaponName;
	event.sourceSpecialPowerName = sourceSpecialPowerName;
	event.damageTypeLabel = damageTypeLabel;
	event.playerName = AsciiString( "<unmatched>" );
	event.effectLabel = AsciiString( "unmatched" );
	event.damageMultiplier = 1.0f;
	event.incomingDamageAmount = incomingDamageAmount;
	event.appliedDamageAmount = incomingDamageAmount;
	m_recentProtectionEvents.push_back( event );
	trimProtectionEvents();

	DEBUG_LOG( ( "[Archipelago] Protection miss target=%s(%u) source=%s weapon=%s special=%s damageType=%s incoming=%.2f",
		event.targetTemplate.str(),
		event.targetId,
		event.sourceTemplate.str(),
		event.sourceWeaponName.str(),
		event.sourceSpecialPowerName.str(),
		event.damageTypeLabel.str(),
		event.incomingDamageAmount ) );
}

// ------------------------------------------------------------------------------------------------
UnsignedInt UnlockableCheckSpawner::hashIndex( UnsignedInt seedVal, UnsignedInt index ) const
{
	return ( seedVal * 31u + index ) * 2654435761u;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSpawnCandidateSeparated( const Coord3D& candidate, Real minSeparationSq, const std::vector<Coord3D>* additionalOccupiedPositions ) const
{
	if ( minSeparationSq <= 0.0f )
		return TRUE;

	for ( size_t guardPosIndex = 0; guardPosIndex < m_spawnedUnits.size(); ++guardPosIndex )
	{
		const Coord3D& existing = m_spawnedUnits[guardPosIndex].guardPos;
		const Real dx = candidate.x - existing.x;
		const Real dy = candidate.y - existing.y;
		if ( dx * dx + dy * dy < minSeparationSq )
			return FALSE;
	}
	if ( additionalOccupiedPositions != NULL )
	{
		for ( size_t additionalPosIndex = 0; additionalPosIndex < additionalOccupiedPositions->size(); ++additionalPosIndex )
		{
			const Coord3D& existing = (*additionalOccupiedPositions)[additionalPosIndex];
			const Real dx = candidate.x - existing.x;
			const Real dy = candidate.y - existing.y;
			if ( dx * dx + dy * dy < minSeparationSq )
				return FALSE;
		}
	}
	return TRUE;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSpawnCandidateClearOfObjects( const Coord3D& candidate, const Object* obj ) const
{
	if ( ThePartitionManager == NULL || obj == NULL )
		return TRUE;

	SimpleObjectIterator* iter = ThePartitionManager->iteratePotentialCollisions( &candidate, obj->getGeometryInfo(), 0.0f, TRUE );
	MemoryPoolObjectHolder hold( iter );
	if ( iter == NULL )
		return TRUE;

	for ( Object* them = iter->first(); them; them = iter->next() )
	{
		if ( them == obj || them->isEffectivelyDead() )
			continue;
		return FALSE;
	}

	return TRUE;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSpawnCandidateTerrainStable( Coord3D candidate, Real footprintSampleRadius, Pathfinder* pathfinder, Bool isCrusher, const LocomotorSet& locomotorSet ) const
{
	if ( TheTerrainLogic == NULL || pathfinder == NULL )
		return FALSE;

	candidate.z = TheTerrainLogic->getGroundHeight( candidate.x, candidate.y );
	const Real centerZ = candidate.z;

	if ( TheTerrainLogic->isUnderwater( candidate.x, candidate.y, NULL, NULL ) )
		return FALSE;
	if ( TheTerrainLogic->isCliffCell( candidate.x, candidate.y ) )
		return FALSE;

	static const Real kSampleAngles[] = {
		0.0f,
		0.78539816339f,
		1.57079632679f,
		2.35619449019f,
		3.14159265359f,
		3.92699071699f,
		4.71238898038f,
		5.49778714378f
	};
	for ( Int sampleIndex = 0; sampleIndex < (Int)ARRAY_SIZE( kSampleAngles ); ++sampleIndex )
	{
		Coord3D samplePos = candidate;
		samplePos.x += cosf( kSampleAngles[sampleIndex] ) * footprintSampleRadius;
		samplePos.y += sinf( kSampleAngles[sampleIndex] ) * footprintSampleRadius;
		samplePos.z = TheTerrainLogic->getGroundHeight( samplePos.x, samplePos.y );

		if ( TheTerrainLogic->isUnderwater( samplePos.x, samplePos.y, NULL, NULL ) )
			return FALSE;
		if ( TheTerrainLogic->isCliffCell( samplePos.x, samplePos.y ) )
			return FALSE;
		if ( fabs( samplePos.z - centerZ ) > kSpawnedUnitPlacementTerrainDeltaTolerance )
			return FALSE;

		PathfindLayerEnum sampleLayer = TheTerrainLogic->getLayerForDestination( &samplePos );
		if ( !pathfinder->validMovementPosition( isCrusher, sampleLayer, locomotorSet, &samplePos ) )
			return FALSE;
	}

	return TRUE;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::finalizeSpawnCandidate( const Coord3D& candidate, Real footprintRadius, Coord3D* out ) const
{
	if ( out == NULL || TheTerrainLogic == NULL )
		return;

	*out = candidate;
	const Real dynamicZBias = std::max( kSpawnedUnitPlacementZBias, std::min( 6.0f, footprintRadius * 0.10f ) );
	out->z = TheTerrainLogic->getGroundHeight( out->x, out->y ) + dynamicZBias;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSpawnCandidateTrackable( Coord3D candidate,
	const Coord3D& anchorPos,
	const Coord3D& groundedAnchor,
	Real minAnchorDistanceSq,
	Real maxAnchorDistanceSq,
	Real minSeparationSq,
	Real footprintSampleRadius,
	Pathfinder* pathfinder,
	Bool isCrusher,
	const LocomotorSet& locomotorSet,
	const Object* obj,
	const std::vector<Coord3D>* additionalOccupiedPositions ) const
{
	if ( TheTerrainLogic == NULL || pathfinder == NULL )
		return FALSE;

	candidate.z = TheTerrainLogic->getGroundHeight( candidate.x, candidate.y );
	const Real anchorDx = candidate.x - anchorPos.x;
	const Real anchorDy = candidate.y - anchorPos.y;
	const Real anchorDistSq = anchorDx * anchorDx + anchorDy * anchorDy;
	if ( anchorDistSq < minAnchorDistanceSq )
		return FALSE;
	if ( maxAnchorDistanceSq > 0.0f && anchorDistSq > maxAnchorDistanceSq )
		return FALSE;
	if ( TheTerrainLogic->isUnderwater( candidate.x, candidate.y, NULL, NULL ) )
		return FALSE;
	if ( TheTerrainLogic->isCliffCell( candidate.x, candidate.y ) )
		return FALSE;

	PathfindLayerEnum layer = TheTerrainLogic->getLayerForDestination( &candidate );
	if ( !pathfinder->validMovementPosition( isCrusher, layer, locomotorSet, &candidate ) )
		return FALSE;
	if ( !pathfinder->clientSafeQuickDoesPathExist( locomotorSet, &groundedAnchor, &candidate ) )
		return FALSE;
	if ( !isSpawnCandidateSeparated( candidate, minSeparationSq, additionalOccupiedPositions ) )
		return FALSE;
	if ( !isSpawnCandidateClearOfObjects( candidate, obj ) )
		return FALSE;
	if ( !isSpawnCandidateTerrainStable( candidate, footprintSampleRadius, pathfinder, isCrusher, locomotorSet ) )
		return FALSE;
	return TRUE;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::resolveTrackableSpawnPosition(
	Object* obj,
	const Coord3D& anchorPos,
	const Coord3D& desiredPos,
	Real minSeparation,
	Real minAnchorDistance,
	Real maxAnchorDistance,
	Coord3D* resolvedPos,
	const std::vector<Coord3D>* additionalOccupiedPositions ) const
{
	if ( obj == NULL || resolvedPos == NULL || TheTerrainLogic == NULL )
		return FALSE;

	Coord3D groundedAnchor = anchorPos;
	groundedAnchor.z = TheTerrainLogic->getGroundHeight( groundedAnchor.x, groundedAnchor.y );

	AIUpdateInterface* ai = obj->getAIUpdateInterface();
	if ( ai == NULL || TheAI == NULL || TheAI->pathfinder() == NULL )
	{
		*resolvedPos = desiredPos;
		resolvedPos->z = TheTerrainLogic->getGroundHeight( resolvedPos->x, resolvedPos->y );
		return TRUE;
	}

	obj->setPosition( &groundedAnchor );
	const LocomotorSet& locomotorSet = ai->getLocomotorSet();
	Pathfinder* pathfinder = TheAI->pathfinder();
	const Bool isCrusher = obj->getCrusherLevel() > 0;
	const Real minSeparationSq = minSeparation > 0.0f ? minSeparation * minSeparation : 0.0f;
	const GeometryInfo& geom = obj->getGeometryInfo();
	const Real footprintRadius = std::max( 28.0f, std::max( geom.getBoundingCircleRadius() * 0.75f, std::max( geom.getMajorRadius(), geom.getMinorRadius() ) * 0.90f ) );
	const Real footprintSampleRadius = std::max( 20.0f, footprintRadius * 0.85f );
	const Real minAnchorDistanceSq = std::max( 0.0f, minAnchorDistance ) * std::max( 0.0f, minAnchorDistance );
	const Real maxAnchorDistanceSq = maxAnchorDistance > 0.0f ? maxAnchorDistance * maxAnchorDistance : 0.0f;

	Coord3D groundedDesired = desiredPos;
	groundedDesired.z = TheTerrainLogic->getGroundHeight( groundedDesired.x, groundedDesired.y );

	if ( isSpawnCandidateTrackable( groundedDesired, anchorPos, groundedAnchor, minAnchorDistanceSq, maxAnchorDistanceSq, minSeparationSq, footprintSampleRadius, pathfinder, isCrusher, locomotorSet, obj, additionalOccupiedPositions ) )
	{
		finalizeSpawnCandidate( groundedDesired, footprintRadius, resolvedPos );
		return TRUE;
	}

	FindPositionOptions findOptions;
	findOptions.flags = FPF_CLEAR_CELLS_ONLY;
	findOptions.minRadius = 0.0f;
	findOptions.maxRadius = kSpawnedUnitSpawnSearchStep * (Real)kSpawnedUnitSpawnSearchRings;
	findOptions.maxZDelta = 25.0f;
	findOptions.ignoreObject = obj;
	findOptions.sourceToPathToDest = obj;

	Coord3D partitionCandidate = groundedDesired;
	if ( ThePartitionManager && ThePartitionManager->findPositionAround( &groundedDesired, &findOptions, &partitionCandidate )
		&& isSpawnCandidateTrackable( partitionCandidate, anchorPos, groundedAnchor, minAnchorDistanceSq, maxAnchorDistanceSq, minSeparationSq, footprintSampleRadius, pathfinder, isCrusher, locomotorSet, obj, additionalOccupiedPositions ) )
	{
		finalizeSpawnCandidate( partitionCandidate, footprintRadius, resolvedPos );
		return TRUE;
	}

	Coord3D adjustedPos = groundedDesired;
	if ( pathfinder->adjustToPossibleDestination( obj, locomotorSet, &adjustedPos )
		&& isSpawnCandidateTrackable( adjustedPos, anchorPos, groundedAnchor, minAnchorDistanceSq, maxAnchorDistanceSq, minSeparationSq, footprintSampleRadius, pathfinder, isCrusher, locomotorSet, obj, additionalOccupiedPositions ) )
	{
		finalizeSpawnCandidate( adjustedPos, footprintRadius, resolvedPos );
		return TRUE;
	}

	for ( Int ring = 1; ring <= kSpawnedUnitSpawnSearchRings; ++ring )
	{
		Real radius = kSpawnedUnitSpawnSearchStep * ring;
		for ( Int sample = 0; sample < kSpawnedUnitSpawnSearchSamples; ++sample )
		{
			Real angle = ( 2.0f * 3.14159265359f * sample ) / (Real)kSpawnedUnitSpawnSearchSamples;
			Coord3D candidate = groundedDesired;
			candidate.x += cosf( angle ) * radius;
			candidate.y += sinf( angle ) * radius;
			if ( isSpawnCandidateTrackable( candidate, anchorPos, groundedAnchor, minAnchorDistanceSq, maxAnchorDistanceSq, minSeparationSq, footprintSampleRadius, pathfinder, isCrusher, locomotorSet, obj, additionalOccupiedPositions ) )
			{
				finalizeSpawnCandidate( candidate, footprintRadius, resolvedPos );
				return TRUE;
			}
		}
	}

	Coord3D anchorCandidate = groundedAnchor;
	if ( ThePartitionManager && ThePartitionManager->findPositionAround( &groundedAnchor, &findOptions, &anchorCandidate )
		&& isSpawnCandidateTrackable( anchorCandidate, anchorPos, groundedAnchor, minAnchorDistanceSq, maxAnchorDistanceSq, minSeparationSq, footprintSampleRadius, pathfinder, isCrusher, locomotorSet, obj, additionalOccupiedPositions ) )
	{
		finalizeSpawnCandidate( anchorCandidate, footprintRadius, resolvedPos );
		return TRUE;
	}

	if ( isSpawnCandidateTrackable( groundedAnchor, anchorPos, groundedAnchor, minAnchorDistanceSq, maxAnchorDistanceSq, minSeparationSq, footprintSampleRadius, pathfinder, isCrusher, locomotorSet, obj, additionalOccupiedPositions ) )
	{
		finalizeSpawnCandidate( groundedAnchor, footprintRadius, resolvedPos );
		return TRUE;
	}

	return FALSE;
}

// ------------------------------------------------------------------------------------------------
Team* UnlockableCheckSpawner::getEnemyTeam( const MapConfig& config ) const
{
	if ( !ThePlayerList )
	{
		DEBUG_LOG( ( "UnlockableCheckSpawner::getEnemyTeam: ThePlayerList is null" ) );
		return nullptr;
	}
	// Generals Challenge: map uses "ThePlayer" (placeholder) with enemies from SidesList.
	// ThePlayer's enemies are set at newGame from the map; use them directly.
	if ( TheCampaignManager )
	{
		Campaign* campaign = TheCampaignManager->getCurrentCampaign();
		if ( campaign && campaign->m_isChallengeCampaign )
		{
			Player* thePlayer = ThePlayerList->findPlayerWithNameKey( NAMEKEY( "ThePlayer" ) );
			if ( thePlayer )
			{
				PlayerMaskType enemyMask = ThePlayerList->getPlayersWithRelationship(
					thePlayer->getPlayerIndex(), ALLOW_ENEMIES );
				if ( enemyMask )
				{
					Player* enemyPlayer = ThePlayerList->getEachPlayerFromMask( enemyMask );
					if ( enemyPlayer )
					{
						Team* team = enemyPlayer->getDefaultTeam();
						if ( team )
						{
							DEBUG_LOG( ( "UnlockableCheckSpawner::getEnemyTeam: using ThePlayer enemy (Challenge)" ) );
							return team;
						}
					}
				}
			}
			DEBUG_LOG( ( "UnlockableCheckSpawner::getEnemyTeam: Challenge but no ThePlayer enemy" ) );
		}
	}
	// Skirmish: human is slot 0 (player0), AI is slot 1 (player1). Team names are
	// "team" + playerName, e.g. "teamplayer1" for the AI.
	Player* enemyPlayer = ThePlayerList->findPlayerWithNameKey( NAMEKEY( "player1" ) );
	DEBUG_LOG( ( "UnlockableCheckSpawner::getEnemyTeam: player1=%p type=%d", (void*)enemyPlayer, enemyPlayer ? (Int)enemyPlayer->getPlayerType() : -1 ) );
	if ( enemyPlayer && enemyPlayer->getPlayerType() == PLAYER_COMPUTER )
	{
		Team* team = enemyPlayer->getDefaultTeam();
		if ( team )
		{
			DEBUG_LOG( ( "UnlockableCheckSpawner::getEnemyTeam: using player1 team" ) );
			return team;
		}
	}
	// Fallback: iterate for any PLAYER_COMPUTER that is ENEMIES with local
	Player* localPlayer = ThePlayerList->getLocalPlayer();
	if ( localPlayer )
	{
		for ( Int i = 0; i < ThePlayerList->getPlayerCount(); ++i )
		{
			Player* p = ThePlayerList->getNthPlayer( i );
			if ( !p || !p->isPlayerActive() || p->getPlayerType() != PLAYER_COMPUTER )
				continue;
			if ( localPlayer->getRelationship( p->getDefaultTeam() ) != ENEMIES )
				continue;
			Team* team = p->getDefaultTeam();
			if ( team )
			{
				DEBUG_LOG( ( "UnlockableCheckSpawner::getEnemyTeam: using enemy from iteration i=%d", i ) );
				return team;
			}
		}
	}
	// Challenge maps such as GC_LaserGeneral omit ThePlayer and leave the AI opponent's
	// playerEnemies empty in SidesList until frame-1 scripts run PLAYER_RELATES_PLAYER.
	// Fall back to the active computer opponent with a playable side (preferring the one
	// owning the most map objects so PlyrAmericaLaserGeneral beats TurretsA1..D2, while
	// breaking 0-object save-load ties deterministically by first player index).
	if ( localPlayer && TheCampaignManager && TheCampaignManager->getCurrentCampaign()
		&& TheCampaignManager->getCurrentCampaign()->m_isChallengeCampaign )
	{
		Player* neutralPlayer = ThePlayerList->getNeutralPlayer();
		Player* bestOpponent = nullptr;
		Int bestObjectCount = -1;
		for ( Int i = 0; i < ThePlayerList->getPlayerCount(); ++i )
		{
			Player* p = ThePlayerList->getNthPlayer( i );
			if ( !p || p == localPlayer || p == neutralPlayer || !p->isPlayerActive() )
				continue;
			if ( p->getPlayerType() != PLAYER_COMPUTER || !p->isPlayableSide() )
				continue;
			if ( localPlayer->getRelationship( p->getDefaultTeam() ) == ALLIES )
				continue;
			Int objCount = 0;
			if ( TheGameLogic != nullptr )
			{
				for ( Object* obj = TheGameLogic->getFirstObject(); obj != nullptr; obj = obj->getNextObject() )
				{
					if ( !obj->isEffectivelyDead() && obj->getControllingPlayer() == p )
						++objCount;
				}
			}
			if ( objCount > bestObjectCount )
			{
				bestObjectCount = objCount;
				bestOpponent = p;
			}
		}
		if ( bestOpponent && bestOpponent->getDefaultTeam() )
		{
			DEBUG_LOG( ( "UnlockableCheckSpawner::getEnemyTeam: using Challenge playable opponent %s (objects=%d)",
				bestOpponent->getPlayerNameKey() != NAMEKEY_INVALID ? KEYNAME( bestOpponent->getPlayerNameKey() ).str() : "?",
				bestObjectCount ) );
			return bestOpponent->getDefaultTeam();
		}
	}
	// Last resort: team by name (e.g. "teamplayer1" for Generals Challenge AI)
	Team* team = TheTeamFactory->findTeam( config.enemyTeamName );
	DEBUG_LOG( ( "UnlockableCheckSpawner::getEnemyTeam: findTeam(%s)=%p", config.enemyTeamName.str(), (void*)team ) );
	return team;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::initializeCurrentMapTracking( const MapConfig& config )
{
	m_currentMapAllCheckIds.clear();
	m_perCampUnitToCluster.clear();
	for ( size_t i = 0; i < config.unitCheckIds.size(); ++i )
	{
		const AsciiString& uk = config.unitCheckIds[i];
		const AsciiString cid = i < config.unitClusterIds.size() ? config.unitClusterIds[i] : AsciiString::TheEmptyString;
		std::map<AsciiString, Bool>::const_iterator pcIt = cid.isNotEmpty() ? config.clusterPerCamp.find( cid ) : config.clusterPerCamp.end();
		if ( pcIt != config.clusterPerCamp.end() && pcIt->second )
		{
			if ( uk.isNotEmpty() )
				m_perCampUnitToCluster[uk] = cid;
		}
		else if ( uk.isNotEmpty() )
		{
			if ( std::find( m_currentMapAllCheckIds.begin(), m_currentMapAllCheckIds.end(), uk ) == m_currentMapAllCheckIds.end() )
				m_currentMapAllCheckIds.push_back( uk );
		}
	}
	for ( std::map<AsciiString, AsciiString>::const_iterator it = config.clusterClearCheckIds.begin(); it != config.clusterClearCheckIds.end(); ++it )
	{
		if ( it->second.isNotEmpty()
			&& std::find( m_currentMapAllCheckIds.begin(), m_currentMapAllCheckIds.end(), it->second ) == m_currentMapAllCheckIds.end() )
		{
			m_currentMapAllCheckIds.push_back( it->second );
		}
	}
	appendUniqueAsciiStrings( m_currentMapAllCheckIds, config.buildingCheckIds );

	m_currentMapUnitTemplates.clear();
	appendUniqueAsciiStrings( m_currentMapUnitTemplates, config.unitTemplates );
	appendUniqueAsciiStrings( m_currentMapUnitTemplates, config.easyUnitTemplates );
	appendUniqueAsciiStrings( m_currentMapUnitTemplates, config.mediumUnitTemplates );
	appendUniqueAsciiStrings( m_currentMapUnitTemplates, config.hardUnitTemplates );
	appendUniqueAsciiStrings( m_currentMapUnitTemplates, config.buildingTemplates );

	m_currentMapCheckRewardGroups.clear();
	for ( size_t unitRewardIndex = 0; unitRewardIndex < config.unitCheckIds.size() && unitRewardIndex < config.unitRewardGroupIds.size(); ++unitRewardIndex )
	{
		if ( config.unitCheckIds[unitRewardIndex].isNotEmpty() && config.unitRewardGroupIds[unitRewardIndex].isNotEmpty() )
			m_currentMapCheckRewardGroups[config.unitCheckIds[unitRewardIndex]] = config.unitRewardGroupIds[unitRewardIndex];
	}
	for ( size_t buildingRewardIndex = 0; buildingRewardIndex < config.buildingCheckIds.size() && buildingRewardIndex < config.buildingRewardGroupIds.size(); ++buildingRewardIndex )
	{
		if ( config.buildingCheckIds[buildingRewardIndex].isNotEmpty() && config.buildingRewardGroupIds[buildingRewardIndex].isNotEmpty() )
			m_currentMapCheckRewardGroups[config.buildingCheckIds[buildingRewardIndex]] = config.buildingRewardGroupIds[buildingRewardIndex];
	}
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::areTrackedTemplatesUnlocked() const
{
	if ( !TheArchipelagoState || m_currentMapUnitTemplates.empty() )
		return FALSE;

	for ( size_t i = 0; i < m_currentMapUnitTemplates.size(); ++i )
	{
		const AsciiString& templateName = m_currentMapUnitTemplates[i];
		if ( !TheArchipelagoState->isUnitUnlocked( templateName ) && !TheArchipelagoState->isBuildingUnlocked( templateName ) )
			return FALSE;
	}
	return TRUE;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::syncCompletedChecksFromArchipelagoState()
{
	if ( !TheArchipelagoState || m_currentMapAllCheckIds.empty() )
		return;

	for ( size_t i = 0; i < m_currentMapAllCheckIds.size(); ++i )
	{
		if ( TheArchipelagoState->isCheckComplete( m_currentMapAllCheckIds[i] ) )
			m_unlockedCheckIds.insert( m_currentMapAllCheckIds[i] );
	}
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::remapCurrentMapRewardGroupsForUnlockedState()
{
	if ( !TheArchipelagoState || TheUnlockRegistry == NULL || m_currentMapAllCheckIds.empty() )
		return;

	std::set<AsciiString> reservedGroupIds;
	for ( size_t i = 0; i < m_currentMapAllCheckIds.size(); ++i )
	{
		const AsciiString &checkId = m_currentMapAllCheckIds[i];
		if ( m_unlockedCheckIds.find( checkId ) != m_unlockedCheckIds.end() )
			continue;

		AsciiString configuredGroupId;
		std::map<AsciiString, AsciiString>::const_iterator existing = m_currentMapCheckRewardGroups.find( checkId );
		if ( existing != m_currentMapCheckRewardGroups.end() )
			configuredGroupId = existing->second;

		AsciiString assignedGroupId = configuredGroupId;
		if ( assignedGroupId.isNotEmpty() )
		{
			if ( reservedGroupIds.find( assignedGroupId ) != reservedGroupIds.end()
				|| TheArchipelagoState->isGroupUnlocked( assignedGroupId ) )
			{
				assignedGroupId.clear();
			}
		}

		if ( assignedGroupId.isEmpty() )
		{
			for ( Int groupIndex = 0; groupIndex < TheUnlockRegistry->getItemPoolGroupCount(); ++groupIndex )
			{
				const UnlockGroup *group = TheUnlockRegistry->getItemPoolGroupAt( groupIndex );
				if ( group == NULL )
					continue;
				if ( reservedGroupIds.find( group->groupName ) != reservedGroupIds.end() )
					continue;
				if ( TheArchipelagoState->isGroupUnlocked( group->groupName ) )
					continue;
				assignedGroupId = group->groupName;
				break;
			}
		}

		if ( assignedGroupId.isEmpty() )
			m_currentMapCheckRewardGroups[checkId] = AsciiString( kNoUpgradeRewardGroupId );
		else
			m_currentMapCheckRewardGroups[checkId] = assignedGroupId;

		if ( assignedGroupId.isNotEmpty() )
			reservedGroupIds.insert( assignedGroupId );
	}
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::rebuildRuntimeStateFromLoadedObjects( const MapConfig& config )
{
	if ( !TheGameLogic )
		return;

	std::set<AsciiString> spawnedUnitCheckIds( config.unitCheckIds.begin(), config.unitCheckIds.end() );
	for ( Object* obj = TheGameLogic->getFirstObject(); obj; obj = obj->getNextObject() )
	{
		if ( !obj || obj->isEffectivelyDead() )
			continue;

		const AsciiString& checkId = obj->getArchipelagoCheckId();
		if ( checkId.isEmpty() || spawnedUnitCheckIds.find( checkId ) == spawnedUnitCheckIds.end() )
			continue;

		const Coord3D* pos = obj->getPosition();
		if ( !pos )
			continue;

		AsciiString clusterId;
		for ( size_t i = 0; i < config.unitCheckIds.size() && i < config.unitClusterIds.size(); ++i )
		{
			if ( config.unitCheckIds[i] == checkId )
			{
				clusterId = config.unitClusterIds[i];
				break;
			}
		}

		SpawnedUnitRuntimeEntry entry;
		entry.objectId = obj->getID();
		entry.lastRevealPos = *pos;
		const ArchipelagoSlotCluster* savedCamp = TheAPCampSetup->cluster(obj);
		entry.guardPos = savedCamp ? savedCamp->center : *pos;
		entry.clusterId = clusterId;
		entry.hasRevealed = TRUE;
		entry.baseVisionRange = obj->getTemplate() ? obj->getTemplate()->friend_calcVisionRange() : obj->getVisionRange();
		{
			BodyModuleInterface* spawnBody = obj->getBodyModule();
			entry.baselineMaxHP = spawnBody != nullptr ? spawnBody->getMaxHealth() : 0.0f;
			if (savedCamp && spawnBody)
				entry.baselineMaxHP /= APCampProfile::health(1.0f, savedCamp->hpMult,
					obj->isKindOf(KINDOF_AIRCRAFT), APCampProfile::overlord(obj->getTemplate()->getName().str()));
		}

		// Overlay exact serialized snapshot state when available (CRIT-03), preserving original
		// guard anchors, baseline HP, and retreat/cooldown state even for legacy non-camp saves.
		std::map<ObjectID, SpawnedUnitRuntimeEntry>::const_iterator savedIt = m_pendingLoadedUnitStates.find( obj->getID() );
		if ( savedIt != m_pendingLoadedUnitStates.end() )
		{
			const SpawnedUnitRuntimeEntry& restored = savedIt->second;
			entry.lastRevealPos = restored.lastRevealPos;
			entry.guardPos = restored.guardPos;
			if ( restored.clusterId.isNotEmpty() )
				entry.clusterId = restored.clusterId;
			entry.hasRevealed = restored.hasRevealed;
			if ( restored.baseVisionRange > 0.0f )
				entry.baseVisionRange = restored.baseVisionRange;
			if ( restored.baselineMaxHP > 0.0f )
				entry.baselineMaxHP = restored.baselineMaxHP;
			entry.lastObservedDamageFrame = restored.lastObservedDamageFrame;
			entry.alertUntilFrame = restored.alertUntilFrame;
			entry.retreatActive = restored.retreatActive;
			entry.retreatCooldownUntil = restored.retreatCooldownUntil;
			entry.lastAggroCommandFrame = restored.lastAggroCommandFrame;
			entry.lastAggroTargetId = restored.lastAggroTargetId;
			entry.retaliationTargetId = restored.retaliationTargetId;
			entry.lastLocalPlayerDamageFrame = restored.lastLocalPlayerDamageFrame;
		}

		m_spawnedUnits.push_back( entry );
	}

	m_pendingLoadedUnitStates.clear();
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::crc( Xfer * /*xfer*/ )
{
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::xfer( Xfer *xfer )
{
	const XferVersion currentVersion = 3;
	XferVersion version = currentVersion;
	xfer->xferVersion( &version, currentVersion );

	UnsignedShort count = static_cast<UnsignedShort>( m_spawnedUnits.size() );
	xfer->xferUnsignedShort( &count );

	if ( xfer->getXferMode() == XFER_SAVE )
	{
		for ( size_t i = 0; i < m_spawnedUnits.size(); ++i )
		{
			SpawnedUnitRuntimeEntry& entry = m_spawnedUnits[i];
			xfer->xferObjectID( &entry.objectId );
			xfer->xferCoord3D( &entry.lastRevealPos );
			xfer->xferCoord3D( &entry.guardPos );
			xfer->xferAsciiString( &entry.clusterId );
			xfer->xferBool( &entry.hasRevealed );
			xfer->xferReal( &entry.baseVisionRange );
			xfer->xferReal( &entry.baselineMaxHP );
			xfer->xferUnsignedInt( &entry.lastObservedDamageFrame );
			xfer->xferUnsignedInt( &entry.alertUntilFrame );
			xfer->xferBool( &entry.retreatActive );
			xfer->xferUnsignedInt( &entry.retreatCooldownUntil );
			xfer->xferUnsignedInt( &entry.lastAggroCommandFrame );
			xfer->xferObjectID( &entry.lastAggroTargetId );
			xfer->xferObjectID( &entry.retaliationTargetId );
			xfer->xferUnsignedInt( &entry.lastLocalPlayerDamageFrame );
		}
		if ( version >= 2 )
		{
			UnsignedShort creditedCount = static_cast<UnsignedShort>( m_creditedObjectIds.size() );
			xfer->xferUnsignedShort( &creditedCount );
			for ( std::set<ObjectID>::const_iterator it = m_creditedObjectIds.begin(); it != m_creditedObjectIds.end(); ++it )
			{
				ObjectID id = *it;
				xfer->xferObjectID( &id );
			}
		}
		if ( version >= 3 )
		{
			UnsignedShort perCampCount = static_cast<UnsignedShort>( m_perCampKilledUnitKeys.size() );
			xfer->xferUnsignedShort( &perCampCount );
			for ( std::map<AsciiString, std::set<AsciiString> >::const_iterator it = m_perCampKilledUnitKeys.begin();
				it != m_perCampKilledUnitKeys.end(); ++it )
			{
				AsciiString cKey = it->first;
				xfer->xferAsciiString( &cKey );
				UnsignedShort ukCount = static_cast<UnsignedShort>( it->second.size() );
				xfer->xferUnsignedShort( &ukCount );
				for ( std::set<AsciiString>::const_iterator uIt = it->second.begin(); uIt != it->second.end(); ++uIt )
				{
					AsciiString uKey = *uIt;
					xfer->xferAsciiString( &uKey );
				}
			}
			UnsignedShort paidCount = static_cast<UnsignedShort>( m_paidKillRewardChecks.size() );
			xfer->xferUnsignedShort( &paidCount );
			for ( std::set<AsciiString>::const_iterator it = m_paidKillRewardChecks.begin();
				it != m_paidKillRewardChecks.end(); ++it )
			{
				AsciiString pKey = *it;
				xfer->xferAsciiString( &pKey );
			}
		}
	}
	else
	{
		m_pendingLoadedUnitStates.clear();
		for ( UnsignedShort i = 0; i < count; ++i )
		{
			SpawnedUnitRuntimeEntry entry;
			xfer->xferObjectID( &entry.objectId );
			xfer->xferCoord3D( &entry.lastRevealPos );
			xfer->xferCoord3D( &entry.guardPos );
			xfer->xferAsciiString( &entry.clusterId );
			xfer->xferBool( &entry.hasRevealed );
			xfer->xferReal( &entry.baseVisionRange );
			xfer->xferReal( &entry.baselineMaxHP );
			xfer->xferUnsignedInt( &entry.lastObservedDamageFrame );
			xfer->xferUnsignedInt( &entry.alertUntilFrame );
			xfer->xferBool( &entry.retreatActive );
			xfer->xferUnsignedInt( &entry.retreatCooldownUntil );
			xfer->xferUnsignedInt( &entry.lastAggroCommandFrame );
			xfer->xferObjectID( &entry.lastAggroTargetId );
			xfer->xferObjectID( &entry.retaliationTargetId );
			xfer->xferUnsignedInt( &entry.lastLocalPlayerDamageFrame );
			if ( entry.objectId != INVALID_ID )
				m_pendingLoadedUnitStates[entry.objectId] = entry;
		}
		m_creditedObjectIds.clear();
		if ( version >= 2 )
		{
			UnsignedShort creditedCount = 0;
			xfer->xferUnsignedShort( &creditedCount );
			for ( UnsignedShort i = 0; i < creditedCount; ++i )
			{
				ObjectID id = INVALID_ID;
				xfer->xferObjectID( &id );
				if ( id != INVALID_ID )
					m_creditedObjectIds.insert( id );
			}
		}
		m_perCampKilledUnitKeys.clear();
		m_perCampClusterLastLocalEngageFrame.clear();
		m_paidKillRewardChecks.clear();
		if ( version >= 3 )
		{
			UnsignedShort perCampCount = 0;
			xfer->xferUnsignedShort( &perCampCount );
			for ( UnsignedShort ci = 0; ci < perCampCount; ++ci )
			{
				AsciiString cKey;
				xfer->xferAsciiString( &cKey );
				UnsignedShort ukCount = 0;
				xfer->xferUnsignedShort( &ukCount );
				std::set<AsciiString>& killedSet = m_perCampKilledUnitKeys[cKey];
				for ( UnsignedShort ui = 0; ui < ukCount; ++ui )
				{
					AsciiString uKey;
					xfer->xferAsciiString( &uKey );
					if ( uKey.isNotEmpty() )
						killedSet.insert( uKey );
				}
			}
			UnsignedShort paidCount = 0;
			xfer->xferUnsignedShort( &paidCount );
			for ( UnsignedShort pi = 0; pi < paidCount; ++pi )
			{
				AsciiString pKey;
				xfer->xferAsciiString( &pKey );
				if ( pKey.isNotEmpty() )
					m_paidKillRewardChecks.insert( pKey );
			}
		}
	}
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::loadPostProcess( void )
{
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::runAfterMapLoad( const AsciiString& mapName, Bool loadingSaveGame )
{
	TheAPCombatBehavior->reset();
	TheAPCampSetup->reset();
	clearSpawnedUnitsOnly();
	m_currentMapDamageOutputScalar = 1.0f;
	m_currentMapDefendRadius = 0.0f;
	m_currentMapMaxChaseRadius = 0.0f;
	m_currentMapUnitMarkerFX.clear();
	m_repeatLocalRewardsForCompletedChecks = FALSE;
	m_currentMapUsesSlotData = FALSE;
	m_currentMapUnitTemplates.clear();
	m_unlockedCheckIds.clear();
	m_currentMapAllCheckIds.clear();
	m_perCampUnitToCluster.clear();
	m_perCampKilledUnitKeys.clear();
	m_perCampClusterLastLocalEngageFrame.clear();
	m_paidKillRewardChecks.clear();
	m_currentMapCheckRewardGroups.clear();
	m_clusterAlertUntilFrames.clear();
	m_clusterAlertThreatPositions.clear();
	m_clusterRetaliationTargetIds.clear();
	m_hasPendingReroll = FALSE;
	m_pendingRerollSpawnFrame = 0u;
	m_hasCurrentMapConfig = FALSE;
	m_currentMapLeafName.clear();
	m_currentMapRerollCount = 0u;

	// Never leak a v3 registry into a later legacy/demo map.
	resetProtectionRegistry();
	loadProtectionConfig();

	DEBUG_LOG( ( "[Archipelago] UnlockableCheckSpawner: runAfterMapLoad map=%s loadingSave=%d enabled=%d", mapName.str(), (Int)loadingSaveGame, (Int)m_enabled ) );

	// Retry config load if not enabled - working directory may differ when entering a game
	if ( !m_enabled && ( TheArchipelagoState == NULL || !TheArchipelagoState->hasSlotDataReference() ) )
	{
		loadConfig();
		DEBUG_LOG( ( "[Archipelago] After loadConfig enabled=%d configs=%d", (Int)m_enabled, (Int)m_mapConfigs.size() ) );
		if ( !m_enabled )
			return;
	}

	AsciiString leafName = getMapLeafName( mapName );
	DEBUG_LOG( ( "UnlockableCheckSpawner: leafName=%s", leafName.str() ) );

	MapConfig seededConfig;
	Bool usingSeededSlotData = FALSE;
	if ( TheArchipelagoState != NULL && TheArchipelagoState->hasSlotDataReference() )
	{
		if ( !TheArchipelagoState->hasVerifiedSlotData() )
		{
			DEBUG_LOG( ( "[Archipelago] Slot-data reference exists but is not verified; seeded spawning disabled, no demo fallback" ) );
			if ( TheInGameUI )
			{
				UnicodeString msgUnicode;
				msgUnicode.translate( AsciiString( "Archipelago slot data rejected. Demo fallback disabled for seeded run." ) );
				TheInGameUI->messageNoFormat( msgUnicode );
			}
			return;
		}

		if ( !buildSlotDataConfigForMap( leafName, seededConfig ) )
		{
			DEBUG_LOG( ( "[Archipelago] Verified slot data has no selected cluster config for map %s", leafName.str() ) );
			return;
		}
		usingSeededSlotData = TRUE;
		m_enabled = TRUE;
	}

	// Case-insensitive lookup (map names may vary)
	std::map<AsciiString, MapConfig>::const_iterator it = m_mapConfigs.end();
	if ( !usingSeededSlotData )
	{
		for ( std::map<AsciiString, MapConfig>::const_iterator mapConfigIt = m_mapConfigs.begin(); mapConfigIt != m_mapConfigs.end(); ++mapConfigIt )
		{
			if ( mapConfigIt->first.compareNoCase( leafName ) == 0 )
			{
				it = mapConfigIt;
				break;
			}
		}
	}
	if ( !usingSeededSlotData && it == m_mapConfigs.end() )
	{
		DEBUG_LOG( ( "[Archipelago] No config for map %s (add section to UnlockableChecksDemo.ini)", leafName.str() ) );
		if ( TheInGameUI )
		{
			AsciiString msg;
			msg.format( "Archipelago: No check configuration found for %s.", leafName.str() );
			UnicodeString msgUnicode;
			msgUnicode.translate( msg );
			TheInGameUI->messageNoFormat( msgUnicode );
		}
		return;
	}

	const MapConfig& config = usingSeededSlotData ? seededConfig : it->second;
	DEBUG_LOG( ( "[Archipelago] Spawner running for map %s seed=%u source=%s", leafName.str(), config.configSeed, config.usesSlotData ? "slot-data" : "demo-ini" ) );
	m_currentMapLeafName = leafName;
	m_currentMapConfig = config;
	m_hasCurrentMapConfig = TRUE;
	m_currentMapUsesSlotData = config.usesSlotData;
	m_currentMapRerollCount = 0u;

	m_currentMapDamageOutputScalar = config.damageOutputScalar > 0.0f ? config.damageOutputScalar : 1.0f;
	m_currentMapDefendRadius = config.defendRadius > 0.0f ? config.defendRadius : 0.0f;
	m_currentMapMaxChaseRadius = config.maxChaseRadius > 0.0f ? config.maxChaseRadius : 0.0f;
	m_currentMapUnitMarkerFX = config.unitMarkerFX;
	m_repeatLocalRewardsForCompletedChecks = config.repeatLocalRewardsForCompletedChecks;
	initializeCurrentMapTracking( config );
	syncCompletedChecksFromArchipelagoState();
	if ( !config.usesSlotData )
		remapCurrentMapRewardGroupsForUnlockedState();
	if ( TheArchipelagoState )
		TheArchipelagoState->armMissionStartOptions( loadingSaveGame );
	DEBUG_LOG( ( "[Archipelago] Pre-spawn sync: %d completed checks from ArchipelagoState", (Int)m_unlockedCheckIds.size() ) );

	// TeamFactory restores prototypes before objects. Dedicated camp teams must
	// exist in the same configured order on both new games and saved-game loads,
	// including camps whose checks were already completed. Never respawn units here.
	prepareCampTeams( config, loadingSaveGame );
	if ( loadingSaveGame )
	{
		DEBUG_LOG(("[Archipelago] Camp teams prepared; saved-object tracking deferred until post-process"));
		return;
	}

	spawnUnitsForMap( leafName, config );
	tagBuildingsForMap( leafName, config );
	if ( TheArchipelagoState )
		TheArchipelagoState->recordInitialTechBuildingsForCurrentMap();
	if ( hasRuntimeSmokeSpawnedDumpRequest() )
	{
		dumpDebugState();
		DEBUG_LOG( ( "[Archipelago] Runtime smoke spawned-unit dump requested after map load" ) );
	}

	// Single concise mission-start line (keeps the 6-line HUD log clean and advertises F9).
	if ( TheInGameUI && ( !config.unitCheckIds.empty() || !config.buildingCheckIds.empty() ) )
	{
		const Int totalChecks = static_cast<Int>( config.unitCheckIds.size() + config.buildingCheckIds.size() );
		AsciiString msg;
		msg.format( "Archipelago: %d checks active (press F9 for Logic Map).", totalChecks );
		UnicodeString msgUnicode;
		msgUnicode.translate( msg );
		TheInGameUI->messageNoFormat( msgUnicode );
	}
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::destroyPlannedObjects( std::vector<PlannedClusterSpawn>& planned ) const
{
	for ( size_t destroyIndex = 0; destroyIndex < planned.size(); ++destroyIndex )
	{
		if ( planned[destroyIndex].object && TheGameLogic )
			TheGameLogic->destroyObject( planned[destroyIndex].object );
	}
	planned.clear();
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::tryPlanClusterAtCenter( const MapConfig& config,
	const std::vector<AsciiString>& clusterChecks,
	const std::map<AsciiString, Int>& configuredIndexByCheckId,
	Int configuredClusterIndex,
	const AsciiString& clusterTier,
	const AsciiString& clusterId,
	const AsciiString& waypointName,
	const std::vector<AsciiString>& templatesToAssign,
	Team* clusterTeam,
	const Coord3D& candidateCenter,
	Real clusterOuterRadius,
	Real clusterMinRadius,
	Real minSeparation,
	std::vector<PlannedClusterSpawn>& plannedOut ) const
{
	std::vector<Coord3D> localOccupiedPositions;
	plannedOut.clear();
	localOccupiedPositions.reserve( clusterChecks.size() );

	for ( size_t slotOrdinal = 0; slotOrdinal < clusterChecks.size(); ++slotOrdinal )
	{
		const AsciiString& checkId = clusterChecks[slotOrdinal];
		std::map<AsciiString, Int>::const_iterator configuredFound = configuredIndexByCheckId.find( checkId );
		const Int configuredIndex = configuredFound != configuredIndexByCheckId.end() ? configuredFound->second : -1;
		UnsignedInt slotHash = hashIndex( config.configSeed ^ 0x9E3779B9u, (UnsignedInt)( configuredClusterIndex + 1 ) * 1024u + (UnsignedInt)slotOrdinal );
		AsciiString templateName;
		AsciiString upgradeName;
		if ( config.usesSlotData && configuredIndex >= 0 && (size_t)configuredIndex < config.unitTemplates.size() )
		{
			templateName = config.unitTemplates[(size_t)configuredIndex];
		}
		else if ( clusterTier.compareNoCase( "hard" ) == 0 )
		{
			// Hard pockets are fully weighted-random now. Overlord variants remain strongly weighted
			// in data, but we still resolve visual variants by applying upgrades to the correct hull
			// after spawn so the planner fits the stock Overlord footprint reliably.
			AsciiString weightedTemplate = pickWeightedClusterTemplate( config, clusterTier, slotHash );
			if ( weightedTemplate.compareNoCase( "Tank_ChinaTankEmperor" ) == 0 )
			{
				templateName = AsciiString( "Tank_ChinaTankEmperor" );
			}
			else if ( weightedTemplate.compareNoCase( "Tank_ChinaTankOverlordGattlingCannon" ) == 0 )
			{
				templateName = AsciiString( "Tank_ChinaTankEmperor" );
				upgradeName = AsciiString( "Upgrade_ChinaOverlordGattlingCannon" );
			}
			else if ( weightedTemplate.compareNoCase( "Tank_ChinaTankOverlordPropagandaTower" ) == 0
				|| weightedTemplate.compareNoCase( "Tank_ChinaTankOverlordBattleBunker" ) == 0 )
			{
				templateName = AsciiString( "Tank_ChinaTankEmperor" );
			}
			else if ( weightedTemplate.compareNoCase( "ChinaTankOverlordGattlingCannon" ) == 0 )
			{
				templateName = AsciiString( "ChinaTankOverlord" );
				upgradeName = AsciiString( "Upgrade_ChinaOverlordGattlingCannon" );
			}
			else if ( weightedTemplate.compareNoCase( "ChinaTankOverlordPropagandaTower" ) == 0 )
			{
				templateName = AsciiString( "ChinaTankOverlord" );
				upgradeName = AsciiString( "Upgrade_ChinaOverlordPropagandaTower" );
			}
			else if ( weightedTemplate.compareNoCase( "ChinaTankOverlordBattleBunker" ) == 0 )
			{
				templateName = AsciiString( "ChinaTankOverlord" );
				upgradeName = AsciiString( "Upgrade_ChinaOverlordBattleBunker" );
			}
			else
			{
				templateName = weightedTemplate;
			}
		}
		else
		{
			templateName = pickWeightedClusterTemplate( config, clusterTier, slotHash );
		}
		if ( templateName.isEmpty() && configuredIndex >= 0 && (size_t)configuredIndex < config.unitTemplates.size() )
			templateName = config.unitTemplates[(size_t)configuredIndex];
		if ( templateName.isEmpty() && !templatesToAssign.empty() )
			templateName = templatesToAssign[slotOrdinal % templatesToAssign.size()];

		const ThingTemplate* tmpl = TheThingFactory->findTemplate( templateName );
		if (TheAPCampSetup->ready()) tmpl = TheAPCampSetup->correctedTemplate(tmpl);
		if ( tmpl == NULL && !TheAPCampSetup->ready() )
		{
			const char* underscore = strchr( templateName.str(), '_' );
			if ( underscore != NULL && underscore[1] != '\0' )
			{
				AsciiString fallbackTemplate = underscore + 1;
				tmpl = TheThingFactory->findTemplate( fallbackTemplate );
				if ( tmpl != NULL )
				{
					DEBUG_LOG( ( "[Archipelago] Spawn template alias %s resolved to stock template %s", templateName.str(), fallbackTemplate.str() ) );
					templateName = fallbackTemplate;
				}
			}
		}
		if ( tmpl == NULL )
		{
			destroyPlannedObjects( plannedOut );
			return FALSE;
		}

		if (TheAPCampSetup->ready()) TheAPCampSetup->prepareRoot(checkId, clusterTeam);
		Object* obj = TheThingFactory->newObject( tmpl, clusterTeam );
		if ( obj == NULL )
		{
			destroyPlannedObjects( plannedOut );
			return FALSE;
		}

		const Real clusterSeedAngle = ( configuredClusterIndex >= 0 && (size_t)configuredClusterIndex < config.clusterAngles.size() )
			? config.clusterAngles[(size_t)configuredClusterIndex] + 0.35f * (Real)( configuredClusterIndex + 1 )
			: 0.35f;
		const Real angleJitter = ( ( (Real)( slotHash % 1000u ) / 1000.0f ) - 0.5f ) * ( 2.0f * kSpawnedClusterLocalAngleJitter );
		const Real slotAngle = clusterSeedAngle + kSpawnedClusterGoldenAngle * (Real)slotOrdinal + angleJitter;
		const Real ordinalAlpha = clusterChecks.size() > 0 ? ( (Real)slotOrdinal + 0.5f ) / (Real)clusterChecks.size() : 0.5f;
		const Real radialAlpha = (Real)sqrt( ordinalAlpha );
		const Real localOuterRadius = std::max( clusterOuterRadius, clusterMinRadius + 1.0f );
		const Real localRadius = clusterMinRadius
			+ ( localOuterRadius - clusterMinRadius )
			* ( kSpawnedClusterLocalMinRadiusScalar
				+ ( kSpawnedClusterLocalMaxRadiusScalar - kSpawnedClusterLocalMinRadiusScalar ) * radialAlpha );

		Coord3D desiredPos = candidateCenter;
		desiredPos.x += cosf( slotAngle ) * localRadius;
		desiredPos.y += sinf( slotAngle ) * localRadius;
		desiredPos.z = TheTerrainLogic->getGroundHeight( desiredPos.x, desiredPos.y );

		Coord3D resolvedPos = desiredPos;
		if ( !resolveTrackableSpawnPosition( obj, candidateCenter, desiredPos, minSeparation, clusterMinRadius, clusterOuterRadius, &resolvedPos, &localOccupiedPositions ) )
		{
			if ( TheGameLogic )
				TheGameLogic->destroyObject( obj );
			destroyPlannedObjects( plannedOut );
			return FALSE;
		}

		localOccupiedPositions.push_back( resolvedPos );
		PlannedClusterSpawn planned;
		planned.object = obj;
		planned.team = clusterTeam;
		planned.clusterId = clusterId;
		planned.clusterTier = clusterTier;
		planned.waypointName = waypointName;
		planned.templateName = templateName;
		planned.upgradeName = upgradeName;
		planned.checkId = checkId;
		planned.rewardLabel = getRewardLabelForCheckId( checkId );
		planned.resolvedPos = resolvedPos;
		planned.clusterCenter = candidateCenter;
		plannedOut.push_back( planned );
	}

	return ( plannedOut.size() == clusterChecks.size() );
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isClusterCenterTerrainUsable( Coord3D candidateCenter, Real clusterOuterRadius ) const
{
	if ( TheTerrainLogic == NULL )
		return FALSE;

	candidateCenter.z = TheTerrainLogic->getGroundHeight( candidateCenter.x, candidateCenter.y );
	if ( TheTerrainLogic->isUnderwater( candidateCenter.x, candidateCenter.y, NULL, NULL ) )
		return FALSE;
	if ( TheTerrainLogic->isCliffCell( candidateCenter.x, candidateCenter.y ) )
		return FALSE;

	const Real centerZ = candidateCenter.z;
	const Real sampleRadius = std::max( 55.0f, clusterOuterRadius * kClusterCenterSampleRadiusScalar );
	static const Real kCenterSampleAngles[] = {
		0.0f,
		0.78539816339f,
		1.57079632679f,
		2.35619449019f,
		3.14159265359f,
		3.92699071699f,
		4.71238898038f,
		5.49778714378f
	};

	for ( Int sampleIndex = 0; sampleIndex < (Int)ARRAY_SIZE( kCenterSampleAngles ); ++sampleIndex )
	{
		Coord3D samplePos = candidateCenter;
		samplePos.x += cosf( kCenterSampleAngles[sampleIndex] ) * sampleRadius;
		samplePos.y += sinf( kCenterSampleAngles[sampleIndex] ) * sampleRadius;
		samplePos.z = TheTerrainLogic->getGroundHeight( samplePos.x, samplePos.y );
		if ( TheTerrainLogic->isUnderwater( samplePos.x, samplePos.y, NULL, NULL ) )
			return FALSE;
		if ( TheTerrainLogic->isCliffCell( samplePos.x, samplePos.y ) )
			return FALSE;
		if ( fabs( samplePos.z - centerZ ) > kClusterCenterTerrainFlatnessTolerance )
			return FALSE;
	}

	return TRUE;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::spawnUnitsForMap( const AsciiString& mapName, const MapConfig& config )
{
	struct SpawnerCommandGuard
	{
		Bool& flag;
		Bool prev;
		explicit SpawnerCommandGuard(Bool& f) : flag(f), prev(f) { flag = TRUE; }
		~SpawnerCommandGuard() { flag = prev; }
	} spawnerCommandGuard(m_spawnerCommandInProgress);

	DEBUG_LOG( ( "[Archipelago] Using %s spawn config", config.usesSlotData ? "Seed-Slot-Data.json" : "UnlockableChecksDemo.ini fallback" ) );

	m_currentMapDamageOutputScalar = config.damageOutputScalar > 0.0f ? config.damageOutputScalar : 1.0f;
	m_currentMapDefendRadius = config.defendRadius > 0.0f ? config.defendRadius : 0.0f;
	m_currentMapMaxChaseRadius = config.maxChaseRadius > 0.0f ? config.maxChaseRadius : 0.0f;
	m_currentMapUnitMarkerFX = config.unitMarkerFX;

	Int numToSpawn = config.spawnCount > 0 ? config.spawnCount : (Int)config.unitCheckIds.size();
	DEBUG_LOG( ( "UnlockableCheckSpawner::spawnUnitsForMap: waypoints=%d templates=%d checkIds=%d numToSpawn=%d",
		(Int)config.unitWaypoints.size(), (Int)config.unitTemplates.size(), (Int)config.unitCheckIds.size(), numToSpawn ) );
	if ( config.unitWaypoints.empty() || config.unitTemplates.empty() || config.unitCheckIds.empty() || numToSpawn <= 0 )
		return;

	Team* team = getEnemyTeam( config );
	if ( !team )
	{
		DEBUG_LOG( ( "UnlockableCheckSpawner: no enemy team for map %s", mapName.str() ) );
		if ( TheInGameUI )
		{
			AsciiString msg;
			msg.format( "Archipelago: No enemy team found for %s.", mapName.str() );
			UnicodeString msgUnicode;
			msgUnicode.translate( msg );
			TheInGameUI->messageNoFormat( msgUnicode );
		}
		return;
	}

	// In demo-repeat mode, keep the full configured check slice so cluster composition stays stable across mission restarts.
	// Outside that mode, prefer checks not already completed.
	std::vector<AsciiString> checkIdsToAssign;
	if ( m_repeatLocalRewardsForCompletedChecks )
	{
		checkIdsToAssign = config.unitCheckIds;
	}
	else
	{
		checkIdsToAssign.reserve( config.unitCheckIds.size() );
		for ( size_t unitCheckIndex = 0; unitCheckIndex < config.unitCheckIds.size(); ++unitCheckIndex )
		{
			const AsciiString& id = config.unitCheckIds[unitCheckIndex];
			const AsciiString cid = unitCheckIndex < config.unitClusterIds.size()
				? config.unitClusterIds[unitCheckIndex] : AsciiString::TheEmptyString;
			std::map<AsciiString, Bool>::const_iterator pcIt = cid.isNotEmpty() ? config.clusterPerCamp.find( cid ) : config.clusterPerCamp.end();
			const Bool isPerCamp = ( pcIt != config.clusterPerCamp.end() && pcIt->second );
			Bool alreadyUnlocked = FALSE;
			if ( isPerCamp )
			{
				std::map<AsciiString, AsciiString>::const_iterator clrIt = config.clusterClearCheckIds.find( cid );
				const AsciiString clearId = clrIt != config.clusterClearCheckIds.end() ? clrIt->second : AsciiString::TheEmptyString;
				if ( clearId.isNotEmpty() )
				{
					alreadyUnlocked = ( m_unlockedCheckIds.find( clearId ) != m_unlockedCheckIds.end() )
						|| ( TheArchipelagoState && TheArchipelagoState->isCheckComplete( clearId ) );
				}
			}
			else
			{
				alreadyUnlocked = ( m_unlockedCheckIds.find( id ) != m_unlockedCheckIds.end() );
				if ( !alreadyUnlocked && TheArchipelagoState )
					alreadyUnlocked = TheArchipelagoState->isCheckComplete( id );
			}
			if ( !alreadyUnlocked )
				checkIdsToAssign.push_back( id );
		}
	}
	// Demo fallback can replay completed checks; seeded mode must not invent or respawn completed selected checks.
	if ( checkIdsToAssign.empty() && !config.usesSlotData )
		checkIdsToAssign = config.unitCheckIds;
	if ( checkIdsToAssign.empty() )
	{
		DEBUG_LOG( ( "[Archipelago] No uncompleted selected checks remain for map %s", mapName.str() ) );
		return;
	}
	DEBUG_LOG( ( "UnlockableCheckSpawner: check assignment pool size=%d (total map checks=%d)", (Int)checkIdsToAssign.size(), (Int)config.unitCheckIds.size() ) );
	std::vector<AsciiString> templatesToAssign = config.unitTemplates;
	DEBUG_LOG( ( "UnlockableCheckSpawner: template assignment pool size=%d (total map templates=%d)", (Int)templatesToAssign.size(), (Int)config.unitTemplates.size() ) );
	std::map<AsciiString, Int> clusterAssignedCounts;
	std::map<AsciiString, Int> clusterSpawnSuccesses;
	std::map<AsciiString, Int> clusterSpawnSkips;
	std::map<AsciiString, std::vector<AsciiString> > clusterCheckIds;
	std::map<AsciiString, Int> configuredIndexByCheckId;
	for ( size_t assignIndex = 0; assignIndex < checkIdsToAssign.size(); ++assignIndex )
	{
		for ( size_t j = 0; j < config.unitCheckIds.size() && j < config.unitClusterIds.size(); ++j )
		{
			if ( config.unitCheckIds[j] == checkIdsToAssign[assignIndex] && config.unitClusterIds[j].isNotEmpty() )
			{
				clusterAssignedCounts[config.unitClusterIds[j]] += 1;
				clusterCheckIds[config.unitClusterIds[j]].push_back( checkIdsToAssign[assignIndex] );
				configuredIndexByCheckId[checkIdsToAssign[assignIndex]] = (Int)j;
				break;
			}
		}
	}

	for ( size_t clusterListIndex = 0; clusterListIndex < config.clusterIds.size(); ++clusterListIndex )
	{
		const AsciiString& clusterId = config.clusterIds[clusterListIndex];
		const Int plannedCount = clusterAssignedCounts.find( clusterId ) != clusterAssignedCounts.end()
			? clusterAssignedCounts[clusterId]
			: 0;
		if ( plannedCount <= 0 )
			continue;

		const std::vector<AsciiString>& clusterChecks = clusterCheckIds[clusterId];
		if ( clusterChecks.empty() )
			continue;

		Team* clusterTeam = getOrCreateClusterTeam( clusterId, team );
		if (TheAPCampSetup->ready() && (!clusterTeam || clusterTeam == team))
		{
			DEBUG_LOG(("[Archipelago] Foundry camp needs its own team: %s", clusterId.str()));
			continue;
		}
		if ( clusterTeam == NULL )
			clusterTeam = team;

		const Int configuredClusterIndex = findConfiguredClusterIndex( config, clusterId );
		AsciiString clusterTier;
		if ( configuredClusterIndex >= 0 && (size_t)configuredClusterIndex < config.clusterTiers.size() )
			clusterTier = config.clusterTiers[(size_t)configuredClusterIndex];

		AsciiString waypointName = !config.unitWaypoints.empty() ? config.unitWaypoints[0] : AsciiString( "Player_1_Start" );
		if ( configuredClusterIndex >= 0
			&& (size_t)configuredClusterIndex < config.clusterWaypoints.size()
			&& config.clusterWaypoints[(size_t)configuredClusterIndex].isNotEmpty() )
			waypointName = config.clusterWaypoints[(size_t)configuredClusterIndex];

		Waypoint* way = TheTerrainLogic->getWaypointByName( waypointName );
		if ( !way )
			way = TheTerrainLogic->getWaypointByName( AsciiString( "Player_1_Start" ) );
		if ( !way )
		{
			DEBUG_LOG( ( "UnlockableCheckSpawner: waypoint %s and Player_1_Start not found for map %s", waypointName.str(), mapName.str() ) );
			continue;
		}

		Coord3D anchorPos = *way->getLocation();
		anchorPos.z = TheTerrainLogic->getGroundHeight( anchorPos.x, anchorPos.y );
		Coord3D desiredCenter = anchorPos;
		Real clusterSpread = std::max( 72.0f, config.spawnOffsetSpread > 0.0f ? config.spawnOffsetSpread : 96.0f );
		Real clusterMinRadius = 0.0f;
		Real clusterAngle = 0.0f;
		if ( configuredClusterIndex >= 0 )
		{
			if ( (size_t)configuredClusterIndex < config.clusterAngles.size() && (size_t)configuredClusterIndex < config.clusterRadii.size() )
			{
				clusterAngle = config.clusterAngles[(size_t)configuredClusterIndex];
				const Real clusterRadius = config.clusterRadii[(size_t)configuredClusterIndex];
				desiredCenter.x += cosf( clusterAngle ) * clusterRadius;
				desiredCenter.y += sinf( clusterAngle ) * clusterRadius;
			}
			if ( (size_t)configuredClusterIndex < config.clusterSpreads.size() )
				clusterSpread = std::max( 90.0f, config.clusterSpreads[(size_t)configuredClusterIndex] );
			if ( (size_t)configuredClusterIndex < config.clusterCenterReservedRadii.size() )
				clusterMinRadius = std::max( 0.0f, config.clusterCenterReservedRadii[(size_t)configuredClusterIndex] );
			if ( (size_t)configuredClusterIndex < config.clusterHasAbsoluteCenters.size()
				&& config.clusterHasAbsoluteCenters[(size_t)configuredClusterIndex]
				&& (size_t)configuredClusterIndex < config.clusterCenters.size() )
			{
				desiredCenter = config.clusterCenters[(size_t)configuredClusterIndex];
			}
		}
		desiredCenter.z = TheTerrainLogic->getGroundHeight( desiredCenter.x, desiredCenter.y );
		if (TheAPCampSetup->ready() && configuredClusterIndex >= 0)
			clusterSpread = config.clusterSpreads[(size_t)configuredClusterIndex];

		Real clusterMinSeparation = std::max( 54.0f, clusterSpread * 0.20f );
		std::vector<PlannedClusterSpawn> clusterPlan;
		Bool clusterFitFound = FALSE;
		Coord3D selectedCenter = desiredCenter;
		std::vector<Coord3D> preferredCenters;
		if ( mapName.compareNoCase( "GC_TankGeneral" ) == 0 && clusterId.compareNoCase( "TG_Hard" ) == 0 )
		{
			static const Real kAuthoredHardCenters[][2] = {
				{ 860.0f, 1735.0f },
				{ 920.0f, 1700.0f },
				{ 790.0f, 1775.0f },
				{ 975.0f, 1665.0f },
				{ 835.0f, 1685.0f },
				{ 905.0f, 1795.0f }
			};
			for ( Int preferredIndex = 0; preferredIndex < (Int)ARRAY_SIZE( kAuthoredHardCenters ); ++preferredIndex )
			{
				Coord3D preferredCenter;
				preferredCenter.x = kAuthoredHardCenters[preferredIndex][0];
				preferredCenter.y = kAuthoredHardCenters[preferredIndex][1];
				preferredCenter.z = TheTerrainLogic->getGroundHeight( preferredCenter.x, preferredCenter.y );
				preferredCenters.push_back( preferredCenter );
			}
		}
		const Real inwardDirX = desiredCenter.x - anchorPos.x;
		const Real inwardDirY = desiredCenter.y - anchorPos.y;
		const Real inwardDirLen = (Real)sqrt( inwardDirX * inwardDirX + inwardDirY * inwardDirY );
		const Real inwardNormX = inwardDirLen > 0.1f ? inwardDirX / inwardDirLen : cosf( clusterAngle );
		const Real inwardNormY = inwardDirLen > 0.1f ? inwardDirY / inwardDirLen : sinf( clusterAngle );
		const Real lateralNormX = -inwardNormY;
		const Real lateralNormY = inwardNormX;
		if (TheAPCampSetup->ready() && TheTerrainLogic
			&& !TheTerrainLogic->isUnderwater(desiredCenter.x, desiredCenter.y, NULL, NULL)
			&& !TheTerrainLogic->isCliffCell(desiredCenter.x, desiredCenter.y))
		{
			// V3 placements are authored: try exact authored center/radius directly without rejecting
			// gentle perimeter slopes on an arbitrary 8-point ring, while each individual unit still
			// undergoes full pathfinder, water, cliff, separation, and object-clearance checks.
			clusterFitFound = tryPlanClusterAtCenter(config, clusterChecks, configuredIndexByCheckId, configuredClusterIndex,
				clusterTier, clusterId, waypointName, templatesToAssign, clusterTeam, desiredCenter, clusterSpread,
				clusterMinRadius, clusterMinSeparation, clusterPlan);
			if (!clusterFitFound)
			{
				const Real tightSeparation = std::max(36.0f, clusterMinSeparation * 0.65f);
				clusterFitFound = tryPlanClusterAtCenter(config, clusterChecks, configuredIndexByCheckId, configuredClusterIndex,
					clusterTier, clusterId, waypointName, templatesToAssign, clusterTeam, desiredCenter, clusterSpread,
					clusterMinRadius, tightSeparation, clusterPlan);
			}
		}
		// V3 placements are authored. Never silently relocate or enlarge a camp.
		for ( Int searchPhase = 0; !TheAPCampSetup->ready() && searchPhase < 4 && !clusterFitFound; ++searchPhase )
		{
			const Real minSeparation = searchPhase == 0
				? clusterMinSeparation
					: std::max( searchPhase == 3 ? 42.0f : 48.0f,
						clusterMinSeparation * ( searchPhase == 1 ? kClusterFallbackMinSeparationScalar : ( searchPhase == 2 ? 0.60f : 0.52f ) ) );
			const Bool hardCluster = clusterTier.compareNoCase( "hard" ) == 0;
			Real clusterOuterRadius;
			if ( hardCluster )
				clusterOuterRadius = clusterSpread * ( searchPhase == 0 ? 1.30f : ( searchPhase == 1 ? 1.45f : ( searchPhase == 2 ? 1.65f : 1.85f ) ) );
			else
				clusterOuterRadius = clusterSpread * ( searchPhase == 0 ? 1.0f : ( searchPhase == 1 ? 1.15f : ( searchPhase == 2 ? 1.30f : 1.45f ) ) );
			for ( size_t preferredIndex = 0; preferredIndex < preferredCenters.size() && !clusterFitFound; ++preferredIndex )
			{
				const Coord3D& preferredCenter = preferredCenters[preferredIndex];
				if ( !isClusterCenterTerrainUsable( preferredCenter, clusterOuterRadius ) )
					continue;
				if ( tryPlanClusterAtCenter( config, clusterChecks, configuredIndexByCheckId, configuredClusterIndex, clusterTier, clusterId, waypointName, templatesToAssign, clusterTeam, preferredCenter, clusterOuterRadius, clusterMinRadius, minSeparation, clusterPlan ) )
				{
					selectedCenter = preferredCenter;
					clusterFitFound = TRUE;
				}
			}
			if ( clusterFitFound )
				break;
			const Real desiredDistanceToAnchor = inwardDirLen;
			const Real maxInwardDistance = hardCluster
				? std::max( 220.0f, desiredDistanceToAnchor * ( searchPhase == 0 ? 0.55f : ( searchPhase == 1 ? 0.68f : ( searchPhase == 2 ? 0.80f : 0.88f ) ) ) )
				: std::max( 45.0f, clusterOuterRadius * 0.28f ) * ( searchPhase == 0 ? 4.0f : 6.0f );
			const Int inwardSamples = hardCluster
				? ( searchPhase == 0 ? 6 : 8 )
				: ( searchPhase == 0 ? 4 : 6 );
			for ( Int inwardIndex = 0; inwardIndex <= inwardSamples && !clusterFitFound; ++inwardIndex )
			{
				const Real inwardDistance = inwardSamples > 0
					? ( maxInwardDistance * (Real)inwardIndex ) / (Real)inwardSamples
					: 0.0f;
				const Real lateralStep = hardCluster
					? std::max( 65.0f, clusterOuterRadius * 0.42f )
					: std::max( 55.0f, clusterOuterRadius * 0.35f );
				const Int lateralSamples = hardCluster ? 4 : 0;
				for ( Int lateralIndex = -lateralSamples; lateralIndex <= lateralSamples && !clusterFitFound; ++lateralIndex )
				{
					Coord3D inwardCenter = desiredCenter;
					if ( inwardDistance > 0.0f )
					{
						inwardCenter.x -= inwardNormX * inwardDistance;
						inwardCenter.y -= inwardNormY * inwardDistance;
					}
					if ( lateralIndex != 0 )
					{
						inwardCenter.x += lateralNormX * lateralStep * (Real)lateralIndex;
						inwardCenter.y += lateralNormY * lateralStep * (Real)lateralIndex;
					}
					inwardCenter.z = TheTerrainLogic->getGroundHeight( inwardCenter.x, inwardCenter.y );
					if ( !isClusterCenterTerrainUsable( inwardCenter, clusterOuterRadius ) )
						continue;
					if ( tryPlanClusterAtCenter( config, clusterChecks, configuredIndexByCheckId, configuredClusterIndex, clusterTier, clusterId, waypointName, templatesToAssign, clusterTeam, inwardCenter, clusterOuterRadius, clusterMinRadius, minSeparation, clusterPlan ) )
					{
						selectedCenter = inwardCenter;
						clusterFitFound = TRUE;
					}
				}
			}
			if ( clusterFitFound )
				break;
			const Real searchStep = kClusterCenterSearchStep + (Real)searchPhase * 8.0f;
			const Int searchRings = kClusterCenterSearchRings + searchPhase * ( hardCluster ? 4 : 2 );
			const Int searchSamples = kClusterCenterSearchSamples + searchPhase * ( hardCluster ? 4 : 2 );
			for ( Int ring = 0; ring <= searchRings && !clusterFitFound; ++ring )
			{
				const Int samplesThisRing = ring == 0 ? 1 : searchSamples;
				for ( Int sample = 0; sample < samplesThisRing; ++sample )
				{
					Coord3D candidateCenter = desiredCenter;
					if ( ring > 0 )
					{
						const Real sampleAngle = ( (Real)sample / (Real)samplesThisRing ) * 6.28318530718f;
						const Real sampleRadius = searchStep * (Real)ring;
						candidateCenter.x += cosf( sampleAngle ) * sampleRadius;
						candidateCenter.y += sinf( sampleAngle ) * sampleRadius;
					}
					candidateCenter.z = TheTerrainLogic->getGroundHeight( candidateCenter.x, candidateCenter.y );
					if ( !isClusterCenterTerrainUsable( candidateCenter, clusterOuterRadius ) )
						continue;
					if ( tryPlanClusterAtCenter( config, clusterChecks, configuredIndexByCheckId, configuredClusterIndex, clusterTier, clusterId, waypointName, templatesToAssign, clusterTeam, candidateCenter, clusterOuterRadius, clusterMinRadius, minSeparation, clusterPlan ) )
					{
						selectedCenter = candidateCenter;
						clusterFitFound = TRUE;
						break;
					}
				}
			}
		}

		if ( !clusterFitFound )
		{
			clusterSpawnSkips[clusterId] = plannedCount;
			DEBUG_LOG( ( "[Archipelago] Failed to fit full cluster %s planned=%d near desired center (%.1f, %.1f); no units spawned for this cluster",
				clusterId.str(), plannedCount, desiredCenter.x, desiredCenter.y ) );
			continue;
		}

		DEBUG_LOG( ( "[Archipelago] Cluster %s fitted full slice at center (%.1f, %.1f) planned=%d spread=%.1f",
			clusterId.str(), selectedCenter.x, selectedCenter.y, plannedCount, clusterSpread ) );

			for ( size_t plannedIndex = 0; plannedIndex < clusterPlan.size(); ++plannedIndex )
			{
				PlannedClusterSpawn& planned = clusterPlan[plannedIndex];
				Object* obj = planned.object;
				obj->setPosition( &planned.resolvedPos );
			if (TheAPCampSetup->ready() && obj->isKindOf(KINDOF_AIRCRAFT))
			{
				Coord3D airborne = planned.resolvedPos; airborne.z += 100.0f;
				obj->setPosition(&airborne);
				obj->setStatus(MAKE_OBJECT_STATUS_MASK(OBJECT_STATUS_AIRBORNE_TARGET));
			}
			obj->setArchipelagoCheckId( planned.checkId );
			if (TheAPCampSetup->ready()) TheAPCampSetup->attachRoot(obj, planned.checkId);
			if ( planned.rewardLabel.isNotEmpty() )
				obj->setName( planned.rewardLabel );
			Real baseVisionRange = obj->getVisionRange();

			SpawnedUnitRuntimeEntry entry;
			entry.objectId = obj->getID();
			entry.lastRevealPos = planned.resolvedPos;
			entry.guardPos = TheAPCampSetup->owns(obj) ? planned.clusterCenter : planned.resolvedPos;
			entry.clusterId = planned.clusterId;
			entry.hasRevealed = FALSE;
			entry.baseVisionRange = baseVisionRange;
			{
				BodyModuleInterface* spawnBody = obj->getBodyModule();
				entry.baselineMaxHP = spawnBody != nullptr ? spawnBody->getMaxHealth() : 0.0f;
			}
			m_spawnedUnits.push_back( entry );

			if ( planned.team != NULL )
				planned.team->setActive();
			TheAI->pathfinder()->addObjectToPathfindMap( obj );

			for ( BehaviorModule** m = obj->getBehaviorModules(); *m; ++m )
			{
				CreateModuleInterface* create = (*m)->getCreate();
				if ( create )
					create->onBuildComplete();
			}

			if ( planned.upgradeName.isNotEmpty() && TheUpgradeCenter != NULL )
			{
				const UpgradeTemplate* upgradeTemplate = TheUpgradeCenter->findUpgrade( planned.upgradeName );
				if ( upgradeTemplate != NULL && obj->affectedByUpgrade( upgradeTemplate ) && !obj->hasUpgrade( upgradeTemplate ) )
					obj->giveUpgrade( upgradeTemplate );
			}
			if (TheAPCampSetup->owns(obj))
			{
				TheAPCampSetup->apply(obj);
			}
			else
			{
			Real vanillaMaxHealth = 0.0f;
			if ( BodyModuleInterface* body = obj->getBodyModule() )
				vanillaMaxHealth = body->getMaxHealth();
			ExperienceTracker* xp = obj->getExperienceTracker();
			if ( xp )
				xp->setVeterancyLevel( LEVEL_HEROIC, FALSE );
			if ( BodyModuleInterface* body = obj->getBodyModule() )
			{
				const Real restoredMaxHealth = vanillaMaxHealth > 0.0f ? vanillaMaxHealth : body->getMaxHealth();
				// 3x health multiplier for spawned cluster units.
				const Real boostedMaxHealth = restoredMaxHealth * 3.0f;
				body->setMaxHealth( boostedMaxHealth, FULLY_HEAL );
			}
			}

			// Issue guard command at spawn so the engine's AIGuardMachine handles targeting,
			// pursuit, and return-to-position behavior natively.
			{
				AIUpdateInterface* spawnAI = obj->getAIUpdateInterface();
				if ( spawnAI )
				{
					// Speed multiplier is applied every frame in the update loop (survives locomotor recreation).

					const AsciiString canonName = getCanonicalSpawnTemplateName( planned.templateName );
					const Bool spawnIsArtillery = isArtillerySupportTemplate( canonName );
					// Use the weapon bonus condition system (same mechanism as the
					// Strategy Center's Search and Destroy tactic) so that the range
					// boost is respected by both the AI targeting AND the weapon
					// firing code.  setWeaponRangeMultiplier only affects targeting
					// but not the actual fire-range check in fireWeaponTemplate().
					obj->setWeaponBonusCondition( WEAPONBONUSCONDITION_BATTLEPLAN_SEARCHANDDESTROY );

					// Collision for spawned cluster units is handled selectively in
					// PartitionManager::processContactList() — they pass through each
					// other and enemy general units but collide with player units.

					if ( spawnIsArtillery )
					{
						// Artillery: fixed 500 detection and attack range.
						obj->setVisionRange( kSpawnedArtilleryVisionRange );
						// Force deployed status so Nuke Cannons (and similar deploy-to-fire units)
						// start ready to fire immediately without needing a deploy command.
						obj->setStatus( MAKE_OBJECT_STATUS_MASK( OBJECT_STATUS_DEPLOYED ) );
					}
					else
					{
						// Non-artillery: base detection range for guard machine targeting.
						if ( kSpawnedUnitBaseVisionRange > baseVisionRange )
							obj->setVisionRange( kSpawnedUnitBaseVisionRange );
					}
					// Ensure unit is awake — enemy AI may default to sleep mood which
					// causes isAllowedToRespondToAiCommands to silently reject all commands.
					spawnAI->setAttitude( ATTITUDE_NORMAL );

					const GuardMode guardMode = spawnIsArtillery
						? GUARDMODE_GUARD_WITHOUT_PURSUIT
						: GUARDMODE_NORMAL;
					spawnAI->aiGuardPosition( TheAPCampSetup->owns(obj) ? &planned.clusterCenter : &planned.resolvedPos, guardMode, CMD_FROM_SCRIPT );
				}
			}

			clusterSpawnSuccesses[planned.clusterId] += 1;
			DEBUG_LOG( ( "[Archipelago] Spawned %s at cluster=%s center=(%.1f, %.1f) -> check %s reward=%s",
				planned.templateName.str(),
				planned.clusterId.str(),
				planned.clusterCenter.x,
				planned.clusterCenter.y,
				planned.checkId.str(),
				getAssignedRewardGroupIdForCheck( planned.checkId ).str() ) );
		}
	}

	for ( std::map<AsciiString, Int>::const_iterator it = clusterAssignedCounts.begin(); it != clusterAssignedCounts.end(); ++it )
	{
		const AsciiString& clusterId = it->first;
		const Int plannedCount = it->second;
		const Int spawnedCount = clusterSpawnSuccesses.find( clusterId ) != clusterSpawnSuccesses.end()
			? clusterSpawnSuccesses.find( clusterId )->second
			: 0;
		const Int skippedCount = clusterSpawnSkips.find( clusterId ) != clusterSpawnSkips.end()
			? clusterSpawnSkips.find( clusterId )->second
			: 0;
		(void)plannedCount;
		(void)spawnedCount;
		(void)skippedCount;
		DEBUG_LOG( ( "[Archipelago] Cluster spawn summary: cluster=%s planned=%d spawned=%d skipped=%d",
			clusterId.str(), plannedCount, spawnedCount, skippedCount ) );
	}

	// spawnerCommandGuard resets m_spawnerCommandInProgress on scope exit.
}

// ------------------------------------------------------------------------------------------------
Object* UnlockableCheckSpawner::resolveSpawnedUnitObject( size_t index ) const
{
	if ( index >= m_spawnedUnits.size() || !TheGameLogic )
		return NULL;
	const ObjectID id = m_spawnedUnits[index].objectId;
	if ( id == INVALID_ID )
		return NULL;
	return TheGameLogic->findObjectByID( id );
}

// ------------------------------------------------------------------------------------------------
Real UnlockableCheckSpawner::getDamageOutputScalar( const Object* source ) const
{
	if (TheAPCampSetup->owns(source)) return TheAPCampSetup->damageScalar(source);
	if ( !source || !m_enabled || m_spawnedUnits.empty() )
		return 1.0f;
	const ObjectID sourceId = source->getID();
	if ( sourceId == INVALID_ID )
		return 1.0f;
	for ( size_t i = 0; i < m_spawnedUnits.size(); ++i )
	{
		if ( m_spawnedUnits[i].objectId == sourceId )
			return m_currentMapDamageOutputScalar;
	}
	return 1.0f;
}

Real UnlockableCheckSpawner::applyCampDamageTypeScalar(const DamageInfo* info, Real amount) const
{
	return TheAPCampSetup->damageTypeScalar(info, amount);
}

// ------------------------------------------------------------------------------------------------
Int UnlockableCheckSpawner::findSpawnedUnitIndex( const Object* obj ) const
{
	if ( obj == NULL )
		return -1;
	const ObjectID objId = obj->getID();
	if ( objId == INVALID_ID )
		return -1;

	for ( size_t i = 0; i < m_spawnedUnits.size(); ++i )
	{
		if ( m_spawnedUnits[i].objectId == objId )
			return (Int)i;
	}

	return -1;
}

// ------------------------------------------------------------------------------------------------
Int UnlockableCheckSpawner::findConfiguredClusterIndex( const MapConfig& config, const AsciiString& clusterId ) const
{
	if ( clusterId.isEmpty() )
		return -1;

	for ( size_t i = 0; i < config.clusterIds.size(); ++i )
	{
		if ( config.clusterIds[i].compareNoCase( clusterId ) == 0 )
			return (Int)i;
	}

	return -1;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isClusterTemporarilyAlerted( const AsciiString& clusterId ) const
{
	if ( clusterId.isEmpty() || !TheGameLogic )
		return FALSE;

	std::map<AsciiString, UnsignedInt>::const_iterator it = m_clusterAlertUntilFrames.find( clusterId );
	if ( it == m_clusterAlertUntilFrames.end() )
		return FALSE;

	return TheGameLogic->getFrame() <= it->second;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSpawnedUnitTemporarilyAlerted( const Object* obj ) const
{
	if ( obj == NULL || !m_enabled || !TheGameLogic )
		return FALSE;

	Int index = findSpawnedUnitIndex( obj );
	if ( index < 0 )
		return FALSE;
	if ( (size_t)index >= m_spawnedUnits.size() || m_spawnedUnits[(size_t)index].retreatActive )
		return FALSE;

	UnsignedInt now = TheGameLogic->getFrame();
	return m_spawnedUnits[(size_t)index].alertUntilFrame > now;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::updateClusterAlertState( UnsignedInt frame )
{
	if ( frame == 0u && TheGameLogic != NULL )
		frame = TheGameLogic->getFrame();

	for ( size_t i = 0; i < m_spawnedUnits.size(); ++i )
	{
		SpawnedUnitRuntimeEntry& entry = m_spawnedUnits[i];
		Object* obj = resolveSpawnedUnitObject( i );
		if ( obj == NULL )
		{
			continue;
		}

		BodyModuleInterface* body = obj->getBodyModule();
		const UnsignedInt* lastDamageTs = body != NULL ? body->getLastDamageTimestamp() : NULL;
		const UnsignedInt lastDamageFrame = lastDamageTs != NULL ? *lastDamageTs : 0u;

		// Guard against sentinel/uninitialized damage timestamps.
		// The body module may return UINT_MAX before any real damage is dealt
		// (e.g., from veterancy/health initialization at spawn).  If that
		// poisons lastObservedDamageFrame, no subsequent real
		// damage frame can ever exceed it, silently disabling all detection.
		if ( entry.lastObservedDamageFrame > frame )
			entry.lastObservedDamageFrame = 0u;

		if ( lastDamageFrame > 0u && lastDamageFrame <= frame && lastDamageFrame > entry.lastObservedDamageFrame )
		{
			entry.lastObservedDamageFrame = lastDamageFrame;
			const UnsignedInt alertUntil = lastDamageFrame + getSpawnedUnitThreatResponseFrames(obj);
			if ( alertUntil > entry.alertUntilFrame )
				entry.alertUntilFrame = alertUntil;

			// Propagate per-unit alert to the cluster so cluster-wide queries work.
			if ( entry.clusterId.isNotEmpty() )
			{
				const AsciiString& cid = entry.clusterId;
				if ( m_clusterAlertUntilFrames.find( cid ) == m_clusterAlertUntilFrames.end()
					|| alertUntil > m_clusterAlertUntilFrames[cid] )
				{
					m_clusterAlertUntilFrames[cid] = alertUntil;
					const Coord3D* objPos = obj->getPosition();
					if ( objPos != NULL )
						m_clusterAlertThreatPositions[cid] = *objPos;
				}

				// Cluster retaliation: identify the attacker and set as cluster-wide target.
				// NOTE: The primary retaliation tracking now lives in beginSpawnedDamageTrace(),
				// which runs inside Object::attemptDamage BEFORE ActiveBody can overwrite
				// m_lastDamageInfo with ally splash damage.  This per-frame poll is kept as
				// a secondary path for damage that bypasses the normal pipeline.
				const DamageInfo* dmgInfo = body->getLastDamageInfo();
				if ( dmgInfo != NULL && dmgInfo->in.m_sourceID != INVALID_ID )
				{
					Object* attacker = TheGameLogic->findObjectByID( dmgInfo->in.m_sourceID );
					if ( attacker != NULL
						&& !attacker->isEffectivelyDead()
						&& !isSpawnedUnit( attacker )
						&& obj->getRelationship( attacker ) == ENEMIES )
					{
						m_clusterRetaliationTargetIds[cid] = attacker->getID();
					}
				}
			}
		}
		else if ( entry.alertUntilFrame <= frame )
		{
			entry.alertUntilFrame = 0u;
		}
	}

	// Expire stale cluster-level alerts and clear dead retaliation targets.
	for ( std::map<AsciiString, UnsignedInt>::iterator alertIt = m_clusterAlertUntilFrames.begin(); alertIt != m_clusterAlertUntilFrames.end(); )
	{
		if ( alertIt->second <= frame )
		{
			m_clusterAlertThreatPositions.erase( alertIt->first );
			std::map<AsciiString, UnsignedInt>::iterator eraseAlertIt = alertIt;
			++alertIt;
			m_clusterAlertUntilFrames.erase( eraseAlertIt );
		}
		else
		{
			++alertIt;
		}
	}

	// Clear retaliation targets that are dead, invalid, or stale (cluster
	// alert expired — no damage received recently).  Also clear per-unit
	// retaliation targets that referenced the removed target.
	for ( std::map<AsciiString, ObjectID>::iterator retaliationIt = m_clusterRetaliationTargetIds.begin(); retaliationIt != m_clusterRetaliationTargetIds.end(); )
	{
		Object* target = TheGameLogic->findObjectByID( (ObjectID)retaliationIt->second );
		const Bool isDead = ( target == NULL || target->isEffectivelyDead() );
		const Bool isStale = !isClusterTemporarilyAlerted( retaliationIt->first );
		if ( isDead || isStale )
		{
			const ObjectID removedId = (ObjectID)retaliationIt->second;
			for ( size_t u = 0; u < m_spawnedUnits.size(); ++u )
			{
				if ( m_spawnedUnits[u].retaliationTargetId == removedId )
					m_spawnedUnits[u].retaliationTargetId = INVALID_ID;
			}
			std::map<AsciiString, ObjectID>::iterator eraseRetaliationIt = retaliationIt;
			++retaliationIt;
			m_clusterRetaliationTargetIds.erase( eraseRetaliationIt );
		}
		else
			++retaliationIt;
	}
}


// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::applyRetreatSpeedBoost( Object* obj, size_t /*index*/ )
{
	if ( obj == NULL )
		return;

	AIUpdateInterface* ai = obj->getAIUpdateInterface();
	if ( ai == NULL )
		return;

	Locomotor* locomotor = ai->getCurLocomotor();
	if ( locomotor == NULL )
		return;

	locomotor->setUltraAccurate( TRUE );
	locomotor->startMove();
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::restoreRetreatSpeedBoost( Object* obj, size_t /*index*/ )
{
	if ( obj == NULL )
		return;

	AIUpdateInterface* ai = obj->getAIUpdateInterface();
	if ( ai == NULL )
		return;

	Locomotor* locomotor = ai->getCurLocomotor();
	if ( locomotor == NULL )
		return;

	locomotor->setUltraAccurate( FALSE );
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::applyRetreatRepair( Object* obj ) const
{
	if ( obj == NULL || obj->isEffectivelyDead() )
		return;

	BodyModuleInterface* body = obj->getBodyModule();
	if ( body == NULL )
		return;

	const Real maxHealth = body->getMaxHealth();
	const Real currentHealth = body->getHealth();
	if ( maxHealth <= 0.0f || currentHealth >= maxHealth )
		return;

	const Real healAmount = ( maxHealth * kSpawnedUnitRetreatRepairPercentPerSecond ) / (Real)LOGICFRAMES_PER_SECOND;
	if ( healAmount <= 0.0f )
		return;

	obj->attemptHealing( healAmount, obj );
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::triggerClusterRetreat( const AsciiString& clusterId )
{
	if ( clusterId.isEmpty() )
		return;

	for ( size_t j = 0; j < m_spawnedUnits.size(); ++j )
	{
		SpawnedUnitRuntimeEntry& entry = m_spawnedUnits[j];
		Object* other = resolveSpawnedUnitObject( j );
		if ( other == NULL || other->isEffectivelyDead() || other->isDestroyed() )
			continue;
		if ( entry.clusterId != clusterId )
			continue;
		if ( entry.retreatActive )
			continue;

		// Artillery never retreats — it stays deployed and fires from its guard position.
		{
			const ThingTemplate* tmpl = other->getTemplate();
			if ( tmpl != NULL )
			{
				const AsciiString canonName = getCanonicalSpawnTemplateName( tmpl->getName() );
				if ( isArtillerySupportTemplate( canonName ) )
					continue;
			}
		}

		AIUpdateInterface* otherAI = other->getAIUpdateInterface();
		if ( otherAI == NULL )
			continue;

		entry.retreatActive = TRUE;
		entry.retaliationTargetId = INVALID_ID;
		otherAI->setAttitude( ATTITUDE_NORMAL );
		otherAI->setCurrentVictim( NULL );
		applyRetreatSpeedBoost( other, j );
		otherAI->aiMoveToPosition( &entry.guardPos, CMD_FROM_SCRIPT );
		entry.lastAggroTargetId = INVALID_ID;
	}
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::canSpawnedUnitFireAtTarget( const Object* obj, const Object* target ) const
{
	if ( obj == NULL || target == NULL )
		return FALSE;

	const CanAttackResult result = obj->getAbleToAttackSpecificObject( ATTACK_NEW_TARGET, target, CMD_FROM_SCRIPT );
	if ( result != ATTACKRESULT_POSSIBLE )
		return FALSE;

	const Weapon* weapon = obj->getCurrentWeapon();
	if ( weapon == NULL )
		return TRUE;

	const Coord3D* sourcePos = obj->getPosition();
	const Coord3D* targetPos = target->getPosition();
	if ( sourcePos == NULL || targetPos == NULL )
		return TRUE;

	const Real minimumRange = weapon->getTemplate() != NULL ? weapon->getTemplate()->getMinimumAttackRange() : 0.0f;
	if ( minimumRange <= 0.0f )
		return TRUE;

	const Real dx = targetPos->x - sourcePos->x;
	const Real dy = targetPos->y - sourcePos->y;
	const Real distance2D = (Real)sqrt( dx * dx + dy * dy );
	return distance2D >= minimumRange;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSafeSupportAttackTarget( const Object* source, const Object* target, const AsciiString& canonicalTemplateName ) const
{
	if ( source == NULL || target == NULL )
		return FALSE;

	Real friendlySafetyRadius = 0.0f;
	if ( canonicalTemplateName.compareNoCase( "ChinaVehicleInfernoCannon" ) == 0 )
		friendlySafetyRadius = kSpawnedInfernoCannonFriendlySafetyRadius;
	else if ( canonicalTemplateName.compareNoCase( "ChinaVehicleNukeLauncher" ) == 0 )
		friendlySafetyRadius = kSpawnedNukeCannonFriendlySafetyRadius;

	if ( friendlySafetyRadius <= 0.0f )
		return TRUE;

	const Coord3D* targetPos = target->getPosition();
	if ( targetPos == NULL )
		return FALSE;

	const Real friendlySafetyRadiusSqr = friendlySafetyRadius * friendlySafetyRadius;
	for ( size_t i = 0; i < m_spawnedUnits.size(); ++i )
	{
		Object* friendly = resolveSpawnedUnitObject( i );
		if ( friendly == NULL || friendly == source || friendly == target )
			continue;
		if ( friendly->isEffectivelyDead() || friendly->isDestroyed() )
			continue;
		if ( source->getRelationship( friendly ) == ENEMIES )
			continue;

		const Coord3D* friendlyPos = friendly->getPosition();
		if ( friendlyPos == NULL )
			continue;

		const Real dx = friendlyPos->x - targetPos->x;
		const Real dy = friendlyPos->y - targetPos->y;
		if ( dx * dx + dy * dy <= friendlySafetyRadiusSqr )
			return FALSE;
	}

	return TRUE;
}

// ------------------------------------------------------------------------------------------------
Object* UnlockableCheckSpawner::findNearestEnemyInfantryForCrusher( Object* obj, Real maxRange ) const
{
	if ( obj == NULL || ThePartitionManager == NULL || maxRange <= 0.0f )
		return NULL;

	Player* owner = obj->getControllingPlayer();
	if ( owner == NULL )
		return NULL;

	PartitionFilterPlayerAffiliation enemyFilter( owner, ALLOW_ENEMIES, TRUE );
	PartitionFilter* filters[2] = { &enemyFilter, NULL };
	SimpleObjectIterator* iter = ThePartitionManager->iterateObjectsInRange(
		obj,
		maxRange,
		FROM_CENTER_2D,
		filters,
		ITER_SORTED_NEAR_TO_FAR );
	if ( iter == NULL )
		return NULL;

	Object* bestTarget = NULL;
	for ( Object* other = iter->first(); other != NULL; other = iter->next() )
	{
		if ( other == obj || other->isEffectivelyDead() || other->isDestroyed() )
			continue;
		if ( isSpawnedUnit( other ) )
			continue;
		if ( !other->isKindOf( KINDOF_INFANTRY ) )
			continue;
		if ( other->isKindOf( KINDOF_AIRCRAFT ) || other->isKindOf( KINDOF_STRUCTURE ) )
			continue;
		bestTarget = other;
		break;
	}

	deleteInstance( iter );
	return bestTarget;
}

// ------------------------------------------------------------------------------------------------
Object* UnlockableCheckSpawner::findNearestEnemyCombatTarget( Object* obj, Real maxRange, Bool allowStructures ) const
{
	if ( obj == NULL || ThePartitionManager == NULL || maxRange <= 0.0f )
		return NULL;

	Player* owner = obj->getControllingPlayer();
	if ( owner == NULL )
		return NULL;

	const AsciiString canonicalTemplateName =
		obj->getTemplate() != NULL ? getCanonicalSpawnTemplateName( obj->getTemplate()->getName() ) : AsciiString::TheEmptyString;
	const Bool requiresAttackableTarget = isArtillerySupportTemplate( canonicalTemplateName );

	PartitionFilterPlayerAffiliation enemyFilter( owner, ALLOW_ENEMIES, TRUE );
	PartitionFilter* filters[2] = { &enemyFilter, NULL };
	SimpleObjectIterator* iter = ThePartitionManager->iterateObjectsInRange(
		obj,
		maxRange,
		FROM_CENTER_2D,
		filters,
		ITER_SORTED_NEAR_TO_FAR );
	if ( iter == NULL )
		return NULL;

	Object* bestTarget = NULL;
	for ( Object* other = iter->first(); other != NULL; other = iter->next() )
	{
		if ( other == obj || other->isEffectivelyDead() || other->isDestroyed() )
			continue;
		if ( isSpawnedUnit( other ) )
			continue;
		if ( other->isKindOf( KINDOF_AIRCRAFT ) )
			continue;
		if ( other->isKindOf( KINDOF_INERT ) || other->isKindOf( KINDOF_PROJECTILE ) )
			continue;
		if ( !allowStructures && other->isKindOf( KINDOF_STRUCTURE ) )
			continue;
		if ( requiresAttackableTarget && !canSpawnedUnitFireAtTarget( obj, other ) )
			continue;
		if ( !isSafeSupportAttackTarget( obj, other, canonicalTemplateName ) )
			continue;
		bestTarget = other;
		break;
	}

	deleteInstance( iter );
	return bestTarget;
}

// ------------------------------------------------------------------------------------------------
AsciiString UnlockableCheckSpawner::getCanonicalSpawnTemplateName( const AsciiString& templateName ) const
{
	if ( templateName.isEmpty() )
		return AsciiString::TheEmptyString;

	const char* underscore = strchr( templateName.str(), '_' );
	if ( underscore != NULL && underscore[1] != '\0' )
		return AsciiString( underscore + 1 );

	return templateName;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isCrusherChaseTemplate( const AsciiString& canonicalTemplateName ) const
{
	return canonicalTemplateName.compareNoCase( "ChinaVehicleDozer" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaVehicleSupplyTruck" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaTankBattleMaster" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaTankGattling" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaTankDragon" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaTankOverlord" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaTankEmperor" ) == 0;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSupportAttackTemplate( const AsciiString& canonicalTemplateName ) const
{
	return canonicalTemplateName.compareNoCase( "ChinaTankECM" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaVehicleNukeLauncher" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaVehicleInfernoCannon" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaVehicleTroopCrawler" ) == 0;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isArtillerySupportTemplate( const AsciiString& canonicalTemplateName ) const
{
	return canonicalTemplateName.compareNoCase( "ChinaVehicleNukeLauncher" ) == 0
		|| canonicalTemplateName.compareNoCase( "ChinaVehicleInfernoCannon" ) == 0
		|| canonicalTemplateName.compareNoCase( "AmericaVehicleTomahawk" ) == 0
		|| canonicalTemplateName.compareNoCase( "GLAVehicleScudLauncher" ) == 0;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::prepareCampTeams( const MapConfig& config, Bool loadingSaveGame )
{
	// Legacy and v2 slot-data configurations keep their existing creation path on new games,
	// while saved-game loads must prepare configured cluster TeamPrototypes before TeamFactory::xfer.
	if ( config.clusterIds.empty() )
		return;
	if ( !loadingSaveGame && ( !config.usesSlotData || !TheAPCampSetup->ready() ) )
		return;
	Team* ownerTeam = getEnemyTeam( config );
	if ( !ownerTeam )
		throw SC_INVALID_DATA;
	for ( size_t i = 0; i < config.clusterIds.size(); ++i )
	{
		if ( loadingSaveGame )
		{
			// Runtime garrison teams can own IDs below the camp teams. Creating
			// singleton instances now would steal those saved IDs before TeamFactory
			// restores them. Prepare the prototype only; native xfer creates instances.
			const AsciiString name = buildSpawnedClusterTeamName( config.clusterIds[i] );
			if ( !TheTeamFactory->findTeamPrototype( name ) )
			{
				Player* owner = ownerTeam->getControllingPlayer();
				if ( !owner || config.clusterIds[i].isEmpty() )
					throw SC_INVALID_DATA;
				Dict dict;
				TheTeamFactory->initTeam( name, KEYNAME( owner->getPlayerNameKey() ), TRUE, &dict, FALSE );
			}
			continue;
		}
		Team* campTeam = getOrCreateClusterTeam( config.clusterIds[i], ownerTeam );
		if ( !campTeam || campTeam == ownerTeam )
			throw SC_INVALID_DATA;
	}
}

void UnlockableCheckSpawner::finishSaveGameLoad()
{
	if ( !m_enabled || !m_hasCurrentMapConfig )
		return;
	// runAfterMapLoad has cleared tracking, but has not created replacement units.
	// Do not reset setup, grant upgrades, heal, rescale, or issue AI orders here.
	if ( !m_spawnedUnits.empty() )
		return;
	for ( size_t i = 0; i < m_currentMapConfig.clusterIds.size(); ++i )
	{
		const AsciiString& id = m_currentMapConfig.clusterIds[i];
		Team* team = TheTeamFactory->findTeam( buildSpawnedClusterTeamName( id ) );
		if ( team ) m_clusterTeamIds[id] = team->getID();
	}
	rebuildRuntimeStateFromLoadedObjects( m_currentMapConfig );
	if ( TheArchipelagoState )
		TheArchipelagoState->recordInitialTechBuildingsForCurrentMap();
	DEBUG_LOG(("[Archipelago] Restored save-game tracking: %d roots, %d completed checks",
		(Int)m_spawnedUnits.size(), (Int)m_unlockedCheckIds.size()));
}

Team* UnlockableCheckSpawner::getOrCreateClusterTeam( const AsciiString& clusterId, Team* fallbackTeam )
{
	if ( clusterId.isEmpty() || fallbackTeam == NULL || TheTeamFactory == NULL )
		return fallbackTeam;

	TeamID cachedId = TEAM_ID_INVALID;
	std::map<AsciiString, TeamID>::const_iterator it = m_clusterTeamIds.find( clusterId );
	if ( it != m_clusterTeamIds.end() )
		cachedId = it->second;

	Team* clusterTeam = cachedId != TEAM_ID_INVALID ? TheTeamFactory->findTeamByID( cachedId ) : NULL;
	if ( clusterTeam == NULL )
	{
		const AsciiString teamName = buildSpawnedClusterTeamName( clusterId );
		clusterTeam = TheTeamFactory->findTeam( teamName );
		if ( clusterTeam == NULL )
		{
			Player* owner = fallbackTeam->getControllingPlayer();
			if ( owner == NULL )
				return fallbackTeam;

			Dict dict;
			TheTeamFactory->initTeam( teamName, KEYNAME( owner->getPlayerNameKey() ), TRUE, &dict );
			clusterTeam = TheTeamFactory->findTeam( teamName );
			if ( clusterTeam == NULL )
				return fallbackTeam;
		}
	}

	if ( Player* owner = fallbackTeam->getControllingPlayer() )
		clusterTeam->setControllingPlayer( owner );
	clusterTeam->setTeamTargetObject( NULL );
	clusterTeam->setActive();
	m_clusterTeamIds[clusterId] = clusterTeam->getID();
	return clusterTeam;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSpawnedUnit( const Object* obj ) const
{
	return ( obj != NULL && m_enabled && findSpawnedUnitIndex( obj ) >= 0 ) ? TRUE : FALSE;
}

void UnlockableCheckSpawner::forgetCampObject(const Object* obj)
{
	if (obj == NULL) return;
	const ObjectID objId = obj->getID();
	if (objId == INVALID_ID) return;
	for (size_t i = 0; i < m_spawnedUnits.size(); ++i)
		if (m_spawnedUnits[i].objectId == objId) m_spawnedUnits[i].objectId = INVALID_ID;
}

void UnlockableCheckSpawner::clearTrackingWithoutDestroy()
{
	m_spawnedUnits.clear();
	m_pendingLoadedUnitStates.clear();
	m_creditedObjectIds.clear();
	m_perCampUnitToCluster.clear();
	m_perCampKilledUnitKeys.clear();
	m_perCampClusterLastLocalEngageFrame.clear();
	m_paidKillRewardChecks.clear();
	m_clusterAlertUntilFrames.clear();
	m_clusterAlertThreatPositions.clear();
	m_clusterRetaliationTargetIds.clear();
	m_clusterTeamIds.clear();
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isSpawnedArtilleryUnit( const Object* obj ) const
{
	return TheAPCombatBehavior->isFixedArtillery(obj);
}
Bool UnlockableCheckSpawner::isArchivedRangedGuardBehaviorEnabled() const
{
	return !(TheArchipelagoState && TheArchipelagoState->hasVerifiedSlotData()
		&& TheArchipelagoState->getSlotData()->isFoundry());
}
AsciiString UnlockableCheckSpawner::getCampTier( const Object* obj ) const
{
	const ArchipelagoSlotCluster* camp = TheAPCampSetup->cluster(obj);
	if (camp) return camp->tier;
	const Int index = findSpawnedUnitIndex(obj);
	if (index < 0 || (size_t)index >= m_spawnedUnits.size()) return AsciiString::TheEmptyString;
	const Int cluster = findConfiguredClusterIndex(m_currentMapConfig, m_spawnedUnits[(size_t)index].clusterId);
	return cluster >= 0 && (size_t)cluster < m_currentMapConfig.clusterTiers.size()
		? m_currentMapConfig.clusterTiers[cluster] : AsciiString::TheEmptyString;
}

Bool UnlockableCheckSpawner::isSpawnedUnitInForcedRetreat( const Object* obj ) const
{
	if (TheAPCampSetup->isReturningChild(obj)) return TRUE;
	if ( obj == NULL || !m_enabled )
		return FALSE;
	Int index = findSpawnedUnitIndex( obj );
	if ( index < 0 || (size_t)index >= m_spawnedUnits.size() )
		return FALSE;
	return m_spawnedUnits[(size_t)index].retreatActive;
}

// ------------------------------------------------------------------------------------------------
GuardMode UnlockableCheckSpawner::getGuardModeForUnit( const Object* obj ) const
{
	if (TheAPCampSetup->owns(obj))
		return TheAPCombatBehavior->isFixedArtillery(obj) ? GUARDMODE_GUARD_WITHOUT_PURSUIT : GUARDMODE_NORMAL;
	// All spawned units use GUARD_WITHOUT_PURSUIT so the engine's guard
	// machine never chases targets outside the guard area.  Pursuit caused
	// a retreat-chase loop: unit pursues target → exits guard radius →
	// forced retreat → arrives back → guard machine pursues again.
	return GUARDMODE_GUARD_WITHOUT_PURSUIT;
}

// ------------------------------------------------------------------------------------------------
const Coord3D* UnlockableCheckSpawner::getGuardPositionForUnit( const Object* obj ) const
{
	const ArchipelagoSlotCluster* camp = TheAPCampSetup->cluster(obj);
	if (camp) return &camp->center;
	if ( !obj || !m_enabled || m_spawnedUnits.empty() )
		return nullptr;
	const Int index = findSpawnedUnitIndex( obj );
	if ( index < 0 || (size_t)index >= m_spawnedUnits.size() )
		return nullptr;
	return &m_spawnedUnits[(size_t)index].guardPos;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::applyProtectionToDamage( Object* target, DamageInfo* damageInfo )
{
	if ( !isSpawnedUnitProtectionTarget( target )
		|| damageInfo == nullptr
		|| !m_protectionRegistryLoaded
		|| !m_protectionRegistryValid )
	{
		// Log once per session so we know protection is skipped and why.
		static Bool sLoggedSkip = FALSE;
		if ( !sLoggedSkip && isSpawnedUnit( target ) && damageInfo != nullptr )
		{
			sLoggedSkip = TRUE;
			DEBUG_LOG( ( "[Archipelago][PROTECTION] applyProtectionToDamage skipped: loaded=%d valid=%d ruleCount=%d",
				(Int)m_protectionRegistryLoaded, (Int)m_protectionRegistryValid, (Int)m_protectionRules.size() ) );
		}
		return FALSE;
	}

	std::vector<AsciiString> objectLabels;
	std::vector<AsciiString> weaponLabels;
	std::vector<AsciiString> specialPowerLabels;
	AsciiString damageTypeLabel = getDamageTypeLabel( damageInfo->in.m_damageType );
	AsciiString emptyLabel;
	const Real incomingDamageAmount = damageInfo->in.m_amount;
	Object* source = TheGameLogic ? TheGameLogic->findObjectByID( damageInfo->in.m_sourceID ) : nullptr;

	if ( damageInfo->in.m_sourceTemplate != nullptr )
		objectLabels.push_back( damageInfo->in.m_sourceTemplate->getName() );

	appendDerivedSourceLabels( source, objectLabels, specialPowerLabels );

	if ( damageInfo->in.m_sourceWeaponName.isNotEmpty() )
		weaponLabels.push_back( damageInfo->in.m_sourceWeaponName );
	appendDerivedSpecialPowerLabels( damageInfo->in.m_sourceSpecialPowerName, specialPowerLabels );

	const ProtectionRule* immunityRule = nullptr;
	const ProtectionRule* bestDamageRule = nullptr;
	AsciiString immunityLabel;
	AsciiString damageLabel;
	Real bestMultiplier = 1.0f;

	for ( size_t damageProtectionRuleIndex = 0; damageProtectionRuleIndex < m_protectionRules.size(); ++damageProtectionRuleIndex )
	{
		const ProtectionRule& rule = m_protectionRules[damageProtectionRuleIndex];
		AsciiString matchedLabel;
		if ( !evaluateProtectionRuleMatch(
			rule,
			objectLabels,
			weaponLabels,
			specialPowerLabels,
			damageTypeLabel,
			emptyLabel,
			emptyLabel,
			matchedLabel ) )
		{
			continue;
		}

		if ( rule.effectKind == PROTECTION_EFFECT_IMMUNITY )
		{
			immunityRule = &rule;
			immunityLabel = matchedLabel;
			break;
		}

		if ( rule.damageMultiplier < bestMultiplier )
		{
			bestMultiplier = rule.damageMultiplier;
			bestDamageRule = &rule;
			damageLabel = matchedLabel;
			if ( bestMultiplier <= 0.0f )
				break;
		}
	}

	if ( immunityRule != nullptr )
	{
		damageInfo->out.m_actualDamageDealt = 0.0f;
		damageInfo->out.m_actualDamageClipped = 0.0f;
		damageInfo->out.m_noEffect = TRUE;
		markSpawnedUnitProvoked( target );
		recordProtectionEvent(
			target,
			source,
			*immunityRule,
			immunityLabel,
			"immunity",
			1.0f,
			damageTypeLabel,
			incomingDamageAmount,
			0.0f,
			damageInfo->in.m_sourceWeaponName,
			damageInfo->in.m_sourceSpecialPowerName );
		if ( m_pendingTraceActive )
			recordPendingTraceProtectionResult( TRUE, immunityLabel, 0.0f, 0.0f );
		return TRUE;
	}

	if ( bestDamageRule != nullptr )
	{
		if ( bestMultiplier <= 0.0f )
		{
			damageInfo->out.m_actualDamageDealt = 0.0f;
			damageInfo->out.m_actualDamageClipped = 0.0f;
			damageInfo->out.m_noEffect = TRUE;
			markSpawnedUnitProvoked( target );
			recordProtectionEvent(
				target,
				source,
				*bestDamageRule,
				damageLabel,
				"damage_blocked",
				bestMultiplier,
				damageTypeLabel,
				incomingDamageAmount,
				0.0f,
				damageInfo->in.m_sourceWeaponName,
				damageInfo->in.m_sourceSpecialPowerName );
			if ( m_pendingTraceActive )
				recordPendingTraceProtectionResult( TRUE, damageLabel, bestMultiplier, 0.0f );
			return TRUE;
		}

		if ( bestMultiplier < 1.0f )
		{
			damageInfo->in.m_amount *= bestMultiplier;
			markSpawnedUnitProvoked( target );
			recordProtectionEvent(
				target,
				source,
				*bestDamageRule,
				damageLabel,
				"damage_scaled",
				bestMultiplier,
				damageTypeLabel,
				incomingDamageAmount,
				damageInfo->in.m_amount,
				damageInfo->in.m_sourceWeaponName,
				damageInfo->in.m_sourceSpecialPowerName );
			if ( m_pendingTraceActive )
				recordPendingTraceProtectionResult( TRUE, damageLabel, bestMultiplier, damageInfo->in.m_amount );
		}

		// Retreating units take reduced damage (stacks with protection rule multiplier).
		if ( isSpawnedUnitInForcedRetreat( target ) )
			damageInfo->in.m_amount *= kSpawnedUnitRetreatDamageMultiplier;

		return FALSE;
	}

	// Retreating units take reduced damage even when no protection rule matched.
	if ( isSpawnedUnitInForcedRetreat( target ) )
		damageInfo->in.m_amount *= kSpawnedUnitRetreatDamageMultiplier;

	recordUnmatchedProtectionEvent(
		target,
		source,
		damageTypeLabel,
		incomingDamageAmount,
		damageInfo->in.m_sourceWeaponName,
		damageInfo->in.m_sourceSpecialPowerName );
	if ( m_pendingTraceActive )
		recordPendingTraceProtectionResult( FALSE, AsciiString::TheEmptyString, 1.0f, damageInfo->in.m_amount );
	return FALSE;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isProtectionActionImmune(
	const Object* target,
	const char* actionTypeLabel,
	const Object* source,
	const AsciiString* sourceWeaponName,
	const AsciiString* sourceSpecialPowerName,
	const char* disabledTypeLabel,
	const char* damageTypeLabel )
{
	if ( !isSpawnedUnitProtectionTarget( target )
		|| !m_protectionRegistryLoaded
		|| !m_protectionRegistryValid )
	{
		return FALSE;
	}

	std::vector<AsciiString> objectLabels;
	std::vector<AsciiString> weaponLabels;
	std::vector<AsciiString> specialPowerLabels;
	AsciiString disabledLabel = disabledTypeLabel != nullptr ? AsciiString( disabledTypeLabel ) : AsciiString::TheEmptyString;
	AsciiString damageLabel = damageTypeLabel != nullptr ? AsciiString( damageTypeLabel ) : AsciiString::TheEmptyString;
	AsciiString actionLabel = actionTypeLabel != nullptr ? AsciiString( actionTypeLabel ) : AsciiString::TheEmptyString;
	AsciiString weaponName = sourceWeaponName != nullptr ? *sourceWeaponName : AsciiString::TheEmptyString;
	AsciiString specialPowerName = sourceSpecialPowerName != nullptr ? *sourceSpecialPowerName : AsciiString::TheEmptyString;

	appendDerivedSourceLabels( source, objectLabels, specialPowerLabels );

	if ( weaponName.isNotEmpty() )
		weaponLabels.push_back( weaponName );
	appendDerivedSpecialPowerLabels( specialPowerName, specialPowerLabels );

	for ( size_t actionProtectionRuleIndex = 0; actionProtectionRuleIndex < m_protectionRules.size(); ++actionProtectionRuleIndex )
	{
		const ProtectionRule& rule = m_protectionRules[actionProtectionRuleIndex];
		if ( rule.effectKind != PROTECTION_EFFECT_IMMUNITY )
			continue;

		AsciiString matchedLabel;
		if ( !evaluateProtectionRuleMatch(
			rule,
			objectLabels,
			weaponLabels,
			specialPowerLabels,
			damageLabel,
			disabledLabel,
			actionLabel,
			matchedLabel ) )
		{
			continue;
		}

		markSpawnedUnitProvoked( target );
		recordProtectionEvent(
			target,
			source,
			rule,
			matchedLabel,
			"action_blocked",
			1.0f,
			damageLabel,
			0.0f,
			0.0f,
			weaponName,
			specialPowerName );
		return TRUE;
	}

	return FALSE;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::isProtectionDisabledTypeImmune( const Object* target, DisabledType type )
{
	AsciiString disabledLabel = getDisabledTypeLabel( type );
	return isProtectionActionImmune(
		target,
		nullptr,
		nullptr,
		nullptr,
		nullptr,
		disabledLabel.isNotEmpty() ? disabledLabel.str() : nullptr,
		nullptr );
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::shouldIssueAggroCommand( size_t index, const Object* target, UnsignedInt frame, UnsignedInt throttleFrames ) const
{
	if ( index >= m_spawnedUnits.size() )
		return TRUE;

	const ObjectID targetId = target ? target->getID() : INVALID_ID;
	if ( m_spawnedUnits[index].lastAggroTargetId != targetId )
		return TRUE;

	return ( frame - m_spawnedUnits[index].lastAggroCommandFrame ) >= throttleFrames;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::markAggroCommandIssued( size_t index, const Object* target, UnsignedInt frame )
{
	if ( index >= m_spawnedUnits.size() )
		return;
	m_spawnedUnits[index].lastAggroCommandFrame = frame;
	m_spawnedUnits[index].lastAggroTargetId = target ? target->getID() : INVALID_ID;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::update()
{
	TheAPCampSetup->update();
	if ( !m_enabled || !TheGameLogic )
		return;

	// Flag all AI commands issued during this update as spawner-originated so
	// isAllowedToRespondToAiCommands can distinguish them from map scripts.
	// RAII guard guarantees reset on every early return or exception path.
	struct SpawnerCommandGuard
	{
		Bool& flag;
		Bool prev;
		explicit SpawnerCommandGuard(Bool& f) : flag(f), prev(f) { flag = TRUE; }
		~SpawnerCommandGuard() { flag = prev; }
	} spawnerCommandGuard(m_spawnerCommandInProgress);

	UnsignedInt frame = TheGameLogic->getFrame();

	if ( m_hasPendingReroll )
	{
		Bool hasLingeringSpawnedObjects = FALSE;
		for ( Object* obj = TheGameLogic->getFirstObject(); obj != NULL; obj = obj->getNextObject() )
		{
			if ( obj->isEffectivelyDead() || obj->isDestroyed() )
				continue;

			const AsciiString& checkId = obj->getArchipelagoCheckId();
			if ( checkId.isEmpty() )
				continue;

			if ( std::find( m_pendingRerollConfig.unitCheckIds.begin(), m_pendingRerollConfig.unitCheckIds.end(), checkId )
				!= m_pendingRerollConfig.unitCheckIds.end() )
			{
				hasLingeringSpawnedObjects = TRUE;
				break;
			}
		}

		if ( !hasLingeringSpawnedObjects && frame >= m_pendingRerollSpawnFrame )
		{
			MapConfig rerollConfig = m_pendingRerollConfig;
			m_hasPendingReroll = FALSE;
			m_pendingRerollSpawnFrame = 0u;
			spawnUnitsForMap( m_currentMapLeafName, rerollConfig );
		}
	}

	if ( m_spawnedUnits.empty() )
		return;

	PlayerMaskType localMask = 0;
	if ( ThePartitionManager && ThePlayerList )
	{
		Player* localPlayer = ThePlayerList->getLocalPlayer();
		if ( localPlayer )
			localMask = localPlayer->getPlayerMask();
	}

	updateClusterAlertState( frame );

	// Smooth sine-based rainbow - no segment boundaries, fluid flow. Tint is additive (-1..1 like FRENZY_COLOR).
	// Tint: subtle; Radar: stronger for visibility.
	static const UnsignedInt kRainbowCycleFrames = 240u;
	static const Real kTintStrength = 0.03f;  // Very subtle on model; minimap uses full saturation
	static const Real kTwoPi = 6.28318530717958647692f;
	static RGBColor s_rainbowColor;
	{
		Real hue = (Real)( frame % kRainbowCycleFrames ) / (Real)kRainbowCycleFrames;
		// Sine-based: smooth continuous transition, no HSV segment pauses
		Real r = 0.5f + 0.5f * (Real)sin( hue * kTwoPi );
		Real g = 0.5f + 0.5f * (Real)sin( hue * kTwoPi + kTwoPi / 3.0f );
		Real b = 0.5f + 0.5f * (Real)sin( hue * kTwoPi + 2.0f * kTwoPi / 3.0f );
		// Map 0..1 to ±kTintStrength for model tint
		s_rainbowColor.red   = ( r - 0.5f ) * ( kTintStrength * 2.0f );
		s_rainbowColor.green = ( g - 0.5f ) * ( kTintStrength * 2.0f );
		s_rainbowColor.blue  = ( b - 0.5f ) * ( kTintStrength * 2.0f );
	}

	for ( size_t i = 0; i < m_spawnedUnits.size(); )
	{
		SpawnedUnitRuntimeEntry& entry = m_spawnedUnits[i];
		Object* obj = resolveSpawnedUnitObject( i );
		if ( !obj || obj->isEffectivelyDead() )
		{
			if ( obj )
				restoreRetreatSpeedBoost( obj, i );

			// Undo our reveal before removing (must do or spawn spot stays revealed)
			if ( localMask && ThePartitionManager && entry.hasRevealed )
			{
				const Coord3D& last = entry.lastRevealPos;
				ThePartitionManager->undoShroudReveal( last.x, last.y, 50.0f, localMask );
			}
			m_spawnedUnits.erase( m_spawnedUnits.begin() + (Int)i );
			continue;
		}

		// Shroud: always undo at last before revealing at current (prevents stacking, reveal follows unit)
		const Real kRevealRadius = 50.0f;
		if ( localMask && ThePartitionManager )
		{
			const Coord3D* pos = obj->getPosition();
			Coord3D& last = entry.lastRevealPos;
			if ( entry.hasRevealed )
				ThePartitionManager->undoShroudReveal( last.x, last.y, kRevealRadius, localMask );
			ThePartitionManager->doShroudReveal( pos->x, pos->y, kRevealRadius, localMask );
			last = *pos;
			entry.hasRevealed = TRUE;
		}

		// Rainbow tint (re-apply every frame; Drawable update may clear it)
		Drawable* draw = obj->getDrawable();
		if ( draw )
			draw->colorTint( &s_rainbowColor );

		// Rainbow on minimap: full saturation for visibility (stronger than model tint)
		Real hue = (Real)( frame % kRainbowCycleFrames ) / (Real)kRainbowCycleFrames;
		Real mr = 0.5f + 0.5f * (Real)sin( hue * kTwoPi );
		Real mg = 0.5f + 0.5f * (Real)sin( hue * kTwoPi + kTwoPi / 3.0f );
		Real mb = 0.5f + 0.5f * (Real)sin( hue * kTwoPi + 2.0f * kTwoPi / 3.0f );
		Color mapColor = GameMakeColor(
			(UnsignedByte)( mr * 255.0f ),
			(UnsignedByte)( mg * 255.0f ),
			(UnsignedByte)( mb * 255.0f ),
			255 );
		if ( IsAPLogicMapRadarColorsEnabled() && TheAPCampSetup && TheAPCampSetup->owns( obj ) )
		{
			const ArchipelagoSlotCluster* radarCamp = TheAPCampSetup->cluster( obj );
			Color logicCol = mapColor;
			if ( radarCamp && APLogicMapLookupCampRadarColor( radarCamp->clusterKey, &logicCol ) )
				mapColor = logicCol;
		}
		obj->setCustomIndicatorColor( mapColor );
		if ( TheRadar )
		{
			RadarObject* ro = obj->friend_getRadarData();
			if ( ro )
				ro->setColor( mapColor );
		}

		if (TheAPCampSetup->owns(obj))
		{
			const ArchipelagoSlotCluster* camp = TheAPCampSetup->cluster(obj);
			// Let the retail AIGuardMachine own target choice, approach, firing,
			// crushing, deploy transitions, and return-to-post behavior. The only
			// movement command here is a last-resort leash if an external effect
			// pushes a unit beyond its authored maximum chase radius.
			{
				AIUpdateInterface* ai = obj->getAIUpdateInterface();
				if ( ai != NULL )
				{
					const Coord3D& guardPos = entry.guardPos;
					const Coord3D* curPos = obj->getPosition();
					const Real dx = curPos->x - guardPos.x;
					const Real dy = curPos->y - guardPos.y;
					const Real distSqr = dx * dx + dy * dy;
					const Real unitMaxChaseRadius = camp->maxChaseRadius;
					const Real unitDefendRadius = camp->defendRadius;
					const Real maxChaseSqr = unitMaxChaseRadius > 0.0f
						? unitMaxChaseRadius * unitMaxChaseRadius
						: 0.0f;
					const Real defendSqr = unitDefendRadius > 0.0f
						? unitDefendRadius * unitDefendRadius
						: 0.0f;
					Bool returningToGuard = entry.retreatActive;

					const ThingTemplate* tmpl = obj->getTemplate();
					const AsciiString canonicalName = tmpl
						? getCanonicalSpawnTemplateName( tmpl->getName() )
						: AsciiString::TheEmptyString;
					const Bool isArtillery = isArtillerySupportTemplate( canonicalName );
					const AsciiString& clusterId = entry.clusterId;
					const Real configuredBaseVision = entry.baseVisionRange > 0.0f
						? entry.baseVisionRange
						: obj->getVisionRange();
					const Real normalVision = isArtillery
						? kSpawnedArtilleryVisionRange
						: std::max( configuredBaseVision, kSpawnedUnitBaseVisionRange );
					const Real desiredVision = isClusterTemporarilyAlerted( clusterId ) && !returningToGuard
						? std::max( normalVision, kSpawnedUnitThreatResponseVisionRange )
						: normalVision;
					if ( obj->getVisionRange() != desiredVision )
						obj->setVisionRange( desiredVision );

					// A no-pursuit artillery guard may keep an attack goal after that
					// target crosses inside its minimum range. Drop only that stale goal
					// and let the retail guard scan choose another legal target.
					if ( isArtillery && !returningToGuard )
					{
						Object* artilleryTarget = ai->getCurrentVictim();
						if ( artilleryTarget == NULL )
							artilleryTarget = ai->getGoalObject();
						if ( artilleryTarget != NULL
							&& !artilleryTarget->isEffectivelyDead()
							&& !artilleryTarget->isDestroyed()
							&& ( !canSpawnedUnitFireAtTarget( obj, artilleryTarget )
								|| !isSafeSupportAttackTarget( obj, artilleryTarget, canonicalName ) ) )
						{
							ai->setCurrentVictim( NULL );
							if ( obj->getTeam() != NULL )
								obj->getTeam()->setTeamTargetObject( NULL );
							ai->setAttitude( ATTITUDE_NORMAL );
							ai->aiGuardPosition( &guardPos, getGuardModeForUnit( obj ), CMD_FROM_SCRIPT );
						}
					}

					const Bool ignoreGuardLeash = FALSE;
					if ( !ignoreGuardLeash && !returningToGuard && maxChaseSqr > 0.0f && distSqr > maxChaseSqr )
					{
						entry.retreatActive = TRUE;
						returningToGuard = TRUE;
						ai->setCurrentVictim( NULL );
						ai->setAttitude( ATTITUDE_NORMAL );
						ai->aiMoveToPosition( &guardPos, CMD_FROM_SCRIPT );
					}
					else if ( returningToGuard && ( defendSqr <= 0.0f || distSqr <= defendSqr ) )
					{
						entry.retreatActive = FALSE;
						ai->setAttitude( ATTITUDE_NORMAL );
						ai->aiGuardPosition( &guardPos, getGuardModeForUnit( obj ), CMD_FROM_SCRIPT );
					}
					else if ( returningToGuard && ai->isIdle() && ( frame % 15u ) == 0u )
					{
						ai->setCurrentVictim( NULL );
						ai->setAttitude( ATTITUDE_NORMAL );
						ai->aiMoveToPosition( &guardPos, CMD_FROM_SCRIPT );
					}

					Locomotor* loco = ai->getCurLocomotor();
					if ( loco != NULL )
						loco->setSpeedMultiplier( kSpawnedUnitBaseSpeedScalar );
				}
			}

			++i;
			continue;
		}

		// --- Per-unit state machine: GUARDING / RETALIATING / RETREATING ---
		{
			AIUpdateInterface* ai = obj->getAIUpdateInterface();
			if ( ai )
			{
				const Coord3D* curPos = obj->getPosition();
				const Coord3D& guardPos = entry.guardPos;
				const Real dx = curPos->x - guardPos.x;
				const Real dy = curPos->y - guardPos.y;
				const Real distSqr = dx * dx + dy * dy;


				const ThingTemplate* tmpl = obj->getTemplate();
				const AsciiString canonicalName = tmpl ? getCanonicalSpawnTemplateName( tmpl->getName() ) : AsciiString::TheEmptyString;
				const Bool isArtillery = isArtillerySupportTemplate( canonicalName );

				// --- Cluster retaliation target lookup ---
				const AsciiString& clusterId = entry.clusterId;
				Object* clusterRetaliationTarget = NULL;
				if ( clusterId.isNotEmpty() )
				{
					std::map<AsciiString, ObjectID>::const_iterator retIt = m_clusterRetaliationTargetIds.find( clusterId );
					if ( retIt != m_clusterRetaliationTargetIds.end() )
					{
						Object* candidate = TheGameLogic->findObjectByID( retIt->second );
						if ( candidate != NULL && !candidate->isEffectivelyDead() && !isSpawnedUnit( candidate ) )
							clusterRetaliationTarget = candidate;
					}
				}

				const Real maxChaseSqr = m_currentMapMaxChaseRadius > 0.0f
					? m_currentMapMaxChaseRadius * m_currentMapMaxChaseRadius
					: 0.0f;
				const Real defendSqr = m_currentMapDefendRadius > 0.0f
					? m_currentMapDefendRadius * m_currentMapDefendRadius
					: 0.0f;
				const Bool insideGuardRadius = ( defendSqr <= 0.0f && maxChaseSqr <= 0.0f )
					|| distSqr <= ( defendSqr > 0.0f ? defendSqr : maxChaseSqr );

				// --- Per-unit retaliation target lifecycle ---
				ObjectID& unitRetaliationId = entry.retaliationTargetId;

				// Clear stale per-unit target.
				if ( unitRetaliationId != INVALID_ID )
				{
					Object* unitTarget = TheGameLogic->findObjectByID( unitRetaliationId );
					if ( unitTarget == NULL || unitTarget->isEffectivelyDead() )
						unitRetaliationId = INVALID_ID;
				}

				// Post-retreat cooldown: blocks both cluster propagation AND
				// direct-hit retaliation movement for a few seconds after retreat
				// so the unit holds position and fires defensively.
				const Bool inCooldown = ( entry.retreatCooldownUntil > frame );

				// Suppress retaliation while retreating: the unit must reach its
				// guard radius before it can engage again.  Clear any target that
				// was set by the damage pipeline during retreat, and skip cluster
				// propagation entirely.
				if ( entry.retreatActive )
				{
					unitRetaliationId = INVALID_ID;
				}
				else if ( !inCooldown )
				{
					// Propagate cluster target to per-unit target when unit is not
					// already retaliating and not in post-retreat cooldown.
					if ( clusterRetaliationTarget != NULL && unitRetaliationId == INVALID_ID )
					{
						unitRetaliationId = clusterRetaliationTarget->getID();
					}
				}

				Bool isRetaliating = ( unitRetaliationId != INVALID_ID );

				// Artillery never moves during retaliation — stays put and fires at whatever
				// is in its (boosted) weapon range.  Skip the three-mode logic entirely.
				if ( !isArtillery )
				{
					// ==================== RETREATING ====================
					if ( entry.retreatActive )
					{
						applyRetreatRepair( obj );

						// Retreat completes when the unit enters the dedicated retreat
						// radius around its guard position.
						const Real retreatDoneSqr = kSpawnedUnitRetreatRadius * kSpawnedUnitRetreatRadius;
						if ( distSqr <= retreatDoneSqr )
						{
							// Retreat complete — restore speed, clear all engagement state,
							// re-issue guard, and start a cooldown to prevent immediate
							// re-engagement from stale cluster retaliation targets.
							restoreRetreatSpeedBoost( obj, i );
							entry.retreatActive = FALSE;
							unitRetaliationId = INVALID_ID;
							isRetaliating = FALSE;
							entry.retaliationTargetId = INVALID_ID;
							entry.retreatCooldownUntil = frame + kSpawnedUnitPostRetreatCooldownFrames;
							ai->setAttitude( ATTITUDE_NORMAL );
							ai->setCurrentVictim( NULL );
							ai->aiGuardPosition( &guardPos, getGuardModeForUnit( obj ), CMD_FROM_SCRIPT );
							entry.lastAggroTargetId = INVALID_ID;
						}
						else if ( ai->isIdle() && ( frame % 15u ) == 0u )
						{
							ai->setCurrentVictim( NULL );
							ai->aiMoveToPosition( &guardPos, CMD_FROM_SCRIPT );
						}
					}

					// ==================== RETALIATING ====================
					if ( !entry.retreatActive && isRetaliating )
					{
						Object* retaliationTarget = TheGameLogic->findObjectByID( unitRetaliationId );
						if ( retaliationTarget == NULL || retaliationTarget->isEffectivelyDead() )
						{
							// Retaliation target died — transition based on position.
							unitRetaliationId = INVALID_ID;
							isRetaliating = FALSE;
							ai->setAttitude( ATTITUDE_NORMAL );
							if ( insideGuardRadius )
							{
								ai->aiGuardPosition( &guardPos, getGuardModeForUnit( obj ), CMD_FROM_SCRIPT );
								entry.lastAggroTargetId = INVALID_ID;
							}
							else
							{
								entry.retreatActive = TRUE;
								ai->setCurrentVictim( NULL );
								applyRetreatSpeedBoost( obj, i );
								ai->aiMoveToPosition( &guardPos, CMD_FROM_SCRIPT );
								entry.lastAggroTargetId = INVALID_ID;
							}
						}
						else if ( maxChaseSqr > 0.0f && distSqr > maxChaseSqr )
						{
							// Outside chase radius — forced cluster-wide retreat.
							unitRetaliationId = INVALID_ID;
							isRetaliating = FALSE;
							entry.retreatActive = TRUE;
							ai->setAttitude( ATTITUDE_NORMAL );
							ai->setCurrentVictim( NULL );
							applyRetreatSpeedBoost( obj, i );
							ai->aiMoveToPosition( &guardPos, CMD_FROM_SCRIPT );
							entry.lastAggroTargetId = INVALID_ID;
							triggerClusterRetreat( clusterId );
						}
						else
						{
							if ( inCooldown )
							{
								// During post-retreat cooldown: fire at the target from
								// current position but don't move.  This lets the unit
								// defend itself without drifting out of the guard area.
								ai->setAttitude( ATTITUDE_AGGRESSIVE );
								ai->setCurrentVictim( retaliationTarget );
							}
							else if ( shouldIssueAggroCommand( i, retaliationTarget, frame, kSpawnedUnitRetaliationThrottleFrames ) )
							{
								// Normal retaliation: attack-move toward the target.
								const Coord3D* targetPos = retaliationTarget->getPosition();
								ai->setAttitude( ATTITUDE_AGGRESSIVE );
								if ( targetPos != NULL )
									ai->aiAttackMoveToPosition( targetPos, NO_MAX_SHOTS_LIMIT, CMD_FROM_SCRIPT );
								else
									ai->aiForceAttackObject( retaliationTarget, NO_MAX_SHOTS_LIMIT, CMD_FROM_SCRIPT );
								markAggroCommandIssued( i, retaliationTarget, frame );
							}
						}
					}

					// ==================== GUARDING (no retaliation, no retreat) ====================
					if ( !entry.retreatActive && !isRetaliating )
					{
						if ( maxChaseSqr > 0.0f && distSqr > maxChaseSqr )
						{
							// Outside chase radius — forced cluster-wide retreat.
							entry.retreatActive = TRUE;
							ai->setCurrentVictim( NULL );
							applyRetreatSpeedBoost( obj, i );
							ai->aiMoveToPosition( &guardPos, CMD_FROM_SCRIPT );
							entry.lastAggroTargetId = INVALID_ID;
							triggerClusterRetreat( clusterId );
						}
						else if ( !insideGuardRadius )
						{
							// Outside guard range but inside chase range — soft re-guard.
							// Don't trigger a full retreat with speed boost; just re-issue
							// the guard command so the guard machine walks the unit back
							// naturally.  This handles minor drift from guard machine
							// micro-movement without causing a retreat-chase loop.
							ai->setCurrentVictim( NULL );
							ai->setAttitude( ATTITUDE_NORMAL );
							ai->aiGuardPosition( &guardPos, getGuardModeForUnit( obj ), CMD_FROM_SCRIPT );
							entry.lastAggroTargetId = INVALID_ID;
						}
						else
						{
							// Inside guard radius — normal guard behavior.
							// Clear any victim assigned by external AI scripts/map
							// triggers so spawned units only engage targets chosen by
							// the spawner's own targeting logic.
							Object* victim = ai->getCurrentVictim();
							if ( victim != NULL && !isValidEnemyCombatTargetForSpawnedUnit( obj, victim ) )
							{
								ai->setCurrentVictim( NULL );
								ai->aiGuardPosition( &guardPos, getGuardModeForUnit( obj ), CMD_FROM_SCRIPT );
								entry.lastAggroTargetId = INVALID_ID;
							}
							else if ( ai->isIdle() )
							{
								ai->aiGuardPosition( &guardPos, getGuardModeForUnit( obj ), CMD_FROM_SCRIPT );
								entry.lastAggroTargetId = INVALID_ID;
							}
							else
							{
								ai->setAttitude( ATTITUDE_NORMAL );
							}
						}
					}
				}

				// Artillery friendly-fire safety: clear target if it would splash friendlies.
				if ( isArtillery )
				{
					Object* victim = ai->getCurrentVictim();
					if ( victim != NULL && !victim->isEffectivelyDead()
						&& !isSafeSupportAttackTarget( obj, victim, canonicalName ) )
					{
						ai->setCurrentVictim( NULL );
						if ( obj->getTeam() != NULL )
							obj->getTeam()->setTeamTargetObject( NULL );
					}
				}

				// Apply speed multiplier every frame (survives locomotor recreation).
				Locomotor* loco = ai->getCurLocomotor();
				if ( loco )
				{
					if ( entry.retreatActive )
						loco->setSpeedMultiplier( kSpawnedUnitRetreatSpeedScalar );
					else
						loco->setSpeedMultiplier( kSpawnedUnitBaseSpeedScalar );
				}
			}
		}

		++i;
	}

	// Stealth detection: spawned units don't have StealthDetectorUpdate modules,
	// so we scan for stealthed enemies near each spawned unit and mark them
	// detected.  Runs every half-second to avoid per-frame overhead.
	if ( frame % ( LOGICFRAMES_PER_SECOND / 2 ) == 0 )
	{
		for ( size_t s = 0; s < m_spawnedUnits.size(); ++s )
		{
			Object* unit = resolveSpawnedUnitObject( s );
			if ( unit == NULL || unit->isEffectivelyDead() )
				continue;
			const Player* owner = unit->getControllingPlayer();
			if ( owner == NULL )
				continue;
			const Real detectRange = unit->getVisionRange();
			if ( detectRange <= 0.0f )
				continue;

			PartitionFilterPlayerAffiliation enemyFilter( owner, ALLOW_ENEMIES, TRUE );
			PartitionFilter* filters[2] = { &enemyFilter, NULL };
			SimpleObjectIterator* iter = ThePartitionManager->iterateObjectsInRange(
				unit, detectRange, FROM_CENTER_2D, filters );
			if ( iter != NULL )
			{
				for ( Object* candidate = iter->first(); candidate != NULL; candidate = iter->next() )
				{
					if ( candidate->testStatus( OBJECT_STATUS_STEALTHED ) )
					{
						StealthUpdate* stealth = candidate->getStealth();
						if ( stealth != NULL )
							stealth->markAsDetected( LOGICFRAMES_PER_SECOND );
					}
				}
				deleteInstance( iter );
			}
		}
	}

	// spawnerCommandGuard resets m_spawnerCommandInProgress on scope exit.
}

Bool UnlockableCheckSpawner::isUnitInPerCampCluster( const AsciiString& unitCheckId ) const
{
	if ( unitCheckId.isEmpty() )
		return FALSE;
	return m_perCampUnitToCluster.find( unitCheckId ) != m_perCampUnitToCluster.end();
}

Bool UnlockableCheckSpawner::isPerCampClusterEngagedByLocal( const AsciiString& unitCheckId, UnsignedInt windowFrames ) const
{
	if ( unitCheckId.isEmpty() || !TheGameLogic )
		return FALSE;
	std::map<AsciiString, AsciiString>::const_iterator clusterIt = m_perCampUnitToCluster.find( unitCheckId );
	if ( clusterIt == m_perCampUnitToCluster.end() )
		return FALSE;
	const AsciiString& clusterKey = clusterIt->second;
	std::map<AsciiString, std::set<AsciiString> >::const_iterator killedIt = m_perCampKilledUnitKeys.find( clusterKey );
	if ( killedIt != m_perCampKilledUnitKeys.end() && !killedIt->second.empty() )
		return TRUE;
	std::map<AsciiString, UnsignedInt>::const_iterator engageIt = m_perCampClusterLastLocalEngageFrame.find( clusterKey );
	if ( engageIt == m_perCampClusterLastLocalEngageFrame.end() || engageIt->second == 0u )
		return FALSE;
	const UnsignedInt now = TheGameLogic->getFrame();
	return ( now >= engageIt->second && ( now - engageIt->second ) <= windowFrames ) ? TRUE : FALSE;
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::onPerCampUnitKilled( const Object* victim )
{
	if ( !victim || !m_enabled || !m_hasCurrentMapConfig )
		return;

	const AsciiString& unitCheckId = victim->getArchipelagoCheckId();
	if ( unitCheckId.isEmpty() )
		return;

	std::map<AsciiString, AsciiString>::const_iterator clusterIt = m_perCampUnitToCluster.find( unitCheckId );
	if ( clusterIt == m_perCampUnitToCluster.end() )
		return;
	const AsciiString& clusterKey = clusterIt->second;

	if ( victim->getID() != INVALID_ID && !m_creditedObjectIds.insert( victim->getID() ).second )
	{
		DEBUG_LOG( ( "[Archipelago] Ignored duplicate per_camp kill callback for already-credited object %d (%s)",
			(Int)victim->getID(), unitCheckId.str() ) );
		return;
	}

	m_perCampKilledUnitKeys[clusterKey].insert( unitCheckId );
	if ( TheGameLogic )
		m_perCampClusterLastLocalEngageFrame[clusterKey] = TheGameLogic->getFrame();

	const AsciiString campTier = getCampTier( victim );
	const Int tierCashPayout = ArchipelagoState::getCheckKillCashPayoutForTier( campTier );
	Player* localPlayer = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
	const UnsignedInt cashBefore = ( localPlayer && localPlayer->getMoney() )
		? localPlayer->getMoney()->countMoney() : 0u;
#endif
	Int awardedCash = 0;
	if ( m_paidKillRewardChecks.insert( unitCheckId ).second )
	{
		if ( localPlayer && tierCashPayout > 0 )
		{
			localPlayer->getMoney()->deposit( tierCashPayout );
			awardedCash = tierCashPayout;
		}
	}

	std::map<AsciiString, Int>::const_iterator totIt = m_currentMapConfig.clusterTotalUnitCounts.find( clusterKey );
	const Int totalInCamp = ( totIt != m_currentMapConfig.clusterTotalUnitCounts.end() ) ? totIt->second : 0;
	const Int killedInCamp = static_cast<Int>( m_perCampKilledUnitKeys[clusterKey].size() );

	AsciiString clearKey;
	std::map<AsciiString, AsciiString>::const_iterator clrIt = m_currentMapConfig.clusterClearCheckIds.find( clusterKey );
	if ( clrIt != m_currentMapConfig.clusterClearCheckIds.end() )
		clearKey = clrIt->second;

	Bool isNewClear = FALSE;
	if ( totalInCamp > 0 && killedInCamp >= totalInCamp && clearKey.isNotEmpty() && TheArchipelagoState )
	{
		isNewClear = TheArchipelagoState->markRuntimeCheckComplete( clearKey, AsciiString( "per-camp-clear" ) );
		m_unlockedCheckIds.insert( clearKey );
		if ( isNewClear && TheInGameUI )
		{
			UnicodeString msg;
			if ( awardedCash > 0 )
				msg.format( L"Archipelago: Camp cleared (+$%d)", awardedCash );
			else
				msg.format( L"Archipelago: Camp cleared" );
			TheInGameUI->messageNoFormat( msg );
		}
	}
	else if ( awardedCash > 0 && TheInGameUI )
	{
		UnicodeString msg;
		msg.format( L"Archipelago: Camp defender eliminated (+$%d) [%d/%d]", awardedCash, killedInCamp, totalInCamp );
		TheInGameUI->messageNoFormat( msg );
	}

#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
	if ( TheAPTestFixture != NULL && TheAPTestFixture->isActive() )
	{
		const UnsignedInt cashAfter = ( localPlayer && localPlayer->getMoney() )
			? localPlayer->getMoney()->countMoney() : cashBefore;
		TheAPTestFixture->onCheckKilled( victim, isNewClear ? clearKey : unitCheckId, campTier, awardedCash, cashBefore, cashAfter, isNewClear, m_currentMapUsesSlotData );
	}
#endif
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::onArchipelagoCheckKilled( const Object* victim, Bool isNewCheck )
{
	if ( !victim || !m_enabled || m_currentMapAllCheckIds.empty() )
		return;

	const AsciiString& checkId = victim->getArchipelagoCheckId();
	if ( checkId.isEmpty() )
		return;

	if ( std::find( m_currentMapAllCheckIds.begin(), m_currentMapAllCheckIds.end(), checkId ) == m_currentMapAllCheckIds.end() )
		return;

	// Guard per-ObjectID check credit so scoreTheKill + onDie on the same death (or destroying
	// an already pilot-sniped/Neutron-neutralized vehicle hulk) never double-pays or double-toasts.
	if ( victim->getID() != INVALID_ID && !m_creditedObjectIds.insert( victim->getID() ).second )
	{
		DEBUG_LOG( ( "[Archipelago] Ignored duplicate kill callback for already-credited object %d (%s)",
			(Int)victim->getID(), checkId.str() ) );
		return;
	}

	const AsciiString campTier = getCampTier( victim );
	const Int tierCashPayout = ArchipelagoState::getCheckKillCashPayoutForTier( campTier );
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
	Player* localPlayerForCash = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
	const UnsignedInt cashBefore = ( localPlayerForCash && localPlayerForCash->getMoney() )
		? localPlayerForCash->getMoney()->countMoney() : 0u;
#endif

	if ( !isNewCheck )
	{
		m_unlockedCheckIds.insert( checkId );
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
		Int awardedCash = 0;
#endif
		if ( !m_currentMapUsesSlotData && m_repeatLocalRewardsForCompletedChecks && TheArchipelagoState )
		{
			AsciiString rewardGroupId = getAssignedRewardGroupIdForCheck( checkId );
			ArchipelagoState::UnlockItemOutcome replayOutcome = TheArchipelagoState->replayConfiguredCheckReward( checkId, rewardGroupId, TRUE, tierCashPayout );
			Player* localPlayer = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
			if ( localPlayer && replayOutcome.cashAward > 0 )
			{
				localPlayer->getMoney()->deposit( replayOutcome.cashAward );
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
				awardedCash = replayOutcome.cashAward;
#endif
			}
			DEBUG_LOG( ( "[Archipelago] Replayed duplicate check reward for %s cash=%d group=%s",
				checkId.str(),
				replayOutcome.cashAward,
				replayOutcome.groupId.str() ) );
		}
		else
		{
			DEBUG_LOG( ( "[Archipelago] Ignored duplicate check completion for %s", checkId.str() ) );
		}
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
		if ( TheAPTestFixture != NULL && TheAPTestFixture->isActive() )
		{
			const UnsignedInt cashAfter = ( localPlayerForCash && localPlayerForCash->getMoney() )
				? localPlayerForCash->getMoney()->countMoney() : cashBefore;
			TheAPTestFixture->onCheckKilled( victim, checkId, campTier, awardedCash, cashBefore, cashAfter, FALSE, m_currentMapUsesSlotData );
		}
#endif
		return;
	}

	m_unlockedCheckIds.insert( checkId );

	if ( !TheArchipelagoState )
		return;

	if ( m_currentMapUsesSlotData )
	{
		Player* localPlayer = ThePlayerList ? ThePlayerList->getLocalPlayer() : NULL;
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
		Int awardedCash = 0;
#endif
		if ( localPlayer && tierCashPayout > 0 )
		{
			localPlayer->getMoney()->deposit( tierCashPayout );
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
			awardedCash = tierCashPayout;
#endif
		}
		if ( TheInGameUI && tierCashPayout > 0 )
		{
			UnicodeString msg;
			msg.format( L"Archipelago: Check completed (+$%d)", tierCashPayout );
			TheInGameUI->messageNoFormat( msg );
		}
		DEBUG_LOG( ( "[Archipelago] Seeded check %s recorded (cash=%d, tier=%s); AP bridge handles item reward",
			checkId.str(),
			tierCashPayout,
			campTier.str() ) );
#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
		if ( TheAPTestFixture != NULL && TheAPTestFixture->isActive() )
		{
			const UnsignedInt cashAfter = ( localPlayer && localPlayer->getMoney() )
				? localPlayer->getMoney()->countMoney() : cashBefore;
			TheAPTestFixture->onCheckKilled( victim, checkId, campTier, awardedCash, cashBefore, cashAfter, TRUE, TRUE );
		}
#endif
		return;
	}

	AsciiString rewardGroupId = getAssignedRewardGroupIdForCheck( checkId );
	ArchipelagoState::UnlockItemOutcome outcome;
	if ( rewardGroupId.isNotEmpty() )
		outcome = TheArchipelagoState->applyConfiguredCheckReward( checkId, rewardGroupId, TRUE, tierCashPayout );
	else
		outcome = TheArchipelagoState->consumeLocalFallbackUnlockItem( checkId, TRUE, tierCashPayout );
	Player* localPlayer = ThePlayerList ? ThePlayerList->getLocalPlayer() : nullptr;
	if ( localPlayer && outcome.cashAward > 0 )
		localPlayer->getMoney()->deposit( outcome.cashAward );

#if defined(ARCHIPELAGO_ENABLE_TEST_FIXTURE)
	if ( TheAPTestFixture != NULL && TheAPTestFixture->isActive() )
	{
		const UnsignedInt cashAfter = ( localPlayer && localPlayer->getMoney() )
			? localPlayer->getMoney()->countMoney() : cashBefore;
		TheAPTestFixture->onCheckKilled( victim, checkId, campTier, outcome.cashAward, cashBefore, cashAfter, TRUE, FALSE );
	}
#endif

	DEBUG_LOG( ( "[Archipelago] Reward for check %s result=%d cash=%d group=%s configured=%d",
		checkId.str(),
		(Int)outcome.result,
		outcome.cashAward,
		outcome.groupId.str(),
		rewardGroupId.isNotEmpty() ? 1 : 0 ) );
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::clearSpawnedUnitsOnly( void )
{
	PlayerMaskType localMask = 0;
	if ( ThePlayerList )
	{
		Player* localPlayer = ThePlayerList->getLocalPlayer();
		if ( localPlayer )
			localMask = localPlayer->getPlayerMask();
	}

	if ( TheTeamFactory != NULL )
	{
		for ( std::map<AsciiString, TeamID>::const_iterator it = m_clusterTeamIds.begin(); it != m_clusterTeamIds.end(); ++it )
		{
			Team* team = TheTeamFactory->findTeamByID( it->second );
			if ( team != NULL )
				team->setTeamTargetObject( NULL );
		}
	}

	for ( size_t i = 0; i < m_spawnedUnits.size(); ++i )
	{
		const SpawnedUnitRuntimeEntry& entry = m_spawnedUnits[i];
		Object* obj = resolveSpawnedUnitObject( i );
		if ( obj != NULL )
		{
			restoreRetreatSpeedBoost( obj, i );
			if ( localMask && ThePartitionManager && entry.hasRevealed )
			{
				const Coord3D& last = entry.lastRevealPos;
				ThePartitionManager->undoShroudReveal( last.x, last.y, 50.0f, localMask );
			}
			if ( TheGameLogic )
				TheGameLogic->destroyObject( obj );
		}
	}

	m_spawnedUnits.clear();
	m_creditedObjectIds.clear();
	m_perCampClusterLastLocalEngageFrame.clear();
	m_clusterAlertUntilFrames.clear();
	m_clusterAlertThreatPositions.clear();
	m_clusterRetaliationTargetIds.clear();
	m_clusterTeamIds.clear();
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::rerollCurrentMapSpawns( void )
{
	if ( !m_enabled || !m_hasCurrentMapConfig )
		return FALSE;

	clearSpawnedUnitsOnly();

	MapConfig rerollConfig = m_currentMapConfig;
	++m_currentMapRerollCount;
	rerollConfig.configSeed = m_currentMapConfig.configSeed + ( m_currentMapRerollCount * 7919u );
	DEBUG_LOG( ( "[Archipelago] Rerolling current map spawns for %s seed=%u reroll=%u",
		m_currentMapLeafName.str(), rerollConfig.configSeed, m_currentMapRerollCount ) );
	m_pendingRerollConfig = rerollConfig;
	m_hasPendingReroll = TRUE;
	m_pendingRerollSpawnFrame = TheGameLogic ? ( TheGameLogic->getFrame() + kSpawnedUnitRerollRespawnDelayFrames ) : 0u;
	return TRUE;
}

// ------------------------------------------------------------------------------------------------
AsciiString UnlockableCheckSpawner::pickWeightedClusterTemplate( const MapConfig& config, const AsciiString& clusterTier, UnsignedInt hashVal ) const
{
	const std::vector<AsciiString>* templates = NULL;
	const std::vector<Real>* weights = NULL;

	if ( clusterTier.compareNoCase( "easy" ) == 0 )
	{
		templates = &config.easyUnitTemplates;
		weights = &config.easyUnitWeights;
	}
	else if ( clusterTier.compareNoCase( "medium" ) == 0 )
	{
		templates = &config.mediumUnitTemplates;
		weights = &config.mediumUnitWeights;
	}
	else if ( clusterTier.compareNoCase( "hard" ) == 0 )
	{
		templates = &config.hardUnitTemplates;
		weights = &config.hardUnitWeights;
	}

	if ( templates == NULL || templates->empty() )
		return AsciiString::TheEmptyString;

	Real totalWeight = 0.0f;
	for ( size_t weightIndex = 0; weightIndex < templates->size(); ++weightIndex )
	{
		const Real weight = ( weights != NULL && weightIndex < weights->size() && (*weights)[weightIndex] > 0.0f ) ? (*weights)[weightIndex] : 1.0f;
		totalWeight += weight;
	}

	if ( totalWeight <= 0.0f )
		return (*templates)[hashVal % templates->size()];

	const Real target = ( (Real)( hashVal % 100000u ) / 100000.0f ) * totalWeight;
	Real cumulative = 0.0f;
	for ( size_t pickIndex = 0; pickIndex < templates->size(); ++pickIndex )
	{
		const Real weight = ( weights != NULL && pickIndex < weights->size() && (*weights)[pickIndex] > 0.0f ) ? (*weights)[pickIndex] : 1.0f;
		cumulative += weight;
		if ( target <= cumulative )
			return (*templates)[pickIndex];
	}

	return templates->back();
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::reportDebugStatus( void ) const
{
	if ( TheInGameUI == NULL )
		return;

	Int aliveCount = 0;
	Int deadCount = 0;
	Int inertCount = 0;
	for ( size_t spawnedStatusIndex = 0; spawnedStatusIndex < m_spawnedUnits.size(); ++spawnedStatusIndex )
	{
		const Object* obj = resolveSpawnedUnitObject( spawnedStatusIndex );
		if ( obj == NULL )
		{
			++deadCount;
			continue;
		}
		if ( obj->isEffectivelyDead() || obj->isDestroyed() )
		{
			++deadCount;
			continue;
		}
		if ( obj->isKindOf( KINDOF_INERT ) )
		{
			++inertCount;
			continue;
		}
		++aliveCount;
	}

	UnicodeString summary;
	summary.format(
		L"[ARCHIPELAGO] Spawned checks %d/%d complete, units alive=%d dead=%d inert=%d",
		(Int)m_unlockedCheckIds.size(),
		(Int)m_currentMapAllCheckIds.size(),
		aliveCount,
		deadCount,
		inertCount );
	TheInGameUI->messageNoFormat( summary );

	UnicodeString leash;
	leash.format(
		L"[ARCHIPELAGO] Spawn leash: defend %.0f, chase %.0f, tracked units=%d",
		m_currentMapDefendRadius,
		m_currentMapMaxChaseRadius,
		(Int)m_spawnedUnits.size() );
	TheInGameUI->messageNoFormat( leash );

	UnicodeString protection;
	protection.format(
		L"[ARCHIPELAGO] Protection registry: loaded=%d valid=%d rules=%d unresolved=%d recent=%d",
		(Int)m_protectionRegistryLoaded,
		(Int)m_protectionRegistryValid,
		(Int)m_protectionRules.size(),
		(Int)m_protectionUnresolvedLabels.size(),
		(Int)m_recentProtectionEvents.size() );
	TheInGameUI->messageNoFormat( protection );

	for ( size_t unresolvedIndex = 0; unresolvedIndex < m_protectionUnresolvedLabels.size() && unresolvedIndex < 3; ++unresolvedIndex )
	{
		UnicodeString unresolved;
		unresolved.format( L"[ARCHIPELAGO] Protection unresolved: %hs", m_protectionUnresolvedLabels[unresolvedIndex].str() );
		TheInGameUI->messageNoFormat( unresolved );
	}

	size_t firstRecentEvent = m_recentProtectionEvents.size() > 3 ? m_recentProtectionEvents.size() - 3 : 0;
	for ( size_t recentEventIndex = m_recentProtectionEvents.size(); recentEventIndex > firstRecentEvent; --recentEventIndex )
	{
		const ProtectionEvent& event = m_recentProtectionEvents[recentEventIndex - 1];
		UnicodeString eventLine;
		eventLine.format(
			L"[ARCHIPELAGO] Protection hit: %hs via %hs [%hs] %.1f->%.1f",
			event.playerName.str(),
			event.matchedLabel.str(),
			event.effectLabel.str(),
			event.incomingDamageAmount,
			event.appliedDamageAmount );
		TheInGameUI->messageNoFormat( eventLine );
	}

	UnicodeString damageTraceSummary;
	damageTraceSummary.format(
		L"[ARCHIPELAGO] Damage trace events: %d (last 3 shown)",
		(Int)m_recentSpawnedDamageEvents.size() );
	TheInGameUI->messageNoFormat( damageTraceSummary );

	size_t firstDmgEvent = m_recentSpawnedDamageEvents.size() > 3 ? m_recentSpawnedDamageEvents.size() - 3 : 0;
	for ( size_t damageEventIndex = m_recentSpawnedDamageEvents.size(); damageEventIndex > firstDmgEvent; --damageEventIndex )
	{
		const SpawnedDamageTraceEvent& evt = m_recentSpawnedDamageEvents[damageEventIndex - 1];
		UnicodeString dmgLine;
		dmgLine.format(
			L"[ARCHIPELAGO] Dmg[%d]: %hs<-%hs %hs %.1f->%.1f hp=%.0f/%.0f bypass=%d prot=%d x%.2f",
			evt.frame,
			evt.targetTemplate.str(),
			evt.sourceTemplate.isNotEmpty() ? evt.sourceTemplate.str() : "?",
			evt.damageTypeLabel.str(),
			evt.incomingDamageBeforeProtection,
			evt.actualDamageDealt,
			evt.hpAfter,
			evt.currentMaxHP,
			(Int)evt.bypassedObjectFilter,
			(Int)evt.protectionRuleMatched,
			evt.protectionMultiplierApplied );
		TheInGameUI->messageNoFormat( dmgLine );
	}

	for ( size_t spawnedDetailIndex = 0; spawnedDetailIndex < m_spawnedUnits.size(); ++spawnedDetailIndex )
	{
		const SpawnedUnitRuntimeEntry& entry = m_spawnedUnits[spawnedDetailIndex];
		const Object* obj = resolveSpawnedUnitObject( spawnedDetailIndex );
		if ( obj == NULL )
			continue;
		AsciiString checkId = obj->getArchipelagoCheckId();
		AsciiString rewardLabel = getRewardLabelForCheckId( checkId );
		const char* stateLabel = ( obj->isEffectivelyDead() || obj->isDestroyed() ) ? "dead" : ( obj->isKindOf( KINDOF_INERT ) ? "inert" : "alive" );
		UnicodeString line;
		line.format(
			L"[ARCHIPELAGO] %hs -> %hs [%hs] cluster=%hs anchor=(%.0f, %.0f)",
			checkId.str(),
			rewardLabel.isNotEmpty() ? rewardLabel.str() : "<unassigned>",
			stateLabel,
			entry.clusterId.isNotEmpty() ? entry.clusterId.str() : "<none>",
			entry.guardPos.x,
			entry.guardPos.y );
		TheInGameUI->messageNoFormat( line );
	}
}

// ------------------------------------------------------------------------------------------------
const char* UnlockableCheckSpawner::getProtectionMatchKindLabel( ProtectionMatchKind kind ) const
{
	switch ( kind )
	{
		case PROTECTION_MATCH_SPECIAL_POWER: return "special_power";
		case PROTECTION_MATCH_WEAPON: return "weapon";
		case PROTECTION_MATCH_OBJECT: return "object";
		case PROTECTION_MATCH_DAMAGE_TYPE: return "damage_type";
		case PROTECTION_MATCH_DISABLED_TYPE: return "disabled_type";
		case PROTECTION_MATCH_ACTION_TYPE: return "action_type";
	}
	return "unknown";
}

// ------------------------------------------------------------------------------------------------
const char* UnlockableCheckSpawner::getProtectionEffectKindLabel( ProtectionEffectKind kind ) const
{
	switch ( kind )
	{
		case PROTECTION_EFFECT_DAMAGE_MULTIPLIER: return "damage_multiplier";
		case PROTECTION_EFFECT_IMMUNITY: return "immunity";
	}
	return "unknown";
}

void UnlockableCheckSpawner::dumpDebugState( void ) const
{
	AsciiString path;
	if ( TheGlobalData != NULL )
	{
		path = TheGlobalData->getPath_UserData();
		path.concat( "Archipelago\\" );
	}
	if ( path.isEmpty() )
		path = ".\\";

	if ( TheFileSystem != NULL )
		TheFileSystem->createDirectory( path );

	path.concat( "ArchipelagoSpawnedUnitState.json" );
	std::ofstream file( path.str() );
	if ( !file.is_open() )
		return;

	file << "{\n";
	file << "  \"trackedSpawnedUnits\": " << (Int)m_spawnedUnits.size() << ",\n";
	file << "  \"completedChecks\": " << (Int)m_unlockedCheckIds.size() << ",\n";
	file << "  \"totalChecks\": " << (Int)m_currentMapAllCheckIds.size() << ",\n";
	file << "  \"defendRadius\": " << m_currentMapDefendRadius << ",\n";
	file << "  \"maxChaseRadius\": " << m_currentMapMaxChaseRadius << ",\n";
	file << "  \"protectionRegistry\": {\n";
	file << "    \"loaded\": " << ( m_protectionRegistryLoaded ? "true" : "false" ) << ",\n";
	file << "    \"valid\": " << ( m_protectionRegistryValid ? "true" : "false" ) << ",\n";
	file << "    \"ruleCount\": " << (Int)m_protectionRules.size() << ",\n";
	file << "    \"unresolvedLabels\": [\n";
	for ( size_t unresolvedDumpIndex = 0; unresolvedDumpIndex < m_protectionUnresolvedLabels.size(); ++unresolvedDumpIndex )
	{
		file << "      \"";
		writeEscapedJsonString( file, m_protectionUnresolvedLabels[unresolvedDumpIndex].str() );
		file << "\"";
		if ( unresolvedDumpIndex + 1 < m_protectionUnresolvedLabels.size() )
			file << ",";
		file << "\n";
	}
	file << "    ],\n";
	file << "    \"rules\": [\n";
	for ( size_t protectionRuleIndex = 0; protectionRuleIndex < m_protectionRules.size(); ++protectionRuleIndex )
	{
		const ProtectionRule& rule = m_protectionRules[protectionRuleIndex];
		file << "      {\n";
		file << "        \"bucket\": \"";
		writeEscapedJsonString( file, rule.bucket.str() );
		file << "\",\n";
		file << "        \"playerName\": \"";
		writeEscapedJsonString( file, rule.playerName.str() );
		file << "\",\n";
		file << "        \"playerCategory\": \"";
		writeEscapedJsonString( file, rule.playerCategory.str() );
		file << "\",\n";
		file << "        \"matchKind\": \"" << getProtectionMatchKindLabel( rule.matchKind ) << "\",\n";
		file << "        \"effectKind\": \"" << getProtectionEffectKindLabel( rule.effectKind ) << "\",\n";
		file << "        \"damageMultiplier\": " << rule.damageMultiplier << ",\n";
		file << "        \"notes\": \"";
		writeEscapedJsonString( file, rule.notes.str() );
		file << "\",\n";
		file << "        \"internalLabels\": [";
		for ( size_t j = 0; j < rule.internalLabels.size(); ++j )
		{
			file << "\"";
			writeEscapedJsonString( file, rule.internalLabels[j].str() );
			file << "\"";
			if ( j + 1 < rule.internalLabels.size() )
				file << ", ";
		}
		file << "]\n";
		file << "      }";
		if ( protectionRuleIndex + 1 < m_protectionRules.size() )
			file << ",";
		file << "\n";
	}
	file << "    ]\n";
	file << "  },\n";
	file << "  \"recentProtectionEvents\": [\n";
	for ( size_t protectionEventIndex = 0; protectionEventIndex < m_recentProtectionEvents.size(); ++protectionEventIndex )
	{
		const ProtectionEvent& event = m_recentProtectionEvents[protectionEventIndex];
		file << "    {\n";
		file << "      \"frame\": " << event.frame << ",\n";
		file << "      \"targetId\": " << event.targetId << ",\n";
		file << "      \"targetTemplate\": \"";
		writeEscapedJsonString( file, event.targetTemplate.str() );
		file << "\",\n";
		file << "      \"sourceTemplate\": \"";
		writeEscapedJsonString( file, event.sourceTemplate.str() );
		file << "\",\n";
		file << "      \"sourceWeaponName\": \"";
		writeEscapedJsonString( file, event.sourceWeaponName.str() );
		file << "\",\n";
		file << "      \"sourceSpecialPowerName\": \"";
		writeEscapedJsonString( file, event.sourceSpecialPowerName.str() );
		file << "\",\n";
		file << "      \"damageType\": \"";
		writeEscapedJsonString( file, event.damageTypeLabel.str() );
		file << "\",\n";
		file << "      \"playerName\": \"";
		writeEscapedJsonString( file, event.playerName.str() );
		file << "\",\n";
		file << "      \"matchedLabel\": \"";
		writeEscapedJsonString( file, event.matchedLabel.str() );
		file << "\",\n";
		file << "      \"effect\": \"";
		writeEscapedJsonString( file, event.effectLabel.str() );
		file << "\",\n";
		file << "      \"damageMultiplier\": " << event.damageMultiplier << ",\n";
		file << "      \"incomingDamageAmount\": " << event.incomingDamageAmount << ",\n";
		file << "      \"appliedDamageAmount\": " << event.appliedDamageAmount << "\n";
		file << "    }";
		if ( protectionEventIndex + 1 < m_recentProtectionEvents.size() )
			file << ",";
		file << "\n";
	}
	file << "  ],\n";
	file << "  \"recentSpawnedDamageEvents\": [\n";
	for ( size_t damageTraceIndex = 0; damageTraceIndex < m_recentSpawnedDamageEvents.size(); ++damageTraceIndex )
	{
		const SpawnedDamageTraceEvent& evt = m_recentSpawnedDamageEvents[damageTraceIndex];
		file << "    {\n";
		file << "      \"frame\": " << evt.frame << ",\n";
		file << "      \"targetId\": " << evt.targetId << ",\n";
		file << "      \"targetTemplate\": \"";
		writeEscapedJsonString( file, evt.targetTemplate.str() );
		file << "\",\n";
		file << "      \"targetCheckId\": \"";
		writeEscapedJsonString( file, evt.targetCheckId.str() );
		file << "\",\n";
		file << "      \"targetClusterId\": \"";
		writeEscapedJsonString( file, evt.targetClusterId.str() );
		file << "\",\n";
		file << "      \"sourceTemplate\": \"";
		writeEscapedJsonString( file, evt.sourceTemplate.str() );
		file << "\",\n";
		file << "      \"sourceWeaponName\": \"";
		writeEscapedJsonString( file, evt.sourceWeaponName.str() );
		file << "\",\n";
		file << "      \"sourceSpecialPowerName\": \"";
		writeEscapedJsonString( file, evt.sourceSpecialPowerName.str() );
		file << "\",\n";
		file << "      \"producerChainSummary\": \"";
		writeEscapedJsonString( file, evt.producerChainSummary.str() );
		file << "\",\n";
		file << "      \"damageTypeLabel\": \"";
		writeEscapedJsonString( file, evt.damageTypeLabel.str() );
		file << "\",\n";
		file << "      \"incomingDamageBeforeProtection\": " << evt.incomingDamageBeforeProtection << ",\n";
		file << "      \"damageAfterProtectionScaling\": " << evt.damageAfterProtectionScaling << ",\n";
		file << "      \"actualDamageDealt\": " << evt.actualDamageDealt << ",\n";
		file << "      \"hpBefore\": " << evt.hpBefore << ",\n";
		file << "      \"hpAfter\": " << evt.hpAfter << ",\n";
		file << "      \"currentMaxHP\": " << evt.currentMaxHP << ",\n";
		file << "      \"baselineMaxHP\": " << evt.baselineMaxHP << ",\n";
		file << "      \"enteredThroughObjectAttemptDamage\": " << ( evt.enteredThroughObjectAttemptDamage ? "true" : "false" ) << ",\n";
		file << "      \"protectionRuleMatched\": " << ( evt.protectionRuleMatched ? "true" : "false" ) << ",\n";
		file << "      \"protectionMatchedLabel\": \"";
		writeEscapedJsonString( file, evt.protectionMatchedLabel.str() );
		file << "\",\n";
		file << "      \"protectionMultiplierApplied\": " << evt.protectionMultiplierApplied << ",\n";
		file << "      \"bypassedObjectFilter\": " << ( evt.bypassedObjectFilter ? "true" : "false" ) << "\n";
		file << "    }";
		if ( damageTraceIndex + 1 < m_recentSpawnedDamageEvents.size() )
			file << ",";
		file << "\n";
	}
	file << "  ],\n";
	file << "  \"units\": [\n";

	for ( size_t spawnedDumpIndex = 0; spawnedDumpIndex < m_spawnedUnits.size(); ++spawnedDumpIndex )
	{
		const SpawnedUnitRuntimeEntry& entry = m_spawnedUnits[spawnedDumpIndex];
		const Object* obj = resolveSpawnedUnitObject( spawnedDumpIndex );
		file << "    {\n";
		file << "      \"index\": " << (Int)spawnedDumpIndex << ",\n";
		file << "      \"objectId\": " << ( obj ? obj->getID() : entry.objectId ) << ",\n";
		file << "      \"template\": \"";
		if ( obj != NULL && obj->getTemplate() != NULL )
			writeEscapedJsonString( file, obj->getTemplate()->getName().str() );
		file << "\",\n";
		file << "      \"checkId\": \"";
		if ( obj != NULL )
			writeEscapedJsonString( file, obj->getArchipelagoCheckId().str() );
		file << "\",\n";
		file << "      \"rewardGroupId\": \"";
		if ( obj != NULL )
			writeEscapedJsonString( file, getAssignedRewardGroupIdForCheck( obj->getArchipelagoCheckId() ).str() );
		file << "\",\n";
		file << "      \"rewardLabel\": \"";
		if ( obj != NULL )
			writeEscapedJsonString( file, getRewardLabelForCheckId( obj->getArchipelagoCheckId() ).str() );
		file << "\",\n";
		file << "      \"clusterId\": \"";
		writeEscapedJsonString( file, entry.clusterId.str() );
		file << "\",\n";
		file << "      \"alive\": " << ( obj != NULL && !obj->isEffectivelyDead() && !obj->isDestroyed() ? "true" : "false" ) << ",\n";
		file << "      \"inert\": " << ( obj != NULL && obj->isKindOf( KINDOF_INERT ) ? "true" : "false" ) << ",\n";
		file << "      \"spawnedCheckUnit\": " << ( obj != NULL && isSpawnedUnit( obj ) ? "true" : "false" ) << ",\n";
		file << "      \"defendRadius\": " << m_currentMapDefendRadius << ",\n";
		file << "      \"maxChaseRadius\": " << m_currentMapMaxChaseRadius << ",\n";
		file << "      \"currentPosition\": ";
		if ( obj != NULL && obj->getPosition() != NULL )
		{
			const Coord3D* pos = obj->getPosition();
			file << "{ \"x\": " << pos->x
				<< ", \"y\": " << pos->y
				<< ", \"z\": " << pos->z << " },\n";
		}
		else
		{
			file << "null,\n";
		}
		file << "      \"guardPosition\": ";
		file << "{ \"x\": " << entry.guardPos.x
			<< ", \"y\": " << entry.guardPos.y
			<< ", \"z\": " << entry.guardPos.z << " }";
		file << "\n";
		file << "    }";
		if ( spawnedDumpIndex + 1 < m_spawnedUnits.size() )
			file << ",";
		file << "\n";
	}

	file << "  ]\n";
	file << "}\n";
	file.close();

	if ( TheInGameUI != NULL )
	{
		UnicodeString msg;
		msg.format( L"[ARCHIPELAGO] Wrote spawned-unit debug state to %hs", path.str() );
		TheInGameUI->messageNoFormat( msg );
	}
}

// ------------------------------------------------------------------------------------------------
void UnlockableCheckSpawner::tagBuildingsForMap( const AsciiString& mapName, const MapConfig& config )
{
	if ( config.buildingTemplates.empty() || config.buildingCheckIds.empty() )
		return;

	// Collect objects matching each template
	std::vector<std::vector<Object*> > byTemplate( config.buildingTemplates.size() );
	for ( Object* obj = TheGameLogic->getFirstObject(); obj; obj = obj->getNextObject() )
	{
		if ( obj->isEffectivelyDead() )
			continue;
		if ( !obj->getTemplate()->isKindOf( KINDOF_STRUCTURE ) )
			continue;

		const AsciiString& tmplName = obj->getTemplate()->getName();
		for ( size_t t = 0; t < config.buildingTemplates.size(); ++t )
		{
			if ( tmplName == config.buildingTemplates[t] )
			{
				byTemplate[t].push_back( obj );
				break;
			}
		}
	}

	// Tag one building per check
	for ( size_t i = 0; i < config.buildingCheckIds.size(); ++i )
	{
		const AsciiString& checkId = config.buildingCheckIds[i];
		// Use first template that has buildings (or round-robin)
		size_t t = i % config.buildingTemplates.size();
		if ( byTemplate[t].empty() )
			continue;

		UnsignedInt h = hashIndex( config.configSeed, (UnsignedInt)i + 1000u ); // offset to avoid collision with unit hash
		Int idx = (Int)( h % byTemplate[t].size() );
		Object* obj = byTemplate[t][idx];
		obj->setArchipelagoCheckId( checkId );
		DEBUG_LOG( ( "[Archipelago] Tagged building %s -> check %s reward=%s", obj->getTemplate()->getName().str(), checkId.str(), getAssignedRewardGroupIdForCheck( checkId ).str() ) );
	}
}

// ------------------------------------------------------------------------------------------------
AsciiString UnlockableCheckSpawner::getAssignedRewardGroupIdForCheck( const AsciiString& checkId ) const
{
	if ( checkId.isEmpty() )
		return AsciiString::TheEmptyString;

	std::map<AsciiString, AsciiString>::const_iterator it = m_currentMapCheckRewardGroups.find( checkId );
	if ( it == m_currentMapCheckRewardGroups.end() )
		return AsciiString::TheEmptyString;
	return it->second;
}

// ------------------------------------------------------------------------------------------------
AsciiString UnlockableCheckSpawner::getRewardLabelForCheckId( const AsciiString& checkId ) const
{
	AsciiString groupId = getAssignedRewardGroupIdForCheck( checkId );
	if ( groupId.isEmpty() )
		return AsciiString::TheEmptyString;
	if ( groupId.compareNoCase( kNoUpgradeRewardGroupId ) == 0 )
		return AsciiString( "No upgrade" );
	if ( TheUnlockRegistry == NULL )
		return groupId;

	const UnlockGroup* group = TheUnlockRegistry->findGroupByName( groupId );
	if ( group == NULL )
		return groupId;
	return group->displayName.isNotEmpty() ? group->displayName : group->groupName;
}

// ------------------------------------------------------------------------------------------------
Bool UnlockableCheckSpawner::getCampAliveStats( const AsciiString& clusterKey, Int* outAlive, Int* outTotal, Int* outAvgHpPct ) const
{
	if ( clusterKey.isEmpty() || !TheAPCampSetup )
		return FALSE;
	Int alive = 0;
	Int total = 0;
	Real hpFracSum = 0.0f;
	for ( size_t i = 0; i < m_spawnedUnits.size(); ++i )
	{
		const Object* obj = resolveSpawnedUnitObject( i );
		if ( !obj || obj->isDestroyed() || obj->isEffectivelyDead() )
			continue;
		if ( !TheAPCampSetup->owns( obj ) )
			continue;
		const ArchipelagoSlotCluster* camp = TheAPCampSetup->cluster( obj );
		if ( !camp || camp->clusterKey.compareNoCase( clusterKey ) != 0 )
			continue;
		total = static_cast<Int>( camp->units.size() );
		alive++;
		const BodyModuleInterface* body = obj->getBodyModule();
		if ( body && body->getMaxHealth() > 0.0f )
			hpFracSum += body->getHealth() / body->getMaxHealth();
		else
			hpFracSum += 1.0f;
	}
	if ( total == 0 && alive == 0 )
		return FALSE;
	if ( outAlive ) *outAlive = alive;
	if ( outTotal ) *outTotal = total > alive ? total : alive;
	if ( outAvgHpPct ) *outAvgHpPct = alive > 0 ? static_cast<Int>( ( hpFracSum / alive ) * 100.0f + 0.5f ) : 0;
	return TRUE;
}
