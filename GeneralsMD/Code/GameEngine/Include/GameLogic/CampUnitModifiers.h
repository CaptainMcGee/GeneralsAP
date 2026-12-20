#pragma once

// Shared by AP camp spawning and the Combat Lab. Keep in sync with
// Data/Archipelago/cluster_tier_scaling.json (checked by the offline tests).
namespace CampUnitModifiers
{
	static const float kToxinDamageScalar = 0.50f;
	static const float kLaserDamageScalar = 0.80f;
	static const float kPaladinPointDefenseRecoveryScalar = 0.35f;
	static const float kMediumLaserTankDamageScalar = 0.75f;
	static const float kAircraftHealthScalar = 1.25f;
	static const float kOverlordHealthScalar = 0.75f;
	static const float kOverlordDamageScalar = 0.75f;
	// Retail beam weapons do not all use DAMAGE_LASER. Missile laser lock is not a beam.
	static const char* const kLaserWeaponNames[] = {
		"Lazr_PaladinTankGun", "AvengerAirLaserOne", "AvengerAirLaserTwo"
	};

	inline float laserTankDamageScalar( bool laserTank, bool mediumCamp )
	{
		return laserTank && mediumCamp ? kMediumLaserTankDamageScalar : 1.0f;
	}

	inline float healthScalar( bool aircraft, bool overlord )
	{
		return ( aircraft ? kAircraftHealthScalar : 1.0f )
			* ( overlord ? kOverlordHealthScalar : 1.0f );
	}
}
