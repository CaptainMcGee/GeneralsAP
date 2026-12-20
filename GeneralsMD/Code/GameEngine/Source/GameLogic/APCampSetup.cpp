#include "PreRTS.h"
#include "GameLogic/APCampSetup.h"
#include "GameLogic/UnlockableCheckSpawner.h"
#include "GameLogic/APCampProfile.h"
#include "GameLogic/ArchipelagoSlotData.h"
#include "GameLogic/Object.h"
#include "GameLogic/GameLogic.h"
#include "GameLogic/ExperienceTracker.h"
#include "GameLogic/Module/BodyModule.h"
#include "GameLogic/Module/AIUpdate.h"
#include "GameLogic/Weapon.h"
#include "Common/GlobalData.h"
#include "Common/ThingTemplate.h"
#include "Common/ThingFactory.h"
#include "Common/Player.h"
#include "Common/Team.h"
#include "Common/Upgrade.h"
#include "Common/INI.h"
#include "Common/FileSystem.h"
#include "Common/File.h"

APCampSetup* getAPCampSetup() { static APCampSetup setup; return &setup; }
void APCampSetup::reset() { m_ready = FALSE; m_roots.clear(); m_camps.clear(); m_campTeams.clear(); m_returningChildren.clear(); m_preparedRoot.clear(); }

Bool APCampSetup::configure(const ArchipelagoSlotMap& map)
{
    reset();
    // The generated correction is separate from retail objects and is only loaded
    // for v3. Compare its bytes with the compiled profile before parsing it.
    ArchipelagoJson::JsonValue profile; std::string error;
    if (!ArchipelagoJson::JsonParser(FoundryCombatProfile::Json).parse(profile, error)) return FALSE;
    const auto& correction = FoundrySlotValidation::field(profile, "nativeObjectCorrections");
    const std::string expected = APCampProfile::correctionBytes(FoundrySlotValidation::field(correction, "content").stringValue);
    File* file = TheFileSystem ? TheFileSystem->openFile("Data\\APCampMarauder.ini", File::READ | File::BINARY) : NULL;
    if (!file) return FALSE;
    std::string bytes; char buffer[4096];
    Int read = 0;
    while ((read = file->read(buffer, sizeof(buffer))) > 0) bytes.append(buffer, read);
    file->close();
    if (bytes != expected) return FALSE;
    INI ini;
    try { ini.load("Data\\APCampMarauder.ini", INI_LOAD_CREATE_OVERRIDES, NULL); }
    catch (...) { reset(); return FALSE; }
    if (!TheThingFactory->findTemplate("CombatLab_GLATankMarauder")) return FALSE;
    for (const auto& source : map.clusters) m_camps.insert(std::make_pair(source.clusterKey, source));
    for (const auto& pair : m_camps) for (const auto& unit : pair.second.units)
    {
        const auto& camp = pair.second;
        const ThingTemplate* original = TheThingFactory->findTemplate(unit.defenderTemplate);
        if (!original || !correctedTemplate(original)) { reset(); return FALSE; }
        for (const auto& upgrade : unit.upgrades)
            if (!TheUpgradeCenter || !TheUpgradeCenter->findUpgrade(upgrade)) { reset(); return FALSE; }
        std::vector<std::string> upgrades, flags;
        for (const auto& value : unit.upgrades) upgrades.push_back(value.str());
        for (const auto& value : unit.weaponSetFlags) flags.push_back(value.str());
        if (!APCampLoadout::validate(unit.defenderTemplate.str(), upgrades, flags)) { reset(); return FALSE; }
        bool one = false, two = false;
        for (const auto& flag : unit.weaponSetFlags)
        {
            const int kind = APCampProfile::weaponFlag(flag.str());
            if (!kind) { reset(); return FALSE; }
            one |= kind == 1; two |= kind == 2;
        }
        if ((one && two) || !m_roots.insert(std::make_pair(unit.runtimeKey, Root{unit, &camp})).second) { reset(); return FALSE; }
    }
    m_ready = TRUE; return TRUE;
}

