"""TravelPlanner Flex Online.
Python + Flask + PostgreSQL (Neon) / SQLite (local development).
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import html
import unicodedata
import time
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlparse

from catalogo_mexico import DESTINOS_NACIONALES, NATIONAL_PLACES, PHOTO_PLACEHOLDER
from catalogo_ampliado import EXPANDED_PLACES
from experiencias_veracruz import EXPERIENCIAS_VERACRUZ, EXPERIENCE_PLACES, PERMISOS, DIR_CONAPESCA
from municipios_veracruz import (
    MUNICIPIOS as VERACRUZ_MUNICIPIOS, CATEGORIAS as MUNICIPAL_CATEGORIAS,
    INTERESES as MUNICIPAL_INTERESES, overpass_query, nearby_query,
    extract_osm, score as puntuar_osm, norm as normalizar_mun, OSM_URL
)
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import quote

from municipios_recomendados import (
    MUNICIPIOS_CON_COBERTURA, ACTIVIDADES_CON_COBERTURA,
    PREFERENCIAS_NATURALEZA, SITIOS_CATEMACO, FOTOS_CATEMACO,
    lugares_para_sembrar, recomendar
)

from municipios_mexico import STATES, ACTIVITIES, get_municipalities, valid_name, poi_query, parse_points, matches
from municipios_mexico import municipal_ideas, canonical_municipality
from catalogo_municipal_v41 import local_municipal_points
from importar_sic_v42 import download as download_sic
from clima_v4 import forecast, geocode_location
from cotizaciones_v43 import hotel_quote_amount, group_transport_total, provider_url, validate_hotel_occupancy
from generador_viajes_v4 import generate, resolve_origin_coordinates, recommend_transport_for_budget
from flask import Flask, g, jsonify, request, send_from_directory, session
from planificador_v3 import create_plan_schema, ensure_trip_plan, reconcile_trip_plan, cancel_trip_participant, set_ticket_link, register_planner, calculated_plan
from restaurantes_v31 import register_restaurants
from google_places_v50 import register_google_places, search_places_for_itinerary, PlacesProviderError
from municipios_destacados_v32 import filas_para_catalogo, recomendaciones as recomendar_destacados
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # SQLite local can still run if psycopg is not installed.
    psycopg = None
    dict_row = None

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / 'static'
DB_PATH = Path(os.environ.get('TRAVELPLANNER_DB', str(ROOT / 'data' / 'travelplanner.sqlite3')))
DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()
IS_RENDER = bool(os.environ.get('RENDER') or os.environ.get('RENDER_SERVICE_ID'))
IS_HOSTED = IS_RENDER or os.environ.get('TRAVELPLANNER_HOSTED') == '1'
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = 'postgresql://' + DATABASE_URL[len('postgres://'):]
# Neon exige TLS; si la URL no incluye sslmode, se agrega explícitamente.
if DATABASE_URL and 'sslmode=' not in DATABASE_URL:
    DATABASE_URL += ('&' if '?' in DATABASE_URL else '?') + 'sslmode=require'
# Cobertura nacional: las 32 entidades federativas. Coordenadas de referencia.
DESTINOS = DESTINOS_NACIONALES

# Fotografías específicas seleccionadas y atribuidas manualmente.
# No se altera la base de datos ni se confunden sitios homónimos (e.g. Mercado Hidalgo
# de Guanajuato vs. Mercado Hidalgo de Veracruz). Para completar más lugares, agregar
# solo fotos verificadas con su página y licencia reales.
CURATED_GALLERIES = {'ex21_faed889549380': [{'imagen': 'https://upload.wikimedia.org/wikipedia/commons/0/03/Mercado_rotonda_en_Xalapa.jpg', 'credito': 'Koffermejia', 'licencia': 'CC BY-SA 4.0', 'fuente': 'https://commons.wikimedia.org/wiki/File:Mercado_rotonda_en_Xalapa.jpg', 'tipo': 'lugar'}], 'ex21_bb479626fb840': [{'imagen': 'https://upload.wikimedia.org/wikipedia/commons/0/0f/Malec%C3%B3n_Boca_del_R%C3%ADo.jpg', 'credito': 'Skavania', 'licencia': 'CC BY 4.0', 'fuente': 'https://commons.wikimedia.org/wiki/File:Malec%C3%B3n_Boca_del_R%C3%ADo.jpg', 'tipo': 'lugar'}, {'imagen': 'https://upload.wikimedia.org/wikipedia/commons/a/ac/Municipio_de_Veracruz_vac%C3%ADo_por_cuarentena.jpg', 'credito': 'YanpolGG', 'licencia': 'CC BY-SA 4.0', 'fuente': 'https://commons.wikimedia.org/wiki/File:Municipio_de_Veracruz_vac%C3%ADo_por_cuarentena.jpg', 'tipo': 'lugar'}, {'imagen': 'https://upload.wikimedia.org/wikipedia/commons/5/52/Monumento_de_La_Sirena%2C_Boca_del_R%C3%ADo%2C_Veracruz.jpg', 'credito': 'Skavania', 'licencia': 'CC BY 4.0', 'fuente': 'https://commons.wikimedia.org/wiki/File:Monumento_de_La_Sirena,_Boca_del_R%C3%ADo,_Veracruz.jpg', 'tipo': 'lugar'}]}

# Solo imágenes identificadas para su recinto; quedan con créditos de Wikimedia.
CURATED_GALLERIES.update(FOTOS_CATEMACO)

def curated_first(place_id):
    pics = CURATED_GALLERIES.get(str(place_id), [])
    return dict(pics[0]) if pics else None

# Fotografías reales seleccionadas manualmente de Wikimedia Commons.
# Se conserva el enlace a la ficha original y la licencia junto a cada foto.
PLACES = [
 ('oax_culturas','Oaxaca','Museo de las Culturas de Oaxaca','Cultura','Museo;Historia;Bajo techo',17.0660,-96.7212,
  'https://upload.wikimedia.org/wikipedia/commons/9/98/Museo_de_las_Culturas_de_Oaxaca.jpg',100,100,1,
  'Recinto cultural instalado en el exconvento de Santo Domingo. La fotografía muestra el entorno del museo.',
  'EdsonCid','CC BY-SA 3.0','https://commons.wikimedia.org/wiki/File:Museo_de_las_Culturas_de_Oaxaca.jpg'),
 ('oax_textil','Oaxaca','Museo Textil de Oaxaca','Cultura','Museo;Artesanía;Bajo techo',17.0597,-96.7231,
  'https://upload.wikimedia.org/wikipedia/commons/b/b2/Museo_Textil_de_Oaxaca_%28MTO%29.jpg',0,75,1,
  'Espacio cultural dedicado a los textiles, técnicas y tradiciones de Oaxaca, México y otras regiones.',
  'ArribalaLuna','CC BY-SA 4.0','https://commons.wikimedia.org/wiki/File:Museo_Textil_de_Oaxaca_(MTO).jpg'),
 ('oax_hierve','Oaxaca','Hierve el Agua','Naturaleza','Mirador;Exterior;Excursión',16.8643,-96.2753,
  'https://upload.wikimedia.org/wikipedia/commons/7/76/Hierve_el_agua%2C_Oaxaca.jpg',280,180,0,
  'Paisaje natural de formaciones minerales y pozas; requiere desplazamiento fuera de la ciudad de Oaxaca.',
  'JishaBP','CC BY-SA 4.0','https://commons.wikimedia.org/wiki/File:Hierve_el_agua,_Oaxaca.jpg'),
 ('oax_mercado','Oaxaca','Mercado 20 de Noviembre','Gastronomía','Comida;Mercado;Bajo techo',17.0586,-96.7264,
  'https://upload.wikimedia.org/wikipedia/commons/8/88/Mercado_a_20_Noviembre%2C_Oaxaca.jpg',220,75,1,
  'Mercado tradicional conocido por su oferta gastronómica y el pasillo de carnes asadas.',
  'Dan Nevill','CC BY 2.0','https://commons.wikimedia.org/wiki/File:Mercado_a_20_Noviembre,_Oaxaca.jpg'),
 ('oax_monte','Oaxaca','Monte Albán','Historia','Arqueología;Exterior;Excursión',17.0432,-96.7671,
  'https://upload.wikimedia.org/wikipedia/commons/thumb/6/6e/Monte_Alb%C3%A1n_en_Oaxaca.jpg/960px-Monte_Alb%C3%A1n_en_Oaxaca.jpg',160,150,0,
  'Zona arqueológica zapoteca ubicada en los Valles Centrales de Oaxaca; visita principalmente al aire libre.',
  'Minkyroa','CC BY 4.0','https://commons.wikimedia.org/wiki/File:Monte_Alb%C3%A1n_en_Oaxaca.jpg'),
 ('oax_jardin','Oaxaca','Jardín Etnobotánico de Oaxaca','Naturaleza','Jardín;Exterior;Cultura',17.0663,-96.7215,
  'https://upload.wikimedia.org/wikipedia/commons/1/18/Jard%C3%ADn_Etnobot%C3%A1nico_%28Oaxaca%2C_Oaxaca%29.jpg',120,90,0,
  'Jardín con especies vegetales nativas y colecciones botánicas vinculadas con la región.',
  'A1437053','CC BY-SA 3.0','https://commons.wikimedia.org/wiki/File:Jard%C3%ADn_Etnobot%C3%A1nico_(Oaxaca,_Oaxaca).jpg'),
 ('ver_ulua','Veracruz','San Juan de Ulúa','Historia','Fortaleza;Exterior;Historia',19.2089,-96.1353,
  'https://upload.wikimedia.org/wikipedia/commons/d/d8/Fuerte_San_Juan_de_Ul%C3%BAa.jpg',120,120,0,
  'Fortaleza histórica junto al puerto de Veracruz; verifica disponibilidad y horarios antes de visitar.',
  'Yobahi','CC BY-SA 4.0','https://commons.wikimedia.org/wiki/File:Fuerte_San_Juan_de_Ul%C3%BAa.jpg'),
 ('ver_naval','Veracruz','Museo Naval México','Cultura','Museo;Historia;Bajo techo',19.1989,-96.1358,
  'https://upload.wikimedia.org/wikipedia/commons/7/7a/Museo_Naval_M%C3%A9xico_04.jpg',100,90,1,
  'Museo dedicado a la historia marítima y naval de México, ubicado en el centro de Veracruz.',
  'WendyAvilesR','CC BY-SA 4.0','https://commons.wikimedia.org/wiki/File:Museo_Naval_M%C3%A9xico_04.jpg'),
 ('ver_malecon','Veracruz','Malecón de Veracruz','Paseo','Paseo;Exterior;Mar',19.2031,-96.1324,
  'https://upload.wikimedia.org/wikipedia/commons/c/c4/Malec%C3%B3n_de_Veracruz.jpg',0,90,0,
  'Paseo público junto al puerto y la costa; ideal para caminar y contemplar la actividad portuaria.',
  'Koffermejia','CC BY-SA 4.0','https://commons.wikimedia.org/wiki/File:Malec%C3%B3n_de_Veracruz.jpg'),
 ('ver_acuario','Veracruz','Acuario de Veracruz','Naturaleza','Acuario;Bajo techo;Familia',19.1892,-96.1230,
  'https://upload.wikimedia.org/wikipedia/commons/6/63/Nuevo_Acuarium_de_Veracruz.jpg',230,120,1,
  'Acuario del puerto de Veracruz. La foto muestra el acceso remodelado en 2024.',
  'Skavania','CC BY 4.0','https://commons.wikimedia.org/wiki/File:Nuevo_Acuarium_de_Veracruz.jpg'),
 ('pue_amparo','Puebla','Museo Amparo','Cultura','Museo;Arte;Bajo techo',19.0389,-98.1981,
  'https://upload.wikimedia.org/wikipedia/commons/5/57/Vista_del_Museo_Amparo_Puebla_M%C3%A9xico.JPG',100,90,1,
  'Museo con colecciones de arte prehispánico, virreinal y contemporáneo en el centro de Puebla.',
  'ALVivaldi','CC BY-SA 4.0','https://commons.wikimedia.org/wiki/File:Vista_del_Museo_Amparo_Puebla_M%C3%A9xico.JPG'),
 ('pue_biblio','Puebla','Biblioteca Palafoxiana','Historia','Biblioteca;Cultura;Bajo techo',19.0422,-98.1980,
  'https://upload.wikimedia.org/wikipedia/commons/c/cc/Biblioteca_Palafoxiana_de_Puebla.jpg',60,65,1,
  'Biblioteca histórica fundada en 1646, reconocida por su colección y mobiliario antiguo.',
  'ProtoplasmaKid','CC BY-SA 4.0','https://commons.wikimedia.org/wiki/File:Biblioteca_Palafoxiana_de_Puebla.jpg'),
]

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS usuario (
 id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
 nombre TEXT NOT NULL, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS viaje (
 id_viaje INTEGER PRIMARY KEY AUTOINCREMENT,
 id_usuario INTEGER NOT NULL REFERENCES usuario(id_usuario) ON DELETE CASCADE,
 nombre TEXT NOT NULL CHECK(length(trim(nombre)) > 0), destino TEXT NOT NULL,
 fecha_inicio TEXT NOT NULL, fecha_fin TEXT NOT NULL,
 num_viajeros INTEGER NOT NULL DEFAULT 1 CHECK(num_viajeros BETWEEN 1 AND 100),
 notas TEXT DEFAULT '', CHECK (fecha_fin >= fecha_inicio)
);
CREATE TABLE IF NOT EXISTS hospedaje (
 id_hospedaje INTEGER PRIMARY KEY AUTOINCREMENT,
 id_viaje INTEGER NOT NULL REFERENCES viaje(id_viaje) ON DELETE CASCADE,
 nombre TEXT NOT NULL, direccion TEXT DEFAULT '', fecha_entrada TEXT NOT NULL,
 fecha_salida TEXT NOT NULL, costo REAL NOT NULL DEFAULT 0 CHECK(costo>=0),
 num_reservacion TEXT DEFAULT '', estado TEXT NOT NULL DEFAULT 'pendiente'
 CHECK(estado IN ('pendiente','reservado','pagado')),
 CHECK(fecha_salida > fecha_entrada)
);
CREATE TABLE IF NOT EXISTS transporte (
 id_transporte INTEGER PRIMARY KEY AUTOINCREMENT,
 id_viaje INTEGER NOT NULL REFERENCES viaje(id_viaje) ON DELETE CASCADE,
 tipo TEXT NOT NULL CHECK(tipo IN ('avion','autobus','auto','tren','otro')),
 origen TEXT NOT NULL, destino TEXT NOT NULL, fecha_hora_salida TEXT NOT NULL,
 fecha_hora_llegada TEXT DEFAULT '', costo REAL NOT NULL DEFAULT 0 CHECK(costo>=0),
 num_reservacion TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS itinerario (
 id_itinerario INTEGER PRIMARY KEY AUTOINCREMENT,
 id_viaje INTEGER NOT NULL REFERENCES viaje(id_viaje) ON DELETE CASCADE,
 fecha TEXT NOT NULL, titulo TEXT DEFAULT '', descripcion TEXT DEFAULT '', UNIQUE(id_viaje,fecha)
);
CREATE TABLE IF NOT EXISTS actividad (
 id_actividad INTEGER PRIMARY KEY AUTOINCREMENT,
 id_itinerario INTEGER NOT NULL REFERENCES itinerario(id_itinerario) ON DELETE CASCADE,
 nombre TEXT NOT NULL, hora_inicio TEXT NOT NULL,
 duracion_min INTEGER NOT NULL DEFAULT 90 CHECK(duracion_min>0),
 lugar TEXT DEFAULT '', costo_estimado REAL NOT NULL DEFAULT 0 CHECK(costo_estimado>=0),
 categoria TEXT NOT NULL DEFAULT 'Cultura', lugar_id TEXT DEFAULT '',
 estado TEXT NOT NULL DEFAULT 'planeada' CHECK(estado IN ('planeada','realizada','cancelada'))
);
CREATE TABLE IF NOT EXISTS presupuesto (
 id_presupuesto INTEGER PRIMARY KEY AUTOINCREMENT,
 id_viaje INTEGER NOT NULL UNIQUE REFERENCES viaje(id_viaje) ON DELETE CASCADE,
 monto_total REAL NOT NULL CHECK(monto_total>=0), moneda TEXT NOT NULL DEFAULT 'MXN'
);
CREATE TABLE IF NOT EXISTS presupuesto_categoria (
 id_pc INTEGER PRIMARY KEY AUTOINCREMENT,
 id_presupuesto INTEGER NOT NULL REFERENCES presupuesto(id_presupuesto) ON DELETE CASCADE,
 categoria TEXT NOT NULL, monto REAL NOT NULL CHECK(monto>=0), UNIQUE(id_presupuesto,categoria)
);
CREATE TABLE IF NOT EXISTS viajero (
 id_viajero INTEGER PRIMARY KEY AUTOINCREMENT,
 id_viaje INTEGER NOT NULL REFERENCES viaje(id_viaje) ON DELETE CASCADE, nombre TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gasto (
 id_gasto INTEGER PRIMARY KEY AUTOINCREMENT,
 id_viaje INTEGER NOT NULL REFERENCES viaje(id_viaje) ON DELETE CASCADE,
 concepto TEXT NOT NULL, monto REAL NOT NULL CHECK(monto>=0), moneda TEXT NOT NULL DEFAULT 'MXN',
 fecha TEXT NOT NULL, categoria TEXT NOT NULL, metodo_pago TEXT DEFAULT 'Efectivo',
 id_pagador INTEGER REFERENCES viajero(id_viajero) ON DELETE SET NULL,
 compartido INTEGER NOT NULL DEFAULT 0 CHECK(compartido IN (0,1))
);
CREATE TABLE IF NOT EXISTS lugar (
 id_lugar TEXT PRIMARY KEY, ciudad TEXT NOT NULL, nombre TEXT NOT NULL, categoria TEXT NOT NULL,
 etiquetas TEXT NOT NULL, lat REAL, lon REAL, imagen TEXT NOT NULL, precio_estimado REAL NOT NULL,
 duracion_min INTEGER NOT NULL, interior INTEGER NOT NULL, descripcion TEXT NOT NULL,
 credito TEXT NOT NULL DEFAULT '', licencia TEXT NOT NULL DEFAULT '', fuente TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS preferencia (
 id_preferencia INTEGER PRIMARY KEY AUTOINCREMENT,
 id_viaje INTEGER NOT NULL REFERENCES viaje(id_viaje) ON DELETE CASCADE,
 categoria TEXT NOT NULL, UNIQUE(id_viaje,categoria)
);
CREATE TABLE IF NOT EXISTS voto (
 id_voto INTEGER PRIMARY KEY AUTOINCREMENT,
 id_viajero INTEGER NOT NULL REFERENCES viajero(id_viajero) ON DELETE CASCADE,
 id_lugar TEXT NOT NULL REFERENCES lugar(id_lugar), decision INTEGER NOT NULL CHECK(decision IN (-1,1)),
 UNIQUE(id_viajero,id_lugar)
);
CREATE TABLE IF NOT EXISTS alternativa_actividad (
 id_alternativa INTEGER PRIMARY KEY AUTOINCREMENT,
 id_actividad INTEGER NOT NULL REFERENCES actividad(id_actividad) ON DELETE CASCADE,
 id_lugar TEXT NOT NULL REFERENCES lugar(id_lugar), motivo TEXT NOT NULL,
 fecha_propuesta TEXT NOT NULL, aplicada INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS escenario_viaje (
 id_escenario INTEGER PRIMARY KEY AUTOINCREMENT,
 id_viaje INTEGER NOT NULL REFERENCES viaje(id_viaje) ON DELETE CASCADE,
 descripcion TEXT NOT NULL, impacto_estimado REAL NOT NULL DEFAULT 0, creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS galeria_lugar (
 id_lugar TEXT NOT NULL REFERENCES lugar(id_lugar) ON DELETE CASCADE,
 posicion INTEGER NOT NULL CHECK(posicion BETWEEN 1 AND 3),
 imagen TEXT NOT NULL,
 credito TEXT NOT NULL DEFAULT '',
 licencia TEXT NOT NULL DEFAULT '',
 fuente TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(id_lugar,posicion)
);
CREATE INDEX IF NOT EXISTS ix_viaje_usuario ON viaje(id_usuario);
CREATE INDEX IF NOT EXISTS ix_itinerario_viaje_fecha ON itinerario(id_viaje,fecha);
"""
SCHEMA_PG = re.sub(r'\bREAL\b', 'DOUBLE PRECISION', SCHEMA.replace('PRAGMA foreign_keys=ON;', '')
             .replace('INTEGER PRIMARY KEY AUTOINCREMENT', 'INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY'))

