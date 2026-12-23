#pragma once
#include "Lib/BaseType.h"
#include "Common/AsciiString.h"
#include "GameLogic/ArchipelagoSlotData.h"
#include <map>
#include <set>

class Object;
class Player;
class ThingTemplate;
class Team;
struct ArchipelagoSlotMap;
struct ArchipelagoSlotUnit;
struct ArchipelagoSlotCluster;
class DamageInfo;

// Only verified Foundry camps enter this registry. Children have lineage, not checks.
class APCampSetup
{
public:
    static const Real kBaseDefenseExclusionMargin;
    static const Real kHomeBaseSafeHarborRadius;
    static const Real kCampVsBaseDefenseDamageMultiplier;

    void reset();
    Bool configure(const ArchipelagoSlotMap& map, const AsciiString& playingGeneralKey = AsciiString::TheEmptyString, Bool pairSpecificCamps = FALSE);
    Bool ready() const { return m_ready; }
    Bool owns(const Object* obj) const;
    Bool attachRoot(Object* obj, const AsciiString& runtimeKey);
    void prepareRoot(const AsciiString& runtimeKey, const Team* team);
    void claimPreparedRoot(Object* obj);
    Bool isCampTeam(const Team* team) const;
    Bool isReturningChild(const Object* obj) const;
    void inherit(const Object* parent, Object* child);
    void apply(Object* obj, Bool restoring = FALSE);
    void update();
    void ownershipChanging(Object* obj);
    Real damageScalar(const Object* source) const;
    Real damageTypeScalar(const DamageInfo* info, Real amount) const;
    Real applyCampVsDefenseDamageScalar(const DamageInfo* info, const Object* target, Real amount) const;
    Bool isBaseDefenseBlockedNearLivingCamp(const Coord3D* worldPos, const ThingTemplate* build, const Player* player) const;
    const ArchipelagoSlotCluster* cluster(const Object* obj) const;
    const ThingTemplate* correctedTemplate(const ThingTemplate* original) const;
private:
    struct Root { ArchipelagoSlotUnit unit; const ArchipelagoSlotCluster* camp; };
    const Root* root(const Object* obj) const;
    Bool resolveStartingBaseAnchor(Coord3D& outAnchor) const;
    Bool m_ready = FALSE;
    Bool m_hasStartingCCPos = FALSE;
    Coord3D m_startingCCPos = { 0.0f, 0.0f, 0.0f };
    std::map<AsciiString, Root> m_roots;
    std::map<AsciiString, ArchipelagoSlotCluster> m_camps;
    std::set<unsigned> m_campTeams;
    std::set<unsigned> m_returningChildren;
    AsciiString m_preparedRoot;
};
APCampSetup* getAPCampSetup();
#define TheAPCampSetup (getAPCampSetup())
