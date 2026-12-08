/* TravelPlanner Flex 3.1 — selecciones presupuestadas.
   Las tarifas son intervalos orientativos de planeación, NO cotizaciones.
   El programa calcula y guarda exclusivamente en endpoints 3.0 ya existentes. */
'use strict';
const TP31 = (() => {
 const GEO = {"Aguascalientes": [21.8853, -102.2916], "Baja California": [32.5149, -117.0382], "Baja California Sur": [22.8905, -109.9167], "Campeche": [19.8301, -90.5349], "Chiapas": [16.7516, -93.1029], "Chihuahua": [28.6353, -106.0889], "Ciudad de México": [19.4326, -99.1332], "Coahuila": [25.4383, -100.9737], "Colima": [19.2452, -103.7241], "Durango": [24.0277, -104.6532], "Estado de México": [19.257, -99.6557], "Guanajuato": [21.019, -101.2574], "Guerrero": [16.8531, -99.8237], "Hidalgo": [20.1011, -98.7591], "Jalisco": [20.6597, -103.3496], "Michoacán": [19.7008, -101.1844], "Morelos": [18.9242, -99.2216], "Nayarit": [21.5042, -104.8946], "Nuevo León": [25.6866, -100.3161], "Oaxaca": [17.0654, -96.7237], "Puebla": [19.0414, -98.2063], "Querétaro": [20.5888, -100.3899], "Quintana Roo": [21.1619, -86.8515], "San Luis Potosí": [22.1565, -100.9855], "Sinaloa": [23.2494, -106.4111], "Sonora": [29.0729, -110.9559], "Tabasco": [17.9895, -92.9475], "Tamaulipas": [23.7369, -99.1411], "Tlaxcala": [19.3139, -98.2404], "Veracruz": [19.1738, -96.1342], "Yucatán": [20.9674, -89.5926], "Zacatecas": [22.7709, -102.5832]};
 const status = {mode:'', options:[], date:'', old:null, kind:'', origin:'', originTripId:null, lastTicketType:'', search:'', replaceId:null, googlePlaces:[],googleMealNames:{},googleMealPrices:{}};
 const m=n=>money(n);
 const safe=s=>esc(s);
 const midpoint=(lo,hi)=>Math.round(((Number(lo)+Number(hi))/2)/10)*10;
 const maps=(name,region)=>'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(name+', '+region+', México');
 const days=()=>v3Days();
 const t=()=>trip();
 const n=()=>Number(t()?.num_viajeros||1);
 const nights=()=>Math.max(1,v3NumDays(t())-1);
 const selectDay=val=>v3DaySelect(val||v3Day()?.fecha);
 const subtitle='<div class="v31-disclaimer">Rangos de referencia para presupuestar en MXN; no son tarifas en vivo ni garantizan disponibilidad. Revisa precios finales, equipaje, impuestos, coberturas y horarios antes de contratar.</div>';
 const homeButton='<button class="btn outline" type="button" data-action="v31-back">← Cambiar opciones</button>';
 const mealTimes={desayuno:'08:30',comida:'14:00',cena:'20:00'};
 const priceLevelLabel=level=>({PRICE_LEVEL_FREE:'Gratuito',PRICE_LEVEL_INEXPENSIVE:'Económico',PRICE_LEVEL_MODERATE:'Moderado',PRICE_LEVEL_EXPENSIVE:'Elevado',PRICE_LEVEL_VERY_EXPENSIVE:'Muy elevado'}[level]||'No informado');
 const googleMoney=(amount,currency='MXN')=>{
  if(amount===null||amount===undefined||!Number.isFinite(Number(amount)))return '';
  try{return new Intl.NumberFormat('es-MX',{style:'currency',currency:currency||'MXN',maximumFractionDigits:2}).format(Number(amount));}
  catch(_){return `${Number(amount).toFixed(2)} ${currency||''}`.trim();}
 };
 const googlePriceRange=raw=>{
  if(!raw||typeof raw!=='object')return null;
  const min=raw.min===null||raw.min===undefined?null:Number(raw.min);
  const max=raw.max===null||raw.max===undefined?null:Number(raw.max);
  if((min===null||!Number.isFinite(min))&&(max===null||!Number.isFinite(max)))return null;
  const currency=String(raw.currency||'').toUpperCase();
  if(!currency)return null;
  const label=min!==null&&max!==null?`${googleMoney(min,currency)}–${googleMoney(max,currency)}`:min!==null?`Desde ${googleMoney(min,currency)}`:`Hasta ${googleMoney(max,currency)}`;
  const midpoint=min!==null&&max!==null?Math.round((min+max)/2):min!==null?min:null;
  return {min,max,currency,label,midpoint};
 };
 const googleRangeMarkup=raw=>{
  const range=googlePriceRange(raw);
  return range?`<div class="v50-google-place-estimate"><strong>${safe(range.label)}</strong><small>Rango de precios mostrado por Google Maps</small></div>`:`<div class="v50-google-place-estimate is-unavailable"><strong>Precio no disponible</strong><small>Google Maps no proporcionó un rango numérico para esta ficha.</small></div>`;
 };
 const card=o=>`<article class="v31-choice"><div class="v31-choice-main"><span class="v31-emoji">${safe(o.icon||'✦')}</span><div class="v31-grow"><strong>${safe(o.name)}</strong><small>${safe(o.desc||'')}</small>${o.url?`<a href="${safe(o.url)}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()">Comprobar proveedor o ubicación ↗</a>`:''}</div></div><div class="v31-choice-footer"><span><strong>${m(o.lo)}–${m(o.hi)}</strong><small>${safe(o.unit||'referencia por persona')}</small></span><button class="btn primary" data-action="v31-pick" data-id="${o.idx}">Elegir →</button></div></article>`;
 function show(title,options, mode, description='') {
  status.options=options.map((o,i)=>({...o,idx:i}));status.mode=mode;
  showModal(title, `<p class="modal-sub">${safe(description)}</p><div class="v31-options">${status.options.map(card).join('')}</div>${subtitle}<div class="form-actions"><button type="button" class="btn outline" data-action="close">Cerrar</button></div>`,true);
 }
 function menu(){
  const groups=[['boleto_ida','🚌','Ida al destino','Autobús o avión con precio orientativo'],['boleto_regreso','✈','Regreso a casa','Opciones de transporte de vuelta'],['hospedaje','🏨','Hospedaje','Tipos de habitación y noches'],['comida','🍽','Dónde comer','Restaurantes, mercados y presupuesto'],['uber','🚕','Uber y taxi','Traslados cortos, largos o aeropuerto'],['renta_auto','🚙','Rentar automóvil','Económico, sedán o SUV'],['actividad','🌿','Actividad','Lugares y precios de referencia'],['gasolina','⛽','Gasolina','Estimación de combustible'],['casetas','🛣','Casetas','Peajes de ida y vuelta'],['otro','＋','Otro costo','Gasto que no está en las opciones']];
  showModal('¿Qué quieres añadir al día '+(state.dayIndex+1)+'?', `<p class="modal-sub">Primero compara opciones y rangos. Después elige una para calcularla en tu viaje.</p><div class="v3-menu-grid">${groups.map(([kind,ico,title,desc])=>`<button data-action="v31-menu" data-kind="${kind}">${ico}<strong>${safe(title)}</strong><small>${safe(desc)}</small></button>`).join('')}</div>`,true);
 }
 function routeDistance(a,b){const c=GEO[a],d=GEO[b];if(!c||!d)return null;const toRad=x=>x*Math.PI/180;const h=Math.sin(toRad((d[0]-c[0])/2))**2+Math.cos(toRad(c[0]))*Math.cos(toRad(d[0]))*Math.sin(toRad((d[1]-c[1])/2))**2;return Math.round(6371*2*Math.atan2(Math.sqrt(h),Math.sqrt(1-h)));}
 // El estado de residencia se guarda en las notas del boleto (sin crear tablas nuevas).
 // Permite recuperar el regreso incluso después de cerrar sesión o cambiar de equipo.
 function homeOriginFromTickets(type){
  const all=days().flatMap(d=>d.conceptos||[]);
  const primary=type==='boleto_regreso'?'boleto_regreso':'boleto_ida';
  const secondary=primary==='boleto_ida'?'boleto_regreso':'boleto_ida';
  const routes=[...all.filter(c=>c.tipo===primary),...all.filter(c=>c.tipo===secondary)];
  for(const item of routes){
   const note=String(item.nota||'');
   const match=note.match(/(?:Estado de origen habitual|Origen habitual|Origen):\s*([^;\n]+)/i);
   if(match){
    const home=match[1].trim();
    if(Object.prototype.hasOwnProperty.call(GEO,home))return home;
   }
  }
  return '';
 }
 function travelLeg(type,home){
  const destination=t()?.destino||'';
  return type==='boleto_regreso' ? {from:destination,to:home} : {from:home,to:destination};
 }
 function ticketOptions(origin,type=status.kind){
  const destination=t().destino;
  const dist=routeDistance(origin,destination);
  if(dist===null)return [];
  const {from,to}=travelLeg(type,origin);
  const sameState=from===to;
  // Estimación con centros estatales, NO tarifa publicada ni distancia real por carretera.
  const km=Math.max(85,dist*1.35);
  const bus=Math.min(3200,Math.max(190,Math.round((140+km*.72)/50)*50));
  const flight=Math.min(8500,Math.max(950,Math.round((780+dist*.95)/50)*50));
  const route=`${from} → ${to}`;
  const context=sameState?'Mismo estado: indica las ciudades o municipios exactos; el importe es solo una referencia genérica.':`Distancia geográfica entre referencias estatales: ${dist} km (no es la distancia real de la ruta).`;
  return [
   {name:'Autobús económico',desc:`${route}. ${context} Verifica terminales, ruta y horarios.`,lo:Math.round(bus*.72/10)*10,hi:Math.round(bus*1.35/10)*10,unit:'por boleto · estimado',icon:'🚌',url:'https://www.ado.com.mx/'},
   {name:'Autobús ejecutivo',desc:`${route}. ${context} Servicio y disponibilidad sujetos a la ruta.`,lo:Math.round(bus*1.3/10)*10,hi:Math.round(bus*2/10)*10,unit:'por boleto · estimado',icon:'🚍',url:'https://etn.com.mx/'},
   {name:'Vuelo básico',desc:`${route}. ${context} No se presupone vuelo directo; verificar TUA, equipaje, conexiones y aeropuertos.`,lo:Math.round(flight*.7/10)*10,hi:Math.round(flight*1.75/10)*10,unit:'por boleto · estimado',icon:'✈',url:'https://www.google.com/travel/flights'},
   {name:'Vuelo con equipaje',desc:`${route}. ${context} Verifica ruta real, equipaje, TUA e impuestos.`,lo:Math.round(flight*1.15/10)*10,hi:Math.round(flight*2.2/10)*10,unit:'por boleto · estimado',icon:'🧳',url:'https://www.google.com/travel/flights'}
  ];
 }
 function ticket(type){
  status.kind=type;status.old=null;
  if(status.originTripId!==state.tripId||status.lastTicketType!==type){
   // No reutilizar orígenes entre viajes ni suponer que ida y regreso
   // terminan siempre en el mismo lugar (trayectos abiertos).
   status.originTripId=state.tripId;
   status.lastTicketType=type;
   status.origin=homeOriginFromTickets(type);
  }
  const home=status.origin;
  const route=travelLeg(type,home);
  const isReturn=type==='boleto_regreso';
  const label=isReturn?'¿A qué estado regresas?':'¿Desde qué estado sales?';
  const placeholder=isReturn?'Selecciona el estado al que regresas':'Selecciona el estado desde donde sales';
  const options=`<option value="">${placeholder}</option>`+Object.keys(GEO).map(g=>`<option value="${safe(g)}" ${g===home?'selected':''}>${safe(g)}</option>`).join('');
  const explanation=isReturn
   ?'Los boletos de regreso salen del destino de tu viaje y vuelven a la ciudad o estado que indiques. Si ya capturaste la ida, sugerimos automáticamente su origen; puedes cambiarlo.'
   :'Los boletos de ida salen del lugar donde vives o iniciarás el recorrido y llegan a tu destino turístico.';
  const routeText=home?`<div class="v31-picked"><strong>Trayecto ${isReturn?'de regreso':'de ida'}: ${safe(route.from)} → ${safe(route.to)}</strong><span>Los importes son referencias entre estados; confirma ciudades, terminales y aeropuertos exactos antes de comprar.</span></div>`:
   `<div class="v3-muted-box">${isReturn?'Salida: '+safe(t().destino)+' → Destino de regreso: por elegir.':'Origen de ida: por elegir → Destino: '+safe(t().destino)+'.'}</div>`;
  showModal(isReturn?'Comparar boletos de regreso':'Comparar boletos de ida',`<p class="modal-sub">${explanation}</p><label class="v31-field-label" for="v31-origin">${label}</label><select id="v31-origin">${options}</select>${routeText}<div id="v31-route-options">${home?`<div class="v31-options">${ticketOptions(home,type).map((o,i)=>card({...o,idx:i})).join('')}</div>`:'<div class="v3-muted-box">Elige tu estado para comparar opciones.</div>'}</div>${subtitle}`,true);
  status.mode='ticket';status.options=ticketOptions(home,type).map((o,i)=>({...o,idx:i}));
 }
 function transport(type){
  status.kind=type;status.old=null;
  const rent=[{name:'Automóvil económico',desc:'Compacto para recorridos urbanos. Seguro, depósito e impuestos por confirmar.',lo:450,hi:900,unit:'por día por vehículo',icon:'🚗',url:'https://www.booking.com/cars/'},{name:'Sedán mediano',desc:'Más espacio. Consulta conductor, seguros y kilometraje permitido.',lo:650,hi:1250,unit:'por día por vehículo',icon:'🚘',url:'https://www.hertzmexico.com/'},{name:'SUV o familiar',desc:'Verifica capacidad de pasajeros y equipaje antes de reservar.',lo:1100,hi:2300,unit:'por día por vehículo',icon:'🚙',url:'https://www.booking.com/cars/'}];
  const uber=[{name:'Traslado corto',desc:'Ejemplo de trayecto urbano; distancia, tránsito y demanda cambian la tarifa.',lo:65,hi:160,unit:'por auto / trayecto',icon:'🚕',url:'https://www.uber.com/global/es/price-estimate/'},{name:'Traslado mediano',desc:'Ejemplo de trayecto por distintos barrios de la ciudad.',lo:130,hi:300,unit:'por auto / trayecto',icon:'🚕',url:'https://www.uber.com/global/es/price-estimate/'},{name:'Aeropuerto o traslado largo',desc:'Ejemplo ilustrativo; pueden existir suplementos y variaciones.',lo:230,hi:550,unit:'por auto / trayecto',icon:'🚖',url:'https://www.uber.com/global/es/price-estimate/'}];
  const other={gasolina:[{name:'Combustible urbano',desc:'Una provisión para recorrido moderado. Ajusta según distancia y consumo.',lo:250,hi:600,unit:'por vehículo',icon:'⛽'},{name:'Carretera / excursiones',desc:'Trayectos largos. Ajusta al consumo del vehículo.',lo:550,hi:1500,unit:'por vehículo',icon:'⛽'}],casetas:[{name:'Peajes del trayecto',desc:'Provisión provisional; comprueba la ruta y autopistas reales.',lo:100,hi:650,unit:'por vehículo',icon:'🛣'},{name:'Ruta de peaje larga',desc:'Provisión para varios peajes y regreso; revisa si es ida y vuelta.',lo:600,hi:1900,unit:'por vehículo',icon:'🛣'}],otro:[{name:'Otros imprevistos',desc:'Concepto editable.',lo:100,hi:500,unit:'por grupo',icon:'＋'}]};
  show(type==='renta_auto'?'Elige automóvil':type==='uber'?'Compara traslados':type==='gasolina'?'Estimación de gasolina':type==='casetas'?'Previsión de casetas':'Otro gasto',type==='renta_auto'?rent:type==='uber'?uber:other[type]||other.otro,'concept','El importe que elijas se guardará como una previsión editable, sin contratar nada.');
 }
 function hotels(replaceId=null){
  status.kind='hospedaje';status.old=null;status.replaceId=replaceId;
  show('Opciones para hospedarte',[
   {name:'Habitación económica',desc:'Estimación por habitación y noche. No corresponde a un hotel reservado.',lo:550,hi:950,unit:'por habitación / noche',icon:'🛏',url:'https://www.booking.com/'},
   {name:'Hotel de gama media',desc:'Tarifa orientativa por habitación y noche; confirmar impuestos y desayuno.',lo:900,hi:1650,unit:'por habitación / noche',icon:'🏨',url:'https://www.booking.com/'},
   {name:'Hotel familiar o boutique',desc:'Revisar capacidad real por habitación y política de menores.',lo:1450,hi:2800,unit:'por habitación / noche',icon:'🏩',url:'https://www.booking.com/'},
  ],'hotel',`Se presupuestan ${nights()} noches. Puedes editar el alojamiento, cambiar de opción o añadir otra estancia.`);
  const existing=state.detail?.hospedajes||[];
  if(existing.length){
   const html='<section class="v32-lodging-existing"><strong>🏨 Hospedaje ya guardado</strong><p>Editar no añade otro hotel ni duplica tu presupuesto.</p>'+existing.map(h=>`<div class="v32-lodging-row"><span>${safe(h.nombre)} · ${m(h.costo)} · ${safe(h.estado)}</span><button class="btn sm outline" data-action="edit-hostel" data-id="${h.id_hospedaje}">✎ Editar</button>${h.estado==='pendiente'&&!h.num_reservacion?`<button class="btn sm soft" data-action="v31-replace-hotel" data-id="${h.id_hospedaje}">Cambiar opción</button>`:''}</div>`).join('')+'</section>';
   document.querySelector('.modal .v31-options')?.insertAdjacentHTML('beforebegin',html);
  }
  if(replaceId){
   const h=existing.find(x=>x.id_hospedaje===Number(replaceId));
   if(!h||h.estado!=='pendiente'||h.num_reservacion)throw Error('Sólo puedes sustituir una estimación sin reserva. Para otro caso usa Editar.');
   document.querySelector('.modal .v31-options')?.insertAdjacentHTML('beforebegin',`<div class="v32-hotel-replace-note">Cambiarás la estimación de <b>${safe(h.nombre)}</b>; no se agregará otro hotel.</div>`);
  }
 }

 function meals(old=null){
  status.old=old;status.kind=old?.tipo||'comida';
  const typ=status.kind,place=t().destino;
  const kindNames={desayuno:'Desayuno',comida:'Comida',cena:'Cena'};
  const base=typ==='desayuno'?[55,130]:typ==='cena'?[80,200]:[75,180];
  const gastro=state.catalog.filter(p=>p.ciudad===place && classifyPlace(p)==='Gastronomía').slice(0,6);
  const presets=[
   {name:'Mercado o fonda local',desc:'Menú sencillo o antojitos. Previsión por comensal, no un precio de carta.',lo:base[0],hi:base[1],unit:'por persona',icon:'🥘',url:maps('mercados y fondas',place)},
   {name:'Restaurante regional',desc:'Comida en establecimiento formal. Añade bebidas y propina cuando corresponda.',lo:typ==='desayuno'?120:180,hi:typ==='desayuno'?250:420,unit:'por persona',icon:'🍛',url:maps('restaurantes regionales',place)},
   {name:'Restaurante de especialidad',desc:'Referencia alta; menú, horarios y cargos deben verificarse.',lo:typ==='desayuno'?200:350,hi:typ==='desayuno'?450:850,unit:'por persona',icon:'🍽',url:maps('restaurantes de especialidad',place)}
  ];
  for(const p of gastro){presets.push({name:p.nombre,desc:`Zona gastronómica documentada en ${place}. El rango es una previsión por comida, NO una tarifa del establecimiento.`,lo:base[0],hi:typ==='desayuno'?190:350,unit:'presupuesto por persona',icon:'📍',url:maps(p.nombre,place)});}
  show('Dónde '+(typ==='desayuno'?'desayunar':typ==='cena'?'cenar':'comer')+' en '+place,presets,'meal','Elige un tipo de comida o una zona concreta. Podrás cambiar el importe al conocer el menú.');
  const wrapper=document.querySelector('.modal .v31-options');
  if(wrapper){
   const btn=document.createElement('button');btn.type='button';btn.className='btn outline v31-real-food-button';btn.dataset.action='v31-restaurants';
   btn.textContent='🔎 Buscar restaurantes reales en Google Maps';
   wrapper.before(btn);
  }
 }
 async function nearbyRestaurants(){
  const pickedDay=v3Day();
  const site=(pickedDay?.actividades||[]).find(a=>a.lat!=null&&a.lon!=null&&Number.isFinite(Number(a.lat))&&Number.isFinite(Number(a.lon)));
  const near=site?' cerca de '+site.nombre:' en '+t().destino;
  showModal('Buscando restaurantes', '<p class="modal-sub">Consultando Google Maps'+safe(near)+'…</p><div class="v3-muted-box">Se mostrarán establecimientos reales. Google Places no proporciona necesariamente precios de menú, disponibilidad de mesas ni reservaciones.</div>',true);
  const params=new URLSearchParams({destino:t().destino});
  if(site){params.set('lat',site.lat);params.set('lon',site.lon);params.set('q','restaurantes y cafeterías cerca de '+site.nombre);}
  try{
   const res=await api('/api/google-places/search?'+params.toString());
   const places=res.resultados||[];
   if(places.length){
    status.googlePlaces=places;
    const targetType=['desayuno','comida','cena'].includes(status.kind)?status.kind:'comida';
    const targetLabel={desayuno:'desayuno',comida:'comida',cena:'cena'}[targetType];
    const cards=places.map((p,i)=>`<article class="v50-google-place"><div class="v50-google-place-main"><span class="v50-google-icon">🍽</span><div class="v50-google-place-copy"><strong>${safe(p.nombre)}</strong><small>${safe(p.tipo||'Establecimiento')}</small><p>${safe(p.direccion||'Dirección no disponible')}</p></div></div>${googleRangeMarkup(p.price_range)}<div class="v50-google-place-actions"><a href="${safe(p.google_maps_url)}" target="_blank" rel="noopener noreferrer">Ver en Google Maps ↗</a><button type="button" class="btn primary sm" data-action="v31-google-add" data-index="${i}">+ Usar para ${targetLabel}</button></div></article>`).join('');
    const priceAccessNotice=res.price_range_field_requested?`Si una ficha no muestra rango, Google Maps no proporcionó ese dato para ese establecimiento.`:`La clave actual no permitió solicitar el campo priceRange. Este campo pertenece al nivel Enterprise de Places API y puede requerir una clave estándar con facturación habilitada.`;
    showModal('Restaurantes para tu '+targetLabel,`<p class="modal-sub">${places.length} resultados para ${safe(t().destino)}. Al seleccionar uno, reemplazará el espacio de ${targetLabel} del día actual; no se agregará como actividad.</p><div class="v50-google-results">${cards}</div><div class="v50-google-attribution" translate="no">Google Maps</div><p class="v50-google-disclosure">${safe(res.aviso||'Resultados proporcionados por Google Maps.')}</p><p class="v50-google-disclosure">${safe(priceAccessNotice)} No se asignarán rangos genéricos ni precios inventados.</p><p class="v50-google-disclosure"><a href="https://support.google.com/local-listings/answer/9851099" target="_blank" rel="noopener noreferrer">Cómo Google obtiene y utiliza la información de precios ↗</a></p><div class="form-actions"><button type="button" class="btn outline" data-action="v31-back">Volver</button><button type="button" class="btn soft" data-action="v31-osm-fallback">Ver alternativa OpenStreetMap</button></div>`,true);
    return;
   }
   await osmRestaurantsFallback('Google Maps no devolvió resultados para este destino.');
  }catch(err){
   await osmRestaurantsFallback(err.message||'Google Maps no está disponible en este momento.');
  }
 }
 async function osmRestaurantsFallback(reason=''){
  const pickedDay=v3Day();
  const site=(pickedDay?.actividades||[]).find(a=>a.lat!=null&&a.lon!=null&&Number.isFinite(Number(a.lat))&&Number.isFinite(Number(a.lon)));
  const near=site?' cerca de '+site.nombre:' cerca de una ubicación de referencia de '+t().destino;
  let res;
  try{
   const query='/api/opciones/restaurantes?destino='+encodeURIComponent(t().destino)+(site?'&lat='+encodeURIComponent(site.lat)+'&lon='+encodeURIComponent(site.lon):'');
   res=await api(query);
  }catch(err){showModal('No se pudo consultar',`<p class="modal-sub">${safe(reason||err.message||'Los servicios externos no respondieron.')}</p><p>Intenta de nuevo más tarde o abre Google Maps para buscar establecimientos.</p><button class="btn primary" data-action="v31-back">Volver a las opciones</button>`,true);return;}
  const opts=(res.resultados||[]).map(r=>({name:r.nombre,desc:'Registrado en OpenStreetMap. '+(r.cocina?'Cocina: '+r.cocina+'. ':'')+'No se consultan menús, tarifas ni disponibilidad.',lo:r.min,hi:r.max,unit:'referencia general por persona',icon:'🍴',url:r.fuente}));
  if(!opts.length){showModal('Sin resultados externos',`<p class="modal-sub">${safe(reason)}</p><p>No se recibieron establecimientos verificables desde Google Maps ni OpenStreetMap. Esto no significa que no existan restaurantes.</p><button class="btn primary" data-action="v31-back">Volver a las opciones</button>`,true);return;}
  show('Restaurantes registrados en OpenStreetMap'+near,opts,'meal',(reason?reason+' ':'')+(res.aviso||'Nombres registrados en OpenStreetMap; verifica horarios, ubicación y menú antes de visitar.'));
 }
 async function addGoogleRestaurant(index){
  const place=status.googlePlaces[Number(index)];
  const day=v3Day();
  const type=['desayuno','comida','cena'].includes(status.kind)?status.kind:'comida';
  const labels={desayuno:'Desayuno',comida:'Comida',cena:'Cena'};
  if(!place||!place.id)throw Error('El establecimiento seleccionado ya no está disponible. Vuelve a buscarlo.');
  if(!day)throw Error('Primero crea o selecciona un día del itinerario.');
  const meal=(status.old&&status.old.tipo===type)?status.old:(day.conceptos||[]).find(x=>x.tipo===type);
  if(!meal)throw Error('No encontramos el espacio de '+labels[type].toLowerCase()+' en este día. Actualiza el itinerario e inténtalo de nuevo.');
  const defaultPrices={desayuno:100,comida:180,cena:140};
  const isDefault=Boolean(meal.automatico)
    && meal.nombre===labels[type]
    && Number(meal.precio_unitario)===defaultPrices[type]
    && Number(meal.cantidad)===1
    && Number(meal.personas)===Number(trip()?.num_viajeros||1)
    && !meal.hora
    && String(meal.nota||'')==='Referencia editable por persona, NO precio verificado.';
  if(!isDefault&&!confirm('Esto sustituirá la comida guardada actualmente en el espacio de '+labels[type].toLowerCase()+'. ¿Quieres continuar?'))return;

  // Volvemos a consultar la ficha. El rango solo se usa en esta sesión; no se
  // copia a la base de datos. Se conserva el Place ID, que sí puede almacenarse.
  let details=null;
  try{const result=await api('/api/google-places/details?place_id='+encodeURIComponent(place.id));details=result.lugar||null;}catch(_){details=null;}
  const range=googlePriceRange(details?.price_range||place.price_range);
  const isMxn=range?.currency==='MXN';
  const estimate=isMxn&&range.midpoint!==null?Math.round(range.midpoint):0;
  const budgetMessage=range
   ? `Google Maps muestra para ${place.nombre}: ${range.label}${range.currency==='MXN'?' MXN':''}. ${isMxn&&estimate>0?`Se propone ${googleMoney(estimate,'MXN')} por persona como presupuesto personal.`:'La moneda no es MXN o el rango no permite calcular un punto medio; captura el presupuesto en MXN después.'}`
   : 'Google Maps no devolvió un rango numérico para este restaurante. Se agregará con presupuesto pendiente ($0) para que puedas capturarlo después.';
  if(!confirm(`${budgetMessage}

Al continuar se guardará el Place ID y tu presupuesto personal; no se almacenará el rango de Google Maps. ¿Agregar a ${labels[type].toLowerCase()}?`))return;
  const defaultTime=mealTimes[type];
  status.googleMealNames[place.id]=place.nombre;
  status.googleMealPrices[place.id]=range;
  const sourceLabel=range?'Presupuesto personal aceptado por el usuario tras consultar Google Maps.':'Presupuesto pendiente; Google Maps no proporcionó priceRange.';
  const body={
   tipo:type,
   fecha:meal.fecha||day.fecha,
   nombre:place.nombre,
   hora:meal.hora||defaultTime,
   precio_unitario:estimate,
   cantidad:1,
   personas:Number(trip()?.num_viajeros||1),
   incluido:0,
   nota:(`Google Place ID: ${place.id}. ${sourceLabel}`).slice(0,350)
  };
  await api(`/api/viajes/${state.tripId}/plan/conceptos/${meal.id_concepto}`,{method:'PUT',body});
  status.googlePlaces=[];
  status.old=null;
  closeModal();
  await v3Refresh();
  toast(range&&isMxn?`${labels[type]} actualizada con ${place.nombre} y presupuesto personal de ${googleMoney(estimate,'MXN')} por persona.`:`${labels[type]} actualizada con ${place.nombre}. Presupuesto pendiente de completar.`);
 }
 async function showGoogleRestaurantDetails(placeId){
  const result=await api('/api/google-places/details?place_id='+encodeURIComponent(placeId));
  const p=result.lugar;
  const range=googlePriceRange(p.price_range);
  const rangeHtml=range?`<div class="v50-google-estimate"><strong>Rango de precios de Google Maps: ${safe(range.label)}</strong><small>Moneda: ${safe(range.currency)}. Este dato se consulta en vivo y no se guarda en la base de datos.</small></div>`:'<div class="v50-google-estimate is-unavailable"><strong>Rango de precios no disponible</strong><small>Google Places no devolvió priceRange para esta ficha o la clave actual no tiene acceso al campo Enterprise.</small></div>';
  const hours=(p.horarios||[]).length?`<div class="v50-google-hours"><strong>Horarios habituales publicados</strong>${p.horarios.map(x=>`<small>${safe(x)}</small>`).join('')}</div>`:'<p class="v50-google-disclosure">Google no proporcionó horarios habituales para esta ficha.</p>';
  const level=p.price_level?`<p>Nivel de precio de Google: <strong>${safe(priceLevelLabel(p.price_level))}</strong></p>`:'';
  showModal('Ficha del restaurante',`<div class="v50-google-detail"><span class="v50-google-icon">🍽</span><h3>${safe(p.nombre)}</h3><p>${safe(p.tipo||'Establecimiento')}</p><p>${safe(p.direccion||'Dirección no disponible')}</p>${level}${rangeHtml}${hours}<a class="btn primary" href="${safe(p.google_maps_url)}" target="_blank" rel="noopener noreferrer">Abrir en Google Maps ↗</a><div class="v50-google-attribution" translate="no">Google Maps</div></div><p class="v50-google-disclosure"><a href="https://support.google.com/local-listings/answer/9851099" target="_blank" rel="noopener noreferrer">Cómo Google obtiene y utiliza la información de precios ↗</a></p>`,true);
 }


 function activities(placeId=null){
  status.kind='actividad';status.old=null;
  const focus=placeId?state.catalog.find(p=>p.id_lugar===placeId):null;
  const pool=focus?[focus]:state.catalog.filter(p=>p.ciudad===t().destino && classifyPlace(p)!=='Gastronomía').slice(0,12);
  const opts=pool.map(p=>{
   const known=Number(p.precio_estimado)>0;
   const indoor=p.interior==1;
   const lo=known?Math.max(0,Math.round(Number(p.precio_estimado)*.7/10)*10):(p.categoria==='Naturaleza'?90:60);
   const hi=known?Math.round(Number(p.precio_estimado)*1.5/10)*10:(p.categoria==='Naturaleza'?420:280);
   return {name:p.nombre,desc:`${p.categoria} · ${p.ciudad}. ${known?'Costo del catálogo sujeto a verificación':'Sin precio oficial verificado; presupuesto general de actividad'}.`,lo,hi,unit:'por persona · referencia',icon:indoor?'🏛':'🌿',placeId:p.id_lugar,url:maps(p.nombre,p.ciudad)};
  });
  if(!focus)opts.push({name:'Recorrido guiado opcional',desc:'Una opción abierta para añadir una experiencia todavía sin proveedor confirmado.',lo:200,hi:750,unit:'por persona',icon:'🗺'});
  show(focus?'Presupuesta tu visita':'Actividades para '+t().destino,opts,'activity','Elige un atractivo o tipo de experiencia. Modifica después la tarifa real y el número de participantes.');
 }
 function pick(i){
  const o=status.options[Number(i)];if(!o)return;
  status.selected=o;
  const isMeal=status.mode==='meal',isHotel=status.mode==='hotel',isActivity=status.mode==='activity';
  const isRent=status.kind==='renta_auto',isTicket=status.mode==='ticket';
  const unit=midpoint(o.lo,o.hi);
  const q=isHotel?nights():isRent?v3NumDays(t()):1;
  const persons=isMeal||isTicket||isActivity?n():1;
  const label=isHotel?'Noches de estancia':isRent?'Días de renta':isTicket?'Boletos por viajero':'Cantidad de servicios';
  const old=status.old;
  const defaultTicketDate=isTicket?(status.kind==='boleto_regreso'?t().fecha_fin:t().fecha_inicio):v3Day()?.fecha;
  const dateInput=isMeal?`<input type="hidden" name="fecha" value="${safe(old.fecha)}"><p class="v31-locked-date">${dateES(old.fecha)} · para cambiar de día, edita la comida correspondiente de ese día.</p>`:selectDay(defaultTicketDate);
  const leg=isTicket?travelLeg(status.kind,status.origin):null;
  const ticketName=isTicket?`${o.name} · ${leg.from} → ${leg.to}`:o.name;
  const ticketCities=isTicket?`<div class="field"><label>Ciudad / municipio de salida (opcional)</label><input name="ciudad_salida" maxlength="80" placeholder="Ej. Boca del Río"></div><div class="field"><label>Ciudad / municipio de llegada (opcional)</label><input name="ciudad_llegada" maxlength="80" placeholder="Ej. Xalapa"></div>`:'';
  showModal('Presupuestar · '+o.name,`<div class="v31-picked"><strong>${safe(o.name)}</strong><span>Rango de referencia: ${m(o.lo)} a ${m(o.hi)} ${safe(o.unit||'')}</span>${o.url?`<a href="${safe(o.url)}" target="_blank" rel="noopener noreferrer">Consultar precios o ubicación ↗</a>`:''}</div><form id="v31-option-form"><div class="form-grid"><div class="field full"><label>Nombre o descripción</label><input name="nombre" maxlength="140" required value="${safe(isMeal?(status.kind==='desayuno'?'Desayuno':status.kind==='cena'?'Cena':'Comida')+' · '+o.name:ticketName)}"></div><div class="field"><label>Día del itinerario</label>${dateInput}</div><div class="field"><label>Hora (opcional)</label><input name="hora" type="time" value="${isMeal?(status.kind==='desayuno'?'08:30':status.kind==='cena'?'20:00':'14:30'):'10:00'}"></div><div class="field"><label>Precio ${isHotel?'por habitación/noche':isRent?'por día':isTicket?'por boleto':isMeal||isActivity?'por persona':'por servicio'} (MXN)</label><input name="precio_unitario" type="number" min="0" max="1000000" step="0.01" value="${unit}" required></div><div class="field"><label>${label}</label><input name="cantidad" type="number" min="1" max="365" step="1" value="${q}" required></div>${isHotel?`<div class="field"><label>Habitaciones que necesitas</label><input name="habitaciones" type="number" min="1" max="20" step="1" value="1" required></div>`:`<div class="field"><label>Personas que consumen o pagan esta unidad</label><input name="personas" type="number" min="1" max="${n()}" step="1" value="${persons}" required></div>`}<div class="field"><label>¿Está incluido en otro pago?</label><select name="incluido"><option value="0">No, contar el costo</option><option value="1">Sí, costo adicional $0</option></select></div>${ticketCities}<div class="field full"><label>Nota</label><textarea name="nota" maxlength="350">Rango orientativo: ${o.lo}–${o.hi} MXN. ${isHotel?'Estimación por habitación/noche. El total se calcula por noches × habitaciones, no por número de viajeros.':isTicket?'Estado de origen habitual: '+status.origin+'; Ruta: '+leg.from+' → '+leg.to+'; ciudades, terminales y disponibilidad por confirmar.':'Confirmar precio real antes del viaje.'}</textarea></div></div><div class="v31-live-total">Costo previsto para tu viaje: <strong id="v31-total">${m(unit*q*(isHotel?1:persons))}</strong></div>${subtitle}<div class="form-actions">${homeButton}<button class="btn primary" type="submit">${isMeal?'Actualizar esta comida':'Añadir al presupuesto'} →</button></div></form>`,true);
 }
 async function save(form){
  const p=Object.fromEntries(new FormData(form).entries());const o=status.selected;const isMeal=status.mode==='meal',isHotel=status.mode==='hotel',isActivity=status.mode==='activity';
  const price=Number(p.precio_unitario),quantity=Number(p.cantidad),people=isHotel?1:Number(p.personas),rooms=isHotel?Number(p.habitaciones||1):1;
  if(!Number.isFinite(price)||price<0||!Number.isFinite(quantity)||quantity<=0||!Number.isInteger(people)||people<1||people>n()||!Number.isInteger(rooms)||rooms<1||rooms>20)throw Error('Revisa precio, cantidad, habitaciones y personas.')
  if(p.fecha<t().fecha_inicio||p.fecha>t().fecha_fin)throw Error('Día fuera de las fechas del viaje.');
  if(isHotel){
    const existing=state.detail?.hospedajes||[];
    const replace=existing.find(x=>x.id_hospedaje===Number(status.replaceId));
    const data={id_viaje:state.tripId,nombre:p.nombre+' (presupuesto, sin reserva)',direccion:'Alojamiento a confirmar',fecha_entrada:t().fecha_inicio,fecha_salida:t().fecha_fin,costo:Math.round(price*quantity*rooms*100)/100,num_reservacion:'',estado:'pendiente',habitaciones:rooms,adultos:n(),precio_por_habitacion:price,moneda:'MXN',detalle_tarifa:'Estimación manual: tarifa por habitación/noche × noches × habitaciones. No se multiplica por pasajeros.'};
    if(replace){
      if(replace.estado!=='pendiente'||replace.num_reservacion)throw Error('No se puede sustituir una reservación confirmada. Selecciona Editar.');
      await api('/api/hospedaje/'+replace.id_hospedaje,{method:'PUT',body:{nombre:data.nombre,costo:data.costo,habitaciones:data.habitaciones,adultos:data.adultos,precio_por_habitacion:data.precio_por_habitacion,detalle_tarifa:data.detalle_tarifa}});
    }else{
      if(existing.length&&!confirm('Ya tienes alojamiento. Agregar otro sumará ambas estancias; si quieres cambiar la opción anterior usa «Cambiar opción». ¿Agregar uno nuevo?'))return;
      await api('/api/hospedaje',{method:'POST',body:data});
    }
  } else if(isActivity){
    const idx=days().find(d=>d.fecha===p.fecha);if(!idx)throw Error('Día no disponible.');
    let cost=Math.round(price*quantity*people*100)/100;
    if(o.placeId){
      const r=await api(`/api/viajes/${state.tripId}/lugares`,{method:'POST',body:{id_lugar:o.placeId,fecha:p.fecha,hora_inicio:p.hora||'10:00'}});
      if(r.id_actividad)await api(`/api/actividad/${r.id_actividad}`,{method:'PUT',body:{costo_estimado:cost,nombre:p.nombre}});
    } else {
      await api('/api/actividad',{method:'POST',body:{id_itinerario:idx.id_itinerario,nombre:p.nombre,hora_inicio:p.hora||'10:00',duracion_min:120,lugar:t().destino,costo_estimado:cost,categoria:'Otros',estado:'planeada'}});
    }
  } else {
    const type=status.kind;
    if(status.mode==='ticket'){
      if(!status.origin||!GEO[status.origin])throw Error('Indica el estado de origen o regreso.');
      const leg=travelLeg(type,status.origin);
      const departure=String(p.ciudad_salida||'').trim();
      const arrival=String(p.ciudad_llegada||'').trim();
      const from=departure?`${departure}, ${leg.from}`:leg.from;
      const to=arrival?`${arrival}, ${leg.to}`:leg.to;
      const defaultName=`${status.selected.name} · ${leg.from} → ${leg.to}`;
      if(p.nombre===defaultName)p.nombre=`${status.selected.name} · ${from} → ${to}`.slice(0,140);
      // Origen habitual primero para recuperarlo al abrir otro día o dispositivo.
      p.nota=`Estado de origen habitual: ${status.origin}; Ruta: ${from} → ${to}; Referencia, no tarifa confirmada. ${p.nota||''}`.slice(0,350);
    }
    const body={tipo:type,fecha:p.fecha,nombre:p.nombre,hora:p.hora,precio_unitario:price,cantidad:quantity,personas:people,incluido:Number(p.incluido),nota:p.nota};
    let url=`/api/viajes/${state.tripId}/plan/conceptos`;const old=status.old;
    if(isMeal){if(!old)throw Error('La comida no existe en el itinerario.');url+='/'+old.id_concepto;}
    await api(url,{method:isMeal?'PUT':'POST',body});
  }
  const day=p.fecha;closeModal();await v3Refresh();let idx=days().findIndex(d=>d.fecha===day);if(idx>=0)state.dayIndex=idx;go('planificar');toast(isMeal?'Comida actualizada con su costo por persona.':'Opción añadida al presupuesto.');
 }
 async function handle(action,el){
  if(action==='v31-menu'){
    const kind=el.dataset.kind;
    if(['boleto_ida','boleto_regreso'].includes(kind))ticket(kind);
    else if(kind==='hospedaje')hotels();
    else if(kind==='actividad')activities();
    else if(kind==='comida'){
      const meal=v3Day()?.conceptos.find(x=>x.tipo==='comida');if(meal)meals(meal);
    }else transport(kind);
    return;
  }
  if(action==='v31-pick')return pick(el.dataset.id);
  if(action==='v31-replace-hotel')return hotels(Number(el.dataset.id));
  if(action==='v31-open-meal-search'){
    const meal=(v3Day()?.conceptos||[]).find(x=>x.id_concepto===Number(el.dataset.id));
    if(!meal||!['desayuno','comida','cena'].includes(meal.tipo))throw Error('No encontramos esa comida en el día actual.');
    meals(meal);
    return;
  }
  if(action==='v31-restaurants')return await nearbyRestaurants();
  if(action==='v31-osm-fallback')return await osmRestaurantsFallback('Alternativa de búsqueda solicitada.');
  if(action==='v31-google-add')return await addGoogleRestaurant(el.dataset.index);
  if(action==='v31-google-details')return await showGoogleRestaurantDetails(el.dataset.placeId);
  if(action==='v31-back'){
    if(status.mode==='ticket')ticket(status.kind);
    else if(status.mode==='meal')meals(status.old);
    else if(status.mode==='hotel')hotels();
    else if(status.mode==='activity')activities(status.selected?.placeId||null);
    else transport(status.kind);
    return;
  }
 }
 function recalc(form){
  const n1=Number(form.elements.precio_unitario?.value)||0,n2=Number(form.elements.cantidad?.value)||0,n3=form.elements.personas?(Number(form.elements.personas.value)||0):1;
  const included=Number(form.elements.incluido?.value)||0;
  const node=document.getElementById('v31-total');const rooms=Number(form.elements.habitaciones?.value)||1;if(node)node.textContent=m(included?0:n1*n2*n3*rooms);
 }
 return {menu,meals,activities,hotels,transport,ticket,handle,save,recalc,status};
})();