PK_MAP = {
 'usuario':'id_usuario','viaje':'id_viaje','hospedaje':'id_hospedaje','transporte':'id_transporte',
 'itinerario':'id_itinerario','actividad':'id_actividad','presupuesto':'id_presupuesto',
 'presupuesto_categoria':'id_pc','viajero':'id_viajero','gasto':'id_gasto','preferencia':'id_preferencia',
 'plan_concepto':'id_concepto','plan_vinculo':'id_vinculo','voto':'id_voto','alternativa_actividad':'id_alternativa','escenario_viaje':'id_escenario'
}

ENTITY = {
 "hospedaje": ("hospedaje", "id_hospedaje", ["id_viaje","nombre","direccion","fecha_entrada","fecha_salida","costo","num_reservacion","estado","proveedor","url_proveedor","habitaciones","adultos","precio_por_habitacion","moneda","cotizado_en","oferta_id","detalle_tarifa"]),
 "transporte": ("transporte", "id_transporte", ["id_viaje","tipo","origen","destino","fecha_hora_salida","fecha_hora_llegada","costo","num_reservacion","proveedor","url_proveedor","moneda","cotizado_en","oferta_id","detalle_tarifa"]),
 "itinerario": ("itinerario", "id_itinerario", ["id_viaje","fecha","titulo","descripcion"]),
 "actividad": ("actividad", "id_actividad", ["id_itinerario","nombre","hora_inicio","duracion_min","lugar","costo_estimado","categoria","lugar_id","estado"]),
 "gasto": ("gasto", "id_gasto", ["id_viaje","concepto","monto","moneda","fecha","categoria","metodo_pago","id_pagador","compartido"]),
 "viajero": ("viajero", "id_viajero", ["id_viaje","nombre"]),
 "preferencia": ("preferencia", "id_preferencia", ["id_viaje","categoria"]),
 "presupuesto_categoria": ("presupuesto_categoria", "id_pc", ["id_presupuesto","categoria","monto"]),
}

class HybridRow(dict):
    """Fila compatible con row['campo'] y row[0], como sqlite3.Row."""
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)

class CursorProxy:
    def __init__(self, cursor, lastrowid=None): self.cursor=cursor; self.lastrowid=lastrowid
    def fetchone(self):
        item=self.cursor.fetchone()
        return HybridRow(item) if item is not None and isinstance(item, dict) else item
    def fetchall(self):
        items=self.cursor.fetchall()
        return [HybridRow(item) if isinstance(item, dict) else item for item in items]
    @property
    def rowcount(self): return self.cursor.rowcount

class PostgresCompat:
    """Adaptador pequeño para conservar las consultas parametrizadas del prototipo SQLite."""
    def __init__(self, conn): self.conn=conn
    def execute(self, sql, params=()):
        sql=sql.replace('INSERT OR IGNORE INTO','INSERT INTO').replace('?', '%s')
        if sql.lstrip().upper().startswith('PRAGMA'):
            return CursorProxy(self.conn.execute('SELECT 1'))
        lastrowid=None
        if sql.lstrip().upper().startswith('INSERT') and 'RETURNING' not in sql.upper():
            match=re.search(r'INSERT\s+INTO\s+([a-z_]+)', sql, re.I)
            table=match.group(1).lower() if match else None
            if table in PK_MAP and 'DO NOTHING' not in sql.upper():
                pk=PK_MAP[table]
                sql += f' RETURNING {pk}'
                cur=self.conn.execute(sql, params)
                returned=cur.fetchone()
                lastrowid=returned[pk] if returned else None
                return CursorProxy(cur,lastrowid)
        cur=self.conn.execute(sql, params)
        return CursorProxy(cur,lastrowid)
    def executemany(self, sql, seq):
        ignore='INSERT OR IGNORE INTO' in sql.upper()
        sql=sql.replace('INSERT OR IGNORE INTO','INSERT INTO').replace('?', '%s')
        if ignore and 'ON CONFLICT' not in sql.upper(): sql += ' ON CONFLICT DO NOTHING'
        cur=self.conn.cursor(); cur.executemany(sql, list(seq)); return CursorProxy(cur)
    def executescript(self, script):
        for statement in script.split(';'):
            statement=statement.strip()
            if statement: self.execute(statement)
    def __getattr__(self,name): return getattr(self.conn,name)

class UserError(Exception):
    def __init__(self, msg, status=400): super().__init__(msg); self.status=status

@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DATABASE_URL:
        if psycopg is None: raise RuntimeError('Instala psycopg[binary] para usar PostgreSQL.')
        raw = psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=12)
        db = PostgresCompat(raw)
    else:
        raw = sqlite3.connect(DB_PATH, timeout=12)
        raw.row_factory = sqlite3.Row
        raw.execute('PRAGMA foreign_keys=ON')
        db = raw
    try:
        yield db
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()

def now(): return dt.datetime.now().isoformat(timespec="seconds")
def _plain_record(record):
    return {k: (float(v) if isinstance(v, Decimal) else v) for k, v in dict(record).items()}
def rows(db, sql, params=()):
    # psycopg 3 devuelve un CursorProxy que expone fetchall(), pero no es iterable.
    # SQLite y PostgreSQL ofrecen fetchall(), por lo que usamos la misma interfaz.
    cursor = db.execute(sql, params)
    return [_plain_record(item) for item in cursor.fetchall()]
def row(db,sql,params=()):
    r=db.execute(sql,params).fetchone();return _plain_record(r) if r else None

QUOTE_COLUMNS = {
    'hospedaje': {
        'proveedor': "TEXT NOT NULL DEFAULT ''",
        'url_proveedor': "TEXT NOT NULL DEFAULT ''",
        'habitaciones': 'INTEGER NOT NULL DEFAULT 1',
        'adultos': 'INTEGER NOT NULL DEFAULT 1',
        'precio_por_habitacion': 'DOUBLE PRECISION NOT NULL DEFAULT 0' if DATABASE_URL else 'REAL NOT NULL DEFAULT 0',
        'moneda': "TEXT NOT NULL DEFAULT 'MXN'",
        'cotizado_en': "TEXT NOT NULL DEFAULT ''",
        'oferta_id': "TEXT NOT NULL DEFAULT ''",
        'detalle_tarifa': "TEXT NOT NULL DEFAULT ''",
    },
    'transporte': {
        'proveedor': "TEXT NOT NULL DEFAULT ''",
        'url_proveedor': "TEXT NOT NULL DEFAULT ''",
        'moneda': "TEXT NOT NULL DEFAULT 'MXN'",
        'cotizado_en': "TEXT NOT NULL DEFAULT ''",
        'oferta_id': "TEXT NOT NULL DEFAULT ''",
        'detalle_tarifa': "TEXT NOT NULL DEFAULT ''",
    },
}

def ensure_quote_columns(db):
    """Add quote metadata to existing lodging/transport tables; no new entities."""
    for table, columns in QUOTE_COLUMNS.items():
        if DATABASE_URL:
            for name, definition in columns.items():
                db.execute(f'ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {definition}')
        else:
            existing = {r['name'] for r in db.execute(f'PRAGMA table_info({table})').fetchall()}
            for name, definition in columns.items():
                if name not in existing:
                    db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript(SCHEMA_PG if DATABASE_URL else SCHEMA)
        # Siembra incremental en Neon (una sola operación por lote). No sobrescribe
        # nombres, costos, fotografías ni otros datos de lugares ya guardados.
        known_ids = {x['id_lugar'] for x in rows(db, 'SELECT id_lugar FROM lugar')}
        pending = []
        for place in list(PLACES) + list(NATIONAL_PLACES) + list(EXPANDED_PLACES) + list(EXPERIENCE_PLACES) + lugares_para_sembrar(PHOTO_PLACEHOLDER) + filas_para_catalogo(PHOTO_PLACEHOLDER):
            item = list(place)
            if item[0] in known_ids:
                continue
            local_photo = STATIC / 'img' / 'real' / f"{item[0]}.jpg"
            if local_photo.is_file():
                item[7] = f"/static/img/real/{item[0]}.jpg"
            else:
                item[7] = item[7] or PHOTO_PLACEHOLDER
            pending.append(tuple(item))
            known_ids.add(item[0])
        if pending:
            db.executemany(
                "INSERT INTO lugar (id_lugar,ciudad,nombre,categoria,etiquetas,lat,lon,imagen,precio_estimado,duracion_min,interior,descripcion,credito,licencia,fuente) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id_lugar) DO NOTHING",
                pending,
            )
        # Nueva tabla aditiva: no altera usuarios, viajes ni tablas antiguas.
        db.execute("""CREATE TABLE IF NOT EXISTS cache_consulta_municipio (
            clave TEXT PRIMARY KEY, payload TEXT NOT NULL, actualizado TEXT NOT NULL
        )""")
        create_plan_schema(db)
        ensure_quote_columns(db)


