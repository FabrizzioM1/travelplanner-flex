import unittest
from cotizaciones_v43 import hotel_quote_amount, group_transport_total, provider_url, validate_hotel_occupancy

class ProviderQuoteTests(unittest.TestCase):
    def test_hotel_total_is_not_multiplied_by_adults_or_nights(self):
        # A provider quote already represents the exact dates, occupancy and room count.
        one_room = hotel_quote_amount(6400, 1)
        self.assertEqual(one_room['total'], 6400)
        self.assertEqual(one_room['per_room_for_stay'], 6400)
        two_rooms = hotel_quote_amount(11800, 2)
        self.assertEqual(two_rooms['total'], 11800)
        self.assertEqual(two_rooms['per_room_for_stay'], 5900)

    def test_transport_total_is_group_total_not_per_passenger(self):
        result = group_transport_total(15200, 4)
        self.assertEqual(result['total'], 15200)
        self.assertEqual(result['per_passenger_reference'], 3800)

    def test_only_https_provider_links(self):
        self.assertEqual(provider_url('https://www.ado.com.mx/home'), 'https://www.ado.com.mx/home')
        with self.assertRaises(ValueError):
            provider_url('http://example.com')

    def test_hotel_occupancy_uses_actual_adults_children_and_rooms(self):
        result=validate_hotel_occupancy(2,2,[5,9],4,1)
        self.assertEqual(result,{'adultos':2,'ninos':2,'edades_ninos':[5,9],'habitaciones':1})
        with self.assertRaises(ValueError):
            validate_hotel_occupancy(3,2,[5,9],4,1)
        with self.assertRaises(ValueError):
            validate_hotel_occupancy(2,1,[],4,1)

if __name__ == '__main__':
    unittest.main()

class QuoteSchemaMigrationTests(unittest.TestCase):
    def test_additive_columns_preserve_existing_tables(self):
        import ast, sqlite3
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        tree=ast.parse((root/'app.py').read_text(encoding='utf-8'))
        wanted={'SCHEMA','QUOTE_COLUMNS'}
        nodes=[]
        for node in tree.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in wanted for t in node.targets):
                nodes.append(node)
            elif isinstance(node,ast.FunctionDef) and node.name=='ensure_quote_columns':
                nodes.append(node)
        env={'DATABASE_URL':''}
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(root/'app.py'),'exec'),env)
        db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
        db.executescript(env['SCHEMA'])
        db.execute("INSERT INTO usuario(nombre,email,password_hash,creado) VALUES (?,?,?,?)",('A','a@b.test','x','2026-12-08'))
        env['ensure_quote_columns'](db)
        for table,columns in env['QUOTE_COLUMNS'].items():
            actual={r['name'] for r in db.execute(f'PRAGMA table_info({table})').fetchall()}
            self.assertTrue(set(columns).issubset(actual))
        self.assertEqual(db.execute('SELECT COUNT(*) FROM usuario').fetchone()[0],1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='hospedaje'").fetchone()[0],1)
        db.close()

class WeatherGeocodingTests(unittest.TestCase):
    def test_mexican_municipality_geocoding(self):
        import io, json
        from clima_v4 import geocode_location, forecast
        payload={'results':[{'name':'Tlalixcoyan','country_code':'MX','admin1':'Veracruz',
                             'latitude':18.8,'longitude':-96.06,'population':12000,'feature_code':'PPL'}]}
        def fake_fetch(*args,**kwargs): return io.BytesIO(json.dumps(payload).encode())
        result=geocode_location('Tlalixcoyan','Veracruz',fetch=fake_fetch)
        self.assertEqual(result['nombre'],'Tlalixcoyan')
        self.assertAlmostEqual(result['lat'],18.8)
        self.assertAlmostEqual(result['lon'],-96.06)

    def test_forecast_outside_16_day_window_is_not_fabricated(self):
        from datetime import date, timedelta
        from clima_v4 import forecast
        start=(date(2026,12,8)+timedelta(days=25)).isoformat()
        result=forecast(18.8,-96.06,start,start,'Tlalixcoyan',today=date(2026,12,8))
        self.assertIsNone(result['clima'])
        self.assertFalse(result['es_pronostico_real'])
        self.assertIn('16 días',result['nota'])
