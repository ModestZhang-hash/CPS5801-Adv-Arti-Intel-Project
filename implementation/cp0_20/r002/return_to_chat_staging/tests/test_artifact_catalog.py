import unittest

from implementation.cp0_20_artifact_catalog import artifact_catalog, roles_for


class ArtifactCatalogTests(unittest.TestCase):
    def test_every_cp0_has_roles(self):
        catalog = artifact_catalog()
        self.assertEqual(sorted({item["dependency_id"] for item in catalog}), [f"CP0-{number:02d}" for number in range(4, 20)])
        self.assertEqual(len(catalog), 40)
        self.assertEqual(len({(item["dependency_id"], item["artifact_role"]) for item in catalog}), 40)
        self.assertEqual(roles_for("CP0-05")[0]["search_roots"], ("execution/cp0_05b",))
        self.assertEqual(roles_for("CP0-06")[0]["search_roots"], ("execution/cp0_06b", "construction_staging"))
        self.assertEqual(roles_for("CP0-07")[0]["search_roots"], ("execution/cp0_07b/r002/passage_materialization/m002",))

    def test_mixed_lifecycle_roles(self):
        def role(cp0_id, name):
            return next(item for item in roles_for(cp0_id) if item["artifact_role"] == name)

        self.assertEqual(role("CP0-12", "cp0_20_controlled_fixtures")["lifecycle_owner"], "CP0_20_R002")
        self.assertEqual(role("CP0-14", "generator_api_contract")["lifecycle_owner"], "NOT_APPLICABLE")
        self.assertEqual(role("CP0-19", "frozen_price_table")["lifecycle_owner"], "UPSTREAM")
        self.assertEqual(role("CP0-19", "initial_budget_ledger")["lifecycle_owner"], "CP0_20_R002")