def _plain_commons(value):
    value = html.unescape(str(value or ''))
    value = re.sub(r'<[^>]*>', ' ', value)
    return re.sub(r'\s+', ' ', value).strip()


def commons_photo_for_place(db, place_id):
    '''Busca una fotografía real en Wikimedia Commons y guarda atribución/licencia.

    Se ejecuta solo cuando el usuario abre el catálogo de un lugar sin foto; la
    respuesta y sus metadatos quedan guardados en PostgreSQL para no repetir la
    consulta en cada visita. Si Commons no responde, se conserva el placeholder.
    '''
    place = row(db, 'SELECT * FROM lugar WHERE id_lugar=?', (place_id,))
    if not place:
        raise UserError('Lugar no encontrado.', 404)
    verified = curated_first(place_id)
    if verified:
        return {**verified, 'encontrada': True}
    current = place.get('imagen') or ''
    if current and current != PHOTO_PLACEHOLDER and not current.endswith('photo-placeholder.svg'):
        return {'imagen': current, 'credito': place.get('credito') or '',
                'licencia': place.get('licencia') or '', 'fuente': place.get('fuente') or '', 'encontrada': True}
    query = f'filetype:bitmap "{place["nombre"]}" {place["ciudad"]} Mexico'
    params = {
        'action': 'query', 'generator': 'search', 'gsrsearch': query,
        'gsrnamespace': 6, 'gsrlimit': 6, 'prop': 'imageinfo',
        'iiprop': 'url|extmetadata', 'iiurlwidth': 960,
        'iiextmetadatafilter': 'Artist|Credit|LicenseShortName|UsageTerms',
        'format': 'json', 'formatversion': 2,
    }
    uri = 'https://commons.wikimedia.org/w/api.php?' + urlencode(params)
    try:
        req = Request(uri, headers={'User-Agent': 'TravelPlannerFlex/2.2 (https://travelplanner-flex.onrender.com; educational project)'})
        with urlopen(req, timeout=7) as response:
            payload = json.load(response)
        pages = (payload.get('query') or {}).get('pages') or []
        if isinstance(pages, dict):
            pages = list(pages.values())
        pages.sort(key=lambda x: (0 if place['nombre'].lower() in x.get('title', '').lower() else 1, x.get('title', '')))
        selected = None
        for page in pages:
            infos = page.get('imageinfo') or []
            if not infos:
                continue
            info = infos[0]
            image_url = info.get('thumburl') or info.get('url')
            if image_url and image_url.lower().split('?')[0].endswith(('.jpg', '.jpeg', '.png', '.webp')):
                selected = (page, info, image_url)
                break
        if not selected:
            return {'imagen': PHOTO_PLACEHOLDER, 'credito': '', 'licencia': '', 'fuente': '', 'encontrada': False}
        page, info, image_url = selected
        meta = info.get('extmetadata') or {}
        artist = _plain_commons((meta.get('Artist') or {}).get('value') or (meta.get('Credit') or {}).get('value'))
        license_name = _plain_commons((meta.get('LicenseShortName') or {}).get('value') or (meta.get('UsageTerms') or {}).get('value'))
        source = info.get('descriptionurl') or ('https://commons.wikimedia.org/wiki/' + page.get('title', '').replace(' ', '_'))
        artist = artist or 'Autor indicado en Wikimedia Commons'
        license_name = license_name or 'Consultar licencia en la ficha original'
        db.execute('UPDATE lugar SET imagen=?,credito=?,licencia=?,fuente=? WHERE id_lugar=?',
                   (image_url, artist, license_name, source, place_id))
        return {'imagen': image_url, 'credito': artist, 'licencia': license_name, 'fuente': source, 'encontrada': True}
    except Exception as exc:
        app.logger.warning('No se pudo resolver fotografía Commons para %s: %s', place_id, exc)
        return {'imagen': PHOTO_PLACEHOLDER, 'credito': '', 'licencia': '', 'fuente': '', 'encontrada': False}

# Galería adicional. Se consultan únicamente archivos de Wikimedia Commons, con
# atribución y licencia. Si no hay 3 fotos verificables, NO se inventan imágenes.
# El almacenamiento es incremental y no toca viajes/reservas ya existentes.
_GALLERY_RETRY = {}

def _search_words(name):
    text = unicodedata.normalize('NFKD', str(name).split('·')[0])
    text = ''.join(c for c in text if not unicodedata.combining(c)).lower()
    words = re.findall(r'[a-z0-9]+', text)
    banned = {'de','del','la','el','los','las','y','en','con','zona','centro','historico','restaurantes',
              'mexico','mexicana','mexicano','parque','nacional','museo','mercado','estado'}
    return {w for w in words if len(w) > 3 and w not in banned}

def _licensed_photos(query, place, seen):
    """Búsqueda de imágenes de Commons con licencia publicada y nombre compatible."""
    params = {
        'action': 'query', 'generator': 'search', 'gsrsearch': f'filetype:bitmap {query}',
        'gsrnamespace': 6, 'gsrlimit': 25, 'prop': 'imageinfo',
        'iiprop': 'url|mime|extmetadata', 'iiurlwidth': 960,
        'iiextmetadatafilter': 'Artist|Credit|LicenseShortName|UsageTerms',
        'format': 'json', 'formatversion': 2,
    }
    uri = 'https://commons.wikimedia.org/w/api.php?' + urlencode(params)
    req = Request(uri, headers={'User-Agent':'TravelPlannerFlex/2.2 (https://travelplanner-flex.onrender.com; educational project)'})
    with urlopen(req, timeout=7) as response:
        payload = json.load(response)
    pages = (payload.get('query') or {}).get('pages') or []
    if isinstance(pages, dict): pages = list(pages.values())
    key_words = _search_words(place['nombre'])
    results = []
    for page in pages:
        infos = page.get('imageinfo') or []
        if not infos: continue
        info = infos[0]
        title = page.get('title','')
        lowered = title.lower()
        if any(w in lowered for w in ('mapa', 'logo', 'icon.', 'bandera', 'escudo', 'plano ', 'map ', 'poster')):
            continue
        normalized = _search_words(title)
        if key_words and not key_words.intersection(normalized):
            continue
        url = info.get('thumburl') or info.get('url') or ''
        if not (url.startswith('https://upload.wikimedia.org/') and
                info.get('mime','').lower() in ('image/jpeg','image/png','image/webp')):
            continue
        source = info.get('descriptionurl') or 'https://commons.wikimedia.org/wiki/'+title.replace(' ','_')
        if not source.startswith('https://commons.wikimedia.org/'):
            continue
        meta = info.get('extmetadata') or {}
        lic = _plain_commons((meta.get('LicenseShortName') or {}).get('value') or
                             (meta.get('UsageTerms') or {}).get('value'))
        if not lic: continue
        if url in seen or source in seen: continue
        seen.add(url); seen.add(source)
        author = _plain_commons((meta.get('Artist') or {}).get('value') or
                                (meta.get('Credit') or {}).get('value')) or 'Ver ficha en Wikimedia Commons'
        results.append({'imagen':url,'credito':author[:250], 'licencia':lic[:150],
                        'fuente':source, 'tipo':'lugar'})
    return results

def gallery_for_place(db,place_id):
    place = row(db,'SELECT * FROM lugar WHERE id_lugar=?',(place_id,))
    if not place: raise UserError('Lugar no encontrado.',404)
    verified = CURATED_GALLERIES.get(str(place_id))
    if verified:
        return {'fotos': [dict(ph) for ph in verified],
                'faltantes': max(0,3-len(verified)), 'id_lugar': place_id,
                'verificacion': 'curada'}
    saved = rows(db,'SELECT imagen,credito,licencia,fuente FROM galeria_lugar WHERE id_lugar=? ORDER BY posicion',(place_id,))
    if len(saved) >= 3 or (_GALLERY_RETRY.get(place_id,0) > time.time()):
        return {'fotos':saved[:3], 'faltantes':max(0,3-len(saved)), 'id_lugar':place_id}
    photos = list(saved)
    seen = {x['imagen'] for x in photos} | {x['fuente'] for x in photos}
    primary = place.get('imagen') or ''
    primary_source = str(place.get('fuente') or '')
    primary_license = str(place.get('licencia') or '')
    if (not photos and primary and primary != PHOTO_PLACEHOLDER and
            not primary.endswith('photo-placeholder.svg') and
            primary.startswith(('https://upload.wikimedia.org/','/static/img/real/')) and
            primary_source.startswith('https://commons.wikimedia.org/wiki/File:') and
            primary_license and not primary_license.lower().startswith('consultar')):
        photos.append({'imagen':primary,'credito':place.get('credito') or 'Consultar autor',
                       'licencia':place.get('licencia') or 'Consultar licencia en origen',
                       'fuente':place.get('fuente') or '', 'tipo':'lugar'})
        seen.add(primary); seen.add(place.get('fuente') or '')
    short = str(place['nombre']).split('·')[0].strip()
    try:
        for query in (f'"{short}" {place["ciudad"]}', f'{short} Mexico'):
            if len(photos) >= 3: break
            for candidate in _licensed_photos(query,place,seen):
                if len(photos) >= 3: break
                photos.append(candidate)
    except Exception as exc:
        app.logger.warning('Commons temporalmente no disponible para %s: %s', place_id, exc)
    for i,ph in enumerate(photos[:3],1):
        db.execute('INSERT INTO galeria_lugar(id_lugar,posicion,imagen,credito,licencia,fuente) VALUES (?,?,?,?,?,?) ON CONFLICT(id_lugar,posicion) DO NOTHING',
                   (place_id,i,ph['imagen'],ph['credito'],ph['licencia'],ph['fuente']))
    _GALLERY_RETRY[place_id] = time.time() + (86400 if len(photos)<3 else 3600)
    stored = rows(db,'SELECT imagen,credito,licencia,fuente FROM galeria_lugar WHERE id_lugar=? ORDER BY posicion',(place_id,))
    return {'fotos':stored[:3], 'faltantes':max(0,3-len(stored)), 'id_lugar':place_id}

def date_value(v,label="Fecha"):
    try:
        parsed=dt.date.fromisoformat(str(v));return parsed
    except Exception: raise UserError(f"{label} inválida: usa AAAA-MM-DD.")

def time_value(v,label="Hora"):
    try:return dt.datetime.strptime(str(v),"%H:%M").time()
    except Exception:raise UserError(f"{label} inválida: usa HH:MM.")

def money(v,label="Monto"):
    try:f=float(v)
    except (ValueError,TypeError):raise UserError(f"{label}: escribe un número.")
    if not 0<=f<=100000000:raise UserError(f"{label}: debe ser un importe positivo.")
    return round(f,2)

def required(data,fields):
    for x in fields:
        if data.get(x) is None or str(data[x]).strip()=="":raise UserError(f"El campo {x} es obligatorio.")

def trip(db, tid):
    t = row(db, "SELECT * FROM viaje WHERE id_viaje=? AND id_usuario=?", (tid, current_user_id()))
    if not t:
        raise UserError("Viaje no encontrado o no tienes permiso para consultarlo.", 404)
    return t

def trip_for_child(db, table,pk,rid):
    if table=="actividad":
        a=row(db,"SELECT i.id_viaje FROM actividad a JOIN itinerario i ON i.id_itinerario=a.id_itinerario WHERE a.id_actividad=?",(rid,))
    elif table=="presupuesto_categoria":
        a=row(db,"SELECT p.id_viaje FROM presupuesto_categoria c JOIN presupuesto p ON c.id_presupuesto=p.id_presupuesto WHERE c.id_pc=?",(rid,))
    elif table=="preferencia":a=row(db,"SELECT id_viaje FROM preferencia WHERE id_preferencia=?",(rid,))
    else:a=row(db,f"SELECT id_viaje FROM {table} WHERE {pk}=?",(rid,))
    if not a:raise UserError("Registro no encontrado.",404)
    return trip(db,a['id_viaje'])

def owner_trip(db,table,payload):
    if table=="actividad":
        a=row(db,"SELECT id_viaje FROM itinerario WHERE id_itinerario=?",(payload.get("id_itinerario"),))
        if not a:raise UserError("Crea primero un día del itinerario.")
        return trip(db,a['id_viaje'])
    if table=="presupuesto_categoria":
        a=row(db,"SELECT id_viaje FROM presupuesto WHERE id_presupuesto=?",(payload.get("id_presupuesto"),))
        if not a:raise UserError("Primero guarda el presupuesto.")
        return trip(db,a['id_viaje'])
    return trip(db,payload.get("id_viaje"))

def validate_item(db,table,data,existing=None):
    t=owner_trip(db,table,data)
    for k in ["costo","costo_estimado","monto"]:
        if k in data:data[k]=money(data[k],k)
    if table in ('hospedaje','transporte'):
        for key in ('proveedor','url_proveedor','moneda','cotizado_en','oferta_id','detalle_tarifa'):
            if key in data and data[key] is not None:
                data[key] = str(data[key])[:12000 if key == 'detalle_tarifa' else 2000]
        if data.get('url_proveedor') and not str(data['url_proveedor']).startswith('https://'):
            raise UserError('El enlace del proveedor debe comenzar con https://.')
    if table == 'hospedaje':
        for key in ('habitaciones','adultos'):
            if key in data:
                try: data[key] = int(data[key])
                except (ValueError, TypeError): raise UserError('Indica un número válido de habitaciones y adultos.')
                if not 1 <= data[key] <= 20: raise UserError('Habitaciones y adultos deben estar entre 1 y 20.')
        if 'precio_por_habitacion' in data: data['precio_por_habitacion'] = money(data['precio_por_habitacion'],'precio por habitación')
    if table=="hospedaje":
        required(data,["nombre","fecha_entrada","fecha_salida","estado"])
        a=date_value(data['fecha_entrada']);b=date_value(data['fecha_salida'])
        if b<=a:raise UserError("La salida debe ser posterior a la entrada.")
        if not(date_value(t['fecha_inicio'])<=a<=date_value(t['fecha_fin'])):raise UserError("La entrada debe estar dentro del viaje.")
        if b>date_value(t['fecha_fin'])+dt.timedelta(days=1):raise UserError("La salida debe coincidir con el viaje o el día siguiente.")
        if data['estado'] not in ['pendiente','reservado','pagado']:raise UserError("Estado inválido.")
    if table=="transporte":
        required(data,["tipo","origen","destino","fecha_hora_salida"])
        try:
            a=dt.datetime.fromisoformat(data['fecha_hora_salida']);
            if data.get('fecha_hora_llegada') and dt.datetime.fromisoformat(data['fecha_hora_llegada'])<a:raise UserError("La llegada no puede ser anterior a la salida.")
            if not (date_value(t['fecha_inicio'])<=a.date()<=date_value(t['fecha_fin'])):
                raise UserError('El transporte debe salir en una fecha dentro del viaje.')
        except ValueError:raise UserError("Fecha y hora inválidas.")
    if table=="itinerario":
        required(data,['fecha']);day=date_value(data['fecha'])
        if not(date_value(t['fecha_inicio'])<=day<=date_value(t['fecha_fin'])):raise UserError("El día debe estar dentro de las fechas del viaje.")
    if table=="actividad":
        required(data,['nombre','hora_inicio','categoria']);time_value(data['hora_inicio'])
        if not 0 < int(data.get('duracion_min',90))<=1440:raise UserError("Duración inválida.")
        if data.get('lugar_id') and not row(db,"SELECT 1 FROM lugar WHERE id_lugar=?",(data['lugar_id'],)):
            raise UserError("Lugar del catálogo no encontrado.")
    if table=="gasto":
        required(data,['concepto','fecha','categoria','moneda']);date_value(data['fecha'])
        if data['moneda'] != (row(db,'SELECT moneda FROM presupuesto WHERE id_viaje=?',(t['id_viaje'],)) or {'moneda':'MXN'})['moneda']:
            raise UserError('La moneda del gasto debe ser la del presupuesto. No convertimos divisas automáticamente.')
        if data.get('id_pagador'):
            payer=row(db,'SELECT id_viaje FROM viajero WHERE id_viajero=?',(data['id_pagador'],))
            if not payer or payer['id_viaje']!=t['id_viaje']:raise UserError('El pagador debe pertenecer al viaje.')
    if table=='viajero':required(data,['nombre'])
    if table=='preferencia':required(data,['categoria'])
    if table=='presupuesto_categoria':required(data,['categoria'])
    return t

