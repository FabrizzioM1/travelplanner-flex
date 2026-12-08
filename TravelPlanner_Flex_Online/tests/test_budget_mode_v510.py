import unittest
from generador_viajes_v4 import recommend_transport_for_budget


class BudgetModeTests(unittest.TestCase):
    def estimate(self, budget, people=2, distance=1000):
        return recommend_transport_for_budget(
            budget=budget, distance_km=distance, people=people, nights=0,
            day_count=1, destination='Veracruz', include_hotel=False,
            include_meals=False, include_activities=False, meal_source='google',
            google_restaurants=[], points=[])

    def test_high_budget_can_recommend_plane(self):
        result = self.estimate(100000)
        self.assertEqual(result['modo_recomendado'], 'avion')
        self.assertTrue(result['dentro_presupuesto'])

    def test_medium_budget_recommends_bus_when_plane_does_not_fit(self):
        result = self.estimate(10000)
        self.assertEqual(result['modo_recomendado'], 'autobus')
        self.assertTrue(result['dentro_presupuesto'])

    def test_budget_that_only_fits_car_recommends_auto(self):
        result = self.estimate(5000, people=4)
        self.assertEqual(result['modo_recomendado'], 'auto')
        self.assertTrue(result['dentro_presupuesto'])

    def test_too_low_budget_returns_cheapest_and_warning_state(self):
        result = self.estimate(100)
        self.assertFalse(result['dentro_presupuesto'])
        self.assertTrue(result['estimacion_total'] > result['presupuesto_maximo'])

    def test_short_route_marks_airfare_unavailable(self):
        result = self.estimate(100000, distance=100)
        self.assertNotEqual(result['modo_recomendado'], 'avion')
        self.assertFalse(result['estimaciones_por_medio']['avion']['disponible'])

    def test_google_without_price_uses_budget_allowance_only(self):
        result = recommend_transport_for_budget(
            budget=100000, distance_km=1000, people=2, nights=0, day_count=1,
            destination='Veracruz', include_hotel=False, include_meals=True,
            include_activities=False, meal_source='google',
            google_restaurants=[{'id':'place-1','nombre':'Restaurante sin precio','tipo':'restaurant'}],
            points=[])
        self.assertTrue(any('asignación provisional' in x for x in result['advertencias']))
        self.assertEqual(result['base_por_categoria']['alimentacion'], 840.0)


if __name__ == '__main__':
    unittest.main()
