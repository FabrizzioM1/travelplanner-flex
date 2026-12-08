import unittest

from generador_viajes_v4 import _unique_meal_assignments


class UniqueMealAssignmentTests(unittest.TestCase):
    def test_google_places_are_not_repeated_across_meals(self):
        google = [
            {"id": f"place_{i}", "nombre": f"Restaurante {i}", "tipo": "restaurant"}
            for i in range(1, 13)
        ]
        assignments = _unique_meal_assignments(google, [], 4, seed=10)
        chosen = [x["google"]["id"] for x in assignments if x["google"]]
        self.assertEqual(len(chosen), 12)
        self.assertEqual(len(set(chosen)), 12)

    def test_breakfast_prefers_cafes_without_repeating(self):
        google = [
            {"id": "cafe_1", "nombre": "Café 1", "tipo": "cafe"},
            {"id": "cafe_2", "nombre": "Café 2", "tipo": "cafe"},
            {"id": "rest_1", "nombre": "Restaurante 1", "tipo": "restaurant"},
            {"id": "rest_2", "nombre": "Restaurante 2", "tipo": "restaurant"},
        ]
        assignments = _unique_meal_assignments(google, [], 1, seed=1)
        self.assertIn(assignments[0]["google"]["id"], {"cafe_1", "cafe_2"})
        ids = [x["google"]["id"] for x in assignments if x["google"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_catalog_fallback_is_unique_and_then_leaves_pending(self):
        catalog = [
            {"id_lugar": "local_1", "nombre": "Local 1"},
            {"id_lugar": "local_2", "nombre": "Local 2"},
        ]
        assignments = _unique_meal_assignments([], catalog, 1, seed=2)
        ids = [x["catalog"]["id_lugar"] for x in assignments if x["catalog"]]
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIsNone(assignments[2]["catalog"])


if __name__ == "__main__":
    unittest.main()