def budget_data(db,tid):
    p=row(db,'SELECT * FROM presupuesto WHERE id_viaje=?',(tid,)) or {'id_presupuesto':None,'monto_total':0.0,'moneda':'MXN'}
    real=db.execute('SELECT COALESCE(SUM(monto),0) FROM gasto WHERE id_viaje=?',(tid,)).fetchone()[0]
    planned_h=db.execute('SELECT COALESCE(SUM(costo),0) FROM hospedaje WHERE id_viaje=?',(tid,)).fetchone()[0]
    planned_t=db.execute('SELECT COALESCE(SUM(costo),0) FROM transporte WHERE id_viaje=?',(tid,)).fetchone()[0]
    planned_a=db.execute('SELECT COALESCE(SUM(a.costo_estimado),0) FROM actividad a JOIN itinerario i ON i.id_itinerario=a.id_itinerario WHERE i.id_viaje=? AND a.estado!=\'cancelada\'',(tid,)).fetchone()[0]
    total=round(planned_h+planned_t+planned_a,2)
    return {'presupuesto':p,'gasto_real':round(real,2),'saldo':round(p['monto_total']-real,2),
            'porcentaje':round(real/p['monto_total']*100,1) if p['monto_total'] else 0,
            'estimado_hospedaje':round(planned_h,2),'estimado_transporte':round(planned_t,2),
            'estimado_actividades':round(planned_a,2),'estimado_total':total,
            'categorias':rows(db,'SELECT * FROM presupuesto_categoria WHERE id_presupuesto=?',(p['id_presupuesto'],)) if p['id_presupuesto'] else [],
            'gastado_categorias':rows(db,'SELECT categoria,SUM(monto) total FROM gasto WHERE id_viaje=? GROUP BY categoria',(tid,))}

def check_warnings(t,days, bud, expenses):
    warnings=[]
    if bud['presupuesto']['monto_total']>0 and bud['saldo']<0:
        warnings.append({'level':'danger','text':f"Los gastos reales superan el presupuesto por ${-bud['saldo']:,.0f} MXN."})
    if bud['presupuesto']['monto_total']>0 and bud['estimado_total']>bud['presupuesto']['monto_total']:
        warnings.append({'level':'warn','text':'Los costos previstos de hospedaje, transporte y actividades superan el presupuesto.'})
    for d in days:
        active=sorted([a for a in d['actividades'] if a['estado']!='cancelada'],key=lambda a:a['hora_inicio'])
        for a,b in zip(active,active[1:]):
            am=int(a['hora_inicio'][:2])*60+int(a['hora_inicio'][3:5])+a['duracion_min']
            bm=int(b['hora_inicio'][:2])*60+int(b['hora_inicio'][3:5])
            if am>bm: warnings.append({'level':'warn','text':f"Actividades encimadas el {d['fecha']}: {a['nombre']} y {b['nombre']}."})
    return warnings

def detail(db,tid):
    t=trip(db,tid)
    days=rows(db,'SELECT * FROM itinerario WHERE id_viaje=? ORDER BY fecha',(tid,))
    for d in days:
        d['actividades']=rows(db,"""SELECT a.*,l.imagen,l.interior,l.lat,l.lon,l.descripcion AS descripcion_lugar
                    FROM actividad a LEFT JOIN lugar l ON l.id_lugar=a.lugar_id
                    WHERE a.id_itinerario=? ORDER BY a.hora_inicio""",(d['id_itinerario'],))
    b=budget_data(db,tid)
    expenses=rows(db,'SELECT g.*,v.nombre AS pagador FROM gasto g LEFT JOIN viajero v ON v.id_viajero=g.id_pagador WHERE g.id_viaje=? ORDER BY g.fecha DESC,g.id_gasto DESC',(tid,))
    travelers=rows(db,'SELECT * FROM viajero WHERE id_viaje=? ORDER BY id_viajero',(tid,))
    votos=rows(db,"""SELECT v.id_lugar, l.nombre AS lugar, SUM(CASE WHEN v.decision=1 THEN 1 ELSE 0 END) si, SUM(CASE WHEN v.decision=-1 THEN 1 ELSE 0 END) no
          FROM voto v JOIN viajero t ON v.id_viajero=t.id_viajero JOIN lugar l ON v.id_lugar=l.id_lugar WHERE t.id_viaje=? GROUP BY v.id_lugar, l.nombre""",(tid,))
    cfg=row(db,'SELECT pagadores FROM plan_configuracion WHERE id_viaje=?',(tid,)) or {'pagadores':len(travelers)}
    marked=rows(db,'SELECT id_viajero FROM plan_aportante WHERE id_viaje=?',(tid,))
    chosen_ids={x['id_viajero'] for x in marked}
    chosen=[q for q in travelers if q['id_viajero'] in chosen_ids] if marked else travelers[:min(len(travelers),int(cfg['pagadores']))]
    chosen_ids={q['id_viajero'] for q in chosen}
    labels={q['id_viajero']:q['nombre']+' (#'+str(q['id_viajero'])+')' for q in travelers}
    split={labels[q['id_viajero']]:{'id_viajero':q['id_viajero'],'nombre':q['nombre'],'pagado':0.0,'parte':0.0,'saldo':0.0,
                                  'es_aportante':q['id_viajero'] in chosen_ids} for q in travelers}
    for ex in expenses:
        if ex['compartido'] and ex['id_pagador'] is not None and chosen:
            share=float(ex['monto'])/len(chosen)
            for q in chosen:split[labels[q['id_viajero']]]['parte']+=share
            if any(q['id_viajero']==ex['id_pagador'] for q in travelers):
                split[labels[ex['id_pagador']]]['pagado']+=float(ex['monto'])
    for x in split.values():
        x['pagado']=round(x['pagado'],2);x['parte']=round(x['parte'],2);x['saldo']=round(x['pagado']-x['parte'],2)
    return {'viaje':t,'dias':days,'hospedajes':rows(db,'SELECT * FROM hospedaje WHERE id_viaje=?',(tid,)),
            'transportes':rows(db,'SELECT * FROM transporte WHERE id_viaje=?',(tid,)),
            'presupuesto':b,'gastos':expenses,'viajeros':travelers,
            'preferencias':[x['categoria'] for x in rows(db,'SELECT categoria FROM preferencia WHERE id_viaje=?',(tid,))],
            'votos':votos,'reparto':split,'escenarios':rows(db,'SELECT * FROM escenario_viaje WHERE id_viaje=? ORDER BY id_escenario DESC',(tid,)),
            'alertas':check_warnings(t,days,b,expenses)}

def create_trip(db, p):
    required(p, ['nombre','destino','fecha_inicio','fecha_fin'])
    if p['destino'] not in DESTINOS: raise UserError('Selecciona una de las 32 entidades federativas disponibles.')
    if date_value(p['fecha_fin']) < date_value(p['fecha_inicio']): raise UserError('La fecha de finalización no puede ser anterior a la de inicio.')
    if (date_value(p['fecha_fin'])-date_value(p['fecha_inicio'])).days >= 60: raise UserError('Esta versión permite planear hasta 60 días por viaje.')
    count = int(p.get('num_viajeros', 1))
    if not 1 <= count <= 100: raise UserError('El número de viajeros debe estar entre 1 y 100.')
    cur = db.execute('INSERT INTO viaje(id_usuario,nombre,destino,fecha_inicio,fecha_fin,num_viajeros,notas) VALUES (?,?,?,?,?,?,?)',
        (current_user_id(), p['nombre'].strip(), p['destino'], p['fecha_inicio'], p['fecha_fin'], count, p.get('notas','')))
    tid = cur.lastrowid
    db.execute('INSERT INTO presupuesto(id_viaje,monto_total,moneda) VALUES (?,?,?)', (tid, money(p.get('presupuesto',0)), 'MXN'))
    created = {'id_viaje': tid, 'fecha_inicio': p['fecha_inicio'], 'fecha_fin': p['fecha_fin'], 'num_viajeros':count}
    ensure_trip_plan(db,created)
    return tid

def recommend(db, tid, for_rain=False):
    t = trip(db, tid)
    data = rows(db, 'SELECT * FROM lugar WHERE ciudad=?', (t['destino'],))
    prefs = {x['categoria'] for x in rows(db, 'SELECT categoria FROM preferencia WHERE id_viaje=?', (tid,))}
    data.sort(key=lambda l: (-int(l['interior']) if for_rain else -int(l['categoria'] in prefs), -int(l['categoria'] in prefs), l['precio_estimado'], l['nombre']))
    for l in data:
        l['motivo'] = ('Bajo techo · Plan B ante lluvia' if for_rain and l['interior'] else 'Coincide con tus intereses' if l['categoria'] in prefs else 'Opción del catálogo')
        l['imagen_url'] = l['imagen']
    return data

def planb_preview(db,activity_id,reason):
    a=row(db,"""SELECT a.*,i.id_viaje,l.interior AS lugar_interior
                     FROM actividad a JOIN itinerario i ON a.id_itinerario=i.id_itinerario
                     LEFT JOIN lugar l ON l.id_lugar=a.lugar_id
                     WHERE a.id_actividad=?""",(activity_id,))
    if not a:raise UserError('Actividad no encontrada.',404)
    t=trip(db,a['id_viaje'])
    options=recommend(db,t['id_viaje'],reason=='lluvia')
    options=[x for x in options if x['id_lugar']!=a['lugar_id'] and (reason!='lluvia' or x['interior'])]
    for x in options:x['diferencia']=round(x['precio_estimado']-a['costo_estimado'],2)
    return {'actividad':a,'motivo':reason,'opciones':options[:8]}

def apply_planb(db,p):
    required(p,['actividad_id','lugar_id','motivo'])
    v=planb_preview(db,int(p['actividad_id']),str(p['motivo']))
    chosen=next((x for x in v['opciones'] if x['id_lugar']==p['lugar_id']),None)
    if not chosen:raise UserError('La alternativa elegida no está disponible en el catálogo filtrado.')
    a=v['actividad'];old=a['costo_estimado'];tid=a['id_viaje']
    db.execute("UPDATE actividad SET nombre=?, lugar=?, costo_estimado=?, duracion_min=?, categoria=?, lugar_id=? WHERE id_actividad=?",
               (chosen['nombre'],chosen['nombre'],chosen['precio_estimado'],chosen['duracion_min'],chosen['categoria'],chosen['id_lugar'],a['id_actividad']))
    db.execute("INSERT INTO alternativa_actividad(id_actividad,id_lugar,motivo,fecha_propuesta,aplicada) VALUES (?,?,?,?,1)",
               (a['id_actividad'],chosen['id_lugar'],p['motivo'],now()))
    db.execute('INSERT INTO escenario_viaje(id_viaje,descripcion,impacto_estimado,creado) VALUES (?,?,?,?)',
               (tid,f"Cambio por {p['motivo']}: {a['nombre']} → {chosen['nombre']}",round(chosen['precio_estimado']-old,2),now()))
    return {'mensaje':'Plan B aplicado al itinerario.','diferencia':round(chosen['precio_estimado']-old,2)}



app = Flask(__name__, static_folder=None)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
if IS_HOSTED and not os.environ.get('SECRET_KEY'):
    raise RuntimeError('Configura SECRET_KEY en las variables del servicio antes de publicar.')

app.config.update(
    SECRET_KEY=os.environ.get('SECRET_KEY', 'local-only-change-this-secret-before-deploying'),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=IS_HOSTED,
    PERMANENT_SESSION_LIFETIME=dt.timedelta(days=14),
    MAX_CONTENT_LENGTH=200_000,
)


def current_user_id():
    return getattr(g, 'user_id', None)


@app.before_request
def load_account_and_protect_api():
    g.user_id = session.get('user_id')
    if request.path.startswith('/api/'):
        public = request.path in ('/api/estado', '/api/login', '/api/register')
        if not public and not g.user_id:
            return jsonify({'error': 'Inicia sesión para continuar.'}), 401
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            expected = session.get('csrf_token', '')
            supplied = request.headers.get('X-CSRF-Token', '')
            if not expected or not secrets.compare_digest(expected, supplied):
                return jsonify({'error': 'La sesión de seguridad venció. Recarga la página e inténtalo de nuevo.'}), 403


@app.after_request
def security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    if request.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.errorhandler(UserError)
def handle_user_error(error):
    return jsonify({'error': str(error)}), error.status


@app.errorhandler(Exception)
def handle_unexpected_error(error):
    app.logger.exception('TravelPlanner error: %s', error)
    return jsonify({'error': 'Ocurrió un error inesperado. Revisa los registros del servidor.'}), 500


@app.get('/terminos')
def terms_page():
    return send_from_directory(STATIC, 'terminos.html')


@app.get('/privacidad')
def privacy_page():
    return send_from_directory(STATIC, 'privacidad.html')


@app.get('/health')
def health():
    return jsonify({'ok': True, 'database': 'postgresql' if DATABASE_URL else 'sqlite-local'})


@app.get('/')
def index():
    return send_from_directory(STATIC, 'index.html')


