from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class CandidateIsolationTests(unittest.TestCase):
    def test_generated_metadata_has_explicit_isolated_directory(self):
        source = (ROOT / 'GeneralsMD/Code/Main/CMakeLists.txt').read_text()
        for filename in ('ingame_names.json', 'template_ingame_names.json'):
            self.assertIn('${ARCHIPELAGO_GENERATED_METADATA_DIR}/' + filename, source)
            self.assertNotIn('${CMAKE_SOURCE_DIR}/Data/Archipelago/' + filename + '")', source)
        report = 'generated_challenge_unit_protection_report.txt'
        self.assertTrue(
            ('${ARCHIPELAGO_GENERATED_METADATA_DIR}/' + report in source)
            or ('${CMAKE_BINARY_DIR}/Data/Archipelago/' + report in source)
        )
        self.assertNotIn('${CMAKE_SOURCE_DIR}/Data/Archipelago/' + report + '")', source)
        self.assertIn('CACHE PATH', source)

    def test_candidate_helper_never_installs_or_runs_game_and_reuses_frozen_dependencies(self):
        source = (ROOT / 'scripts/build_foundry_candidate.ps1').read_text()
        self.assertIn('-DARCHIPELAGO_GENERATED_METADATA_DIR=$output\\generated-metadata', source)
        self.assertIn('-DFETCHCONTENT_FULLY_DISCONNECTED=ON', source)
        self.assertIn('-DFETCHCONTENT_SOURCE_DIR_LZHL=$lzhl', source)
        self.assertIn('-DVCPKG_MANIFEST_INSTALL=OFF', source)
        self.assertNotIn('& $exe', source)
        self.assertNotIn('--target install', source)
        self.assertNotIn('Start-Process', source)
        self.assertIn('At least 4 GiB free space', source)

    def test_candidate_contract_is_explicit_and_default_sources_are_preserved(self):
        helper = (ROOT / 'scripts/build_foundry_candidate.ps1').read_text()
        self.assertIn('[string]$CandidateBundle', helper)
        self.assertIn("Join-Path $output 'foundry-contract'", helper)
        self.assertIn('-DRTS_AP_FOUNDRY_CONTRACT_ROOT=$candidateContract', helper)
        cmake = (ROOT / 'GeneralsMD/Code/GameEngine/CMakeLists.txt').read_text()
        self.assertIn('BEFORE PUBLIC "${_foundry_include}"', cmake)
        project = (ROOT / 'tools/bridge/GeneralsAPBridge/GeneralsAPBridge.csproj').read_text()
        self.assertIn('<Compile Remove="FoundryProfile.g.cs"', project)
        self.assertIn("'$(FoundryContractRoot)' != ''", project)
        self.assertIn('Candidate Foundry bridge profile is missing.', project)


if __name__ == '__main__':
    unittest.main()
