"""Municipal references for named points already in the bundled tourism catalog.
Shared or uncertain boundaries are omitted; these are references, not live availability.
"""
from catalogo_ampliado import EXPANDED_PLACES
from catalogo_mexico import NATIONAL_PLACES
from municipios_mexico import canonical_municipality, matches
from catalogo_oficial_v42 import official_points
from urllib.parse import urlencode
from collections import defaultdict

# Same order as catalogo_ampliado.PICKS. '-' means deliberately not assigned.
MAP = '''Aguascalientes|Aguascalientes;Aguascalientes;Aguascalientes;Aguascalientes;Aguascalientes;-;Aguascalientes;Aguascalientes;Aguascalientes
Baja California|Tijuana;Ensenada;Ensenada;Tijuana;Ensenada;Ensenada;Tijuana;Tijuana;Playas de Rosarito
Baja California Sur|La Paz;Loreto;Los Cabos;La Paz;Los Cabos;Los Cabos;La Paz;La Paz;Los Cabos
Campeche|Campeche;Campeche;Campeche;-;Campeche;Campeche;Campeche;Campeche;Carmen
Chiapas|San Cristóbal de las Casas;Palenque;San Cristóbal de las Casas;-;-;-;San Cristóbal de las Casas;San Cristóbal de las Casas;San Cristóbal de las Casas
Chihuahua|Chihuahua;Chihuahua;Chihuahua;-;Ocampo;Chihuahua;Chihuahua;Bocoyna;Chihuahua
Ciudad de México|Cuauhtémoc;Miguel Hidalgo;Cuauhtémoc;Miguel Hidalgo;Xochimilco;Cuajimalpa de Morelos;Cuauhtémoc;Coyoacán;Cuauhtémoc
Coahuila|Saltillo;Torreón;Saltillo;Viesca;Cuatro Ciénegas;Saltillo;Torreón;Saltillo;Parras
Colima|Colima;Colima;Colima;Comala;Manzanillo;Comala;Comala;Colima;Manzanillo
Durango|Durango;Durango;Durango;Pueblo Nuevo;Durango;Durango;Durango;Durango;Durango
Estado de México|-;Toluca;Toluca;-;Tenancingo;Valle de Bravo;Toluca;Metepec;Valle de Bravo
Guanajuato|Guanajuato;Guanajuato;León;Guanajuato;León;Guanajuato;Guanajuato;León;San Miguel de Allende
Guerrero|Acapulco de Juárez;Taxco de Alarcón;Taxco de Alarcón;Acapulco de Juárez;Acapulco de Juárez;Pilcaya;Acapulco de Juárez;Taxco de Alarcón;Acapulco de Juárez
Hidalgo|Pachuca de Soto;Pachuca de Soto;Actopan;Huasca de Ocampo;Cardonal;-;Pachuca de Soto;Mineral del Monte;Huasca de Ocampo
Jalisco|Guadalajara;Guadalajara;Guadalajara;-;-;Puerto Vallarta;Guadalajara;Guadalajara;Guadalajara
Michoacán|Morelia;Morelia;Tzintzuntzan;-;Uruapan;Ocampo;Morelia;Uruapan;Pátzcuaro
Morelos|Cuernavaca;Cuernavaca;Tepoztlán;Tepoztlán;Jojutla;-;Tepoztlán;Cuernavaca;Tlayacapan
Nayarit|Tepic;Compostela;Ixtlán del Río;Bahía de Banderas;Bahía de Banderas;Santa María del Oro;Tepic;Bahía de Banderas;San Blas
Nuevo León|Monterrey;Monterrey;Monterrey;Monterrey;San Pedro Garza García;Santa Catarina;Monterrey;Monterrey;Santiago
Oaxaca|Oaxaca de Juárez;-;Oaxaca de Juárez;San Lorenzo Albarradas;Oaxaca de Juárez;-;Oaxaca de Juárez;Oaxaca de Juárez;Oaxaca de Juárez
Puebla|Puebla;Puebla;-;Puebla;Puebla;-;Puebla;Puebla;Puebla
Querétaro|Querétaro;Querétaro;Querétaro;Ezequiel Montes;Querétaro;-;Querétaro;Querétaro;Ezequiel Montes
Quintana Roo|Benito Juárez;Tulum;Cozumel;Benito Juárez;Bacalar;-;Benito Juárez;Benito Juárez;Playa del Carmen
San Luis Potosí|San Luis Potosí;San Luis Potosí;San Luis Potosí;Aquismón;Catorce;San Luis Potosí;San Luis Potosí;San Luis Potosí;Xilitla
Sinaloa|Mazatlán;Culiacán;Mazatlán;Mazatlán;Mazatlán;Culiacán;Mazatlán;Culiacán;Mazatlán
Sonora|Hermosillo;Hermosillo;Álamos;Hermosillo;Hermosillo;-;Hermosillo;Álamos;Guaymas
Tabasco|Centro;Centro;Comalcalco;-;Centro;Tacotalpa;Centro;Paraíso;Tacotalpa
Tamaulipas|Victoria;Victoria;Tampico;Ciudad Madero;Tampico;-;Tampico;Tampico;Ciudad Madero
Tlaxcala|Tlaxcala;Natívitas;Tlaxcala;-;Nanacamilpa de Mariano Arista;Atlangatepec;Tlaxcala;Huamantla;Apizaco
Veracruz|Veracruz;Veracruz;Xalapa;Veracruz;Úrsulo Galván;Catemaco;Veracruz;Xalapa;Boca del Río
Yucatán|Tinum;Santa Elena;Mérida;Tinum;Progreso;Celestún;Mérida;Mérida;Mérida
Zacatecas|Zacatecas;Zacatecas;Zacatecas;Zacatecas;Sombrerete;Zacatecas;Zacatecas;Zacatecas;Jerez'''
ASSIGNMENTS=dict((s,ns.split(';')) for s,ns in (l.split('|') for l in MAP.splitlines()))
INDEX=defaultdict(list)
KEYS=('id_lugar','ciudad','nombre','categoria','etiquetas','lat','lon','imagen','precio_estimado','duracion_min','interior','descripcion','credito','licencia','fuente')