@app.get('/static/<path:filename>')
def static_files(filename):
    return send_from_directory(STATIC, filename)


@app.get('/api/estado')
def api_estado():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_urlsafe(32)
    return jsonify({'autenticado': bool(session.get('user_id')), 'csrf': session['csrf_token'], 'modo': 'online' if DATABASE_URL else 'local'})


def login_user(user):
    session.clear()
    session['user_id'] = int(user['id_usuario'])
    session['user_name'] = user['nombre']
    session['csrf_token'] = secrets.token_urlsafe(32)
    session.permanent = True
    return {'ok': True, 'csrf': session['csrf_token'], 'nombre': user['nombre']}


@app.post('/api/register')
def api_register():
    p = request.get_json(silent=True) or {}
    nombre = str(p.get('nombre','')).strip()
    email = str(p.get('email','')).strip().lower()
    password = str(p.get('password',''))
    if len(nombre) < 2 or len(nombre) > 100:
        raise UserError('Escribe tu nombre (de 2 a 100 caracteres).')
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 180:
        raise UserError('Escribe un correo electrónico válido.')
    if len(password) < 10:
        raise UserError('La contraseña debe tener al menos 10 caracteres.')
    with connect() as db:
        if row(db, 'SELECT id_usuario FROM usuario WHERE email=?', (email,)):
            raise UserError('Ya existe una cuenta con ese correo. Inicia sesión.')
        cur = db.execute('INSERT INTO usuario(nombre,email,password_hash,creado) VALUES (?,?,?,?)',
                         (nombre, email, generate_password_hash(password), now()))
        user = {'id_usuario': cur.lastrowid, 'nombre': nombre}
    return jsonify(login_user(user)), 201


@app.post('/api/login')
def api_login():
    p = request.get_json(silent=True) or {}
    email = str(p.get('email','')).strip().lower()
    password = str(p.get('password',''))
    with connect() as db:
        user = row(db, 'SELECT * FROM usuario WHERE email=?', (email,))
    if not user or not check_password_hash(user['password_hash'], password):
        raise UserError('Correo o contraseña incorrectos.', 401)
    return jsonify(login_user(user))


@app.post('/api/logout')
def api_logout():
    session.clear()
    return jsonify({'ok': True})



# Consulta geográfica bajo demanda (solo tras presionar Buscar).
# No consultar automáticamente 212 municipios, ni usar el servicio OSM masivamente.
_OSM_QUERY_LOCK = threading.Lock()
_last_osm_access = 0.0
_osm_blocked_until = 0.0


def _read_cache(key):
    with connect() as db:
        return row(db, 'SELECT payload,actualizado FROM cache_consulta_municipio WHERE clave=?', (key,))


def _write_cache(key, payload):
    with connect() as db:
        db.execute('''INSERT INTO cache_consulta_municipio(clave,payload,actualizado)
            VALUES(?,?,?) ON CONFLICT(clave) DO UPDATE
            SET payload=excluded.payload, actualizado=excluded.actualizado''',
            (key, json.dumps(payload, ensure_ascii=False), dt.datetime.now(dt.timezone.utc).isoformat()))


def _get_osm(key, query, ttl_days=7):
    '''Caché persistente en Neon y límite compartido por proceso.
    Si Overpass falla se prefiere una caché antigua antes que inventar sitios.
    '''
    global _last_osm_access, _osm_blocked_until
    cached = _read_cache(key)
    old = None
    if cached:
        try:
            old = json.loads(cached['payload'])
            ts = dt.datetime.fromisoformat(cached['actualizado'])
            if ts.tzinfo is None: ts=ts.replace(tzinfo=dt.timezone.utc)
            if (dt.datetime.now(dt.timezone.utc)-ts).total_seconds()<ttl_days*86400:
                return old, 'cache'
        except (ValueError,TypeError,KeyError): pass
    if os.environ.get('TP24_OFFLINE') == '1':
        return old, 'offline'
    if time.time() < _osm_blocked_until:
        return old, 'limitado'
    if not _OSM_QUERY_LOCK.acquire(blocking=False):
        return old, 'ocupado'
    try:
        if time.time() < _osm_blocked_until: return old, 'limitado'
        # En Render Free 14 s de espera de red puede ser más; bloquear a nivel de app por instante.
        if time.time() - _last_osm_access < 6:
            return old, 'pausa'
        _last_osm_access = time.time()
        data = urlencode({'data':query}).encode('utf-8')
        req = Request(OSM_URL, data=data, headers={
            'User-Agent':'TravelPlannerFlex/2.4 (educational webapp; https://travelplanner-flex.onrender.com)',
            'Accept':'application/json',
            'Content-Type':'application/x-www-form-urlencoded'})
        with urlopen(req,timeout=19) as r:
            result = json.load(r)
        if not isinstance(result,dict) or not isinstance(result.get('elements'),list):
            raise ValueError('Respuesta OSM inválida')
        _write_cache(key,result)
        return result,'openstreetmap'
    except HTTPError as err:
        if err.code in (429,502,503,504):_osm_blocked_until=time.time()+180
        app.logger.warning('OSM consulta %s: HTTP %s', key, err.code)
        return old, 'no-disponible'
    except (URLError,TimeoutError,ValueError, OSError) as err:
        app.logger.warning('OSM consulta %s: %s',key,type(err).__name__)
        return old,'no-disponible'
    finally:
        _OSM_QUERY_LOCK.release()


def _upsert_osm_lugares(items):
    '''Agrega fichas OSM o v42 por ID sin modificar las filas existentes.'''
    if not items:return
    records=[]
    for item in items:
        place_id = str(item.get('id_lugar') or '').strip()
        if not place_id:
            continue
        official = place_id.startswith('v42_')
        raw_tags = item.get('etiquetas') or []
        if isinstance(raw_tags, str):
            raw_tags = [tag.strip() for tag in raw_tags.split(';') if tag.strip()]
        tags = ';'.join(str(tag) for tag in raw_tags)
        municipality = str(item.get('municipio') or '').strip()
        if official:
            # Algunos registros del catálogo nacional no incluyen municipio.
            # El municipio es metadato opcional y no debe interrumpir el itinerario.
            if municipality:
                tags += (';' if tags else '') + 'Municipio ' + municipality
        else:
            tags += (';' if tags else '') + 'Origen OSM'
        records.append((
            place_id,
            item.get('estado') or 'Veracruz',
            item.get('nombre') or 'Lugar sin nombre',
            item.get('categoria') or 'Lugares',
            tags,
            item.get('lat'),
            item.get('lon'),
            PHOTO_PLACEHOLDER,
            0,
            item.get('duracion_min', 90),
            item.get('interior', 0),
            item.get('descripcion') or '',
            (item.get('credito') or '') if official else 'Contribuidores de OpenStreetMap',
            (item.get('licencia') or '') if official else 'ODbL 1.0',
            item.get('fuente') or ''
        ))
    with connect() as db:
        db.executemany('''INSERT INTO lugar
          (id_lugar,ciudad,nombre,categoria,etiquetas,lat,lon,imagen,precio_estimado,duracion_min,interior,descripcion,credito,licencia,fuente)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id_lugar) DO NOTHING''',records)


def _municipio_recomendaciones_online(estado,municipio,actividad,interes,cerca=False,online=True):
    if estado not in DESTINOS or not valid_name(municipio):
        raise UserError('Selecciona un estado y un municipio válido.')
    if actividad not in ACTIVITIES: raise UserError('Selecciona una actividad válida.')
    if interes not in MUNICIPAL_INTERESES: interes='Todos'
    if estado!='Veracruz' or actividad not in MUNICIPAL_CATEGORIAS:
        points,center,has_area,status = national_points(estado,municipio) if online else ([],None,False,'local')
        nearstatus=None
        if cerca and center:
            raw,nearstatus=_get_osm('v4:near:'+estado+':'+municipio,poi_query(estado,coords=center))
            extra,_,_=parse_points(raw,estado,coords=center)
            known={x['id_lugar'] for x in points};points += [x for x in extra if x['id_lugar'] not in known]
        selected=[]
        for item in points:
            if not matches(item,actividad):continue
            item['puntaje'],item['desglose']=puntuar_osm(item,'Todas',interes)
            item['motivo']='Coincide con la categoría solicitada; verifica acceso y servicios.'
            item['acceso']='Consulta horarios, precios, permisos y disponibilidad con el proveedor.'
            item['subactividades']=item['etiquetas'];item['imagen']=PHOTO_PLACEHOLDER;item['tipo_precio']='Consultar tarifa'
            selected.append(item)
        _upsert_osm_lugares(selected)
        selected.sort(key=lambda x:(-x['puntaje'],x['nombre']))
        return {'lugares':selected[:75],'total':len(selected),'estado':estado,'municipio':municipio,'estado_consulta':status,'estado_cercania':nearstatus,'limite_municipal_encontrado':has_area,'centro_referencia':center,'aviso':'Datos de OSM; no son reservas, precios ni reseñas.'}
    if municipio not in VERACRUZ_MUNICIPIOS: raise UserError('Selecciona un municipio de Veracruz.')

    # Conservar los 8 sitios verificados del piloto Catemaco.
    curated = recomendar(estado,municipio,'Naturaleza','Todas') if municipio=='Catemaco' and actividad in ('Naturaleza','Todas') else []
    curated += recomendar_destacados(municipio, actividad, interes)
    for item in curated:
        item['categoria']=item.get('categoria','Naturaleza')
        item['cerca']=False
        item['tipo_fuente']=item.get('tipo_fuente','Fuente oficial')
        item['tipo_precio']='Consultar tarifa'
        # Recalcular afinidad cuando hay selección de interés.
        if interes!='Todos' and municipio=='Catemaco':
            affinity=15 if any(normalizar_mun(interes)==normalizar_mun(t) or normalizar_mun(interes) in normalizar_mun(t) for t in item.get('subactividades',[])) else 0
            item['puntaje']=item['puntaje'] - item['desglose'][2]['puntos'] + affinity
            item['desglose'][2]['puntos']=affinity
            item['desglose'][2]['criterio']='Interés seleccionado'
    found,center,has_area,status = national_points(estado,municipio) if online else ([],None,False,'local')
    # Nunca describir puntos cerca como dentro del municipio.
    nearby=[];nearstatus=None
    if cerca and center and all(v is not None for v in center):
        near_raw,nearstatus=_get_osm('ver:cerca:'+municipio,nearby_query(*center))
        if near_raw:
            nearby, _, _ = extract_osm(near_raw,municipio,nearby=True,center=center)
            inner={(normalizar_mun(x['nombre']),round(float(x['lat']),3),round(float(x['lon']),3)) for x in found if x.get('lat') and x.get('lon')}
            nearby=[x for x in nearby if (normalizar_mun(x['nombre']),round(float(x['lat']),3),round(float(x['lon']),3)) not in inner]
    osm_items=[]
    for item in found + nearby:
        result=puntuar_osm(item,actividad,interes)
        if not result:continue
        item['puntaje'],item['desglose']=result
        item['motivo']=('Coincide con la actividad e interés seleccionados. ' +
                     ('Su posición está dentro de la relación municipal de OSM.' if not item['cerca'] else
                      'Está en un radio cercano; municipio exacto por verificar.'))
        item['acceso']='La ficha OSM es colaborativa. Consulta horarios, seguridad, permisos y servicios antes de acudir.'
        item['tipo_precio']='Consultar tarifa'
        item['subactividades']=item.get('etiquetas',[])
        item['imagen']=PHOTO_PLACEHOLDER
        osm_items.append(item)
    if osm_items:_upsert_osm_lugares(osm_items)
    # Evita fichas duplicadas de Catemaco en catálogo curado/OSM.
    seen={normalizar_mun(x['nombre']) for x in curated}
    results=list(curated)
    for item in sorted(osm_items,key=lambda x:(-x['puntaje'],x['nombre'])):
        key=normalizar_mun(item['nombre'])
        if key not in seen:
            seen.add(key);results.append(item)
    results.sort(key=lambda x:(-x['puntaje'],bool(x.get('cerca')),x['nombre']))
    # Limitar resultados para no saturar la interfaz ni el servidor.
    return {
        'lugares':results[:75], 'total':len(results),
        'municipios':{'Veracruz':list(VERACRUZ_MUNICIPIOS)},
        'estados':['Veracruz'], 'actividades':list(MUNICIPAL_CATEGORIAS),
        'preferencias':list(MUNICIPAL_INTERESES),
        'estado':estado,'municipio':municipio,
        'origen':'fichas municipales curadas + OSM consultado bajo demanda',
        'fuente_municipios':'https://www.inegi.org.mx/servicios/catalogounico/',
        'osm_fuente':'https://www.openstreetmap.org/copyright',
        'estado_consulta':status,'estado_cercania':nearstatus,
        'limite_municipal_encontrado':has_area,'incluye_cercanos':cerca,
        'centro_referencia':list(center) if center else None,
        'criterios':{'coincidencia_actividad':40,'municipio':25,'afinidad_interes':15,'respaldo_fuente':15,'ficha':5},
        'aviso':'Coincidencia 0–100, NO número de visitas, calidad, precio ni reseñas. OSM es una fuente colaborativa incompleta. Los lugares cercanos pueden pertenecer a otro municipio.'
    }

# State-level public cultural directory. Fetch only on demand; persist normalized
# venue records (not the original contact directory) in the existing cache.
_SIC_LOCK=threading.Lock()
_SIC_RETRY={}

def sic_points_for_municipality(state,municipality,activity):
    if activity not in ('Todas','Cultura','Museos','Artesanías'):return []
    code=STATES[state][0]
    tables=('museo',) if activity=='Museos' else ('museo','centro_cultural','rnbp') if activity in ('Todas','Cultura') else ()
    items=[]
    for table in tables:
        key=f'v42:sic:{code}:{table}'
        cached=_read_cache(key);old=[];fresh=False
        if cached:
            try:
                old=json.loads(cached['payload']);ts=dt.datetime.fromisoformat(cached['actualizado'])
                if ts.tzinfo is None:ts=ts.replace(tzinfo=dt.timezone.utc)
                fresh=isinstance(old,list) and (dt.datetime.now(dt.timezone.utc)-ts).total_seconds()<30*86400
                if not isinstance(old,list):old=[]
            except (TypeError,ValueError,KeyError):old=[]
        if not fresh and os.environ.get('TP24_OFFLINE')!='1' and time.time()>=_SIC_RETRY.get(key,0) and _SIC_LOCK.acquire(blocking=False):
            try:
                old=download_sic(table,code,timeout=4);_write_cache(key,old)
            except Exception as err:
                _SIC_RETRY[key]=time.time()+300
                app.logger.warning('SIC %s: %s',key,type(err).__name__)
            finally:_SIC_LOCK.release()
        items.extend(x for x in old if x.get('estado')==state and x.get('municipio')==municipality and matches(x,activity))
    return items


