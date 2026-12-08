import json
import os
import sys
import unittest
import types

# El entorno de desarrollo de este parche puede no incluir Flask; el módulo
# solo necesita estos nombres al importarse. En Render se usa Flask real.
try:
    import flask  # noqa: F401
except ModuleNotFoundError:
    flask_stub = types.ModuleType('flask')
    flask_stub.jsonify = lambda *args, **kwargs: None
    flask_stub.request = types.SimpleNamespace()
    flask_stub.send_file = lambda *args, **kwargs: None
    sys.modules['flask'] = flask_stub

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT)

import generador_viajes_v4 as generator
import planificador_v3 as planner


class FakeCursor:
    def __init__(self, lastrowid=1, value=None):
        self.lastrowid = lastrowid
        self.value = value

    def fetchone(self):
        return self.value


class FakeDB:
    def __init__(self):
        self.calls = []
        self.counter = 0

    def execute(self, sql, params=()):
        self.counter += 1
        self.calls.append((sql, params))
        if 'COALESCE(SUM(monto),0)' in sql:
            return FakeCursor(self.counter, (0,))
        return FakeCursor(self.counter, None)


class BudgetEstimateTests(unittest.TestCase):
    def test_hotel_is_estimated_per_room_not_per_person(self):
        db = FakeDB()
        days = [
            {'id_itinerario': 1, 'fecha': '2026-12-10'},
            {'id_itinerario': 2, 'fecha': '2026-12-11'},
            {'id_itinerario': 3, 'fecha': '2026-12-12'},
        ]

        def rows_fn(_db, sql, params=()):
            if 'SELECT * FROM itinerario' in sql:
                return days
            return []

        p = {
            'num_viajeros': 4,
            'fecha_inicio': '2026-12-10',
            'fecha_fin': '2026-12-13',
            'destino': 'Veracruz',
            'municipio': 'Boca del Río',
            'origen': 'Xalapa',
            'origin_coords': (19.5438, -96.9102),
            'medio': 'avion',
            'integrantes': [],
        }
        generator.generate(
            db, 1, p, [], (19.1, -96.1), rows_fn,
            options={
                'incluir_transporte': False,
                'incluir_hospedaje': True,
                'incluir_comidas': False,
                'incluir_actividades': False,
            },
        )
        hotel = next(params for sql, params in db.calls if 'INSERT INTO hospedaje' in sql)
        self.assertEqual(hotel[5], 4050)  # 1 habitación x $1,350 x 3 noches
        self.assertEqual(hotel[10], 1)     # habitaciones
        self.assertEqual(hotel[11], 4)     # adultos
        detail = json.loads(hotel[9])
        self.assertEqual(detail['total_minimo'], 2550)
        self.assertEqual(detail['total_maximo'], 6600)

    def test_flight_range_is_not_fixed_900_per_passenger(self):
        low_mid_high, basis = generator._transport_range('avion', 1000)
        self.assertEqual(basis, 'por pasajero y trayecto')
        self.assertGreater(low_mid_high[1], 900)
        self.assertLess(low_mid_high[0], low_mid_high[1])
        self.assertLess(low_mid_high[1], low_mid_high[2])

    def test_short_air_route_is_not_given_fake_fare(self):
        values, basis = generator._transport_range('avion', 98)
        self.assertEqual(values, (0, 0, 0))
        self.assertIn('ruta corta', basis)

    def test_google_restaurant_price_uses_returned_mxn_range(self):
        self.assertEqual(
            generator._google_price_range({
                'price_range': {'min': 200, 'max': 300, 'currency': 'MXN'}
            }),
            (200.0, 300.0),
        )
        self.assertIsNone(generator._google_price_range({
            'price_range': {'min': 200, 'max': 300, 'currency': 'USD'}
        }))

    def test_budget_scenarios_use_hotel_and_transport_ranges(self):
        db = FakeDB()
        trip_info = {
            'id_viaje': 1,
            'fecha_inicio': '2026-12-10',
            'fecha_fin': '2026-12-13',
            'num_viajeros': 4,
            'origen': 'Xalapa',
            'destino': 'Veracruz',
        }
        hotel_detail = {
            'tipo': 'estimacion', 'total_minimo': 2550,
            'total_estimado': 4050, 'total_maximo': 6600,
        }
        transport_detail = {
            'tipo': 'estimacion', 'total_minimo': 5200,
            'total_estimado': 8800, 'total_maximo': 12000,
        }
        days = [
            {'id_itinerario': 1, 'fecha': '2026-12-10', 'titulo': 'Día 1'},
            {'id_itinerario': 2, 'fecha': '2026-12-11', 'titulo': 'Día 2'},
            {'id_itinerario': 3, 'fecha': '2026-12-12', 'titulo': 'Día 3'},
        ]
        hotels = [{
            'id_hospedaje': 1, 'fecha_entrada': '2026-12-10',
            'fecha_salida': '2026-12-13', 'costo': 4050,
            'detalle_tarifa': json.dumps(hotel_detail),
        }]
        transports = [
            {'id_transporte': 1, 'fecha_hora_salida': '2026-12-10T07:00',
             'costo': 8800, 'detalle_tarifa': json.dumps(transport_detail),
             'origen': 'Xalapa', 'destino': 'Veracruz'},
            {'id_transporte': 2, 'fecha_hora_salida': '2026-12-13T19:00',
             'costo': 8800, 'detalle_tarifa': json.dumps(transport_detail),
             'origen': 'Veracruz', 'destino': 'Xalapa'},
        ]

        def rows_fn(_db, sql, params=()):
            if 'FROM plan_configuracion WHERE' in sql:
                return [{'id_viaje': 1, 'pagadores': 4, 'reserva_pct': 15}]
            if 'SELECT * FROM plan_concepto' in sql:
                return []
            if 'SELECT * FROM itinerario' in sql:
                return days
            if 'SELECT * FROM hospedaje' in sql:
                return hotels
            if 'SELECT * FROM transporte' in sql:
                return transports
            if 'FROM actividad a JOIN itinerario' in sql:
                return []
            if 'SELECT * FROM plan_vinculo' in sql:
                return []
            if 'SELECT id_viajero,nombre FROM viajero' in sql:
                return []
            if 'SELECT id_viajero FROM plan_aportante' in sql:
                return []
            return []

        result = planner.calculated_plan(db, trip_info, rows_fn)
        self.assertLess(result['escenarios']['minimo'], result['subtotal'])
        self.assertGreater(result['escenarios']['maximo'], result['subtotal'])
        self.assertEqual(result['subtotal'], 21650)


if __name__ == '__main__':
    unittest.main()