const APCampSetup::Root* APCampSetup::root(const Object* obj) const
{
    if (!obj || !obj->getControllingPlayer()) return NULL;
    const auto it = m_roots.find(obj->getAPCampRoot());
    return APCampProfile::ownsStamp(m_ready, it != m_roots.end(), obj->getAPCampOwner(), obj->getControllingPlayer()->getPlayerIndex()) ? &it->second : NULL;
}
Bool APCampSetup::owns(const Object* obj) const { return root(obj) != NULL; }
const ArchipelagoSlotCluster* APCampSetup::cluster(const Object* obj) const
{
    const Root* entry = root(obj); return entry ? entry->camp : NULL;
}
const ThingTemplate* APCampSetup::correctedTemplate(const ThingTemplate* original) const
{
    if (original && original->getName() == AsciiString("GLATankMarauder"))
        return TheThingFactory->findTemplate("CombatLab_GLATankMarauder");
    return original;
}
Bool APCampSetup::attachRoot(Object* obj, const AsciiString& runtimeKey)
{
    if (!m_ready || !obj || !obj->getControllingPlayer() || m_roots.find(runtimeKey) == m_roots.end()) return FALSE;
    obj->setAPCampRoot(runtimeKey, obj->getControllingPlayer()->getPlayerIndex());
    if (obj->getTeam()) m_campTeams.insert((unsigned)obj->getTeam()->getID());
    return TRUE;
}
void APCampSetup::prepareRoot(const AsciiString& key, const Team* team)
{
    m_preparedRoot = key;
    if (m_ready && team) m_campTeams.insert((unsigned)team->getID());
}
void APCampSetup::claimPreparedRoot(Object* obj)
{
    if (m_preparedRoot.isEmpty()) return;
    const AsciiString key = m_preparedRoot; m_preparedRoot.clear();
    attachRoot(obj, key);
}
Bool APCampSetup::isCampTeam(const Team* team) const { return m_ready && team && m_campTeams.count((unsigned)team->getID()) != 0; }
Bool APCampSetup::isReturningChild(const Object* obj) const { return owns(obj) && m_returningChildren.count((unsigned)obj->getID()) != 0; }
void APCampSetup::inherit(const Object* parent, Object* child)
{
    if (parent == child || !owns(parent) || !child || parent->getControllingPlayer() != child->getControllingPlayer()) return;
    if (child->getAPCampRoot().isEmpty()) child->setAPCampRoot(parent->getAPCampRoot(), parent->getAPCampOwner());
}
void APCampSetup::apply(Object* obj, Bool restoring)
{
    const Root* entry = root(obj);
    if (!entry || obj->isDestroyed() || obj->isEffectivelyDead()) return;
    // Save-loaded bodies and modules already contain their modifiers. Never heal
    // or scale them again. Projectiles only retain outgoing damage provenance.
    if (!APCampProfile::needsSetup(obj->isAPCampSetupApplied(), restoring, obj->isKindOf(KINDOF_PROJECTILE))) return;
    const Bool isRoot = obj->getArchipelagoCheckId() == obj->getAPCampRoot();
    if (!isRoot && !obj->isKindOf(KINDOF_INFANTRY) && !obj->isKindOf(KINDOF_VEHICLE)
        && !obj->isKindOf(KINDOF_AIRCRAFT) && !obj->isKindOf(KINDOF_MOB_NEXUS) && !obj->isKindOf(KINDOF_DRONE)) return;
    obj->markAPCampSetupApplied(); // Drone creation during an upgrade can re-enter.
    const auto& unit = entry->unit; const auto& camp = *entry->camp;
    for (const auto& name : unit.upgrades)
    {
        const UpgradeTemplate* upgrade = TheUpgradeCenter->findUpgrade(name);
        // Object masks also support PLAYER-type upgrades. Never grant them to the
        // controlling player: that would change the ordinary mission army.
        if (upgrade && !obj->hasUpgrade(upgrade)) obj->giveUpgrade(upgrade);
    }
    if (isRoot) for (const auto& name : unit.weaponSetFlags)
    {
        const int value = APCampProfile::weaponFlag(name.str());
        if (value == 1) { obj->clearWeaponSetFlag(WEAPONSET_CRATEUPGRADE_TWO); obj->setWeaponSetFlag(WEAPONSET_CRATEUPGRADE_ONE); }
        if (value == 2) { obj->clearWeaponSetFlag(WEAPONSET_CRATEUPGRADE_ONE); obj->setWeaponSetFlag(WEAPONSET_CRATEUPGRADE_TWO); }
        if (value == 3) obj->setWeaponSetFlag(WEAPONSET_PLAYER_UPGRADE);
    }
    BodyModuleInterface* body = obj->getBodyModule();
    ExperienceTracker* xp = obj->getExperienceTracker();
    Real base = body ? body->getMaxHealth() : 0.0f;
    if (xp && TheGlobalData)
    {
        const Real bonus = TheGlobalData->m_healthBonus[xp->getVeterancyLevel()];
        base = APCampProfile::unrankedHealth(base, bonus);
    }
    if (xp) { xp->setVeterancyLevel((VeterancyLevel)camp.veterancyRank, FALSE); xp->setTrainable(FALSE); }
    if (body) body->setMaxHealth(APCampProfile::health(base, camp.hpMult, obj->isKindOf(KINDOF_AIRCRAFT),
        APCampProfile::overlord(obj->getTemplate()->getName().str())), FULLY_HEAL);
    obj->setWeaponBonusCondition(WEAPONBONUSCONDITION_BATTLEPLAN_SEARCHANDDESTROY);
    if (!isRoot && obj->getVisionRange() < 250.0f) obj->setVisionRange(250.0f);
    if (obj->getAIUpdateInterface()) obj->getAIUpdateInterface()->setAttitude(ATTITUDE_NORMAL);
}
void APCampSetup::update()
{
    if (!m_ready || !TheGameLogic) return;
    for (Object* obj = TheGameLogic->getFirstObject(); obj; obj = obj->getNextObject())
    {
        if (obj->getAPCampRoot().isEmpty())
        {
            inherit(TheGameLogic->findObjectByID(obj->getProducerID()), obj);
            if (obj->getAPCampRoot().isEmpty()) inherit(obj->getContainedBy(), obj);
        }
        if (owns(obj) && obj->getTeam()) m_campTeams.insert((unsigned)obj->getTeam()->getID());
        apply(obj);
        const Root* entry = root(obj);
        // Free transport passengers use the same hard escape/return boundaries.
        // Drones and Mob members stay under their native slave/controller orders.
        if (!entry || obj->isDestroyed() || obj->isEffectivelyDead() || obj->getContainedBy()
            || obj->getArchipelagoCheckId().isNotEmpty() || !obj->isKindOf(KINDOF_INFANTRY)
            || obj->isKindOf(KINDOF_DRONE) || APCampLoadout::core(entry->unit.defenderTemplate.str()) == "GLAInfantryAngryMobNexus") continue;
        AIUpdateInterface* ai = obj->getAIUpdateInterface();
        if (!ai) continue;
        const auto& camp = *entry->camp;
        const Real dx = obj->getPosition()->x - camp.center.x, dy = obj->getPosition()->y - camp.center.y;
        const Real distance = dx * dx + dy * dy;
        const unsigned id = (unsigned)obj->getID();
        if (!isReturningChild(obj) && distance > camp.maxChaseRadius * camp.maxChaseRadius)
        {
            m_returningChildren.insert(id); ai->setCurrentVictim(NULL);
            ai->aiMoveToPosition(&camp.center, CMD_FROM_SCRIPT);
        }
        else if (isReturningChild(obj) && distance <= camp.defendRadius * camp.defendRadius)
        {
            m_returningChildren.erase(id); ai->aiGuardPosition(&camp.center, GUARDMODE_NORMAL, CMD_FROM_SCRIPT);
        }
        else if (isReturningChild(obj) && ai->isIdle() && (TheGameLogic->getFrame() % 15u) == 0u)
        {
            ai->setCurrentVictim(NULL);
            ai->aiMoveToPosition(&camp.center, CMD_FROM_SCRIPT);
        }
    }
}
void APCampSetup::ownershipChanging(Object* obj)
{
    const Root* entry = root(obj);
    if (!entry) return;
    if (obj->isAPCampSetupApplied() && !obj->isDestroyed() && !obj->isEffectivelyDead())
    {
        BodyModuleInterface* body = obj->getBodyModule();
        const Real factor = APCampProfile::health(1.0f, entry->camp->hpMult, obj->isKindOf(KINDOF_AIRCRAFT),
            APCampProfile::overlord(obj->getTemplate()->getName().str()));
        const Real rankBonus = obj->getExperienceTracker() && TheGlobalData
            ? TheGlobalData->m_healthBonus[obj->getExperienceTracker()->getVeterancyLevel()] : 1.0f;
        if (body && factor > 0) body->setMaxHealth(body->getMaxHealth() / factor * rankBonus, PRESERVE_RATIO);
        if (obj->getExperienceTracker()) obj->getExperienceTracker()->setTrainable(obj->getTemplate()->isTrainable());
        obj->clearWeaponBonusCondition(WEAPONBONUSCONDITION_BATTLEPLAN_SEARCHANDDESTROY);
        obj->clearWeaponBonusCondition(WEAPONBONUSCONDITION_ENTHUSIASTIC);
    }
    if (obj->getArchipelagoCheckId() == obj->getAPCampRoot()) obj->setArchipelagoCheckId(AsciiString::TheEmptyString);
    if (TheUnlockableCheckSpawner) TheUnlockableCheckSpawner->forgetCampObject(obj);
    m_returningChildren.erase((unsigned)obj->getID());
    obj->clearAPCampRoot();
}
Real APCampSetup::damageScalar(const Object* source) const
{
    const Root* entry = root(source);
    return entry ? APCampProfile::damage(entry->camp->damageMult, entry->unit.defenderTemplate.str(), entry->camp->tier.str()) : 1.0f;
}
Real APCampSetup::damageTypeScalar(const DamageInfo* info, Real amount) const
{
    if (!info || amount <= 0 || info->in.m_damageType == DAMAGE_HEALING || info->in.m_damageType == DAMAGE_UNRESISTABLE) return amount;
    const Bool isCampSource = info->in.m_sourceIsCampUnit || (TheGameLogic && owns(TheGameLogic->findObjectByID(info->in.m_sourceID)));
    if (!isCampSource) return amount;
    if (info->in.m_damageType == DAMAGE_POISON) return amount * CampUnitModifiers::kToxinDamageScalar;
    Bool beam = info->in.m_damageType == DAMAGE_LASER;
    for (const char* name : CampUnitModifiers::kLaserWeaponNames) beam |= info->in.m_sourceWeaponName.compareNoCase(name) == 0;
    return beam ? amount * CampUnitModifiers::kLaserDamageScalar : amount;
}