def _municipio_recomendaciones(estado,municipio,actividad,interes,cerca=False,online=True):
    municipio=canonical_municipality(estado,municipio)
    if not municipio or actividad not in ACTIVITIES:
        raise UserError('Selecciona un estado, municipio y actividad del catálogo.')
    result=_municipio_recomendaciones_online(estado,municipio,actividad,interes,cerca,online)
    records={normalizar_mun(x['nombre']):x for x in result['lugares']}
    local=local_municipal_points(estado,municipio,actividad)
    if online and not records and not local:
        local.extend(sic_points_for_municipality(estado,municipio,actividad))
    for x in local:
        if normalizar_mun(x['nombre']) in records: continue
        x['puntaje'],x['desglose']=puntuar_osm(x,'Todas',interes)
        # Municipal reference, not a checked boundary. Keep the location and source distinction visible.
        if x.get('municipio_documentado'):
            x['desglose'][1].update(criterio='Municipio indicado por la fuente oficial',puntos=25)
        else:
            x['desglose'][1].update(criterio='Municipio de referencia (ubicación por confirmar)',puntos=18)
        x['puntaje']=sum(b['puntos'] for b in x['desglose'])
        x.update(motivo=x.get('actividad_sugerida') or 'Ficha del catálogo anterior vinculada al municipio de referencia.',acceso='Verifica ubicación exacta, acceso, horarios y tarifas.',subactividades=x['etiquetas'],tipo_precio='Consultar tarifa')
        records[normalizar_mun(x['nombre'])]=x
    places=sorted(records.values(),key=lambda x:(-x['puntaje'],'library' in x.get('etiquetas',[]),x['nombre']))
    result.update(lugares=places[:75],total=len(places),ideas=[] if places else municipal_ideas(estado,municipio,actividad),catalogo_local=True)
    return result


def national_points(state,municipality=''):
    coords=DESTINOS[state]
    raw,status=_get_osm('v42:poi:'+state+':'+municipality,poi_query(state,municipality or None,coords))
    points,center,area=parse_points(raw,state,municipality,coords if not municipality else None)
    return points,center,area,status


