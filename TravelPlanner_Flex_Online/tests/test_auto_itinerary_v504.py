import sqlite3
import unittest
from generador_viajes_v4 import generate


def rows(db, sql, params=()):
    cur = db.execute(sql, params)
    return [dict(x) for x in cur.fetchall()]


class AutomaticItinerary504Tests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        CREATE TABLE viajero(id_viajero INTEGER PRIMARY KEY AUTOINCREMENT,id_viaje INTEGER,nombre TEXT);
        CREATE TABLE itinerario(id_itinerario INTEGER PRIMARY KEY AUTOINCREMENT,id_viaje INTEGER,fecha TEXT,titulo TEXT,descripcion TEXT);
        CREATE TABLE plan_concepto(id_concepto INTEGER PRIMARY KEY AUTOINCREMENT,id_viaje INTEGER,fecha TEXT,tipo TEXT,nombre TEXT,hora TEXT,precio_unitario REAL,cantidad REAL,personas INTEGER,incluido INTEGER DEFAULT 0,automatico INTEGER DEFAULT 0,nota TEXT DEFAULT '');
        CREATE TABLE transporte(id_transporte INTEGER PRIMARY KEY AUTOINCREMENT,id_viaje INTEGER,tipo TEXT,origen TEXT,destino TEXT,fecha_hora_salida TEXT,fecha_hora_llegada TEXT,costo REAL,num_reservacion TEXT,proveedor TEXT,detalle_tarifa TEXT);
        CREATE TABLE plan_vinculo(id_vinculo INTEGER PRIMARY KEY AUTOINCREMENT,id_viaje INTEGER,id_concepto INTEGER,tipo TEXT,id_registro INTEGER);
        CREATE TABLE hospedaje(id_hospedaje INTEGER PRIMARY KEY AUTOINCREMENT,id_viaje INTEGER,nombre TEXT,direccion TEXT,fecha_entrada TEXT,fecha_salida TEXT,costo REAL,num_reservacion TEXT,estado TEXT,proveedor TEXT,detalle_tarifa TEXT);
        CREATE TABLE actividad(id_actividad INTEGER PRIMARY KEY AUTOINCREMENT,id_itinerario INTEGER,nombre TEXT,hora_inicio TEXT,duracion_min INTEGER,lugar TEXT,costo_estimado REAL,categoria TEXT,lugar_id TEXT,estado TEXT);
        ''')
        for day, date in enumerate(('2027-01-10', '2027-01-11'), 1):
            cur = self.db.execute('INSERT INTO itinerario(id_viaje,fecha,titulo,descripcion) VALUES (?,?,?,?)', (1, date, f'Día {day}', ''))
            for kind, price in (('desayuno', 100), ('comida', 180), ('cena', 140)):
                self.db.execute('INSERT INTO plan_concepto(id_viaje,fecha,tipo,nombre,hora,precio_unitario,cantidad,personas,automatico,nota) VALUES (?,?,?,?,?,?,?,?,?,?)',
                                (1, date, kind, kind.title(), '', price, 1, 2, 1, 'Referencia editable por persona.'))
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def params(self):
        return {'num_viajeros': 2, 'fecha_inicio': '2027-01-10', 'fecha_fin': '2027-01-11',
                'destino': 'Veracruz', 'municipio': 'Veracruz', 'origen': 'Xalapa',
                'origin_coords': (19.54, -96.93), 'medio': 'autobus', 'integrantes': []}

    def test_defaults_generate_all_selected_sections_and_google_place_ids(self):
        points = [
            {'id_lugar': 'p1', 'nombre': 'Museo', 'categoria': 'Cultura', 'etiquetas': ['museum'], 'lat': 19.2, 'lon': -96.1, 'precio_estimado': 50},
            {'id_lugar': 'p2', 'nombre': 'Parque', 'categoria': 'Naturaleza', 'etiquetas': ['park'], 'lat': 19.2, 'lon': -96.2, 'precio_estimado': 0},
        ]
        google_food = [
            {'id': 'ChIJ12345678901234567890', 'nombre': 'Café real', 'tipo': 'Café'},
            {'id': 'ChIJ09876543210987654321', 'nombre': 'Restaurante real', 'tipo': 'Restaurante'},
        ]
        google_hotels = [{'id': 'ChIJ11223344556677889900', 'nombre': 'Hotel real'}]
        result = generate(self.db, 1, self.params(), points, (19.2, -96.1), rows,
                          options={'incluir_transporte': True, 'incluir_hospedaje': True,
                                   'incluir_comidas': True, 'incluir_actividades': True,
                                   'fuente_restaurantes': 'google', 'preferencia_actividades': 'Todas'},
                          google_restaurants=google_food, google_hotels=google_hotels)
        meals = rows(self.db, "SELECT * FROM plan_concepto WHERE id_viaje=1 AND tipo IN ('desayuno','comida','cena')")
        self.assertEqual(len(meals), 6)
        self.assertTrue(all('Google Place ID:' in x['nota'] for x in meals))
        self.assertTrue(all(x['precio_unitario'] == 0 for x in meals))
        hotel = rows(self.db, 'SELECT * FROM hospedaje WHERE id_viaje=1')[0]
        self.assertEqual(hotel['costo'], 0)
        self.assertIn('Google Place ID:', hotel['direccion'])
        self.assertEqual(len(rows(self.db, 'SELECT * FROM transporte WHERE id_viaje=1')), 2)
        activities = rows(self.db, 'SELECT * FROM actividad')
        self.assertEqual(len(activities), 2)
        self.assertEqual(result['transportes'], 2)
        self.assertTrue(result['restaurantes_google'])

    def test_user_can_exclude_every_section_independently(self):
        result = generate(self.db, 1, self.params(), [], None, rows,
                          options={'incluir_transporte': False, 'incluir_hospedaje': False,
                                   'incluir_comidas': False, 'incluir_actividades': False})
        self.assertEqual(rows(self.db, 'SELECT * FROM transporte'), [])
        self.assertEqual(rows(self.db, 'SELECT * FROM hospedaje'), [])
        self.assertEqual(rows(self.db, 'SELECT * FROM actividad'), [])
        self.assertEqual(rows(self.db, "SELECT * FROM plan_concepto WHERE tipo IN ('desayuno','comida','cena')"), [])
        self.assertEqual(result['transportes'], 0)
        self.assertEqual(result['actividades'], 0)

    def test_google_unavailable_falls_back_to_local_restaurants_and_never_fakes_hotel_price(self):
        points = [{'id_lugar': 'r1', 'nombre': 'Fonda local', 'categoria': 'Gastronomía',
                   'etiquetas': ['restaurant'], 'fuente': 'OpenStreetMap'}]
        generate(self.db, 1, self.params(), points, None, rows,
                 options={'incluir_transporte': False, 'incluir_hospedaje': True,
                          'incluir_comidas': True, 'incluir_actividades': False,
                          'fuente_restaurantes': 'google'}, google_restaurants=[])
        meal = rows(self.db, "SELECT * FROM plan_concepto WHERE tipo='comida'")[0]
        self.assertIn('Fonda local', meal['nombre'])
        hotel = rows(self.db, 'SELECT * FROM hospedaje')[0]
        self.assertEqual(hotel['costo'], 0)
        self.assertIn('pendiente', hotel['detalle_tarifa'])

    def test_activity_preference_filters_generated_activities(self):
        points = [
            {'id_lugar': 'culture', 'nombre': 'Museo', 'categoria': 'Cultura', 'etiquetas': ['museum'], 'lat': 19.2, 'lon': -96.1},
            {'id_lugar': 'nature', 'nombre': 'Parque natural', 'categoria': 'Naturaleza', 'etiquetas': ['park'], 'lat': 19.2, 'lon': -96.2},
        ]
        generate(self.db, 1, self.params(), points, (19.2, -96.1), rows,
                 options={'incluir_transporte': False, 'incluir_hospedaje': False,
                          'incluir_comidas': False, 'incluir_actividades': True,
                          'preferencia_actividades': 'Naturaleza'})
        activities = rows(self.db, 'SELECT * FROM actividad')
        self.assertTrue(activities)
        self.assertTrue(all(x['categoria'] == 'Naturaleza' for x in activities))


if __name__ == '__main__':
    unittest.main()