def add(row,municipality):
    state=row[1]; municipality=canonical_municipality(state,municipality)
    if not municipality:return
    x=dict(zip(KEYS,row));x['etiquetas']=x['etiquetas'].split(';');x.update(estado=state,municipio=municipality,actividad=x['categoria'],cerca=False,informacion={},tipo_fuente='Catálogo existente · referencia municipal (verificar acceso)')
    x['fuente']=x['fuente'] or 'https://www.google.com/maps/search/?'+urlencode({'api':1,'query':x['nombre']+', '+municipality+', '+state})
    INDEX[state,municipality].append(x)

seen=defaultdict(int)
for row in EXPANDED_PLACES:
    state=row[1];i=seen[state];seen[state]+=1
    add(row,ASSIGNMENTS[state][i])

# Additional named destinations whose municipal identity is explicit in the existing catalog.
EXTRA={'ags_calvillo':'Calvillo','ags_centro':'Aguascalientes','bc_valle':'Ensenada','bc_bufadora':'Ensenada','bcs_balandra':'La Paz','bcs_arco':'Los Cabos','camp_centro':'Campeche','camp_edzna':'Campeche','chis_palenque':'Palenque','chih_centro':'Chihuahua','cdmx_bellas':'Cuauhtémoc','cdmx_chapultepec':'Miguel Hidalgo','coah_desierto':'Saltillo','coah_dunas':'Viesca','col_comala':'Comala','dgo_centro':'Durango','dgo_mexiquillo':'Pueblo Nuevo','edomex_cosmovitral':'Toluca','gto_alhondiga':'Guanajuato','gto_callejon':'Guanajuato','gro_quebrada':'Acapulco de Juárez','gro_roqueta':'Acapulco de Juárez','hgo_prismas':'Huasca de Ocampo'}
for row in NATIONAL_PLACES:
    if row[0] in EXTRA:add(row,EXTRA[row[0]])

def local_municipal_points(state,municipality,activity='Todas'):
    municipality=canonical_municipality(state,municipality)
    return [*official_points(state,municipality,activity), *[dict(x) for x in INDEX.get((state,municipality),[]) if matches(x,activity)]]