def _auto_flag(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on', 'si', 'sí')


def auto_trip(p):
    required(p, ['nombre', 'destino', 'fecha_inicio', 'fecha_fin', 'origen_estado'])
    state = str(p['destino']).strip()
    origin_state = str(p['origen_estado']).strip()
    mun = str(p.get('municipio', '')).strip()
    if state not in DESTINOS or origin_state not in DESTINOS:
        raise UserError('Estado inválido.')
    if mun and not valid_name(mun):
        raise UserError('Municipio inválido.')
    try:
        count = int(p.get('num_viajeros', 1))
    except (TypeError, ValueError):
        raise UserError('Número de viajeros inválido.')
    start = date_value(p['fecha_inicio'])
    end = date_value(p['fecha_fin'])
    if not 1 <= count <= 100 or not 0 <= (end - start).days < 60:
        raise UserError('Viaje de 1–60 días y 1–100 viajeros.')
    raw_names = p.get('integrantes', [])
    if isinstance(raw_names, str):
        raw_names = [x.strip() for x in raw_names.splitlines() if x.strip()]
    if not isinstance(raw_names, list) or len(raw_names) > count or any(not isinstance(x, str) or not x.strip() or len(x) > 100 for x in raw_names):
        raise UserError('Revisa los nombres de integrantes.')

    mode = str(p.get('medio', 'autobus')).strip().lower()
    if mode not in ('autobus', 'avion', 'auto'):
        raise UserError('Selecciona autobús, avión o automóvil como transporte principal.')
    budget_mode = str(p.get('modo_presupuesto', 'sin_presupuesto')).strip().lower()
    if budget_mode not in ('sin_presupuesto', 'limite'):
        raise UserError('Selecciona si deseas generar el itinerario con o sin presupuesto máximo.')
    budget_limit = None
    if budget_mode == 'limite':
        try:
            budget_limit = float(p.get('presupuesto_maximo'))
        except (TypeError, ValueError):
            raise UserError('Escribe un presupuesto máximo válido en pesos mexicanos.')
        if not (0 < budget_limit <= 100000000):
            raise UserError('El presupuesto máximo debe ser mayor que $0 y no superar $100,000,000 MXN.')
    include_transport = _auto_flag(p.get('incluir_transporte'), True)
    include_hotel = _auto_flag(p.get('incluir_hospedaje'), True)
    include_meals = _auto_flag(p.get('incluir_comidas'), True)
    include_activities = _auto_flag(p.get('incluir_actividades'), True)
    meal_source = str(p.get('fuente_restaurantes', 'google')).strip().lower()
    if meal_source not in ('google', 'catalogo'):
        meal_source = 'google'
    hotel_source = str(p.get('fuente_hospedaje', 'pendiente')).strip().lower()
    if hotel_source not in ('google', 'pendiente'):
        hotel_source = 'pendiente'
    activity_preference = str(p.get('preferencia_actividades', 'Todas')).strip()
    if activity_preference not in ACTIVITIES:
        activity_preference = 'Todas'

    if mun:
        mun = canonical_municipality(state, mun)
        if not mun:
            raise UserError('Municipio fuera del estado seleccionado.')

    # Las consultas de catálogo/OSM son auxiliares: si el proveedor no responde,
    # el generador debe continuar con el catálogo local disponible.
    try:
        points, center, area, status = national_points(state, mun)
    except Exception as exc:
        app.logger.warning('Generador automático: consulta nacional no disponible (%s).', type(exc).__name__)
        points, center, area, status = [], None, False, 'no-disponible'
    if mun:
        try:
            points.extend(local_municipal_points(state, mun))
        except Exception as exc:
            app.logger.warning('Generador automático: catálogo municipal no disponible (%s).', type(exc).__name__)
        if not any(x.get('categoria') not in ('Gastronomía', 'Hoteles', 'Compras') for x in points):
            try:
                points.extend(sic_points_for_municipality(state, mun, 'Cultura'))
            except Exception:
                pass

    # Fallback geográfico con los lugares locales; nunca se inventa un lugar.
    with connect() as db:
        catalog = rows(db, 'SELECT * FROM lugar WHERE ciudad=?', (state,))
    from municipios_veracruz import haversine
    for x in catalog:
        if x.get('lat') is None or x.get('lon') is None or str(x['id_lugar']).startswith('osm_'):
            continue
        try:
            if mun:
                exact = any(normalizar_mun(tag.strip()) == normalizar_mun('Municipio ' + mun)
                            for tag in str(x.get('etiquetas', '')).split(';'))
                if not exact and (normalizar_mun(mun) != normalizar_mun(STATES[state][2])
                                  or haversine(*DESTINOS[state], x['lat'], x['lon']) > 12):
                    continue
            elif haversine(*DESTINOS[state], x['lat'], x['lon']) > 25:
                continue
            x['etiquetas'] = str(x.get('etiquetas', '')).split(';')
            points.append(x)
        except (TypeError, ValueError):
            continue

    if not center and points:
        center = next(((x.get('lat'), x.get('lon')) for x in points
                       if x.get('lat') is not None and x.get('lon') is not None), None)
    _upsert_osm_lugares([x for x in points if str(x.get('id_lugar', '')).startswith(('osm_', 'v42_'))])

    google_restaurants = []
    google_hotels = []
    warnings = []
    if include_meals and meal_source == 'google':
        # Tres búsquedas complementarias amplían el conjunto de opciones sin
        # repetir un único resultado destacado (p. ej. el mismo restaurante).
        restaurant_queries = (
            ('restaurantes', 20),
            ('cafeterías y lugares para desayunar', 12),
            ('restaurantes de comida local y tradicional', 12),
        )
        restaurant_by_id = {}
        query_errors = []
        for restaurant_query, page_size in restaurant_queries:
            try:
                results = search_places_for_itinerary(
                    restaurant_query, state, mun, center=center,
                    include_price=True, page_size=page_size)
                for place in results:
                    place_id = str(place.get('id') or '').strip()
                    if place_id:
                        restaurant_by_id.setdefault(place_id, place)
            except PlacesProviderError as exc:
                query_errors.append(str(exc))
            except Exception as exc:
                app.logger.warning(
                    'Generador automático: búsqueda de restaurantes "%s" (%s).',
                    restaurant_query, type(exc).__name__)
                query_errors.append(type(exc).__name__)
        google_restaurants = list(restaurant_by_id.values())
        if not google_restaurants:
            warnings.append('Google Maps no devolvió restaurantes; se usarán opciones distintas del catálogo cuando existan.')
        elif len(google_restaurants) < min(12, max(3, (end - start).days * 3)):
            warnings.append(
                f'Google Maps devolvió {len(google_restaurants)} restaurantes distintos. '
                'El generador evitará repetirlos y dejará comidas pendientes si no hay suficientes opciones.'
            )
        if query_errors and not google_restaurants:
            warnings.append('No se pudo completar la búsqueda de restaurantes en Google Maps.')
    if include_hotel and hotel_source == 'google' and (end - start).days > 0:
        try:
            google_hotels = search_places_for_itinerary(
                'hoteles', state, mun, center=center, include_price=False, page_size=8)
            if not google_hotels:
                warnings.append('Google Maps no devolvió hoteles; el hospedaje quedará pendiente de seleccionar.')
        except PlacesProviderError as exc:
            warnings.append('No se pudo consultar Google Maps para hoteles: ' + str(exc))
        except Exception as exc:
            app.logger.warning('Generador automático: Google hoteles (%s).', type(exc).__name__)
            warnings.append('No se pudo consultar Google Maps para hoteles; el hospedaje quedará pendiente.')

    origin_city = str(p.get('origen_ciudad', '')).strip()[:100]
    origin_coords, origin_coords_source, origin_coords_warning = resolve_origin_coordinates(
        origin_city, origin_state, DESTINOS[origin_state], geocode_location)
    if origin_coords_warning:
        warnings.append(origin_coords_warning)

    budget_recommendation = None
    if budget_mode == 'limite' and include_transport:
        try:
            distance_km = haversine(*origin_coords, *center) if center else None
            budget_recommendation = recommend_transport_for_budget(
                budget=budget_limit,
                distance_km=distance_km,
                people=count,
                nights=max(0, (end - start).days),
                day_count=(end - start).days + 1,
                destination=state,
                municipality=mun,
                include_hotel=include_hotel,
                include_meals=include_meals,
                include_activities=include_activities,
                meal_source=meal_source,
                google_restaurants=google_restaurants,
                points=points,
                activity_preference=activity_preference,
                seed=0,
                center=center,
            )
            mode = budget_recommendation.get('modo_recomendado') or 'autobus'
            warnings.extend(budget_recommendation.get('advertencias') or [])
        except Exception as exc:
            app.logger.exception('No se pudo calcular la recomendación por presupuesto.')
            warnings.append('No se pudo comparar el presupuesto con los medios de transporte; se usará autobús como opción inicial.')
            mode = 'autobus'
    elif budget_mode == 'limite' and not include_transport:
        warnings.append('Elegiste un presupuesto máximo, pero desactivaste el transporte; no se pudo recomendar avión, autobús o automóvil.')

    p = {
        **p,
        'municipio': mun,
        'origen': (origin_city + ', ' if origin_city else '') + origin_state,
        'origin_coords': origin_coords,
        'origin_coords_source': origin_coords_source,
        'medio': mode,
        'num_viajeros': count,
        'integrantes': [x.strip() for x in raw_names],
    }
    options = {
        'incluir_transporte': include_transport,
        'incluir_hospedaje': include_hotel,
        'incluir_comidas': include_meals,
        'incluir_actividades': include_activities,
        'fuente_restaurantes': meal_source,
        'fuente_hospedaje': hotel_source,
        'preferencia_actividades': activity_preference,
        'modo_presupuesto': budget_mode,
        'presupuesto_maximo': budget_limit,
        'meal_seed': 0 if budget_mode == 'limite' else None,
    }
    ref = {'estado': state, 'municipio': mun, 'coords': list(center) if center else None,
           'opciones': options, 'presupuesto_recomendacion': budget_recommendation}
    p['notas'] = '[TP4:' + json.dumps(ref, ensure_ascii=False, separators=(',', ':')) + ']\n' + str(p.get('notas', ''))[:2000]

    with connect() as db:
        tid = create_trip(db, p)
        info = generate(db, tid, p, points, center, rows, options=options,
                        google_restaurants=google_restaurants, google_hotels=google_hotels)
        if info.get('comidas_sin_restaurante'):
            warnings.append(
                f'{info["comidas_sin_restaurante"]} comida(s) quedaron pendientes porque no había suficientes restaurantes distintos. '
                'Puedes buscar otro establecimiento desde cada comida.'
            )
        total = calculated_plan(db, trip(db, tid), rows)['total_recomendado']
        db.execute('UPDATE presupuesto SET monto_total=? WHERE id_viaje=?', (total, tid))

    info['avisos'] = warnings
    info['opciones'] = options
    info['origen_coordenadas_fuente'] = origin_coords_source
    if budget_recommendation:
        info['presupuesto'] = budget_recommendation
    return {
        'id_viaje': tid,
        'fuentes': info,
        'estado_consulta': status,
        'aviso': 'Itinerario creado como borrador editable. Hospedaje y transporte incluyen rangos presupuestarios orientativos, no cotizaciones ni disponibilidad confirmada. El hospedaje supone una habitación para todo el grupo; confirma su capacidad y tarifa con el establecimiento.',
    }


@app.route('/api/<path:subpath>', methods=['GET','POST','PUT','DELETE'])
def api_router(subpath):
    path = '/api/' + subpath
    method = request.method
    qs = request.args
    p = request.get_json(silent=True) or {}

    if path == '/api/municipios-mexico' and method == 'GET':
        state=qs.get('estado','Veracruz')
        if state not in STATES: raise UserError('Estado inválido.')
        names,source=get_municipalities(state,_read_cache,_write_cache)
        return jsonify({'estado':state,'municipios':names,'fuente':source,'completo':source!='parcial'})
    if path == '/api/viajes/automatico' and method == 'POST':
        return jsonify(auto_trip(p)),201

    if path == '/api/municipios-veracruz' and method == 'GET':
        return jsonify({'estados':['Veracruz'], 'municipios':{'Veracruz':list(VERACRUZ_MUNICIPIOS)}, 'actividades':list(MUNICIPAL_CATEGORIAS), 'intereses':list(MUNICIPAL_INTERESES), 'total_municipios':len(VERACRUZ_MUNICIPIOS)})

    if path == '/api/recomendaciones-municipio' and method == 'GET':
        estado = qs.get('estado', 'Veracruz')[:80]
        municipio = qs.get('municipio', 'Catemaco')[:100]
        actividad = qs.get('actividad', 'Naturaleza')[:50]
        interes = qs.get('interes', 'Todos')[:70]
        cerca = qs.get('cerca', '0') == '1'
        result=_municipio_recomendaciones(estado,municipio,actividad,interes,cerca,qs.get('en_linea','1')=='1')
        _upsert_osm_lugares([x for x in result['lugares'] if str(x['id_lugar']).startswith('v42_')])
        return jsonify(result)

    if path == '/api/experiencias' and method == 'GET':
        # Catálogo de referencia, sin afirmar que existe disponibilidad en vivo.
        estado = qs.get('estado', 'Veracruz')
        actividad = qs.get('actividad', 'Pescar')
        if estado != 'Veracruz' or actividad != 'Pescar':
            return jsonify({'experiencias': [], 'actividad': actividad,
                            'estado': estado, 'nota': 'Esta combinación aún no tiene fichas verificadas.'})
        return jsonify({'experiencias': EXPERIENCIAS_VERACRUZ, 'actividad': actividad,
                        'estado': estado, 'permiso_url': PERMISOS,
                        'directorio_url': DIR_CONAPESCA,
                        'nota': 'Zonas de consulta, no salidas contratadas. No hay disponibilidad ni precios en vivo.'})

    if path == '/api/catalogo' and method == 'GET':
        city = qs.get('ciudad','')
        with connect() as db:
            data = rows(db, 'SELECT * FROM lugar WHERE ciudad=? ORDER BY categoria,nombre', (city,)) if city else rows(db, 'SELECT * FROM lugar ORDER BY ciudad,categoria,nombre')
        for item in data:
            verified = curated_first(item['id_lugar'])
            if verified:
                item.update({key: verified[key] for key in ('imagen','credito','licencia','fuente')})
            item['imagen_url'] = item['imagen']
            item['foto_pendiente'] = (item['imagen'] == PHOTO_PLACEHOLDER or str(item['imagen']).endswith('photo-placeholder.svg'))
        return jsonify({'lugares': data, 'destinos': list(DESTINOS.keys()), 'cobertura_entidades': len(DESTINOS)})

    if path == '/api/preferencias' and method == 'GET':
        tid = qs.get('viaje','')
        with connect() as db:
            trip(db, tid)
            return jsonify({'items': rows(db, 'SELECT * FROM preferencia WHERE id_viaje=?', (tid,))})

    if path == '/api/viajes' and method == 'GET':
        with connect() as db:
            alltrips = rows(db, 'SELECT * FROM viaje WHERE id_usuario=? ORDER BY id_viaje DESC', (current_user_id(),))
            for t in alltrips: t['resumen'] = budget_data(db, t['id_viaje'])
        return jsonify({'viajes': alltrips})

    if path == '/api/viajes' and method == 'POST':
        # Optional municipality for manual drafts; preserve dates and explicit reference.
        municipality=str(p.get('municipio','')).strip()
        if municipality:
            state=p.get('destino')
            if state not in DESTINOS or not valid_name(municipality):raise UserError('Estado o municipio inválido.')
            _,center,_,_=national_points(state,municipality)
            if not center:
                center=next(((x['lat'],x['lon']) for x in local_municipal_points(state,municipality) if x.get('municipio_documentado') and x.get('lat') is not None and x.get('lon') is not None),None)
            ref={'estado':state,'municipio':municipality,'coords':list(center) if center else None}
            p['notas']='[TP4:'+json.dumps(ref,ensure_ascii=False,separators=(',',':'))+']\n'+str(p.get('notas',''))[:2000]
        with connect() as db: tid = create_trip(db, p)
        return jsonify({'id_viaje': tid}), 201

    bits = path.strip('/').split('/')

    if len(bits) == 4 and bits[:3] == ['api', 'catalogo', 'galeria'] and method == 'GET':
        with connect() as db:
            return jsonify(gallery_for_place(db, bits[3]))

    if len(bits) == 4 and bits[:3] == ['api', 'catalogo', 'foto'] and method == 'GET':
        with connect() as db:
            return jsonify(commons_photo_for_place(db, bits[3]))

    if len(bits) == 4 and bits[:2] == ['api', 'viajes'] and bits[2].isdigit() and bits[3] == 'lugares' and method == 'POST':
        vid = int(bits[2])
        required(p, ['id_lugar'])
        with connect() as db:
            t = trip(db, vid)
            place = row(db, 'SELECT * FROM lugar WHERE id_lugar=?', (p['id_lugar'],))
            if not place:
                raise UserError('El lugar ya no está disponible en el catálogo.', 404)
            if place['ciudad'] != t['destino']:
                raise UserError('El lugar debe pertenecer al destino del viaje seleccionado.')
            chosen_time = str(p.get('hora_inicio', '10:00'))
            time_value(chosen_time, 'Hora de actividad')
            day_date = p.get('fecha') or t['fecha_inicio']
            parsed = date_value(day_date, 'Fecha de actividad')
            if not (date_value(t['fecha_inicio']) <= parsed <= date_value(t['fecha_fin'])):
                raise UserError('La fecha elegida debe estar dentro del viaje.')
            if str(place['id_lugar']).startswith('exp22_'):
                repeated = row(db, '''SELECT a.id_actividad FROM actividad a
                    JOIN itinerario i ON i.id_itinerario=a.id_itinerario
                    WHERE i.id_viaje=? AND i.fecha=? AND a.lugar_id=?
                          AND a.hora_inicio=? AND a.estado!='cancelada' ''',
                    (vid, day_date, place['id_lugar'], chosen_time))
                if repeated:
                    raise UserError('Esta experiencia ya está añadida a esa hora. Elige otra fecha u horario.', 409)
            day = row(db, 'SELECT * FROM itinerario WHERE id_viaje=? AND fecha=?', (vid, day_date))
            if not day:
                cur_day = db.execute('INSERT INTO itinerario(id_viaje,fecha,titulo,descripcion) VALUES (?,?,?,?)',
                                     (vid, day_date, 'Día de exploración', 'Lugares agregados desde Explorar México.'))
                day_id = cur_day.lastrowid
            else:
                day_id = day['id_itinerario']
            cur_activity = db.execute('''INSERT INTO actividad
                (id_itinerario,nombre,hora_inicio,duracion_min,lugar,costo_estimado,categoria,lugar_id,estado)
                VALUES (?,?,?,?,?,?,?,?,?)''',
                (day_id, place['nombre'], chosen_time, place['duracion_min'],
                 place['nombre'], place['precio_estimado'], place['categoria'], place['id_lugar'], 'planeada'))
            return jsonify({'ok': True, 'id_actividad': cur_activity.lastrowid, 'id_itinerario': day_id}), 201

    if len(bits) >= 3 and bits[:2] == ['api','viajes'] and bits[2].isdigit():
        vid = int(bits[2])
        with connect() as db:
            if len(bits) == 3 and method == 'GET': return jsonify(detail(db, vid))
            if len(bits) == 3 and method == 'DELETE':
                trip(db, vid)
                db.execute('DELETE FROM viaje WHERE id_viaje=? AND id_usuario=?', (vid, current_user_id()))
                return jsonify({'ok': True})
            if len(bits) == 3 and method == 'PUT':
                old = trip(db, vid); merged = {**old, **p}
                if (old.get('notas') or '').startswith('[TP4:') and ']\n' in old['notas'] and 'notas' in p and not str(p['notas']).startswith('[TP4:') and old['destino']==merged['destino']:
                    merged['notas']=old['notas'].split(']\n',1)[0]+']\n'+str(p['notas'])
                required(merged, ['nombre','destino','fecha_inicio','fecha_fin'])
                if merged['destino'] not in DESTINOS: raise UserError('Destino no disponible.')
                if date_value(merged['fecha_fin']) < date_value(merged['fecha_inicio']): raise UserError('Fechas invertidas.')
                count = int(merged['num_viajeros'])
                if not 1<=count<=100: raise UserError('Debes indicar de 1 a 100 viajeros.')
                try: reconcile_trip_plan(db,old,merged,rows)
                except ValueError as err: raise UserError(str(err),409)
                db.execute('UPDATE viaje SET nombre=?,destino=?,fecha_inicio=?,fecha_fin=?,num_viajeros=?,notas=? WHERE id_viaje=? AND id_usuario=?',
                           (merged['nombre'],merged['destino'],merged['fecha_inicio'],merged['fecha_fin'],count,merged.get('notas',''),vid,current_user_id()))
                ensure_trip_plan(db,{**merged,'id_viaje':vid})
                return jsonify({'ok': True})
            if len(bits) == 4 and bits[3] == 'cancelar-viajero' and method == 'POST':
                old = trip(db, vid)
                try: result=cancel_trip_participant(db,old,p.get('id_viajero'),rows)
                except ValueError as err:raise UserError(str(err),409)
                return jsonify(result)
            if len(bits) == 4 and bits[3] == 'recomendaciones' and method == 'GET':
                return jsonify({'lugares': recommend(db, vid, qs.get('lluvia','0') == '1')})
            if len(bits) == 4 and bits[3] == 'ruta' and method == 'GET':
                trip(db, vid)
                day = qs.get('fecha','')
                acts = rows(db, """SELECT a.nombre,a.lugar_id,l.lat,l.lon FROM actividad a
                    JOIN itinerario i ON i.id_itinerario=a.id_itinerario JOIN lugar l ON l.id_lugar=a.lugar_id
                    WHERE i.id_viaje=? AND i.fecha=? AND a.estado!='cancelada'""", (vid,day))
                if acts:
                    ordered=[acts.pop(0)]
                    while acts:
                        here=ordered[-1]
                        j=min(range(len(acts)), key=lambda k:(acts[k]['lat']-here['lat'])**2+(acts[k]['lon']-here['lon'])**2)
                        ordered.append(acts.pop(j))
                else: ordered=[]
                return jsonify({'orden': ordered, 'aviso': 'Orden aproximado por proximidad geográfica; no son rutas, tiempos ni distancias viales.'})

    if path == '/api/presupuesto' and method == 'POST':
        required(p, ['id_viaje','monto_total','moneda'])
        if p['moneda'] != 'MXN': raise UserError('El prototipo calcula pesos mexicanos (MXN).')
        with connect() as db:
            trip(db, p['id_viaje'])
            db.execute('INSERT INTO presupuesto(id_viaje,monto_total,moneda) VALUES (?,?,?) ON CONFLICT(id_viaje) DO UPDATE SET monto_total=excluded.monto_total,moneda=excluded.moneda',
                       (p['id_viaje'], money(p['monto_total']), 'MXN'))
        return jsonify({'ok': True})

    if path == '/api/voto' and method == 'POST':
        required(p, ['id_viajero','id_lugar','decision'])
        if int(p['decision']) not in (-1,1): raise UserError('Voto inválido.')
        with connect() as db:
            traveler = row(db, 'SELECT id_viaje FROM viajero WHERE id_viajero=?', (p['id_viajero'],))
            if not traveler: raise UserError('Viajero desconocido.')
            trip(db, traveler['id_viaje'])
            if not row(db, 'SELECT id_lugar FROM lugar WHERE id_lugar=?', (p['id_lugar'],)): raise UserError('Lugar desconocido.')
            db.execute('INSERT INTO voto(id_viajero,id_lugar,decision) VALUES (?,?,?) ON CONFLICT(id_viajero,id_lugar) DO UPDATE SET decision=excluded.decision',
                       (p['id_viajero'],p['id_lugar'],int(p['decision'])))
        return jsonify({'ok': True})

    if path == '/api/planb' and method == 'POST':
        with connect() as db: return jsonify(planb_preview(db, int(p.get('id_actividad',0)), p.get('motivo','lluvia')))

    if path == '/api/planb/aplicar' and method == 'POST':
        with connect() as db: return jsonify(apply_planb(db, p))

    if path == '/api/exportar' and method == 'GET':
        uid = current_user_id()
        trip_filter = '(SELECT id_viaje FROM viaje WHERE id_usuario=?)'
        with connect() as db:
            content = {
              'usuario': rows(db, 'SELECT id_usuario,nombre,email,creado FROM usuario WHERE id_usuario=?', (uid,)),
              'viaje': rows(db, 'SELECT * FROM viaje WHERE id_usuario=?', (uid,)),
              'hospedaje': rows(db, f'SELECT * FROM hospedaje WHERE id_viaje IN {trip_filter}', (uid,)),
              'transporte': rows(db, f'SELECT * FROM transporte WHERE id_viaje IN {trip_filter}', (uid,)),
              'itinerario': rows(db, f'SELECT * FROM itinerario WHERE id_viaje IN {trip_filter}', (uid,)),
              'actividad': rows(db, f'SELECT a.* FROM actividad a JOIN itinerario i ON i.id_itinerario=a.id_itinerario WHERE i.id_viaje IN {trip_filter}', (uid,)),
              'presupuesto': rows(db, f'SELECT * FROM presupuesto WHERE id_viaje IN {trip_filter}', (uid,)),
              'presupuesto_categoria': rows(db, f'SELECT c.* FROM presupuesto_categoria c JOIN presupuesto p ON p.id_presupuesto=c.id_presupuesto WHERE p.id_viaje IN {trip_filter}', (uid,)),
              'gasto': rows(db, f'SELECT * FROM gasto WHERE id_viaje IN {trip_filter}', (uid,)),
              'viajero': rows(db, f'SELECT * FROM viajero WHERE id_viaje IN {trip_filter}', (uid,)),
              'plan_concepto': rows(db, f'SELECT * FROM plan_concepto WHERE id_viaje IN {trip_filter}', (uid,)),
              'plan_configuracion': rows(db, f'SELECT * FROM plan_configuracion WHERE id_viaje IN {trip_filter}', (uid,)),
              'plan_vinculo': rows(db, f'SELECT * FROM plan_vinculo WHERE id_viaje IN {trip_filter}', (uid,)),
              'plan_aportante': rows(db, f'SELECT * FROM plan_aportante WHERE id_viaje IN {trip_filter}', (uid,)),
              'preferencia': rows(db, f'SELECT * FROM preferencia WHERE id_viaje IN {trip_filter}', (uid,)),
              'voto': rows(db, f'SELECT v.* FROM voto v JOIN viajero t ON t.id_viajero=v.id_viajero WHERE t.id_viaje IN {trip_filter}', (uid,)),
              'alternativa_actividad': rows(db, f'SELECT a.* FROM alternativa_actividad a JOIN actividad x ON x.id_actividad=a.id_actividad JOIN itinerario i ON i.id_itinerario=x.id_itinerario WHERE i.id_viaje IN {trip_filter}', (uid,)),
              'escenario_viaje': rows(db, f'SELECT * FROM escenario_viaje WHERE id_viaje IN {trip_filter}', (uid,)),
              'lugar': rows(db, 'SELECT * FROM lugar ORDER BY ciudad,nombre'),
            }
        return jsonify({'version':'4.3','fecha_exportacion':now(),'datos':content})

    if path == '/api/clima' and method == 'GET':
        tid=qs.get('viaje','')
        if not tid.isdigit():raise UserError('Selecciona un viaje para consultar su clima.')
        with connect() as db:t=trip(db,int(tid))
        state_name=t['destino']; municipality=''; lat=lon=None; coords_fallback=None
        label=state_name+', México'
        notes=t.get('notas') or ''
        if notes.startswith('[TP4:'):
            try:
                ref=json.loads(notes.split(']\n',1)[0][5:]); coords=ref.get('coords')
                if ref.get('estado')==state_name:
                    municipality=str(ref.get('municipio') or '').strip()
                    if coords and len(coords)==2 and all(isinstance(x,(float,int)) for x in coords) and 14<=coords[0]<=33 and -119<=coords[1]<=-86:
                        coords_fallback=(float(coords[0]),float(coords[1]))
            except (ValueError,TypeError,KeyError):pass
        # Prefer the geocoded municipality, then use the coordinates saved with the trip.
        if municipality:
            geo=geocode_location(municipality,state_name)
            if geo: lat,lon=geo['lat'],geo['lon']
        if (lat is None or lon is None) and coords_fallback:
            lat,lon=coords_fallback
        if (lat is None or lon is None) and not municipality:
            if state_name in DESTINOS: lat,lon=DESTINOS[state_name]
            else:
                geo=geocode_location(state_name,'México')
                if geo: lat,lon=geo['lat'],geo['lon']
        if lat is None or lon is None:
            message=('No se pudieron localizar coordenadas para '+municipality+'. Edita el viaje y selecciona otro municipio.' if municipality else 'No se pudieron localizar coordenadas para el destino. Edita el viaje y selecciona un municipio.')
            return jsonify({'clima':None,'es_pronostico_real':False,'nota':message,'ubicacion':(municipality+', ' if municipality else '')+state_name})
        label = (municipality+', ' if municipality else '')+state_name+', México'
        return jsonify(forecast(lat,lon,t['fecha_inicio'],t['fecha_fin'],label))

    if path == '/api/proveedores/vuelos/guardar' and method == 'POST':
        tid=int(p.get('viaje') or 0)
        with connect() as db:
            t=trip(db,tid)
            origin=str(p.get('origen') or '').strip()[:120]
            destination=str(p.get('destino') or '').strip()[:120]
            departure=str(p.get('salida') or '').strip()
            arrival=str(p.get('llegada') or '').strip()
            return_departure=str(p.get('regreso_salida') or '').strip()
            return_arrival=str(p.get('regreso_llegada') or '').strip()
            airline=str(p.get('aerolinea') or '').strip()[:100]
            flight_no=str(p.get('numero_vuelo') or '').strip()[:80]
            provider=str(p.get('proveedor') or 'Google Flights').strip()[:80]
            url=str(p.get('url_proveedor') or '').strip()
            try: total=group_transport_total(money(p.get('precio_total'),'precio total del vuelo'),t['num_viajeros'])['total']
            except ValueError as exc: raise UserError(str(exc))
            if not origin or not destination or not departure or not airline or not url:
                raise UserError('Indica origen, destino, salida, aerolínea y enlace del proveedor.')
            try: url=provider_url(url)
            except ValueError as exc: raise UserError(str(exc))
            dep_dt=dt.datetime.fromisoformat(departure)
            if not (date_value(t['fecha_inicio'])<=dep_dt.date()<=date_value(t['fecha_fin'])):
                raise UserError('La salida del vuelo debe estar dentro de las fechas del viaje.')
            if arrival and dt.datetime.fromisoformat(arrival)<dep_dt: raise UserError('La llegada no puede ser anterior a la salida.')
            if return_departure:
                ret_dt=dt.datetime.fromisoformat(return_departure)
                if ret_dt < dep_dt: raise UserError('El regreso no puede ser anterior a la salida de ida.')
                if not (date_value(t['fecha_inicio'])<=ret_dt.date()<=date_value(t['fecha_fin'])):
                    raise UserError('El vuelo de regreso debe estar dentro de las fechas del viaje.')
                if return_arrival and dt.datetime.fromisoformat(return_arrival)<ret_dt:
                    raise UserError('La llegada del regreso no puede ser anterior a su salida.')
            details={'fuente':'Precio consultado por el usuario en el proveedor','proveedor':provider,
                     'adultos':t['num_viajeros'],'precio_total_grupo':total,'moneda':'MXN',
                     'numero_vuelo':flight_no,'fecha_regreso':str(p.get('fecha_regreso') or ''),'regreso_salida':return_departure,'regreso_llegada':return_arrival,
                     'cotizado_en':now(),'nota':'Precio copiado desde la página del proveedor. Cotización guardada; no es boleto emitido.'}
            cur=db.execute('''INSERT INTO transporte
                (id_viaje,tipo,origen,destino,fecha_hora_salida,fecha_hora_llegada,costo,num_reservacion,
                 proveedor,url_proveedor,moneda,cotizado_en,oferta_id,detalle_tarifa)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (tid,'avion',origin,destination,departure,arrival,total,'',provider,url,'MXN',now(),flight_no,
                 json.dumps(details,ensure_ascii=False)[:12000]))
            return jsonify({'ok':True,'id_transporte':cur.lastrowid,'precio_total':total,
                            'aviso':'Precio registrado desde el proveedor. No se compró ni emitió el boleto.'}),201

    if path == '/api/proveedores/hoteles/guardar' and method == 'POST':
        tid=int(p.get('viaje') or 0)
        with connect() as db:
            t=trip(db,tid)
            name=str(p.get('nombre') or '').strip()[:180]
            address=str(p.get('direccion') or '').strip()[:500]
            checkin=str(p.get('entrada') or t['fecha_inicio'])[:10]
            checkout=str(p.get('salida') or t['fecha_fin'])[:10]
            try:
                rooms=int(p.get('habitaciones') or 1);adults=int(p.get('adultos') or t['num_viajeros']);children=int(p.get('ninos') or 0)
                ages=[int(x.strip()) for x in str(p.get('edades_ninos') or '').split(',') if x.strip()]
            except (ValueError,TypeError): raise UserError('Revisa habitaciones, adultos y edades de los niños.')
            room_type=str(p.get('tipo_habitacion') or '').strip()[:300]
            provider=str(p.get('proveedor') or 'Booking.com').strip()[:80]
            url=str(p.get('url_proveedor') or '').strip()
            try: hotel_amount=hotel_quote_amount(money(p.get('precio_total'),'precio total de la estancia'),rooms)
            except ValueError as exc: raise UserError(str(exc))
            total=hotel_amount['total']
            if not name or not url: raise UserError('Indica el nombre del hotel y el enlace de la oferta consultada.')
            try: url=provider_url(url)
            except ValueError as exc: raise UserError(str(exc))
            try: occupancy=validate_hotel_occupancy(adults,children,ages,t['num_viajeros'],rooms)
            except ValueError as exc: raise UserError(str(exc))
            if date_value(checkout)<=date_value(checkin): raise UserError('La salida del hotel debe ser posterior a la entrada.')
            if date_value(checkin)<date_value(t['fecha_inicio']) or date_value(checkout)>date_value(t['fecha_fin'])+dt.timedelta(days=1):
                raise UserError('La estancia debe coincidir con las fechas del viaje o salir como máximo al día siguiente.')
            per_room=hotel_amount['per_room_for_stay']
            details={'fuente':'Precio consultado por el usuario en el proveedor','proveedor':provider,
                     'adultos':adults,'ninos':children,'edades_ninos':ages,'habitaciones':rooms,'tipo_habitacion':room_type,
                     'precio_total_estancia':total,'precio_por_habitacion_estancia':per_room,
                     'noches':(date_value(checkout)-date_value(checkin)).days,'moneda':'MXN','cotizado_en':now(),
                     'nota':'El total copiado del proveedor ya corresponde a esta ocupación, número de habitaciones y estancia. No se multiplica por pasajeros ni noches.'}
            cur=db.execute('''INSERT INTO hospedaje
                (id_viaje,nombre,direccion,fecha_entrada,fecha_salida,costo,num_reservacion,estado,
                 proveedor,url_proveedor,habitaciones,adultos,precio_por_habitacion,moneda,cotizado_en,oferta_id,detalle_tarifa)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (tid,name,address,checkin,checkout,total,'','pendiente',provider,url,rooms,adults,per_room,'MXN',now(),'',json.dumps(details,ensure_ascii=False)[:12000]))
            return jsonify({'ok':True,'id_hospedaje':cur.lastrowid,'precio_total':total,'precio_por_habitacion':per_room,
                            'habitaciones':rooms,'noches':details['noches'],
                            'aviso':'Precio registrado desde el proveedor. No se ha realizado una reservación ni un pago.'}),201

    if path == '/api/proveedores/autobuses/guardar' and method == 'POST':
        tid=int(p.get('viaje') or 0)
        with connect() as db:
            t=trip(db,tid)
            origin=str(p.get('origen') or '').strip()[:120];destination=str(p.get('destino') or '').strip()[:120]
            provider=str(p.get('proveedor') or 'ADO').strip()[:80]
            departure=str(p.get('salida') or '').strip();arrival=str(p.get('llegada') or '').strip()
            url=str(p.get('url_proveedor') or 'https://www.ado.com.mx/home').strip()
            try: total=group_transport_total(money(p.get('precio_total'), 'precio total de autobús'),t['num_viajeros'])['total']
            except ValueError as exc: raise UserError(str(exc))
            if not origin or not destination or not departure: raise UserError('Indica origen, destino y fecha/hora de salida.')
            try: url=provider_url(url)
            except ValueError as exc: raise UserError(str(exc))
            dep_dt=dt.datetime.fromisoformat(departure)
            if not (date_value(t['fecha_inicio'])<=dep_dt.date()<=date_value(t['fecha_fin'])): raise UserError('La salida del autobús debe estar dentro de las fechas del viaje.')
            if arrival and dt.datetime.fromisoformat(arrival)<dep_dt: raise UserError('La llegada no puede ser anterior a la salida.')
            details={'fuente':'Precio consultado por el usuario en el proveedor','adultos':t['num_viajeros'],
                     'precio_total_grupo':total,'moneda':'MXN','cotizado_en':now(),
                     'nota':'Precio copiado desde la página del operador; no es un boleto comprado.'}
            cur=db.execute('''INSERT INTO transporte
                (id_viaje,tipo,origen,destino,fecha_hora_salida,fecha_hora_llegada,costo,num_reservacion,
                 proveedor,url_proveedor,moneda,cotizado_en,oferta_id,detalle_tarifa)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (tid,'autobus',origin,destination,departure,arrival,total,'',provider,url,'MXN',now(),'',json.dumps(details,ensure_ascii=False)))
            return jsonify({'ok':True,'id_transporte':cur.lastrowid,'precio_total':total,
                            'aviso':'Precio registrado desde el proveedor. No se compró ni reservó el boleto.'}),201

    if len(bits) >= 2 and bits[0] == 'api' and bits[1] in ENTITY:
        table = bits[1]; sqltable, pk, allowed = ENTITY[table]
        rid = int(bits[2]) if len(bits)==3 and bits[2].isdigit() else None
        if method == 'POST' and len(bits)==2:
            data = {k:p[k] for k in allowed if k in p}
            with connect() as db:
                validate_item(db, table, data)
                if table == 'presupuesto_categoria':
                    db.execute('INSERT INTO presupuesto_categoria(id_presupuesto,categoria,monto) VALUES (?,?,?) ON CONFLICT(id_presupuesto,categoria) DO UPDATE SET monto=excluded.monto',
                               (data['id_presupuesto'],data['categoria'],data['monto']))
                    return jsonify({'ok':True}), 201
                keys=list(data.keys())
                if not keys: raise UserError('Campos vacíos.')
                cur=db.execute(f"INSERT INTO {sqltable} ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})", [data[x] for x in keys])
                if table=='transporte' and p.get('vincular_concepto_id'):
                    try: set_ticket_link(db,int(data['id_viaje']),cur.lastrowid,p.get('vincular_concepto_id'),rows)
                    except (ValueError,TypeError) as err:raise UserError(str(err))
                return jsonify({'id':cur.lastrowid}), 201
        if rid is not None and method in ('PUT','DELETE'):
            with connect() as db:
                trip_for_child(db, table, pk, rid)
                if method == 'DELETE':
                    if table=='transporte':
                        # Generated linked ticket is only a draft; deleting it removes the matching plan line too.
                        linked=row(db,"SELECT p.id_concepto,p.nota FROM plan_vinculo v JOIN plan_concepto p ON p.id_concepto=v.id_concepto WHERE v.tipo='transporte' AND v.id_registro=?",(rid,))
                        if linked and 'horario propuesto, no boleto comprado' in (linked['nota'] or ''):
                            db.execute('DELETE FROM plan_concepto WHERE id_concepto=?',(linked['id_concepto'],))
                        db.execute("DELETE FROM plan_vinculo WHERE tipo='transporte' AND id_registro=?",(rid,))
                    db.execute(f'DELETE FROM {sqltable} WHERE {pk}=?', (rid,))
                    return jsonify({'ok':True})
                orig=row(db, f'SELECT * FROM {sqltable} WHERE {pk}=?', (rid,))
                if not orig: raise UserError('Registro no encontrado.',404)
                for key in ('id_viaje','id_itinerario','id_presupuesto'):
                    if key in orig and key in p and str(p[key]) != str(orig[key]):
                        raise UserError('No se puede cambiar el registro a otro viaje.')
                upd={k:p[k] for k in allowed if k in p}
                merged={**orig,**upd}
                validate_item(db, table, merged, orig)
                keys=list(upd.keys())
                if keys: db.execute(f"UPDATE {sqltable} SET {','.join(x+'=?' for x in keys)} WHERE {pk}=?", [merged[x] for x in keys]+[rid])
                if table=='transporte' and 'vincular_concepto_id' in p:
                    try: set_ticket_link(db,int(orig['id_viaje']),rid,p['vincular_concepto_id'],rows)
                    except (ValueError,TypeError) as err:raise UserError(str(err))
                return jsonify({'ok':True})

    raise UserError('Función no encontrada.',404)


# Funciones 3.0 registradas sin eliminar rutas anteriores ni tablas existentes.
register_planner(app, connect, trip, rows, UserError)
register_restaurants(app, DESTINOS)
register_google_places(app, DESTINOS)

if IS_HOSTED and not DATABASE_URL:
    raise RuntimeError('Configura DATABASE_URL con la cadena de conexión de Neon PostgreSQL.')

init_db()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT',8000)), debug=False)
