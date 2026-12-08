/* TravelPlanner Flex — interfaz sin dependencias externas. JS para la vista; Python para datos. */
'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const state={tab:'inicio',trips:[],tripId:null,detail:null,catalog:[],destinations:[],filter:'Todos',city:'Veracruz',exploreDestination:null,exploreMode:'lugares',catalogSearch:'',transportOrigin:'',photoRequests:{},draft:null,pendingPlaceId:null,pendingRecommendation:null,authed:false,modal:null,voter:null,weather:null,csrf:null,gallery:null,experiences:[],experienceMode:'Pescar',experienceRegion:'Veracruz',experienceZone:'Todas',experienceType:'Todas',experienceLevel:'Todos',experiencePhotoIndex:0,experienceDetail:null,municipioEstado:'Veracruz',municipioNombre:'Catemaco',municipioActividad:'Todas',municipioInteres:'Todos',municipioOrden:'puntaje',municipioResultados:[],municipioCargando:false,municipioCargado:false,municipioInfo:null,municipioExplicacion:null,municipioNombres:[],municipioFiltroCerca:false,municipioCatalogoCargado:false};
const money=n=>new Intl.NumberFormat('es-MX',{style:'currency',currency:'MXN',maximumFractionDigits:0}).format(Number(n)||0);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const dateES=s=>{if(!s)return 'Sin fecha';const [y,m,d]=String(s).slice(0,10).split('-');return `${d}/${m}/${y}`};
const classifyPlace=p=>p?.categoria==='Gastronomía'?'Gastronomía':(['Naturaleza','Paseo','Aire libre'].includes(p?.categoria)?'Aire libre':'Cultura');
const mapsForPlace=p=>'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent((p?.nombre||'')+', '+(p?.ciudad||'')+', México');
const restaurantsNear=p=>'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent('restaurantes cerca de '+(p?.nombre||'')+', '+(p?.ciudad||'')+', México');
function commonsImageURL(raw, source){
 const image=String(raw||'');
 if(!image.startsWith('https://upload.wikimedia.org/'))return image;
 const page=String(source||'');
 const prefix='https://commons.wikimedia.org/wiki/File:';
 try{
   let name='';
   if(page.startsWith(prefix))name=decodeURIComponent(page.slice(prefix.length).split('?')[0]);
   else{
     // Algunos registros antiguos no tienen página de fuente, pero conservan
     // una URL directa de Wikimedia con el nombre original del fichero.
     const filename=image.split('?')[0].split('/').pop();
     name=decodeURIComponent(filename||'').replace(/^\d+px-/, '');
   }
   name=name.replace(/ /g,'_');
   if(!name||name.includes('/')||name.includes('\\'))return image;
   return 'https://commons.wikimedia.org/wiki/Special:Redirect/file/'+encodeURIComponent(name)+'?width=960';
 }catch(_){return image}
}
function brokenPhoto(el){
 const backup=el.dataset.originalPhoto;
 if(backup&&el.dataset.photoFallback!=='1'&&el.src!==backup){
   el.dataset.photoFallback='1';el.src=backup;return;
 }
 el.onerror=null;el.src='/static/img/photo-placeholder.svg';
}
const img=l=>commonsImageURL(l?.imagen||'/static/img/photo-placeholder.svg',l?.fuente);
const photo=(src,cl='card-img',alt='Fotografía del lugar')=>`<img loading="lazy" class="${cl}" src="${esc(src)}" alt="${esc(alt)}" onerror="brokenPhoto(this)">`;
function showResolvedPlacePhoto(node){
 const box=node?.closest('.place-photo-fallback');
 if(box&&!node.src.includes('photo-placeholder.svg'))box.classList.add('loaded');
}
function placePhotoWrap(p){
 const missing=!(p?.imagen)||String(p.imagen).endsWith('photo-placeholder.svg');
 if(!missing) return placePhoto(p);
 const icon=classifyPlace(p)==='Gastronomía'?'🍽':classifyPlace(p)==='Aire libre'?'🌿':'🏛';
 return `<div class="place-photo-fallback">${placePhoto(p)}<div class="place-photo-fallback-inner"><span class="place-photo-symbol" aria-hidden="true">${icon}</span><strong>${esc(p.nombre)}</strong><span>Fotografía pendiente de verificar</span><a href="${mapsForPlace(p)}" target="_blank" rel="noopener noreferrer">📷 Ver fotos reales en Maps ↗</a></div></div>`;
}

function placePhoto(place,cl='card-img'){const src=img(place);const pending=(!src||src==='/static/img/photo-placeholder.svg'||src.endsWith('photo-placeholder.svg'))&&!place?.foto_intentada;return `<img loading="lazy" class="${cl}" src="${esc(src)}" alt="Fotografía de ${esc(place?.nombre||'destino')}" ${pending?`data-place-photo="${esc(place?.id_lugar||'')}"`:''} data-original-photo="${esc(place?.imagen||'')}" onerror="brokenPhoto(this)">`}
async function hydratePlacePhotos(){
 const groups=new Map();
 for(const node of document.querySelectorAll('[data-place-photo]:not([data-photo-requested])')){
   const id=node.dataset.placePhoto;
   if(!id)continue;
   node.dataset.photoRequested='1';
   node.addEventListener('load',()=>showResolvedPlacePhoto(node));
   if(!groups.has(id))groups.set(id,[]);
   groups.get(id).push(node);
 }
 const entries=[...groups];
 for(let i=0;i<entries.length;i+=3){
   await Promise.all(entries.slice(i,i+3).map(async ([id,nodes])=>{
     const place=placeById(id);
     if(state.photoRequests[id]){
       if(place?.imagen&&place.imagen!=='/static/img/photo-placeholder.svg'){
         nodes.forEach(n=>{n.dataset.originalPhoto=place.imagen;n.src=commonsImageURL(place.imagen,place.fuente)});
       }
       return;
     }
     state.photoRequests[id]=true;
     try{
       const result=await api('/api/catalogo/foto/'+encodeURIComponent(id));
       if(place)Object.assign(place,result,{foto_intentada:!result.encontrada});
       nodes.forEach(n=>{
         if(result.imagen&&result.imagen!=='/static/img/photo-placeholder.svg'){
           n.dataset.originalPhoto=result.imagen;
           n.src=commonsImageURL(result.imagen,result.fuente);
         }else n.removeAttribute('data-place-photo');
       });
     }catch(_){
       if(place)place.foto_intentada=true;
       nodes.forEach(n=>n.removeAttribute('data-place-photo'));
     }
   }));
 }
}
// Los nombres de Google se vuelven a consultar usando el Place ID guardado.
// No copiamos nombres ni direcciones de Google a la base de datos.
function v3GooglePriceRangeLabel(range){
 if(!range||typeof range!=='object')return 'Rango de precios no disponible en Google Maps';
 const min=range.min===null||range.min===undefined?null:Number(range.min);
 const max=range.max===null||range.max===undefined?null:Number(range.max);
 const currency=String(range.currency||'').toUpperCase();
 if(!currency||((min===null||!Number.isFinite(min))&&(max===null||!Number.isFinite(max))))return 'Rango de precios no disponible en Google Maps';
 const fmt=value=>{try{return new Intl.NumberFormat('es-MX',{style:'currency',currency,maximumFractionDigits:2}).format(value)}catch(_){return `${value} ${currency}`}};
 const label=min!==null&&max!==null?`${fmt(min)}–${fmt(max)}`:min!==null?`Desde ${fmt(min)}`:`Hasta ${fmt(max)}`;
 return `Rango Google Maps: ${label}`;
}
async function hydrateGoogleMealNames(){
 const nodes=[...document.querySelectorAll('[data-google-place-name][data-place-id], [data-google-place-price][data-place-id]')];
 const ids=[...new Set(nodes.map(n=>n.dataset.placeId).filter(Boolean))];
 for(const id of ids){
  try{
   const result=await api('/api/google-places/details?place_id='+encodeURIComponent(id));
   const place=result.lugar||{};
   const name=place.nombre||'Restaurante de Google Maps';
   if(typeof TP31!=='undefined'&&TP31.status){TP31.status.googleMealNames[id]=name;TP31.status.googleMealPrices[id]=place.price_range||null;}
   nodes.filter(n=>n.dataset.placeId===id&&n.isConnected).forEach(n=>{
    if(n.hasAttribute('data-google-place-name'))n.textContent=name;
    if(n.hasAttribute('data-google-place-price'))n.textContent=v3GooglePriceRangeLabel(place.price_range);
   });
  }catch(_){
   nodes.filter(n=>n.dataset.placeId===id&&n.isConnected).forEach(n=>{
    if(n.hasAttribute('data-google-place-name')&&(!n.textContent||n.textContent.includes('Consultando')))n.textContent=n.dataset.googlePlaceKind==='hotel'?'Hotel sugerido en Google Maps':'Restaurante guardado desde Google Maps';
    if(n.hasAttribute('data-google-place-price'))n.textContent='Rango de precios no disponible en Google Maps';
   });
  }
 }
}
const tag=(s,cl='')=>`<span class="pill ${cl}">${esc(s)}</span>`;
function toast(msg,error=false){let el=document.createElement('div');el.className='toast'+(error?' err':'');el.textContent=msg;$('#toast-root').append(el);setTimeout(()=>el.remove(),4500)}
async function api(url,options={}){const method=(options.method||'GET').toUpperCase();const secure=method!=='GET'&&state.csrf?{'X-CSRF-Token':state.csrf}:{};const opts={...options,credentials:'same-origin',headers:{'Content-Type':'application/json',...secure,...(options.headers||{})}};if(options.body && typeof options.body!=='string')opts.body=JSON.stringify(options.body);
 const r=await fetch(url,opts);let d;try{d=await r.json()}catch{throw Error('El servidor no respondió correctamente.')}if(!r.ok)throw Error(d.error||'Error de conexión');return d}
function fail(err){toast(err.message||'Ocurrió un error',true)}
async function init(){try{let res=await api('/api/estado');state.csrf=res.csrf;if(res.autenticado)await authDone();else{$('#login').classList.remove('hidden');$('#shell').classList.add('hidden')}}catch(e){fail(e)}}
async function authDone(){state.authed=true;$('#login').classList.add('hidden');$('#shell').classList.remove('hidden');let cat=await api('/api/catalogo');state.catalog=cat.lugares;state.destinations=cat.destinos||[];const xp=await api('/api/experiencias?estado=Veracruz&actividad=Pescar');state.experiences=xp.experiencias||[];await loadTrips();if(!state.exploreDestination)state.exploreDestination=trip()?.destino||'Veracruz';render()}
async function loadTrips(id){const x=await api('/api/viajes');state.trips=x.viajes;const ids=state.trips.map(t=>t.id_viaje);if(id && ids.includes(Number(id)))state.tripId=Number(id);else if(!ids.includes(state.tripId))state.tripId=ids[0]||null;await loadDetail()}
async function loadDetail(){if(!state.tripId){state.detail=null;state.plan=null;return}state.detail=await api('/api/viajes/'+state.tripId);state.plan=await api('/api/viajes/'+state.tripId+'/plan');if(!state.voter || !state.detail.viajeros.some(v=>v.id_viajero===state.voter))state.voter=state.detail.viajeros[0]?.id_viajero||null}
function trip(){return state.detail?.viaje||null}
function placeById(id){return state.catalog.find(l=>l.id_lugar===id)}
function renderNav(){let sel=$('#trip-select');sel.innerHTML=state.trips.length?state.trips.map(t=>`<option value="${t.id_viaje}" ${t.id_viaje===state.tripId?'selected':''}>${esc(t.nombre)}</option>`).join(''):'<option value="">Sin viajes</option>';
 $$('[data-nav]').forEach(x=>x.classList.toggle('active',x.dataset.nav===state.tab))}
function render(){renderNav();let content={inicio:v3Landing,planificar:v3Planner,resumen:v3Summary,mas:v3More,explorar:explore,municipios:municipiosPage,experiencias:experiences,agenda:agenda,reservas:reservations,finanzas:v3Payments,grupo:group,ajustes:settings}[state.tab]||v3Landing;$('#content').innerHTML=content();renderDock();hydratePlacePhotos();hydrateGoogleMealNames()}
function go(tab){if(tab==='explorar'&&!state.exploreDestination)state.exploreDestination=trip()?.destino||'Veracruz';state.tab=tab;state.filter='Todos';render();if(tab==='municipios'&&!state.municipioCatalogoCargado)loadMunicipalList();window.scrollTo({top:0,behavior:'smooth'})}
function header(eyebrow,title,sub,button=''){return `<div class="titlebar"><div><span class="eyebrow">${eyebrow}</span><h2>${title}</h2><p>${sub}</p></div>${button}</div>`}
function empty(label='Primero crea un viaje',sub='Tu siguiente aventura empieza con un destino y unas fechas.'){
 return `<div class="empty"><div class="big">✈</div><h3>${label}</h3><p>${sub}</p><button class="btn primary" data-action="newtrip">+ Crear viaje</button></div>`}
function tripTiles(){if(!state.trips.length)return empty();return `<div class="grid grid-2">${state.trips.map(t=>{let l=state.catalog.find(x=>x.ciudad===t.destino);return `<article class="card trip-card">${placePhoto(l,'')}<div class="stack"><h4>${esc(t.nombre)}</h4><div class="small muted">${esc(t.destino)} · ${dateES(t.fecha_inicio)} al ${dateES(t.fecha_fin)}</div><div class="tiny">${tag('Saldo '+money(t.resumen.saldo),t.resumen.saldo<0?'alert':'')}</div><div class="btn-group"><button class="btn sm primary" data-action="choose-trip" data-id="${t.id_viaje}">Abrir →</button><button class="btn sm outline" data-action="edit-trip" data-id="${t.id_viaje}">Editar</button><button class="btn sm warn" data-action="delete-trip" data-id="${t.id_viaje}">Eliminar</button></div></div></article>`}).join('')}</div>`}
function home(){let t=trip(),b=state.detail?.presupuesto;if(!t)return header('ORGANIZA MEJOR','Viajar debería ser sencillo','Explora destinos, compara hospedaje y revisa transportes antes de crear tu itinerario.','<button class="btn primary" data-nav="explorar">Explorar México ↗</button>')+`<section class="section callout"><strong>Empieza por descubrir.</strong> Puedes explorar atractivos, buscar hoteles y consultar alternativas de transporte en las 32 entidades de México sin tener un viaje creado.</section><section class="section">${tripTiles()}</section>`;
 let mainPic=state.catalog.find(p=>p.ciudad===t.destino);return `<section class="hero"><div class="hero-info"><span class="eyebrow" style="color:#74d9d2">TU PRÓXIMA EXPERIENCIA</span><h1>Los mejores viajes<br>comienzan con un plan.</h1><p>Descubre experiencias, arma tu ruta y reacciona a los imprevistos sin perder el control de tu dinero.</p><div class="btn-group"><button class="btn light" data-action="newtrip">+ Nuevo viaje</button><button class="btn primary" data-nav="explorar">Explorar lugares ↗</button></div></div><div class="hero-photo">${placePhoto(mainPic,'')}</div></section>
 <section class="section">${header('MI VIAJE ACTUAL',esc(t.nombre),esc(t.destino)+' · '+dateES(t.fecha_inicio)+' al '+dateES(t.fecha_fin))}
 <div class="grid grid-4"><div class="stat"><div class="tiny muted">Presupuesto</div><div class="number">${money(b.presupuesto.monto_total)}</div></div><div class="stat"><div class="tiny muted">Gastos reales</div><div class="number">${money(b.gasto_real)}</div></div><div class="stat emph"><div class="tiny muted">Disponible</div><div class="number" style="color:${b.saldo<0?'#bb433b':'#12847b'}">${money(b.saldo)}</div></div><div class="stat"><div class="tiny muted">Actividades previstas</div><div class="number">${state.detail.dias.reduce((s,d)=>s+d.actividades.length,0)}</div></div></div></section>
 <section class="section"><div class="section-heading"><div><h3>¿Qué quieres hacer?</h3><p>Cada módulo se conecta con el mismo viaje.</p></div></div><div class="module-links"><button data-nav="explorar">◈ Ver lugares con fotos</button><button data-nav="experiencias">🎣 Buscar por actividad</button><button data-nav="municipios">🌿 Recomendar por municipio</button><button data-nav="agenda">▦ Organizar días</button><button data-nav="reservas">▤ Hospedaje y transporte</button><button data-nav="finanzas">◉ Controlar presupuesto</button><button data-nav="grupo">♧ Votar en grupo</button></div></section>
 <section class="section">${state.detail.alertas.map(a=>`<div class="alertbox ${a.level==='danger'?'danger':''}">⚠ ${esc(a.text)}</div>`).join('')}
 <div class="section-heading"><h3>Mis viajes</h3><button class="btn outline sm" data-action="newtrip">+ Crear otro</button></div>${tripTiles()}</section>
 <section class="section callout">✦ <strong>TravelPlanner Flex</strong> propone alternativas y detecta horarios encimados. Las fotografías del catálogo son imágenes reales seleccionadas de Wikimedia Commons; consulta el crédito y la licencia en los detalles de cada lugar. Los costos manuales son estimaciones; las cotizaciones de vuelos, hoteles y autobuses guardan el precio copiado desde el proveedor y la fecha de consulta.</section>`}
function explore(){
 const destination=state.exploreDestination||'Veracruz';
 const allPlaces=[...new Map(state.catalog.filter(p=>p.ciudad===destination).map(p=>[p.nombre.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('es-MX').trim(),p]).reverse()).values()].reverse();
 const query=state.catalogSearch.trim().toLocaleLowerCase('es-MX');
 const filtered=allPlaces.filter(p=>(state.filter==='Todos'||classifyPlace(p)===state.filter)&&(!query||`${p.nombre} ${p.descripcion} ${p.categoria}`.toLocaleLowerCase('es-MX').includes(query)));
 const cats=['Todos','Cultura','Aire libre','Gastronomía'];
 const tabs=[['lugares','Lugares'],['hospedaje','Hoteles'],['transporte','Transporte']];
 const municipalShortcut=`<div class="experience-shortcut"><div><strong>🌿 ¿Qué visitar en un municipio?</strong><span>Selecciona estado, municipio e interés. Consulta por qué recomendamos cada lugar.</span></div><button class="btn primary" data-nav="municipios">Recomendaciones por municipio →</button></div>`;
 const expShortcut=`<div class="experience-shortcut"><div><strong>🎣 ¿Buscas algo que hacer?</strong><span>Pesca deportiva y otras experiencias, sin elegir destino primero.</span></div><button class="btn primary" data-nav="experiencias">Explorar por actividad →</button></div>`;
 const tabHtml=`<div class="explore-tabs">${tabs.map(([key,label])=>`<button class="${state.exploreMode===key?'active':''}" data-action="explore-mode" data-mode="${key}">${label}</button>`).join('')}</div>`;
 const selector=`<div class="destination-search"><div class="field"><label for="city-filter">Destino o entidad</label><select id="city-filter">${state.destinations.map(c=>`<option value="${esc(c)}" ${destination===c?'selected':''}>${esc(c)}</option>`).join('')}</select></div><div class="destination-note"><strong>${allPlaces.length} lugares destacados</strong><span>Catálogo nacional · México</span></div></div>`;
 let panel='';
 if(state.exploreMode==='lugares'){
   panel=`<div class="filters"><input id="catalog-search" class="catalog-search" type="search" placeholder="Buscar lugar, actividad o categoría…" value="${esc(state.catalogSearch)}"><span class="tiny muted">${filtered.length} resultados</span></div><div class="filter-bar filters" role="group" aria-label="Filtrar lugares">${cats.map(c=>`<button data-action="filter" data-filter="${esc(c)}" class="${state.filter===c?'on':''}" aria-pressed="${state.filter===c}">${esc(c)} <span class="filter-count">${c==='Todos'?allPlaces.length:allPlaces.filter(p=>classifyPlace(p)===c).length}</span></button>`).join('')}</div><p class="filter-help">Elige un filtro. Gastronomía reúne mercados y zonas para comer, no restaurantes con horarios o precios verificados. Pulsa “Ver fotos y detalles” para deslizar la galería.</p><div class="grid grid-3">${filtered.map(l=>`<article class="card place-card">${placePhotoWrap(l)}<div class="card-footer"><div class="row between">${tag(classifyPlace(l))}${tag(l.interior?'Bajo techo':'Exterior',l.interior?'':'ochre')}</div><div class="meta"><h4>${esc(l.nombre)}</h4><p>${esc(l.descripcion)}</p><span class="tiny muted">${esc(l.ciudad)} · Foto: ${esc(l.credito||'Crédito y licencia al consultar la imagen')}</span></div><div class="row between"><span class="cost">${Number(l.precio_estimado)>0?money(l.precio_estimado):'Consultar tarifa'}</span><span class="tiny muted">~ ${l.duracion_min} min</span></div><div class="btn-group"><button class="btn sm primary" data-action="add-place" data-id="${l.id_lugar}">+ Mi itinerario</button><button class="btn sm outline" data-action="info-place" data-id="${l.id_lugar}">📷 Ver fotos y detalles</button>${classifyPlace(l)==='Gastronomía'?`<a class="btn sm soft" href="${restaurantsNear(l)}" target="_blank" rel="noopener noreferrer">🍽 Dónde comer ↗</a>`:''}</div></div></article>`).join('')||'<div class="empty">No encontramos lugares con ese filtro. Prueba otra búsqueda.</div>'}</div><p class="illustration-label">Los lugares son una selección inicial representativa, no un inventario exhaustivo de todos los atractivos de México. Los costos se muestran solo cuando existe un dato cargado; confirma tarifas y horarios con cada recinto.</p>`;
 }else if(state.exploreMode==='hospedaje'){
   const t=trip();const dates=t&&t.destino===destination?`&checkin=${encodeURIComponent(t.fecha_inicio)}&checkout=${encodeURIComponent(t.fecha_fin)}&group_adults=${Math.max(1,Number(t.num_viajeros)||1)}`:'';
   const q=`${destination}, México`;const bookingFor=term=>`https://www.booking.com/searchresults.es.html?ss=${encodeURIComponent(term+' en '+q)}${dates}`;const mapsFor=term=>`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(term+' en '+q)}`;const google=`https://www.google.com/travel/search?q=${encodeURIComponent('hoteles en '+q)}`;const airbnb=`https://www.airbnb.mx/s/${encodeURIComponent(q)}/homes`;
   const choices=[['Ahorro','Hostales y hoteles económicos','Para priorizar el costo y destinar más presupuesto a experiencias.','Busca opciones económicas, hostales y habitaciones privadas.'],['Céntrico','Hoteles cerca de los atractivos','Para reducir traslados y aprovechar mejor cada día.','Compara la ubicación con los lugares que agregaste al itinerario.'],['Familiar','Alojamientos para grupos y familias','Para revisar habitaciones múltiples, estacionamiento y servicios.','Verifica capacidad, políticas para menores y cancelación.'],['Experiencia','Hoteles boutique y alojamientos especiales','Para priorizar diseño, ubicación o una experiencia distinta.','Compara reseñas recientes y servicios incluidos.']];
   panel=`<div class="recommendation-intro"><span class="eyebrow">HOSPEDAJE SEGÚN TU ESTILO</span><h3>Encuentra dónde quedarte en ${esc(destination)}</h3><p>Te llevamos a buscadores con resultados actualizados. Las tarifas, impuestos y disponibilidad se consultan directamente con cada proveedor.</p></div><div class="grid grid-2 recommendation-grid">${choices.map(([tier,title,desc,tip])=>{const term=tier==='Ahorro'?'hostales y hoteles económicos':tier==='Céntrico'?'hoteles céntricos':tier==='Familiar'?'hoteles familiares':'hoteles boutique';return `<article class="card recommendation-card"><div class="recommendation-icon">⌂</div><div class="recommendation-body"><span class="pill">${tier}</span><h4>${title}</h4><p>${desc}</p><small>${tip}</small><div class="provider-links"><a class="btn sm primary" href="${bookingFor(term)}" target="_blank" rel="noopener noreferrer">Booking.com ↗</a><a class="btn sm outline" href="${mapsFor(term)}" target="_blank" rel="noopener noreferrer">Google Maps ↗</a></div><button class="btn sm soft" data-action="register-hotel" data-tier="${tier}">Registrar opción en mi viaje</button></div></article>`}).join('')}</div><div class="callout orange">TravelPlanner no confirma reservas ni recibe pagos. Revisa reseñas, ubicación, políticas de cancelación y precio final antes de reservar. También puedes <a href="${google}" target="_blank" rel="noopener noreferrer">comparar hoteles en Google Travel ↗</a> o <a href="${airbnb}" target="_blank" rel="noopener noreferrer">ver alojamientos en Airbnb ↗</a>.</div>`;
 }else{
   const origin=state.transportOrigin||'';const route=`${origin||'tu origen'} a ${destination}, México`;const busSearch=`https://www.google.com/search?q=${encodeURIComponent('autobuses de '+route)}`;const flightSearch=`https://www.google.com/travel/flights?q=${encodeURIComponent('Vuelos de '+route)}`;const mapRoute=`https://www.google.com/maps/dir/?api=1&origin=${encodeURIComponent(origin||'México')}&destination=${encodeURIComponent(destination+', México')}&travelmode=driving`;
   const bus=[['ADO','https://www.ado.com.mx/'],['ETN Turistar','https://etn.com.mx/'],['Primera Plus','https://www.primeraplus.com.mx/'],['Autobuses Futura','https://www.futura.com.mx/'],['Ómnibus de México','https://www.odm.com.mx/']];const air=[['Volaris','https://www.volaris.com/'],['Viva','https://www.vivaaerobus.com/'],['Aeroméxico','https://www.aeromexico.com/']];
   panel=`<div class="recommendation-intro"><span class="eyebrow">COMPARA CÓMO LLEGAR</span><h3>Opciones de transporte hacia ${esc(destination)}</h3><p>Indica desde dónde sales. Las rutas, horarios y tarifas dependen de la fecha y de la cobertura de cada proveedor.</p></div><div class="transport-origin"><div class="field"><label for="transport-origin">¿Desde dónde viajas?</label><input id="transport-origin" type="text" placeholder="Ej. Veracruz, Veracruz" value="${esc(origin)}"></div><button class="btn primary" data-action="refresh-transport">Actualizar ruta</button></div><div class="grid grid-2 recommendation-grid"><article class="card recommendation-card"><div class="recommendation-icon">▤</div><div class="recommendation-body"><span class="pill">Autobús</span><h4>Compara líneas de autobús</h4><p>Consulta cobertura de ruta, terminales, horarios y equipaje directamente con la empresa.</p><div class="provider-links">${bus.map(([name,url])=>`<a class="provider-link" href="${url}" target="_blank" rel="noopener noreferrer">${name} ↗</a>`).join('')}<a class="provider-link" href="${busSearch}" target="_blank" rel="noopener noreferrer">Buscar esta ruta ↗</a></div><button class="btn sm soft" data-action="register-transport" data-type="autobus">Registrar autobús en mi viaje</button></div></article><article class="card recommendation-card"><div class="recommendation-icon">✈</div><div class="recommendation-body"><span class="pill">Avión</span><h4>Compara vuelos</h4><p>Revisa aeropuertos cercanos, escalas, equipaje y cargos adicionales.</p><div class="provider-links">${air.map(([name,url])=>`<a class="provider-link" href="${url}" target="_blank" rel="noopener noreferrer">${name} ↗</a>`).join('')}<a class="provider-link" href="${flightSearch}" target="_blank" rel="noopener noreferrer">Google Flights ↗</a></div><button class="btn sm soft" data-action="register-transport" data-type="avion">Registrar vuelo en mi viaje</button></div></article><article class="card recommendation-card"><div class="recommendation-icon">⌖</div><div class="recommendation-body"><span class="pill">Automóvil</span><h4>Consulta una ruta por carretera</h4><p>Revisa recorrido, casetas y condiciones viales antes de salir.</p><div class="provider-links"><a class="btn sm outline" href="${mapRoute}" target="_blank" rel="noopener noreferrer">Abrir ruta en Google Maps ↗</a></div><button class="btn sm soft" data-action="register-transport" data-type="auto">Registrar automóvil en mi viaje</button></div></article><article class="card recommendation-card"><div class="recommendation-icon">⇄</div><div class="recommendation-body"><span class="pill">Transporte local</span><h4>Muévete en el destino</h4><p>Consulta transporte público, taxis autorizados y movilidad local.</p><div class="provider-links"><a class="btn sm outline" href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent('transporte público en '+destination+', México')}" target="_blank" rel="noopener noreferrer">Buscar opciones locales ↗</a></div></div></article></div><div class="callout orange">No mostramos horarios, precios ni asientos como si fueran datos en vivo. La disponibilidad se consulta en el sitio del proveedor.</div>`;
 }
 return header('DESCUBRE · COMPARA · ELIGE','Explora México','Lugares, hospedaje y transporte antes o después de crear un viaje.',`<button class="btn primary" data-action="newtrip">+ Crear viaje</button>`)+`<section class="section">${municipalShortcut}${expShortcut}${selector}${tabHtml}<div class="explore-panel">${panel}</div></section>`;
}
/* TravelPlanner Flex 2.2 — Explorar por actividad (Pescar en Veracruz). */
const experienceById=id=>state.experiences.find(x=>x.id===id);
const experienceMaps=e=>'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent('pesca recreativa '+e.zona+', Veracruz, México');
const experienceGuides=e=>'https://www.google.com/maps/search/?api=1&query='+encodeURIComponent('guías pesca deportiva '+e.zona+', Veracruz, México');
const experiencePlacePhoto=(e,cls='experience-image')=>{
 const p=e.fotos?.[0];
 return `<div class="experience-cover"><img loading="lazy" class="${cls}" src="${esc(p?.imagen||'/static/img/photo-placeholder.svg')}" alt="Vista del entorno de ${esc(e.zona)}" onerror="this.onerror=null;this.closest('.experience-cover')?.classList.add('no-photo');this.hidden=true"><div class="experience-photo-backup"><span>🎣</span><strong>${esc(e.zona)}</strong><a href="${esc(p?.fuente||experienceMaps(e))}" target="_blank" rel="noopener noreferrer">Ver foto original ↗</a></div><div class="experience-cover-caption">Fotografía del entorno · no de una salida contratada</div></div>`;
};
function experiences(){
 const all=state.experiences.filter(x=>x.estado===state.experienceRegion && x.actividad===state.experienceMode);
 const zones=['Todas',...new Set(all.map(e=>e.zona))];
 const types=['Todas',...new Set(all.map(e=>e.modalidad))];
 const filtered=all.filter(e=>(state.experienceZone==='Todas'||e.zona===state.experienceZone)&&
    (state.experienceType==='Todas'||e.modalidad===state.experienceType)&&
    (state.experienceLevel==='Todos'||e.nivel===state.experienceLevel));
 const typesUi=V4_ACTIVITIES.filter(x=>x!=='Todas');
 return header('ELIGE LO QUE QUIERES HACER','Explora por actividad',
    'No necesitas conocer el destino. Elige una actividad y te mostramos zonas para planearla.')+
 `<section class="section"><div class="experience-intro"><div><span class="eyebrow">EXPERIENCIAS QUE SE ADAPTAN A TI</span>
 <h3>¿Qué quieres hacer?</h3><p>Elige una actividad para buscarla en cualquier estado y municipio. Conservamos el catálogo piloto de pesca en Veracruz debajo.</p></div>
 <div class="field"><label for="experience-national-state">Estado donde quieres buscar</label><select id="experience-national-state">${state.destinations.map(x=>`<option ${x===(state.experienceNationalState||state.municipioEstado)?'selected':''} value="${esc(x)}">${esc(x)}</option>`).join('')}</select></div><div class="experience-activity-list">${typesUi.map(a=>`<button type="button" class="experience-activity-option" data-action="experience-activity" data-type="${esc(a)}">${esc(a)}<small>Elegir municipio</small></button>`).join('')}</div></div>
 <div class="experience-controls card"><div class="field"><label for="experience-region">Región</label><select id="experience-region"><option value="Veracruz" selected>Veracruz</option></select></div>
 <div class="field"><label for="experience-zone">Zona</label><select id="experience-zone">${zones.map(z=>`<option value="${esc(z)}" ${state.experienceZone===z?'selected':''}>${esc(z)}</option>`).join('')}</select></div>
 <div class="field"><label for="experience-type">Modalidad</label><select id="experience-type">${types.map(t=>`<option value="${esc(t)}" ${state.experienceType===t?'selected':''}>${esc(t)}</option>`).join('')}</select></div>
 <div class="field"><label for="experience-level">Nivel orientativo</label><select id="experience-level">${['Todos','Principiante','Intermedio'].map(t=>`<option value="${t}" ${state.experienceLevel===t?'selected':''}>${t}</option>`).join('')}</select></div>
 <button type="button" class="btn outline" data-action="experience-reset">Limpiar filtros</button></div>
 <div class="experience-subheading"><div><h3>🎣 Pescar en Veracruz</h3><p>${filtered.length} zonas de referencia para consultar excursiones y guías</p></div><a href="https://www.gob.mx/conapesca/es/documentos/conapesca-01-016-pesca-deportivo-recreativa" target="_blank" rel="noopener noreferrer">Permisos y reglas oficiales ↗</a></div>
 <div class="experience-grid">${filtered.map(e=>`<article class="experience-card">${experiencePlacePhoto(e)}<div class="experience-card-body"><div class="experience-tags"><span>${esc(e.modalidad)}</span><span>${esc(e.nivel)}</span></div><h4>${esc(e.nombre)}</h4><p>${esc(e.descripcion)}</p><div class="experience-metadata">📍 ${esc(e.zona)} · ⏱ ${e.duracion_min} min sugeridos para agenda</div><div class="experience-price">Precio: consultar al operador</div><div class="experience-buttons"><button class="btn sm primary" data-action="experience-detail" data-id="${esc(e.id)}">Detalles y guías</button><button class="btn sm outline" data-action="experience-add" data-id="${esc(e.id)}">+ Mi viaje</button></div></div></article>`).join('')||'<div class="empty">No hay zonas con esta combinación. Prueba limpiar filtros.</div>'}</div>
 <div class="callout orange experience-advice"><strong>Antes de salir:</strong> las fotografías son del entorno, no de operadores. Estos resultados no confirman permisos, capturas, precios ni disponibilidad; revisa la normativa, el clima y las condiciones de seguridad con un guía autorizado.</div></section>`;
}
function experienceDetailHTML(e){
 const photos=e.fotos||[],idx=((state.experiencePhotoIndex%photos.length)+photos.length)%photos.length,p=photos[idx];
 const gallery=`<div class="experience-detail-gallery"><div class="experience-photo-frame"><img src="${esc(p?.imagen||'/static/img/photo-placeholder.svg')}" alt="Vista ${idx+1} del entorno de ${esc(e.zona)}" onerror="this.onerror=null;this.closest('.experience-photo-frame')?.classList.add('no-photo');this.hidden=true"><div class="experience-photo-backup"><span>🎣</span><strong>${esc(e.zona)}</strong><a href="${esc(p?.fuente||experienceMaps(e))}" target="_blank" rel="noopener noreferrer">Abrir fotografía original ↗</a></div>
 ${photos.length>1?`<button class="experience-arrow prev" aria-label="Foto anterior" data-action="experience-prev">‹</button><button class="experience-arrow next" aria-label="Siguiente fotografía" data-action="experience-next">›</button>`:''}
 <span class="experience-photo-count">${idx+1} / ${photos.length}</span></div>
 <div class="experience-photo-footer"><span>Foto del entorno · ${esc(p?.credito||'Wikimedia Commons')} · ${esc(p?.licencia||'')}</span><a href="${esc(p?.fuente||'https://commons.wikimedia.org')}" target="_blank" rel="noopener noreferrer">Fuente y licencia ↗</a></div>
 ${photos.length>1?`<div class="experience-photo-dots">${photos.map((_,i)=>`<button aria-label="Ver foto ${i+1}" class="${i===idx?'active':''}" data-action="experience-dot" data-index="${i}"></button>`).join('')}</div>`:''}</div>`;
 const ops=e.operadores||[];
 const cards=ops.length?ops.map(op=>`<div class="experience-operator"><div><h4>${esc(op.nombre)}</h4><p>${esc(op.tipo)}</p><p>${esc(op.descripcion)}</p><small>${esc(op.vigencia)}</small></div><div class="experience-operator-actions">${op.telefono?`<a class="btn sm outline" href="tel:+52${esc(op.telefono)}">Llamar ↗</a>`:''}<a class="btn sm soft" href="${esc(op.fuente)}" target="_blank" rel="noopener noreferrer">Ver fuente ↗</a></div></div>`).join(''):'<p class="small muted">No tenemos todavía un operador específico verificado para esta zona. Puedes consultar el directorio o buscar guías locales; confirma que estén activos y autorizados.</p>';
 return `${gallery}<div class="experience-detail-content"><div class="experience-tags"><span>${esc(e.modalidad)}</span><span>${esc(e.nivel)}</span></div><p>${esc(e.descripcion)}</p><p><strong>Duración sugerida para agendar:</strong> ${e.duracion_min} minutos. No es la duración de un paquete ofertado.</p>
 <p><strong>Qué debes confirmar:</strong> ${esc(e.equipo)}</p><p><strong>Antes de ir:</strong> ${esc(e.nota)}</p>
 <h3>Operadores y consultas</h3>${cards}<div class="experience-links"><a class="btn primary" href="${experienceGuides(e)}" target="_blank" rel="noopener noreferrer">Buscar guías en Maps ↗</a><a class="btn outline" href="${experienceMaps(e)}" target="_blank" rel="noopener noreferrer">Ver zona ↗</a><a class="btn soft" href="https://www.gob.mx/conapesca/documentos/prestadores-de-servicios?state=published" target="_blank" rel="noopener noreferrer">Directorio CONAPESCA ↗</a><a class="btn soft" href="https://www.gob.mx/conapesca/es/documentos/conapesca-01-016-pesca-deportivo-recreativa" target="_blank" rel="noopener noreferrer">Permisos y reglas ↗</a></div>
 <div class="experience-bottom"><strong>Costo: por cotizar · Sin reservación automática</strong><button class="btn primary" data-action="experience-add" data-id="${esc(e.id)}">+ Agregar a mi viaje</button></div></div>`;
}
function openExperienceDetails(id){const e=experienceById(id);if(!e){toast('No se encontró la experiencia.',true);return;}state.experienceDetail=e;state.experiencePhotoIndex=0;showModal(e.nombre,experienceDetailHTML(e),true);}
function updateExperienceGallery(){if(!state.experienceDetail)return;const m=$('#modal-root .modal');if(!m)return;const heading=m.querySelector('.modal-head')?.outerHTML||'';
 // Replace only the gallery, preserving the rest of the modal's interactive content.
 const tmp=document.createElement('div');tmp.innerHTML=experienceDetailHTML(state.experienceDetail);const replacement=tmp.querySelector('.experience-detail-gallery');const old=m.querySelector('.experience-detail-gallery');if(old&&replacement)old.replaceWith(replacement);
}
function openExperienceAdd(id){
 const e=experienceById(id);if(!e){toast('Experiencia no encontrada.',true);return;}
 const options=state.trips.filter(t=>t.destino==='Veracruz');
 if(!options.length){closeModal();state.pendingPlaceId=e.lugar_id;openForm('viaje',null,{destino:'Veracruz',nombre:'Mi viaje de pesca'});toast('Crea un viaje a Veracruz y agregaremos la experiencia al primer día.');return;}
 const chosen=options.find(t=>t.id_viaje===state.tripId)||options[0];
 state.experienceDetail=e;
 showModal('Agrega a tu itinerario',`<p class="modal-sub">${esc(e.nombre)} · El costo todavía no está confirmado. Podrás editarlo cuando cotices con el operador.</p>
 <form id="experience-plan-form" data-id="${esc(id)}"><div class="form-grid"><div class="field full"><label for="experience-trip">Viaje a Veracruz *</label><select id="experience-trip" required>${options.map(t=>`<option value="${t.id_viaje}" ${chosen.id_viaje===t.id_viaje?'selected':''}>${esc(t.nombre)} (${dateES(t.fecha_inicio)} – ${dateES(t.fecha_fin)})</option>`).join('')}</select></div><div class="field"><label for="experience-date">Fecha *</label><input id="experience-date" type="date" required min="${esc(chosen.fecha_inicio)}" max="${esc(chosen.fecha_fin)}" value="${esc(chosen.fecha_inicio)}"></div><div class="field"><label for="experience-time">Hora prevista *</label><input id="experience-time" type="time" required value="08:00"></div></div><div class="form-actions"><button type="button" class="btn outline" data-action="close">Cancelar</button><button type="submit" class="btn primary">Guardar en itinerario →</button></div></form>`,true);
}

function agenda(){if(!trip())return header('ITINERARIO','Organiza tus días','')+empty();let d=state.detail,days=d.dias;return header('PLANEA SIN CHOQUES','Itinerario de '+esc(d.viaje.destino),'Selecciona un día, agrega lugares y usa Plan B cuando cambien las cosas.',`<div class="btn-group agenda-tools"><button class="btn primary" data-action="add-day">+ Agregar día</button><button class="btn planb-trigger" data-action="planb-trip">↗ Plan B del viaje</button><button class="btn outline" data-action="auto-route">◈ Ruta sugerida</button><button class="btn outline" data-action="weather">☂ Pronóstico</button></div>`)+
 `<section class="section"><div class="callout"><strong>¿Cambio de planes?</strong> En cualquier actividad pulsa «Plan B» y elige «Lluvia», «Cancelación» o «Presupuesto». La app mostrará alternativas y su diferencia de costo estimado.</div>
 ${days.length?days.map(d=>`<article class="card day-card"><div class="day-head"><div><div class="day-date">${dateES(d.fecha)}</div><h3>${esc(d.titulo||'Mi día')}</h3><p class="muted tiny" style="margin:6px 0">${esc(d.descripcion||'Organiza tus experiencias')}</p></div><div class="btn-group"><button class="btn sm outline" data-action="edit-day" data-id="${d.id_itinerario}">Editar</button><button class="btn sm primary" data-action="add-activity" data-id="${d.id_itinerario}">+ Actividad</button><button class="btn sm warn" data-action="delete-item" data-table="itinerario" data-id="${d.id_itinerario}">Eliminar</button></div></div>
 ${d.actividades.length?d.actividades.map(a=>`<div class="activity">${photo(a.imagen||img(state.catalog[0]),'','Fotografía del lugar de la actividad')}<div class="desc"><h4>${esc(a.nombre)} ${a.estado==='cancelada'?tag('Cancelada','alert'):''}</h4><p>⏱ ${esc(a.hora_inicio)} · ${a.duracion_min} min · ${esc(a.categoria)} · ${money(a.costo_estimado)} estimado</p><p>${esc(a.lugar||'Lugar por definir')}</p></div><div class="activity-row-actions"><strong class="activity-cost">${money(a.costo_estimado)}</strong><button class="btn sm planb-trigger activity-planb-inline" data-action="planb" data-id="${a.id_actividad}" title="Buscar una alternativa para esta actividad">↗ Plan B</button><button class="btn sm outline" data-action="edit-activity" data-id="${a.id_actividad}" title="Editar actividad">✎</button><button class="btn sm warn" data-action="delete-item" data-table="actividad" data-id="${a.id_actividad}" title="Eliminar actividad">×</button></div></div>`).join(''):`<div class="empty"><div class="big">☼</div><p>Este día todavía no tiene actividades.</p><button class="btn sm primary" data-action="add-activity" data-id="${d.id_itinerario}">+ Agregar actividad</button></div>`}</article>`).join(''):empty('Tu agenda está vacía','Primero agrega un día y después actividades con hora y lugar.')}
 </section>`}
function providerHotelChildren(h){try{const d=JSON.parse(h.detalle_tarifa||'{}');return Number(d.ninos)>0?` · ${Number(d.ninos)} niño(s)`:''}catch(_){return ''}}
function providerReturnInfo(t){try{const d=JSON.parse(t.detalle_tarifa||'{}');if(d.regreso_salida)return `<p>Regreso: ${esc(String(d.regreso_salida).replace('T',' '))}${d.regreso_llegada?' · llegada '+esc(String(d.regreso_llegada).replace('T',' ')):''}</p>`;if(d.fecha_regreso)return `<p>Fecha de regreso: ${dateES(d.fecha_regreso)}</p>`;}catch(_){}return ''}
function v3HotelReservationCard(h){
 const placeId=v3GooglePlaceId(h.direccion);
 const name=placeId?`<span data-google-place-name data-google-place-kind="hotel" data-place-id="${esc(placeId)}">Consultando hotel en Google Maps…</span>`:esc(h.nombre);
 const address=placeId?'Ubicación disponible en Google Maps':esc(h.direccion||'Sin dirección');
 const mapLink=placeId?`<a href="https://www.google.com/maps/search/?api=1&query_place_id=${encodeURIComponent(placeId)}" target="_blank" rel="noopener noreferrer">Ver hotel en Google Maps ↗</a>`:'';
 return `<div class="card reservation"><div class="detail"><div class="row"><h4>${name}</h4>${tag(h.estado,h.estado==='pendiente'?'ochre':'')}</div><p>📍 ${address} · ${dateES(h.fecha_entrada)} → ${dateES(h.fecha_salida)}</p><p>Precio total de estancia: ${money(h.costo)} · ${h.habitaciones||1} habitación(es) · ${(h.proveedor||h.detalle_tarifa)?(h.adultos||trip().num_viajeros):trip().num_viajeros} adulto(s)${providerHotelChildren(h)}</p>${placeId?'<p class="tiny muted">Sugerencia de establecimiento; disponibilidad y tarifa no consultadas.</p>':''}${h.proveedor==='Estimación TravelPlanner Flex'?'<p class="tiny muted">Precio orientativo por una habitación para todo el grupo; confirma capacidad, tarifa y disponibilidad con el hotel.</p>':''}${h.proveedor?`<p class="tiny muted">${h.proveedor==='Estimación TravelPlanner Flex'?'Estimación orientativa de TravelPlanner Flex · No es cotización ni disponibilidad confirmada':`Cotizado con ${esc(h.proveedor)}${h.cotizado_en?' · '+esc(h.cotizado_en):''} · ${h.estado==='pendiente'?'Cotización pendiente, no reservada':'Estado: '+esc(h.estado)}`}</p>`:''}${mapLink}${h.url_proveedor?`<a href="${esc(h.url_proveedor)}" target="_blank" rel="noopener noreferrer">Ver proveedor ↗</a>`:''}<p>Folio de reservación: ${esc(h.num_reservacion||'Pendiente')}</p></div><div class="actions"><button class="btn sm outline" data-action="edit-hostel" data-id="${h.id_hospedaje}">Editar</button><button class="btn sm warn" data-action="delete-item" data-table="hospedaje" data-id="${h.id_hospedaje}">Eliminar</button></div></div>`;
}
function v3HotelGroupItem(h){
 const placeId=v3GooglePlaceId(h.direccion);
 const label=placeId?`<span data-google-place-name data-google-place-kind="hotel" data-place-id="${esc(placeId)}">Hotel sugerido en Google Maps</span>`:esc('Hospedaje: '+h.nombre);
 return `<div class="v3-cost-line"><div><strong>${label}</strong><small>Costo total de estancia, contado una sola vez · ${h.proveedor==='Estimación TravelPlanner Flex'?'estimación orientativa, no cotización':h.costo>0?'importe registrado':'precio pendiente de cotizar'}</small></div><span>${money(h.costo)}</span><button class="v3-icon-btn" data-action="edit-hostel" data-id="${h.id_hospedaje}" aria-label="Editar hospedaje">✎ Editar</button><button class="v3-icon-btn" data-action="delete-item" data-table="hospedaje" data-id="${h.id_hospedaje}" aria-label="Eliminar hospedaje">×</button></div>`;
}
function reservations(){if(!trip())return header('RESERVACIONES','Hospedaje y transporte','')+empty();let d=state.detail;return header('COTIZA · COMPARA · GUARDA','Hospedaje y transporte','Consulta cotizaciones reales cuando el proveedor esté conectado. Guardar aquí no compra ni confirma una reserva.',`<div class="btn-group"><button class="btn primary" data-action="v43-flights">✈ Buscar vuelos reales</button><button class="btn outline" data-action="v43-hotels">⌂ Buscar hoteles reales</button><button class="btn outline" data-action="v43-buses">🚌 Consultar autobuses</button></div>`)+
 `<section class="section"><div class="section-heading"><h3>🏠 Hospedajes</h3><button class="btn primary sm" data-action="add-hostel">+ Hospedaje manual</button></div>${d.hospedajes.length?d.hospedajes.map(h=>v3HotelReservationCard(h)).join(''):`<div class="empty">Aún no hay hospedajes. Busca hoteles reales o agrega uno manualmente.</div>`}</section>
 <section class="section"><div class="section-heading"><h3>✈ Transportes</h3><button class="btn primary sm" data-action="add-transport">+ Transporte manual</button></div>${d.transportes.length?d.transportes.map(t=>`<div class="card reservation"><div class="detail"><h4>${esc(t.tipo).toUpperCase()} · ${esc(t.origen)} → ${esc(t.destino)}</h4><p>Salida: ${esc((t.fecha_hora_salida||'').replace('T',' '))} · Llegada: ${esc((t.fecha_hora_llegada||'Pendiente').replace('T',' '))}</p>${providerReturnInfo(t)}<p>Precio total para el grupo: ${money(t.costo)} · Folio: ${esc(t.num_reservacion||'Pendiente')}</p>${t.proveedor?`<p class="tiny muted">${t.proveedor==='Estimación TravelPlanner Flex'?'Estimación orientativa de TravelPlanner Flex · No es tarifa ni boleto confirmado':`Fuente: ${esc(t.proveedor)}${t.cotizado_en?' · '+esc(t.cotizado_en):''} · Cotización, no boleto comprado`}</p>`:''}${t.url_proveedor?`<a href="${esc(t.url_proveedor)}" target="_blank" rel="noopener noreferrer">Consultar proveedor ↗</a>`:''}</div><div class="actions"><button class="btn sm outline" data-action="edit-transport" data-id="${t.id_transporte}">Editar</button><button class="btn sm warn" data-action="delete-item" data-table="transporte" data-id="${t.id_transporte}">Eliminar</button></div></div>`).join(''):`<div class="empty">Todavía no hay transportes registrados. Consulta vuelos o autobuses reales.</div>`}</section>`}
function finance(){if(!trip())return header('CONTROL DE COSTOS','Presupuesto y gastos','')+empty();let d=state.detail,b=d.presupuesto,limit=b.presupuesto.monto_total,used=b.gasto_real,perc=limit?Math.min(100,Math.round(used/limit*100)):0;return header('NO MÁS GASTOS SORPRESA','Tus números, a la vista','Diferenciamos costos planeados de dinero realmente gastado.',`<div class="btn-group"><button class="btn outline" data-action="edit-budget">Editar presupuesto</button><button class="btn primary" data-action="add-expense">+ Registrar gasto</button></div>`)+
 `<section class="section"><div class="grid grid-3"><div class="stat"><div class="small muted">Presupuesto total</div><div class="number">${money(limit)}</div></div><div class="stat"><div class="small muted">Gastos reales</div><div class="number">${money(used)}</div></div><div class="stat ${b.saldo<0?'danger':'emph'}"><div class="small muted">Saldo disponible</div><div class="number">${money(b.saldo)}</div></div></div><div class="card card-pad" style="margin-top:15px"><div class="row between"><h4>Presupuesto utilizado</h4><strong>${b.porcentaje}%</strong></div><div class="progress"><span style="width:${perc}%;background:${b.saldo<0?'#d65f55':'#128c86'}"></span></div><p class="tiny muted">Gasto real, no las estimaciones de actividades ni reservaciones.</p></div></section>
 <section class="section"><div class="grid grid-2"><div class="card card-pad"><div class="section-heading"><h3>Costos planeados</h3></div><div class="stack"><div class="row between"><span class="small">Hospedaje</span><b>${money(b.estimado_hospedaje)}</b></div><div class="row between"><span class="small">Transporte</span><b>${money(b.estimado_transporte)}</b></div><div class="row between"><span class="small">Actividades</span><b>${money(b.estimado_actividades)}</b></div><div class="divider"></div><div class="row between"><strong>Total estimado</strong><strong>${money(b.estimado_total)}</strong></div><p class="tiny muted">No se suma automáticamente a los gastos reales para evitar duplicaciones.</p></div></div><div class="card card-pad"><div class="section-heading"><h3>Presupuesto por categoría</h3><button class="btn sm soft" data-action="add-category">+ Categoría</button></div>${b.categorias.length?b.categorias.map(c=>`<div class="row between" style="margin:11px 0"><span class="small">${esc(c.categoria)}</span><div class="row"><b class="small">${money(c.monto)}</b><button class="btn sm warn" data-action="delete-item" data-table="presupuesto_categoria" data-id="${c.id_pc}">×</button></div></div>`).join(''):`<p class="muted small">Sin categorías aún.</p>`}</div></div></section>
 <section class="section"><div class="section-heading"><h3>Gastos registrados</h3><button class="btn sm primary" data-action="add-expense">+ Gasto</button></div>${d.gastos.length?d.gastos.map(g=>`<div class="card reservation"><div class="detail"><h4>${esc(g.concepto)} · ${money(g.monto)}</h4><p>${esc(g.categoria)} · ${dateES(g.fecha)} · ${esc(g.metodo_pago)} ${g.compartido?'· Compartido':''}</p></div><div class="actions"><button class="btn sm outline" data-action="edit-expense" data-id="${g.id_gasto}">Editar</button><button class="btn sm warn" data-action="delete-item" data-table="gasto" data-id="${g.id_gasto}">Eliminar</button></div></div>`).join(''):`<div class="empty">Aún no registras gastos reales.</div>`}</section>`}
function group(){if(!trip())return header('PLAN EN EQUIPO','Viajes en grupo','')+empty();let d=state.detail,places=state.catalog.filter(l=>l.ciudad===d.viaje.destino);return header('DECIDAN ENTRE TODOS','Viaje en grupo','Añade integrantes, voten por lugares y revisen quién pagó los gastos compartidos.',`<button class="btn primary" data-action="add-traveler">+ Integrante</button>`)+
 `<section class="section"><div class="grid grid-2"><div class="card card-pad"><h3>Integrantes</h3><p class="tagline">Participantes de este viaje</p><div class="divider"></div>${d.viajeros.length?d.viajeros.map(x=>`<div class="row between" style="padding:5px 0"><span>${esc(x.nombre)}</span><button class="btn sm warn" data-action="delete-item" data-table="viajero" data-id="${x.id_viajero}">Eliminar</button></div>`).join(''):'<p class="muted small">Agrega a tu grupo.</p>'}</div><div class="card card-pad"><h3>Intereses del viaje</h3><p class="tagline">Ayudan a ordenar las recomendaciones.</p><div class="divider"></div><div class="chips">${['Cultura','Historia','Naturaleza','Gastronomía','Paseo'].map(c=>`<button data-action="preference" data-cat="${c}" class="${d.preferencias.includes(c)?'on':''}">${c}</button>`).join('')}</div></div></div></section>
 <section class="section"><div class="section-heading"><h3>Voten experiencias</h3></div><div class="row small"><label for="voter">Vota como:</label><select id="voter" class="select-plain">${d.viajeros.map(v=>`<option value="${v.id_viajero}" ${v.id_viajero===state.voter?'selected':''}>${esc(v.nombre)}</option>`).join('')}</select><span class="tiny muted">Votaciones registradas por integrante dentro de tu viaje.</span></div><div class="card" style="margin-top:12px">${places.map(l=>{let votes=d.votos.find(v=>v.id_lugar===l.id_lugar);return `<div class="vote-card">${photo(img(l),'')}<div class="text"><h4>${esc(l.nombre)}</h4><p>${esc(l.categoria)} · Sí: ${votes?.si||0} · No: ${votes?.no||0}</p></div><div class="btn-group"><button class="btn sm soft" data-action="vote" data-id="${l.id_lugar}" data-vote="1">👍</button><button class="btn sm outline" data-action="vote" data-id="${l.id_lugar}" data-vote="-1">👎</button></div></div>`}).join('')}</div></section>
 <section class="section"><h3>Reparto de gastos compartidos</h3><p class="tagline">Se reparte entre los aportantes seleccionados en Resumen (o entre los primeros registrados, si no indicas nombres).</p><div class="card card-pad" style="margin-top:12px">${Object.entries(d.reparto).map(([n,v])=>`<div class="row between" style="padding:9px 0;border-bottom:1px solid var(--line)"><div><strong>${esc(n)}</strong><p class="muted tiny" style="margin:5px 0">Pagó ${money(v.pagado)} · Parte ${money(v.parte)}</p></div>${tag((v.saldo>=0?'A favor ':'Por pagar ')+money(Math.abs(v.saldo)),v.saldo<0?'ochre':'')}</div>`).join('')||'<p>Agrega viajeros para empezar.</p>'}</div></section>`}
function settings(){return header('INFORMACIÓN Y CONTROL','Configuración','Administra tus datos y consulta las fuentes de las fotografías.')+
 `<section class="section"><div class="grid grid-2"><div class="card card-pad"><h3>Exportar mis datos</h3><p class="tagline">Descarga viajes, reservaciones, itinerarios, presupuestos, gastos y preferencias en formato JSON.</p><br><button class="btn primary" data-action="export">↓ Descargar respaldo</button></div><div class="card card-pad"><h3>Tu cuenta</h3><p class="tagline">Tus viajes se guardan en la base de datos de tu cuenta y se comparten entre tus dispositivos al iniciar sesión.</p><br><button class="btn outline" data-action="logout">Cerrar sesión</button></div></div></section><section class="section callout orange"><strong>Alcance real:</strong> TravelPlanner no vende boletos ni confirma reservaciones. Los precios y tiempos son estimaciones; verifica horarios, tarifas y disponibilidad con los recintos. Plan B sugiere alternativas del catálogo y requiere que confirmes el cambio.</section><section class="section"><h3>Qué incluye la aplicación</h3><div class="special-flow"><span>Cuenta por usuario</span><span>Base de datos compartida</span><span>32 entidades · lugares destacados</span><span>Créditos y licencias</span><span>Detección de horarios</span><span>Plan B</span><span>Vista móvil y PC</span><span>Exportación JSON</span></div></section>`}
function renderDock(){let el=$('#dock');el.classList.add('hidden');el.innerHTML='';return;let d=state.draft,t=trip();if(!d&&['explorar','experiencias','municipios','ajustes'].includes(state.tab)){el.classList.add('hidden');el.innerHTML='';return}if(d){el.classList.remove('hidden');el.innerHTML=`<div class="dock-main"><div class="dock-title">✈ Tu viaje se está formando</div><div class="bar-data">${d.destino?`<span>📍 ${esc(d.destino)}</span>`:''}${d.fecha_inicio?`<span>📅 ${dateES(d.fecha_inicio)}</span>`:''}${d.presupuesto?`<span>💰 ${money(d.presupuesto)}</span>`:''}</div></div><div class="dock-right"><strong>Revisa y guarda</strong><button class="btn primary sm" data-action="submit-trip-draft">Guardar viaje →</button></div>`;return}
 if(!t){el.classList.add('hidden');return}let b=state.detail.presupuesto;el.classList.remove('hidden');el.innerHTML=`<div class="dock-main"><div class="dock-title">✈ Mi viaje: ${esc(t.destino)}</div><div class="bar-data"><span>📅 ${dateES(t.fecha_inicio)}</span><span>💰 Presupuesto ${money(b.presupuesto.monto_total)}</span><span>📊 Gastado ${money(b.gasto_real)}</span><span>🗓 ${state.detail.dias.reduce((acc,v)=>acc+v.actividades.length,0)} actividades</span></div></div><div class="dock-right"><strong style="color:${b.saldo<0?'#c65345':'#138278'}">Saldo ${money(b.saldo)}</strong><button class="btn primary sm" data-nav="agenda">Ver plan →</button></div>`}

// TravelPlanner Flex 2.4 — selector de 212 municipios, OSM en demanda y ranking transparente.
const V4_ACTIVITIES=['Todas','Naturaleza','Cultura','Gastronomía','Hoteles','Pescar','Senderismo','Bucear','Kayak','Acampar','Playas','Compras','Museos','Artesanías','Fotografía','Ciclismo'];
async function loadMunicipalList(){
 const region=state.municipioEstado;
 try{
  const d=await api('/api/municipios-mexico?estado='+encodeURIComponent(region));
  if(state.municipioEstado!==region)return;
  state.municipioNombres=d.municipios||[];state.municipioFuente=d.fuente;
  state.municipioCatalogoCargado=true;
  if(!state.municipioNombres.includes(state.municipioNombre))state.municipioNombre=state.municipioNombres[0]||'';
  if(state.tab==='municipios'){render();if(state.municipioNombre)await loadMunicipalRecommendations(false);}
 }catch(err){if(state.municipioEstado!==region)return;state.municipioFuente='parcial';state.municipioCatalogoCargado=true;state.municipioNombres=[];if(state.tab==='municipios')render();fail(err)}
}
async function loadMunicipalRecommendations(online=false){
 if(!state.municipioNombre)return;
 const req=(state.municipioRequest||0)+1;state.municipioRequest=req;
 const current=()=>state.municipioRequest===req&&p.get('estado')===state.municipioEstado&&p.get('municipio')===state.municipioNombre&&p.get('actividad')===state.municipioActividad&&p.get('interes')===state.municipioInteres;
 const p=new URLSearchParams({estado:state.municipioEstado,municipio:state.municipioNombre,actividad:state.municipioActividad,interes:state.municipioInteres,cerca:state.municipioFiltroCerca?'1':'0',en_linea:online?'1':'0'});
 state.municipioCargando=true;
 if(!online){state.municipioInfo=null;state.municipioResultados=[];state.municipioCargado=false;}
 if(state.tab==='municipios')render();
 try{
   const result=await api('/api/recomendaciones-municipio?'+p.toString());
   if(!current())return;
   state.municipioResultados=result.lugares||[];state.municipioInfo=result;state.municipioCargado=true;
   for(const r of state.municipioResultados){
      if(!placeById(r.id_lugar))state.catalog.push({...r,ciudad:state.municipioEstado,imagen:r.imagen||'/static/img/photo-placeholder.svg',categoria:r.categoria||r.actividad,costo_estimado:0,precio_estimado:r.precio_estimado||0,duracion_min:r.duracion_min||90});
   }
 }catch(err){if(current())fail(err)}
 finally{if(current()){state.municipioCargando=false;if(state.tab==='municipios')render()}}
 // Local results first; if absent, attempt real sources automatically. No loop.
 if(!online&&current()&&state.tab==='municipios'&&state.municipioCargado&&!state.municipioResultados.length)await loadMunicipalRecommendations(true);
}
function municipiosPage(){
 const municipio=state.municipioNombre;
 const inputSelect=(id,label,opts,val)=>`<div class="field"><label for="${id}">${label}</label><select id="${id}">${opts.map(x=>`<option value="${esc(x)}" ${x===val?'selected':''}>${esc(x)}</option>`).join('')}</select></div>`;
 const view=[...state.municipioResultados];
 if(state.municipioOrden==='nombre')view.sort((a,b)=>a.nombre.localeCompare(b.nombre,'es'));
 const cards=view.map((item,i)=>{
  const expanded=state.municipioExplicacion===item.id_lugar;
  const photo=placeById(item.id_lugar);
  const photoHtml=photo&&photo.imagen&&!(photo.imagen.includes('photo-placeholder.svg'))?placePhotoWrap(photo):`<div class="municipal-photo-placeholder" aria-label="Lugar sin fotografía reutilizable">📍<small>Foto por documentar</small></div>`;
  const source=item.fuente && item.fuente.startsWith('https://') ? item.fuente : 'https://www.openstreetmap.org/copyright';
  const placeLabel=item.cerca?'Alrededores (municipio por comprobar)':municipio+', '+state.municipioEstado;
  const mapUrl=`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent((item.lat!=null&&item.lon!=null)?`${item.lat},${item.lon}`:item.nombre+', '+municipio+', '+state.municipioEstado)}`;
  return `<article class="card municipal-card"><div class="municipal-cover">${photoHtml}<span class="municipal-rank">${state.municipioOrden==='puntaje'?'#'+(i+1):esc(state.municipioEstado)}</span></div>
  <div class="municipal-body"><div class="row between"><span class="pill">${esc(item.categoria||'Naturaleza')}</span><span class="municipal-score" title="Coincidencia, NO valoración">${item.puntaje}/100 coincidencia</span></div>
  <h3>${esc(item.nombre)}</h3>${item.actividad_sugerida?`<p><strong>Actividad sugerida:</strong> ${esc(item.actividad_sugerida)}</p>`:''}<div class="municipal-tags"><span>${esc(placeLabel)}</span>${(item.subactividades||[]).slice(0,3).map(t=>`<span>${esc(t)}</span>`).join('')}</div>
  <p>${esc(item.descripcion||'Lugar que puedes investigar antes de viajar.')}</p>
  <div class="municipal-why"><strong>¿Por qué aparece?</strong><span>${esc(item.motivo||'Se relaciona con la categoría y la ubicación seleccionadas.')}</span></div>
  <button class="municipal-explain-toggle" data-action="municipio-explicacion" data-id="${esc(item.id_lugar)}" aria-expanded="${expanded}">${expanded?'Ocultar':'Ver'} criterios del ranking ${expanded?'−':'+'}</button>
  ${expanded?`<div class="municipal-breakdown">${(item.desglose||[]).map(x=>`<div><span>${esc(x.criterio)}</span><strong>${x.puntos}/${x.maximo}</strong></div>`).join('')}<small>0–100 significa afinidad con la búsqueda. No es calificación, visita, precio ni popularidad. Fuente: ${esc(item.tipo_fuente||'Datos públicos')}.</small></div>`:''}
  <p class="municipal-practical">${esc(item.acceso||'Comprueba horarios y reglas de acceso antes de visitar.')}</p>
  <div class="municipal-actions"><button class="btn sm primary" data-action="add-place" data-id="${esc(item.id_lugar)}">+ Agregar al viaje</button><button class="btn sm outline" data-action="info-place" data-id="${esc(item.id_lugar)}">Fotos / ficha</button><a class="btn sm soft" href="${esc(mapUrl)}" target="_blank" rel="noopener noreferrer">Mapa ↗</a></div>
  <div class="municipal-source"><a href="${esc(source)}" target="_blank" rel="noopener noreferrer">Fuente original ↗</a><span>${esc(item.tipo_fuente||'OSM')}</span></div></div></article>`;
 }).join('');
 const info=state.municipioInfo||{};
 const status=info.estado_consulta||'';
 const statusText = {'local':'Catálogo local disponible; puedes buscar más sitios en línea.','cache':'Datos del catálogo guardados.','openstreetmap':'Consulta actualizada desde OpenStreetMap.','offline':'Modo sin consulta externa: solo fichas verificadas guardadas.','limitado':'El proveedor limitó temporalmente consultas; intenta después.','ocupado':'Hay otra consulta en curso; inténtalo de nuevo.','pausa':'Espera unos segundos antes de consultar otro municipio.','no-disponible':'OpenStreetMap no respondió; mostrando los datos que tenemos.','':'Pulsa Buscar para consultar lugares documentados.'}[status]||'Consulta disponible';
 const warning = status==='local'?'Las fichas identifican sitios con nombre y fuente. Las ideas solo aparecen si no hay coincidencias documentadas.':!state.municipioCargado?'Selecciona municipio y actividad, después pulsa Buscar. La información se consulta bajo demanda.':info.limite_municipal_encontrado?'Los puntos OSM provienen del límite municipal cartografiado. Verifica acceso y situación real.':"No pudimos verificar el límite municipal en OSM; no hemos añadido lugares de otro municipio como si fueran de éste.";
 return header('DESCUBRE MÁS MUNICIPIOS','Encuentra experiencias cerca de ti','Consulta municipios y alcaldías de México. Lugares con nombre, actividades sugeridas y fuentes. Búsqueda adicional en OSM y directorios públicos.')+
 `<section class="municipal-banner"><div><span class="eyebrow">MÉXICO · 32 ENTIDADES · 2,478 MUNICIPIOS Y ALCALDÍAS</span><h3>Descubre un municipio de México.</h3><p>Recomendaciones según actividad, interés y fuente. No por supuestas reseñas o visitantes.</p></div><span class="municipal-banner-symbol">🌿</span></section>
 <section class="municipal-filters card card-pad">${inputSelect('municipio-estado','Estado',state.destinations,state.municipioEstado)}${state.municipioFuente==='parcial'?`<div class="field"><label>Municipio (catálogo no disponible, escribe el nombre oficial)</label><input id="municipio-nombre" list="v4-municipios" value="${esc(municipio)}"><datalist id="v4-municipios">${state.municipioNombres.map(x=>`<option value="${esc(x)}"></option>`).join('')}</datalist></div>`:inputSelect('municipio-nombre','Municipio ('+state.municipioNombres.length+' opciones)',state.municipioNombres.length?state.municipioNombres:[''],municipio)}${inputSelect('municipio-actividad','Actividad',V4_ACTIVITIES,state.municipioActividad)}${inputSelect('municipio-interes','Me interesa',['Todos','Agua y lagunas','Selva y senderos','Fauna','Historia','Museos','Comida local','Parques'],state.municipioInteres==='Todas'?'Todos':state.municipioInteres)}${inputSelect('municipio-orden','Ordenar por',['Mejor coincidencia','Nombre (A–Z)'],state.municipioOrden==='puntaje'?'Mejor coincidencia':'Nombre (A–Z)')}
 <label class="municipal-nearby"><input type="checkbox" id="municipio-cerca" ${state.municipioFiltroCerca?'checked':''}> Mostrar también lugares de los alrededores (hasta 15 km aproximadamente)</label>
 <button class="btn primary" data-action="municipio-actualizar" ${state.municipioCargando||!state.municipioCatalogoCargado||!municipio?'disabled':''}>${state.municipioCargando?'Consultando…':'Buscar más lugares reales →'}</button></section>
 ${(info.ideas||[]).length&&!state.municipioCargando?`<section class="section"><h3>Ideas alternativas (no son lugares comprobados)</h3><p class="tagline">Propuestas editables para planificar. No son establecimientos ni servicios confirmados.</p><div class="municipal-grid">${(info.ideas||[]).map(x=>`<article class="card card-pad"><span class="pill">Idea · ${esc(x.categoria)}</span><h3>${esc(x.nombre)}</h3><p>${esc(x.descripcion)}</p><div class="municipal-actions"><button class="btn sm primary" data-action="municipio-idea" data-id="${esc(x.id)}">+ Mi itinerario</button><a class="btn sm outline" href="${esc(x.mapa)}" target="_blank" rel="noopener noreferrer">Consultar opciones ↗</a></div></article>`).join('')}</div></section>`:''}
 <section class="section"><div class="municipal-results-title"><div><h3>${state.municipioCargando?'Buscando…':state.municipioCargado?view.length+' recomendaciones encontradas':'Busca lugares de tu municipio'}</h3><p>${esc(municipio)}, ${esc(state.municipioEstado)} · ${esc(state.municipioActividad)} · ${esc(statusText)}</p></div><span class="pill">Ranking transparente /100</span></div>
 <div class="municipal-explanation"><strong>Cómo ordenamos:</strong> Actividad 40 · Municipio 25 · Interés 15 · Fuente 15 · Ficha 5. ${esc(warning)}<div><small>© colaboradores de OpenStreetMap · ODbL. Datos colaborativos, no se garantiza exhaustividad ni vigencia. <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">Atribución</a>.</small></div></div>
 ${view.length?`<div class="municipal-grid">${cards}</div>`:`<div class="empty"><h3>${state.municipioCargado?'No hay resultados verificados para esta búsqueda':'¿Qué te gustaría visitar?'}</h3><p>${state.municipioCargado?'Prueba otra categoría o consulta el mapa. Que no haya resultados no significa que no existan lugares en ese municipio.':'Elige un municipio y actividad, y pulsa Buscar. También puedes explorar el catálogo anterior.'}</p><a class="btn soft" href="https://www.openstreetmap.org/search?query=${encodeURIComponent(municipio+', '+state.municipioEstado+', México')}" target="_blank" rel="noopener noreferrer">Buscar en OpenStreetMap ↗</a></div>`}
 </section>`;
}

function galleryBody(){
 const g=state.gallery; if(!g)return '';
 const photos=g.fotos||[],index=Math.min(g.index||0,Math.max(0,photos.length-1)),pic=photos[index];
 const frame=pic?`<img src="${esc(commonsImageURL(pic.imagen,pic.fuente))}" data-original-photo="${esc(pic.imagen)}" alt="Fotografía ${index+1} de ${esc(g.place.nombre)}" onerror="brokenPhoto(this)">`:
   `<div class="gallery-empty-fallback"><span aria-hidden="true">📷</span><h3>Fotos de ${esc(g.place.nombre)}</h3><p>No tenemos una foto con licencia reutilizable de este lugar. Puedes consultar fotografías reales en su ficha de Maps.</p><a class="btn primary" target="_blank" rel="noopener noreferrer" href="${mapsForPlace(g.place)}">Ver fotografías reales en Google Maps ↗</a></div>`;
 const counter=photos.length?`${index+1} / ${photos.length}`:'Sin fotografías verificadas';
 const dots=photos.map((x,i)=>`<button class="gallery-dot ${i===index?'active':''}" aria-label="Ver fotografía ${i+1}" aria-pressed="${i===index}" data-action="gallery-dot" data-index="${i}"></button>`).join('');
 const credit=pic?`<span>Foto: ${esc(pic.credito||'Consultar autor')} · ${esc(pic.licencia||'Consultar licencia')}</span><a href="${esc(pic.fuente||'#')}" target="_blank" rel="noopener noreferrer">Fuente y licencia ↗</a>`:'<span>Sin fotos de Wikimedia verificadas para esta ficha.</span>';
 return `<div class="gallery-carousel" data-gallery="${esc(g.place.id_lugar)}"><div class="gallery-frame">${frame}
  ${photos.length>1?`<button class="gallery-arrow prev" data-action="gallery-prev" aria-label="Fotografía anterior">‹</button><button class="gallery-arrow next" data-action="gallery-next" aria-label="Siguiente fotografía">›</button>`:''}
  <span class="gallery-counter">${counter}</span></div><div class="gallery-dots">${dots}</div><div class="gallery-credit">${credit}</div></div>
  ${g.loading?'<p class="gallery-status" role="status">Buscando más fotografías en Wikimedia Commons…</p>':g.faltantes>0?`<p class="gallery-status">Encontramos ${photos.length} de 3 fotografías verificables. No rellenamos las faltantes con fotos de otros sitios. <a target="_blank" rel="noopener noreferrer" href="${mapsForPlace(g.place)}">Ver fotos del lugar en Maps ↗</a></p>`:'<p class="gallery-status">Desliza a los lados o utiliza las flechas para ver las fotografías.</p>'}`;
}
function renderGallery(){const slot=$('#gallery-slot');if(slot&&state.gallery)slot.innerHTML=galleryBody()}
async function openGallery(place){
 state.gallery={place,fotos:[],index:0,loading:true,faltantes:3};
 const gps=Number.isFinite(Number(place.lat))&&Number.isFinite(Number(place.lon))&&place.lat!==null;
 showModal(esc(place.nombre),`<div id="gallery-slot">${galleryBody()}</div><p class="body-copy">${esc(place.descripcion)}</p>
 <p class="gallery-place-note">${esc(place.ciudad)} · ${esc(classifyPlace(place))}. Precios y disponibilidad sujetos a consulta.</p>
 <div class="btn-group"><button class="btn primary" data-action="add-place" data-id="${esc(place.id_lugar)}">+ Agregar al itinerario</button><a class="btn outline" href="${mapsForPlace(place)}" target="_blank" rel="noopener noreferrer">Ver ubicación en Maps ↗</a>${classifyPlace(place)==='Gastronomía'?`<a class="btn soft" href="${restaurantsNear(place)}" target="_blank" rel="noopener noreferrer">🍽 Buscar dónde comer ↗</a>`:''}</div>`,true);
 try{
   const result=await api('/api/catalogo/galeria/'+encodeURIComponent(place.id_lugar));
   if(state.gallery?.place.id_lugar!==place.id_lugar)return;
   state.gallery.fotos=result.fotos||[];state.gallery.faltantes=result.faltantes??Math.max(0,3-state.gallery.fotos.length);
 }catch(e){if(state.gallery?.place.id_lugar!==place.id_lugar)return;state.gallery.fotos=[];state.gallery.faltantes=3;toast('No se pudo consultar la galería: '+e.message,true)}
 finally{if(state.gallery?.place.id_lugar===place.id_lugar){state.gallery.loading=false;renderGallery()}}
}
function showModal(title,body,wide=false){$('#modal-root').innerHTML=`<div class="modal-layer"><div class="modal ${wide?'wide':''}" role="dialog" aria-modal="true"><div class="modal-head"><h2>${title}</h2><button class="xbutton" data-action="close" aria-label="Cerrar">×</button></div>${body}</div></div>`;hydratePlacePhotos()}
function closeModal(){state.draft=null;state.pendingPlaceId=null;state.pendingRecommendation=null;$('#modal-root').innerHTML='';renderDock()}
function input(name,label,type='text',val='',required=false,extra=''){
 let star=required?'<span style="color:#dc544d"> *</span>':'';
 let spec=type==='select'?
 `<select name="${name}" ${required?'required':''}>${extra.split('|').map(v=>{const [key,lab]=v.includes(':')?v.split(':'):[v,v];return `<option value="${esc(key)}" ${String(key)===String(val)?'selected':''}>${esc(lab)}</option>`}).join('')}</select>`:
 type==='textarea'?`<textarea name="${name}" ${required?'required':''}>${esc(val)}</textarea>`:
 type==='checkbox'?`<label><input name="${name}" type="checkbox" value="1" ${val?'checked':''} style="width:auto"> Compartido entre quienes aportan</label>`:
 `<input name="${name}" type="${type}" value="${esc(val)}" ${required?'required':''} ${type==='number'?'min="0" step="0.01"':''} ${extra}>`;
 return `<div class="field ${type==='textarea'||type==='checkbox'?'full':''}"><label>${esc(label)}${star}</label>${spec}</div>`
}
function formModal(title,type,fields,vals={},editId=null,help='',extraHtml=''){
 let linkedField='';
 if(type==='transporte' && state.plan){
   const plan=state.plan;
   const linked=plan.vinculos||[];
   const selected=linked.find(x=>x.tipo==='transporte'&&Number(x.id_registro)===Number(editId||0))?.id_concepto||0;
   const tickets=(plan.dias||[]).flatMap(d=>d.conceptos||[]).filter(x=>
     ['boleto_ida','boleto_regreso'].includes(x.tipo) &&
     (!linked.some(l=>l.id_concepto===x.id_concepto)||Number(x.id_concepto)===Number(selected)));
   linkedField=`<div class="field full"><label>¿Este transporte ya lo habías presupuestado?</label><select name="vincular_concepto_id"><option value="0">No · es un transporte adicional</option>${tickets.map(x=>`<option value="${x.id_concepto}" ${x.id_concepto===selected?'selected':''}>${esc(x.nombre)} · ${dateES(x.fecha)} · ${money(Number(x.precio_unitario)*Number(x.cantidad)*Number(x.personas))}</option>`).join('')}</select><small>Si seleccionas un boleto existente, el presupuesto lo cuenta solo una vez. No vincules servicios distintos.</small></div>`;
 }
 let html=`<p class="modal-sub">${help||'Los campos marcados con * son obligatorios. Puedes editar esta información después.'}</p><form id="editor-form" data-kind="${type}" data-id="${editId??''}"><div class="form-grid">${fields.map(f=>input(f[0],f[1],f[2]||'text',vals[f[0]]??f[3]??'',!!f[4],f[5]||'')).join('')}${linkedField}</div>${extraHtml}<div class="form-actions"><button type="button" class="btn outline" data-action="close">Cancelar</button><button type="submit" class="btn primary">${editId?'Guardar cambios':'Guardar'} →</button></div></form>`;showModal(title,html)}
function tripFields(v={}){let today=new Date();let s=v.fecha_inicio||new Date(today.getTime()+8*86400000).toISOString().slice(0,10);let e=v.fecha_fin||new Date(today.getTime()+11*86400000).toISOString().slice(0,10);return [
 ['nombre','Nombre del viaje','text',v.nombre||'Mi próxima aventura',true],['destino','Destino','select',v.destino||state.exploreDestination||state.city||'Veracruz',true,(state.destinations.length?state.destinations: ['Aguascalientes','Baja California','Baja California Sur','Campeche','Chiapas','Chihuahua','Ciudad de México','Coahuila','Colima','Durango','Estado de México','Guanajuato','Guerrero','Hidalgo','Jalisco','Michoacán','Morelos','Nayarit','Nuevo León','Oaxaca','Puebla','Querétaro','Quintana Roo','San Luis Potosí','Sinaloa','Sonora','Tabasco','Tamaulipas','Tlaxcala','Veracruz','Yucatán','Zacatecas']).map(x=>x+':'+x).join('|')],
 ['fecha_inicio','Fecha de inicio','date',s,true],['fecha_fin','Fecha de fin','date',e,true],
 ['num_viajeros','Número de viajeros','number',v.num_viajeros||1,true,'min="1" step="1"'],
['notas','Notas de viaje','textarea',v4PlainNotes(v.notas)]];}
const fields={
 hospedaje:[['nombre','Hotel o alojamiento','text','',true],['direccion','Dirección'],['fecha_entrada','Entrada','date','',true],['fecha_salida','Salida','date','',true],['costo','Costo total de la estancia (MXN)','number',0,true],['num_reservacion','Número de reservación'],['estado','Estado','select','pendiente',true,'pendiente:Pendiente|reservado:Reservado|pagado:Pagado']],
 transporte:[['tipo','Tipo de transporte','select','autobus',true,'avion:Avión|autobus:Autobús|auto:Auto|tren:Tren|otro:Otro'],['origen','Origen','text','',true],['destino','Destino','text','',true],['fecha_hora_salida','Fecha y hora salida','datetime-local','',true],['fecha_hora_llegada','Fecha y hora llegada','datetime-local'],['costo','Costo total de boletos/reserva (MXN)','number',0,true],['num_reservacion','Folio o boleto']],
 itinerario:[['fecha','Fecha del día','date','',true],['titulo','Título del día','text','Recorrido cultural'],['descripcion','Descripción','textarea']],
 actividad:[['nombre','Actividad','text','',true],['hora_inicio','Hora de inicio','time','10:00',true],['duracion_min','Duración en minutos','number',90,true],['lugar','Lugar'],['costo_estimado','Costo estimado (MXN)','number',0,true],['categoria','Categoría','select','Cultura',true,'Cultura|Historia|Naturaleza|Gastronomía|Paseo|Transporte|Otros'],['estado','Estado','select','planeada',true,'planeada:Planeada|realizada:Realizada|cancelada:Cancelada']],
 gasto:[['concepto','Concepto','text','',true],['monto','Monto real (MXN)','number',0,true],['fecha','Fecha del gasto','date','',true],['categoria','Categoría','select','Comida',true,'Hospedaje|Transporte|Comida|Actividades|Otros'],['metodo_pago','Método de pago','select','Efectivo',true,'Efectivo|Tarjeta|Transferencia|Otro'],['id_pagador','Quién pagó','select','','',''],['compartido','Gasto compartido','checkbox',0]],
 viajero:[['nombre','Nombre del viajero','text','',true]],
 presupuesto_categoria:[['categoria','Categoría','select','Actividades',true,'Hospedaje|Transporte|Comida|Actividades|Otros'],['monto','Monto planeado MXN','number',500,true]],
 presupuesto:[['monto_total','Presupuesto total en MXN','number',0,true]],
};
function openForm(type,editId=null,extras={}){
 let d=state.detail,t=trip();if(!t && type!=='viaje'){toast('Primero crea un viaje.',true);return}
 if(type==='viaje'){
   let v=editId?state.trips.find(x=>x.id_viaje===editId):{destino:extras.destino||state.exploreDestination||state.city||'Veracruz'};state.draft=editId?null:{destino:v?.destino||state.exploreDestination||state.city,presupuesto:12000};
   const participants=editId&&state.detail?.viaje?.id_viaje===editId?(state.detail.viajeros||[]):[];
   const participationPanel=editId?`<section class="v34-members"><h3>Integrantes del viaje</h3><p class="tiny muted">Si alguien canceló, usa su botón. Se descontará un viajero y se recalcularán las comidas automáticas. Las reservas ya contratadas deben revisarse manualmente.</p>${participants.length?participants.map(x=>`<div class="v34-member-row"><strong>${esc(x.nombre)}</strong><button class="btn sm outline" type="button" data-action="v34-cancel-participant" data-id="${x.id_viajero}">Ya no viaja</button></div>`).join(''):'<p class="tiny muted">No hay integrantes con nombre registrados. Puedes cambiar el número directamente. Para añadir nombres ve a Más → Viaje en grupo.</p>'}<p class="tiny muted">Si ya hay pagos registrados a nombre de alguien, deberás reasignarlos antes de quitarlo, para conservar el historial.</p></section>`:'';
   formModal(editId?'Editar viaje':'Crear un viaje nuevo','viaje',tripFields(v),{...v,notas:v4PlainNotes(v?.notas)},editId,
    editId?'Puedes cambiar nombre, destino, fechas, personas y notas. Se conservan los datos del itinerario. Al reducir viajeros, verifica los boletos y las reservas existentes.':'Escoge un destino y comienza a armar tu viaje. La barra inferior resumirá tus elecciones.',participationPanel+(!editId?`<div class="field"><label>Municipio / alcaldía (opcional, para clima)</label><select name="municipio" id="v41-manual-municipio"><option value="">Sin municipio específico</option></select><small id="v41-manual-status"></small></div>`:''));if(!editId)v41ManualMunicipios(v.destino,extras.municipio||'');renderDock();return
 }
 let original=null,day=null;
 if(type==='hospedaje')original=d.hospedajes.find(x=>x.id_hospedaje===editId);
 if(type==='transporte')original=d.transportes.find(x=>x.id_transporte===editId);
 if(type==='itinerario')original=d.dias.find(x=>x.id_itinerario===editId);
 if(type==='actividad'){
   for(let entry of d.dias){let a=entry.actividades.find(x=>x.id_actividad===editId);if(a){original=a;day=entry;break}}
 }
 if(type==='gasto')original=d.gastos.find(x=>x.id_gasto===editId);
 if(type==='viajero')original=d.viajeros.find(x=>x.id_viajero===editId);
 if(type==='presupuesto_categoria')original=d.presupuesto.categorias.find(x=>x.id_pc===editId);
 if(type==='presupuesto')original=d.presupuesto.presupuesto;
 let value={...original,...extras};
 if(type==='actividad')value.hora_inicio=value.hora_inicio||'10:00';
 if(type==='hospedaje'&&!editId){value.fecha_entrada=value.fecha_entrada||t.fecha_inicio;value.fecha_salida=value.fecha_salida||t.fecha_fin}
 if(type==='itinerario'&&!editId)value.fecha=t.fecha_inicio;
 if(type==='gasto'&&!editId)value.fecha=new Date().toISOString().slice(0,10);
 if(type==='transporte'&&!editId){value.origen=value.origen||'Mi ciudad';value.destino=value.destino||t.destino;value.fecha_hora_salida=value.fecha_hora_salida||t.fecha_inicio+'T08:00'}
 if(type==='actividad'&&!editId){let dayId=extras.id_itinerario||day?.id_itinerario||d.dias[0]?.id_itinerario;
   if(!dayId){toast('Primero agrega un día del itinerario.',true);go('agenda');return}
   value.id_itinerario=dayId;
 }
 let fs=[...(fields[type]||[])];if(type==='actividad')fs.unshift(['id_itinerario','Día del itinerario','select',value.id_itinerario,true,d.dias.map(x=>x.id_itinerario+':'+dateES(x.fecha)).join('|')]);
 if(type==='gasto'){
   const ix=fs.findIndex(x=>x[0]==='id_pagador');fs[ix]=['id_pagador','Quién pagó','select',value.id_pagador||'',false,
     '0:Sin especificar'+(d.viajeros.length?'|':'')+d.viajeros.map(v=>v.id_viajero+':'+v.nombre).join('|')];
 }
 let titles={hospedaje:'Hospedaje',transporte:'Transporte',itinerario:'Día del itinerario',actividad:'Actividad',gasto:'Gasto real',viajero:'Integrante',presupuesto_categoria:'Categoría presupuestal',presupuesto:'Presupuesto'};
 formModal((editId?'Editar ':'Agregar ')+titles[type],type,fs,value,editId,
 type==='gasto'?'Registra únicamente dinero realmente gastado. Los importes planeados se muestran por separado.':
 type==='actividad'?'Los costos de las actividades son estimaciones hasta que registres un gasto real.':
 'Puedes modificar el registro después; solo se guardará en tu viaje actual.');
}
async function submitForm(form){let kind=form.dataset.kind,id=form.dataset.id?Number(form.dataset.id):null;
 const data=Object.fromEntries(new FormData(form).entries());
 if(kind==='viaje'){
   if(data.fecha_inicio>data.fecha_fin)throw Error('La fecha final no puede ser anterior a la inicial.');if(state.pendingPlaceId&&placeById(state.pendingPlaceId)?.ciudad!==data.destino)throw Error('El destino del viaje debe coincidir con el lugar que seleccionaste.');if(state.pendingRecommendation&&state.exploreDestination!==data.destino)throw Error('El destino del viaje debe coincidir con la recomendación seleccionada.');
   if(id){
     const before=state.trips.find(x=>x.id_viaje===id);
     const registered=state.detail?.viaje?.id_viaje===id?(state.detail.viajeros||[]):[];
     if(before&&Number(data.num_viajeros)<registered.length)throw Error('Tienes '+registered.length+' integrantes registrados. Primero pulsa «Ya no viaja» junto a quien canceló y después ajusta los demás datos.');
     if(before&&before.destino!==data.destino&&state.detail?.viaje?.id_viaje===id&&((state.detail.dias||[]).some(x=>x.actividades?.length)||(state.detail.hospedajes||[]).length||(state.detail.transportes||[]).length)){
       if(!confirm('Cambiaste el destino. Las actividades, hoteles y boletos existentes NO se eliminarán ni cambiarán solos. ¿Quieres conservarlos y revisarlos manualmente?'))return;
     }
     await api('/api/viajes/'+id,{method:'PUT',body:data});closeModal();await loadTrips(id);state.dayIndex=0;go('planificar');toast('Viaje actualizado. Revisa boletos, hospedaje y aportantes si cambiaste personas o destino.');return
   }
   else{
     let res=await api('/api/viajes',{method:'POST',body:data});const pendingPlace=state.pendingPlaceId;const pendingRecommendation=state.pendingRecommendation;state.pendingPlaceId=null;state.pendingRecommendation=null;closeModal();await loadTrips(res.id_viaje);state.city=data.destino;
     if(pendingPlace){go('planificar');v3RecommendPlace(pendingPlace);toast('Viaje creado. Elige el día para tu actividad.');return}
     if(pendingRecommendation){if(pendingRecommendation.kind==='transporte')pendingRecommendation.extras.fecha_hora_salida=data.fecha_inicio+'T08:00';go(pendingRecommendation.kind==='actividad'?'planificar':'reservas');openForm(pendingRecommendation.kind,null,pendingRecommendation.extras);toast('Viaje creado. Completa los datos de la opción elegida.');return}
   }
   state.dayIndex=0;go('planificar');toast('¡Tu viaje está creado! Ahora planea cada día.');return
 }
 if(kind==='presupuesto'){
   await api('/api/presupuesto',{method:'POST',body:{id_viaje:state.tripId,monto_total:data.monto_total,moneda:'MXN'}});
 }else{
   if(!['actividad','presupuesto_categoria'].includes(kind))data.id_viaje=state.tripId;
   if(kind==='presupuesto_categoria')data.id_presupuesto=state.detail.presupuesto.presupuesto.id_presupuesto;
   if(kind==='transporte'){
     data.vincular_concepto_id=Number(data.vincular_concepto_id||0);
     if(!data.vincular_concepto_id && state.plan){
       const candidate=(state.plan.dias||[]).flatMap(day=>day.conceptos||[]).find(x=>
          ['boleto_ida','boleto_regreso'].includes(x.tipo) &&
          x.fecha===String(data.fecha_hora_salida||'').slice(0,10) &&
          Math.abs(Number(x.precio_unitario)*Number(x.cantidad)*Number(x.personas)-Number(data.costo))<0.01 &&
          !(state.plan.vinculos||[]).some(link=>Number(link.id_concepto)===Number(x.id_concepto)));
       if(candidate && !confirm('Este transporte cuesta lo mismo que un boleto ya presupuestado el mismo día. ¿Es un gasto DIFERENTE? Si es la misma reserva, cancela y selecciónala en «¿Ya lo habías presupuestado?»'))return;
     }
   }
   if(kind==='gasto'){data.moneda='MXN';data.compartido=data.compartido?1:0;data.id_pagador=data.id_pagador && data.id_pagador!=='0'?Number(data.id_pagador):null}
   if(kind==='actividad' && state.modal?.chosenPlace){data.lugar_id=state.modal.chosenPlace;}
   if(id)await api(`/api/${kind}/${id}`,{method:'PUT',body:data});else await api(`/api/${kind}`,{method:'POST',body:data});
 }
 state.modal=null;closeModal();await loadTrips(state.tripId);render();toast('Guardado correctamente.')
}
async function showPlanB(id,initialReason='lluvia'){state.modal={activity:id};const body=`<p class="modal-sub">Imagina que llueve, se cancela una actividad o debes gastar menos. Revisa alternativas del catálogo local y confirma el cambio antes de aplicarlo.</p><div class="field"><label>¿Qué pasó?</label><select id="planb-reason"><option value="lluvia" ${initialReason==='lluvia'?'selected':''}>☂ Lluvia (solo lugares bajo techo)</option><option value="cancelacion" ${initialReason==='cancelacion'?'selected':''}>✕ Actividad cancelada</option><option value="presupuesto" ${initialReason==='presupuesto'?'selected':''}>◉ Necesito gastar menos</option></select></div><div id="planb-list" style="margin-top:15px">Buscando alternativas…</div>`;
 showModal('Plan B · Ajusta tu viaje',body,true);await updatePlanB();$('#planb-reason').addEventListener('change',updatePlanB)}
function openTripPlanBChooser(){
 const items=(state.detail?.dias||[]).flatMap(day=>(day.actividades||[]).map(activity=>({day,activity})));
 if(!items.length){toast('Primero agrega al menos una actividad para poder crear un Plan B.',true);return;}
 const options=items.map(({day,activity})=>`<option value="${Number(activity.id_actividad)}">${esc(dateES(day.fecha))} · ${esc(activity.hora_inicio||'Hora pendiente')} · ${esc(activity.nombre)}</option>`).join('');
 const body=`<p class="modal-sub">Selecciona la actividad que quieres sustituir o adaptar. Después podrás elegir si el cambio es por lluvia, cancelación o presupuesto.</p><div class="field"><label for="planb-activity-select">Actividad</label><select id="planb-activity-select">${options}</select></div><div class="form-actions"><button class="btn outline" data-action="close">Cancelar</button><button class="btn planb-trigger" data-action="planb-selected">Buscar alternativas ↗</button></div>`;
 showModal('Plan B · Selecciona una actividad',body);
}
async function updatePlanB(){let mot=$('#planb-reason')?.value||'lluvia';try{let d=await api('/api/planb',{method:'POST',body:{id_actividad:state.modal.activity,motivo:mot}});
  const opts=d.opciones.sort((a,b)=>mot==='presupuesto'?(Number(a.diferencia||0)-Number(b.diferencia||0)):0);
  $('#planb-list').innerHTML=opts.length?opts.map(l=>`<div class="planb-option">${photo(img(l),'')}<div class="grow"><h4>${esc(l.nombre)}</h4><p>${esc(l.motivo)} · ${l.duracion_min} min</p><strong class="small">${Number(l.precio_estimado)>0?money(l.precio_estimado):'Consultar tarifa'}</strong> <span class="tiny muted">${Number(l.precio_estimado)>0?'('+((l.diferencia>=0?'+':'')+money(l.diferencia))+' previsto)':'(sin costo confirmado)'}</span></div><button class="btn sm primary" data-action="apply-planb" data-id="${l.id_lugar}">Elegir</button></div>`).join(''):'<div class="empty">No hay alternativas en este catálogo para este motivo.</div>';
 }catch(e){fail(e)}}
async function chooseAction(action,el){let id=el.dataset.id,tab=el.dataset.nav;try{
 if(tab){go(tab);return}
 if(action.startsWith('v43-') && window.TP43){await TP43.handleAction(action,el);return}
 if(action==='experience-activity'){const region=$('#experience-national-state')?.value||state.municipioEstado;if(region!==state.municipioEstado){state.municipioEstado=region;state.municipioNombre='';state.municipioNombres=[];state.municipioCatalogoCargado=false;}state.municipioActividad=el.dataset.type;state.municipioResultados=[];state.municipioInfo=null;state.municipioCargado=false;go('municipios');if(state.municipioCatalogoCargado)await loadMunicipalRecommendations(false);return}
 if(action==='experience-reset'){state.experienceZone='Todas';state.experienceType='Todas';state.experienceLevel='Todos';render();return}
 if(action==='experience-detail'){openExperienceDetails(id);return}
 if(action==='experience-add'){openExperienceAdd(id);return}
 if(action==='experience-prev' || action==='experience-next' || action==='experience-dot'){
   const photos=state.experienceDetail?.fotos||[];if(!photos.length)return;
   if(action==='experience-prev')state.experiencePhotoIndex=(state.experiencePhotoIndex-1+photos.length)%photos.length;
   if(action==='experience-next')state.experiencePhotoIndex=(state.experiencePhotoIndex+1)%photos.length;
   if(action==='experience-dot')state.experiencePhotoIndex=Number(el.dataset.index)||0;
   updateExperienceGallery();return;
 }
 if(action==='municipio-actualizar'){await loadMunicipalRecommendations(true);return}
 if(action==='municipio-idea'){const x=state.municipioInfo?.ideas?.find(x=>x.id===id);if(!x)return;const extras={nombre:x.nombre,lugar:x.lugar,categoria:['Cultura','Naturaleza','Gastronomía'].includes(x.categoria)?x.categoria:'Otros',hora_inicio:'10:00',duracion_min:90,costo_estimado:0};if(!trip()||trip().destino!==state.municipioEstado){state.exploreDestination=state.municipioEstado;state.pendingRecommendation={kind:'actividad',extras};openForm('viaje',null,{destino:state.municipioEstado,municipio:state.municipioNombre});return}openForm('actividad',null,extras);return}
 if(action==='municipio-volver'){state.municipioEstado='Veracruz';state.municipioNombre='Catemaco';state.municipioActividad='Naturaleza';state.municipioInteres='Todos';state.municipioCargado=false;await loadMunicipalList();return}
 if(action==='municipio-explicacion'){state.municipioExplicacion=state.municipioExplicacion===id?null:id;render();return}
 if(action==='v4-auto'){v4AutoForm();return}
 if(action==='newtrip'){openForm('viaje');return}
 if(action==='choose-trip'){await loadTrips(Number(id));state.dayIndex=0;go('planificar');return}
 if(action==='edit-trip'){await loadTrips(Number(id));openForm('viaje',Number(id));return}
 if(action==='v34-cancel-participant'){
   const participant=state.detail?.viajeros?.find(x=>Number(x.id_viajero)===Number(id));
   if(!participant){toast('No se encontró a ese integrante.',true);return}
   if(!confirm('¿'+participant.nombre+' ya no viajará? El viaje tendrá una persona menos. Se actualizarán las comidas automáticas, pero revisa boletos, hotel y reservas pagadas. Los gastos reales no se borrarán.'))return;
   const result=await api('/api/viajes/'+state.tripId+'/cancelar-viajero',{method:'POST',body:{id_viajero:Number(id)}});
   await loadTrips(state.tripId);openForm('viaje',state.tripId);
   toast(participant.nombre+' ya no participa. Ahora viajan '+result.num_viajeros+'. Revisa boletos, hospedaje y aportantes.');return;
 }
 if(action==='delete-trip'){
   const doomed=state.trips.find(t=>Number(t.id_viaje)===Number(id));
   if(!doomed){toast('No se encontró ese viaje. Actualiza la lista.',true);return}
   if(!confirm('¿Eliminar definitivamente «'+doomed.nombre+'»?\n\nSe borrarán sus días, comidas, hospedajes, boletos, actividades, participantes y gastos registrados.\n\nEsta acción NO se puede deshacer.'))return;
   await api('/api/viajes/'+id,{method:'DELETE'});
   if(Number(state.tripId)===Number(id)){state.dayIndex=0;state.voter=null}
   await loadTrips();go('inicio');toast('Viaje «'+doomed.nombre+'» eliminado.');return;
 }
 if(action==='filter'){state.filter=el.dataset.filter;render();return}
 if(action==='explore-mode'){state.exploreMode=el.dataset.mode||'lugares';render();return}
 if(action==='refresh-transport'){state.transportOrigin=$('#transport-origin')?.value.trim()||'';render();toast('Ruta actualizada.');return}
 if(action?.startsWith('gallery-') && state.gallery){
   const photos=state.gallery.fotos||[];
   if(!photos.length)return;
   if(action==='gallery-prev')state.gallery.index=(state.gallery.index-1+photos.length)%photos.length;
   if(action==='gallery-next')state.gallery.index=(state.gallery.index+1)%photos.length;
   if(action==='gallery-dot')state.gallery.index=Math.max(0,Math.min(photos.length-1,Number(el.dataset.index)||0));
   renderGallery();return;
 }
 if(action==='add-place'){
   let l=placeById(id);if(!l){toast('Lugar no encontrado en el catálogo.',true);return}
   if(!trip()||l.ciudad!==trip().destino){state.pendingPlaceId=id;openForm('viaje',null,{destino:l.ciudad,municipio:l.municipio&&!l.cerca?l.municipio:''});return}
   if($('#modal-root').innerHTML)closeModal();
   v3RecommendPlace(id);return
 }
 if(action==='register-hotel'){
   const tier=el.dataset.tier||'seleccionado';const extras={nombre:'Hospedaje por confirmar · '+tier,direccion:state.exploreDestination,fecha_entrada:trip()?.destino===state.exploreDestination?trip().fecha_inicio:'',fecha_salida:trip()?.destino===state.exploreDestination?trip().fecha_fin:'',costo:0,estado:'pendiente'};
   if(!trip()||trip().destino!==state.exploreDestination){state.pendingRecommendation={kind:'hospedaje',extras};openForm('viaje',null,{destino:state.exploreDestination});return}
   openForm('hospedaje',null,extras);return
 }
 if(action==='register-transport'){
   const kind=el.dataset.type||'autobus';const extras={tipo:kind,origen:state.transportOrigin||'Por definir',destino:state.exploreDestination,fecha_hora_salida:(trip()?.fecha_inicio||new Date().toISOString().slice(0,10))+'T08:00',costo:0};
   if(!trip()||trip().destino!==state.exploreDestination){state.pendingRecommendation={kind:'transporte',extras};openForm('viaje',null,{destino:state.exploreDestination});return}
   openForm('transporte',null,extras);return
 }
 if(action==='info-place'){let l=placeById(id);if(l)await openGallery(l);return}
 if(action==='add-day'){openForm('itinerario');return}
 if(action==='edit-day'){openForm('itinerario',Number(id));return}
 if(action==='add-activity'){openForm('actividad',null,{id_itinerario:Number(id)});return}
 if(action==='edit-activity'){openForm('actividad',Number(id));return}
 if(action==='add-hostel'){openForm('hospedaje');return}
 if(action==='edit-hostel'){openForm('hospedaje',Number(id));return}
 if(action==='add-transport'){openForm('transporte');return}
 if(action==='edit-transport'){openForm('transporte',Number(id));return}
 if(action==='edit-budget'){openForm('presupuesto');return}
 if(action==='add-category'){openForm('presupuesto_categoria');return}
 if(action==='add-expense'){openForm('gasto');return}
 if(action==='edit-expense'){openForm('gasto',Number(id));return}
 if(action==='add-traveler'){openForm('viajero');return}
 if(action==='delete-item'){
   if(!confirm('¿Seguro que quieres eliminar este registro? Esta acción es permanente.'))return;
   await api(`/api/${el.dataset.table}/${id}`,{method:'DELETE'});await loadTrips(state.tripId);render();toast('Registro eliminado.');return;
 }
 if(action==='preference'){
   let c=el.dataset.cat,existing=state.detail.preferencias.includes(c);
   if(existing){let x=await api(`/api/viajes/${state.tripId}`); // verify current travel scope
     // retrieve id via optional direct request? Prefer local endpoint exposes preferences via detail name only.
     const p=(await api('/api/preferencias?viaje='+state.tripId));
     let found=p.items.find(v=>v.categoria===c);if(found)await api('/api/preferencia/'+found.id_preferencia,{method:'DELETE'});
   }else await api('/api/preferencia',{method:'POST',body:{id_viaje:state.tripId,categoria:c}});
   await loadDetail();render();toast('Intereses actualizados.');return;
 }
 if(action==='vote'){
   if(!state.voter){toast('Primero agrega un integrante.',true);return}
   await api('/api/voto',{method:'POST',body:{id_viajero:state.voter,id_lugar:id,decision:Number(el.dataset.vote)}});
   await loadDetail();render();toast('Voto registrado.');return
 }
 if(action==='planb-trip'){openTripPlanBChooser();return}
 if(action==='planb-selected'){
   const selected=Number($('#planb-activity-select')?.value||0);
   if(!selected){toast('Selecciona una actividad.',true);return}
   await showPlanB(selected);return
 }
 if(action==='planb'){await showPlanB(Number(id));return}
 if(action==='apply-planb'){
   let reason=$('#planb-reason').value;
   await api('/api/planb/aplicar',{method:'POST',body:{actividad_id:state.modal.activity,lugar_id:id,motivo:reason}});
   state.modal=null;closeModal();await loadTrips(state.tripId);go('agenda');toast('Plan B aplicado. Revisa el nuevo costo y horario.');return
 }
 if(action==='auto-route'){
   if(!state.detail.dias.length){toast('Primero crea un día.');return}
   const day=state.detail.dias.find(d=>d.actividades.length)||state.detail.dias[0];
   let res=await api('/api/viajes/'+state.tripId+'/ruta?fecha='+day.fecha);
   showModal('Orden sugerido · '+dateES(day.fecha),`<p class="modal-sub">${esc(res.aviso)}</p>${res.orden.length?`<ol>${res.orden.map(x=>`<li style="padding:9px">${esc(x.nombre)}</li>`).join('')}</ol>`:'<div class="empty">Agrega lugares del catálogo a un día para recibir una sugerencia.</div>'}<div class="form-actions"><button class="btn primary" data-action="close">Entendido</button></div>`);return
 }
 if(action==='weather'){
   if(!state.tripId || !trip()) { toast('Primero selecciona un viaje para consultar su pronóstico.',true); return; }
   // Obtener el pronóstico del servidor para el viaje seleccionado. Antes se
   // intentaba renderizar `res` sin haberlo declarado ni solicitado.
   const res = await api('/api/clima?viaje='+encodeURIComponent(state.tripId));
   showModal('Pronóstico del viaje',`<p class="modal-sub"><strong>${esc(res.ubicacion||trip().destino)}</strong> · ${dateES(trip().fecha_inicio)} al ${dateES(trip().fecha_fin)}<br>${esc(res.nota||'')}</p>${res.clima?`<div class="v43-weather-grid">${res.clima.time.map((day,i)=>`<article class="v43-weather-day"><strong>${dateES(day)}</strong><b>${esc(v4WeatherLabel(res.clima.weather_code[i]))}</b><span>${res.clima.temperature_2m_min[i]??'—'}° a ${res.clima.temperature_2m_max[i]??'—'}°C</span><small>☂ ${res.clima.precipitation_probability_max[i]??'—'}% prob. de lluvia · ${res.clima.precipitation_sum?.[i]??'—'} mm</small><small>Viento máx. ${res.clima.wind_speed_10m_max?.[i]??'—'} km/h</small></article>`).join('')}</div>`:'<div class="callout orange">No hay pronóstico real disponible para las fechas seleccionadas. No se mostrarán datos inventados ni días ajenos al viaje.</div>'}<p class="tiny muted">Fuente: <a href="https://open-meteo.com/en/docs" target="_blank" rel="noopener noreferrer">Open-Meteo ↗</a> · Pronóstico de hasta 16 días.</p><div class="form-actions"><button class="btn primary" data-action="close">Entendido</button></div>`,true);return
 }
 if(action==='export'){
   const d=await api('/api/exportar');const blob=new Blob([JSON.stringify(d,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='travelplanner-flex-respaldo.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);toast('Respaldo descargado.');return
 }
 if(action==='logout'){
   await api('/api/logout',{method:'POST',body:{}});state.authed=false;state.csrf=null;const fresh=await api('/api/estado');state.csrf=fresh.csrf;state.draft=null;closeModal();$('#login').classList.remove('hidden');$('#shell').classList.add('hidden');return
 }
 if(action==='close'){closeModal();return}
 if(action==='submit-trip-draft'){$('#editor-form')?.requestSubmit();return}
 }catch(e){fail(e)}}
// Delegación única para botones en contenido, barra inferior y modales.
document.addEventListener('click',e=>{const b=e.target.closest('[data-action],[data-nav]');if(b){e.preventDefault();chooseAction(b.dataset.action||'',b)}});
document.addEventListener('change',async e=>{
 if(e.target.name==='modo_presupuesto'&&e.target.closest('#v4-auto-form')){v4ToggleBudgetFields();return}
 if(e.target.name==='incluir_transporte'&&e.target.closest('#v4-auto-form')){v4ToggleBudgetFields();return}
 if(e.target.name==='destino'&&e.target.closest('#editor-form[data-kind="viaje"]')&&$('#v41-manual-municipio')){await v41ManualMunicipios(e.target.value);return}
 if(e.target.id==='v4-destino'){await v4AutoMunicipios(e.target.value);return}
 if(e.target.id==='trip-select'){try{await loadTrips(Number(e.target.value));state.dayIndex=0;go('planificar')}catch(err){fail(err)}}
 if(e.target.id==='city-filter'){state.exploreDestination=e.target.value;state.city=e.target.value;state.filter='Todos';state.catalogSearch='';render();}
 if(e.target.id==='municipio-estado'){state.municipioEstado=e.target.value;state.municipioNombre='';state.municipioNombres=[];state.municipioFuente=null;state.municipioCatalogoCargado=false;state.municipioCargado=false;state.municipioResultados=[];state.municipioInfo=null;state.municipioRequest=(state.municipioRequest||0)+1;state.municipioCargando=false;render();await loadMunicipalList()}
 if(e.target.id==='municipio-nombre'){state.municipioNombre=e.target.value.trim();await loadMunicipalRecommendations(false)}
 if(e.target.id==='municipio-actividad'){state.municipioActividad=e.target.value;await loadMunicipalRecommendations(false)}
 if(e.target.id==='municipio-interes'){state.municipioInteres=e.target.value;await loadMunicipalRecommendations(false)}
 if(e.target.id==='municipio-orden'){state.municipioOrden=e.target.value==='Nombre (A–Z)'?'nombre':'puntaje';render()}
 if(e.target.id==='municipio-cerca'){state.municipioFiltroCerca=e.target.checked;await loadMunicipalRecommendations(false)}

 if(e.target.id==='experience-national-state'){state.experienceNationalState=e.target.value;return}
 if(e.target.id==='experience-zone'){state.experienceZone=e.target.value;render()}
 if(e.target.id==='experience-type'){state.experienceType=e.target.value;render()}
 if(e.target.id==='experience-level'){state.experienceLevel=e.target.value;render()}
 if(e.target.id==='experience-region'){state.experienceRegion=e.target.value;state.experienceZone='Todas';render()}
 if(e.target.id==='experience-trip'){
   const t=state.trips.find(x=>x.id_viaje===Number(e.target.value));
   if(t){const inp=$('#experience-date');if(inp){inp.min=t.fecha_inicio;inp.max=t.fecha_fin;inp.value=t.fecha_inicio}}
 }
 if(e.target.id==='voter'){state.voter=Number(e.target.value)}
});
document.addEventListener('input',e=>{
 if(e.target.closest('#editor-form[data-kind="viaje"]') && state.draft){
   const form=e.target.closest('form'),fd=Object.fromEntries(new FormData(form).entries());
   state.draft={destino:fd.destino,fecha_inicio:fd.fecha_inicio,fecha_fin:fd.fecha_fin,presupuesto:fd.presupuesto||0};renderDock();
 }
 if(e.target.id==='catalog-search'){state.catalogSearch=e.target.value;const pos=e.target.selectionStart;render();const next=$('#catalog-search');if(next){next.focus();next.setSelectionRange(pos,pos)}}
 if(e.target.id==='transport-origin'){state.transportOrigin=e.target.value}
});
document.addEventListener('submit',async e=>{
 if(e.target.id && e.target.id.startsWith('v43-')){e.preventDefault();try{await TP43.handleSubmit(e.target)}catch(err){fail(err)}return}
 if(e.target.id==='login-form'){
   e.preventDefault();
   try{const res=await api('/api/login',{method:'POST',body:{email:$('#email').value,password:$('#password').value}});state.csrf=res.csrf;await authDone();toast('Bienvenido a TravelPlanner Flex.');}
   catch(err){fail(err)}return
 }
 if(e.target.id==='register-form'){
   e.preventDefault();
   try{const res=await api('/api/register',{method:'POST',body:{nombre:$('#reg-name').value,email:$('#reg-email').value,password:$('#reg-password').value}});state.csrf=res.csrf;await authDone();toast('Tu cuenta está lista. ¡Comencemos a planear!');}
   catch(err){fail(err)}return
 }
 if(e.target.id==='experience-plan-form'){
   e.preventDefault();
   const form=e.target;const btn=form.querySelector('[type="submit"]');btn.disabled=true;
   try{
     const tid=Number($('#experience-trip').value),date=$('#experience-date').value,time=$('#experience-time').value;
     const experience=experienceById(form.dataset.id);
     const t=state.trips.find(x=>x.id_viaje===tid);
     if(!experience||!t)throw Error('No se encontró el viaje o la experiencia.');
     if(date<t.fecha_inicio || date>t.fecha_fin)throw Error('La fecha debe estar dentro del viaje.');
     await api(`/api/viajes/${tid}/lugares`,{method:'POST',body:{id_lugar:experience.lugar_id,fecha:date,hora_inicio:time}});
     closeModal();await loadTrips(tid);go('agenda');toast('Experiencia añadida. Consulta al operador antes de reservar.');
   }catch(err){fail(err);btn.disabled=false}
   return;
 }
 if(e.target.id==='v33-payers-form'){
   e.preventDefault();
   try{
     const ids=[...e.target.querySelectorAll('input[name="aportante"]:checked')].map(x=>Number(x.value));
     if(!ids.length)throw Error('Elige al menos una persona que aporte.');
     await api(`/api/viajes/${state.tripId}/plan/aportantes`,{method:'PUT',body:{ids}});
     await v3Refresh();go('resumen');toast('Aportantes actualizados.');
   }catch(err){fail(err)}return;
 }
 if(e.target.id==='v4-auto-form'){e.preventDefault();await v4SubmitAuto(e.target);return}
 if(e.target.id==='editor-form'){e.preventDefault();const btn=e.target.querySelector('[type="submit"]');btn.disabled=true;try{await submitForm(e.target)}catch(err){fail(err);btn.disabled=false}}
});
$('#show-register').addEventListener('click',()=>{$('#login-form').classList.add('hidden');$('#register-form').classList.remove('hidden')});
$('#show-login').addEventListener('click',()=>{$('#register-form').classList.add('hidden');$('#login-form').classList.remove('hidden')});
$('#account-btn').addEventListener('click',()=>chooseAction('logout',document.createElement('button')));
let galleryTouchX=null;
document.addEventListener('touchstart',e=>{if(e.target.closest('.gallery-frame'))galleryTouchX=e.changedTouches[0]?.screenX??null},{passive:true});
document.addEventListener('touchend',e=>{if(galleryTouchX===null||!state.gallery)return;const dx=(e.changedTouches[0]?.screenX??galleryTouchX)-galleryTouchX;galleryTouchX=null;if(Math.abs(dx)>45){const c=state.gallery.fotos?.length||0;if(c>1){state.gallery.index=(state.gallery.index+(dx<0?1:-1)+c)%c;renderGallery()}}},{passive:true});
let expTouchX=null;
document.addEventListener('touchstart',e=>{if(e.target.closest('.experience-photo-frame'))expTouchX=e.changedTouches[0]?.screenX??null},{passive:true});
document.addEventListener('touchend',e=>{if(expTouchX===null || !state.experienceDetail)return;
 const dx=(e.changedTouches[0]?.screenX??expTouchX)-expTouchX;expTouchX=null;
 if(Math.abs(dx)>45){const c=state.experienceDetail.fotos?.length||0;if(c>1){state.experiencePhotoIndex=(state.experiencePhotoIndex+(dx<0?1:-1)+c)%c;updateExperienceGallery()}}
},{passive:true});
window.addEventListener('keydown',e=>{if(e.key==='Escape' && $('#modal-root').firstChild)closeModal()});
/* TravelPlanner Flex 3.0 · experiencia centrada en cada día del itinerario.
 * Sin frameworks; reutiliza autenticación, catálogo y formularios existentes.
 */
state.plan=null;
state.dayIndex=0;
const PLANNER_TYPES={
 boleto_ida:['Boletos de ida','Precio por boleto (MXN)','Boletos para cada viajero'],
 boleto_regreso:['Boletos de regreso','Precio por boleto (MXN)','Boletos para cada viajero'],
 uber:['Uber o taxi','Costo por viaje (MXN)','Un viaje para el grupo; puedes indicar varios viajes'],
 renta_auto:['Renta de automóvil','Costo por día (MXN)','Indica cuántos días se renta; gasolina, casetas y estacionamiento van aparte'],
 gasolina:['Gasolina','Costo estimado (MXN)','No se multiplica por cada viajero'],
 casetas:['Casetas','Costo estimado (MXN)','No se multiplica por cada viajero'],
 estacionamiento:['Estacionamiento','Costo estimado (MXN)','No se multiplica por cada viajero'],
 traslado:['Traslado local','Costo por traslado (MXN)','Puedes agregar varios traslados'],
 otro:['Otro gasto previsto','Precio unitario (MXN)','Agrega cualquier gasto que falte']
};
const FOOD_LABELS={desayuno:'Desayuno',comida:'Comida',cena:'Cena'};
const CAT_LABELS={alimentacion:'Alimentación',ida_y_regreso:'Ida y regreso',transporte_local:'Traslados y auto',hospedaje:'Hospedaje',actividades:'Actividades',otros:'Otros'};
function v3Days(){return state.plan?.dias||[]}
function v3SelectDay(i){const ds=v3Days();state.dayIndex=Math.min(Math.max(0,i),Math.max(0,ds.length-1));render()}
function v3Day(){return v3Days()[Math.min(state.dayIndex,Math.max(0,v3Days().length-1))]}
function v3NumDays(t){if(!t)return 1;const a=Date.parse(t.fecha_inicio+'T00:00:00'),b=Date.parse(t.fecha_fin+'T00:00:00');return Math.max(1,Math.round((b-a)/86400000)+1)}
function v3LineTotal(it){return Number(it?.total)||0}
function v3DaySelect(val=''){return `<select name="fecha" required>${v3Days().map((d,i)=>`<option value="${esc(d.fecha)}" ${d.fecha===val?'selected':''}>Día ${i+1} · ${dateES(d.fecha)}</option>`).join('')}</select>`}
function v3Landing(){const trips=state.trips;return `<div class="v3-shell"><div class="v3-welcome"><div><span class="v3-kicker">TU PRÓXIMA AVENTURA</span><h1>Planea fácil.<br>Viaja tranquilo.</h1><p>Crea tu viaje y organiza cada día. Transporte, hospedaje, tres comidas y experiencias; el presupuesto se calcula solo.</p><div class="v4-choices"><button class="btn outline" data-action="newtrip">+ Crear itinerario manual</button><button class="btn primary" data-action="v4-auto">✦ Generar itinerario automático</button></div></div><div class="v3-welcome-decoration">✈<span>Destino · Fechas · Plan · Presupuesto</span></div></div><section class="v3-section"><div class="v3-section-header"><h2>Mis viajes</h2><span>${trips.length} guardados</span></div>${trips.length?`<div class="v3-trip-grid">${trips.map(t=>`<article class="v3-trip-card"><div><small>${esc(t.destino)} · ${dateES(t.fecha_inicio)} al ${dateES(t.fecha_fin)}</small><h3>${esc(t.nombre)}</h3><p>${v3NumDays(t)} días · ${t.num_viajeros} viajeros</p></div><div class="v34-trip-buttons"><button class="btn primary" data-action="choose-trip" data-id="${t.id_viaje}">Abrir planificación →</button><button class="btn outline" data-action="edit-trip" data-id="${t.id_viaje}" aria-label="Editar ${esc(t.nombre)}">✎ Editar viaje</button><button type="button" class="v342-delete-trip" data-action="delete-trip" data-id="${t.id_viaje}" aria-label="Eliminar el viaje ${esc(t.nombre)}" title="Eliminar este viaje definitivamente">Eliminar</button></div></article>`).join('')}</div>`:`<div class="v3-blank">Todavía no tienes viajes. Elige la modalidad manual o automática para comenzar.</div>`}</section><section class="v3-section"><div class="v3-minibox"><strong>¿Primero quieres inspirarte?</strong><p>Explora los atractivos y selecciona los que más te gusten.</p><button class="btn outline" data-nav="explorar">Descubrir lugares</button></div></section></div>`}
const V3_MEAL_TIMES={desayuno:'08:30',comida:'14:00',cena:'20:00'};
function v3GooglePlaceId(note){return (String(note||'').match(/Google Place ID:([A-Za-z0-9_-]{10,256})/)||[])[1]||''}
function v3RangeFromNote(note){return null /* los rangos de Google se consultan en vivo por Place ID; no se conservan en notas */}
function v3TimeEnd(start,duration){const m=String(start||'10:00').match(/^(\d{2}):(\d{2})$/);if(!m)return start||'10:00';const total=(Number(m[1])*60+Number(m[2])+Math.max(0,Number(duration)||0))%1440;return String(Math.floor(total/60)).padStart(2,'0')+':'+String(total%60).padStart(2,'0')}
function v3MealRow(item){
 const note=String(item.nota||''),placeId=v3GooglePlaceId(note),googleMeal=Boolean(placeId),time=item.hora||V3_MEAL_TIMES[item.tipo]||'14:00';
 const incomplete=Number(item.precio_unitario)===0&&!item.incluido;
 const title=googleMeal?(TP31.status?.googleMealNames?.[placeId]||item.nombre||'Restaurante guardado desde Google Maps'):item.nombre;
 const titleMarkup=googleMeal?`<strong data-google-place-name data-place-id="${esc(placeId)}">${esc(title)}</strong>`:`<strong>${esc(title)}</strong>`;
 const priceText=googleMeal?(incomplete?'Presupuesto pendiente de completar':`Presupuesto personal: ${money(item.precio_unitario)} por persona`):incomplete?'Monto pendiente · editar':money(item.precio_unitario)+' por persona';
 const liveRange=googleMeal?`<small class="v3-google-price-live" data-google-place-price data-place-id="${esc(placeId)}">Consultando rango de Google Maps…</small>`:'';
 const detail=`${esc(time)} · ${priceText}`;
 return `<div class="v3-meal-item"><button class="v3-meal ${item.incluido?'is-included':''}" data-action="v3-edit" data-id="${item.id_concepto}" aria-label="Editar ${esc(title)}"><span class="v3-meal-icon">${item.tipo==='desayuno'?'☕':item.tipo==='comida'?'🍽':'🌙'}</span><span class="v3-meal-content">${titleMarkup}<small>${detail}</small>${liveRange}</span><b>${googleMeal&&incomplete?'Por confirmar':money(item.total)}</b><span class="v3-edit-icon">✎</span></button><button type="button" class="v3-meal-search" data-action="v31-open-meal-search" data-id="${item.id_concepto}">${googleMeal?'Cambiar restaurante':'Buscar restaurante real'}</button></div>`;
}
function v3ActivityGroupItem(a){
 const start=a.hora_inicio||'10:00',end=v3TimeEnd(start,a.duracion_min||90);
 return v3GroupItem('actividad',a.nombre,a.costo_estimado,a.id_actividad,`${start}–${end} · ${a.duracion_min||90} min · ${a.lugar||'Sin ubicación'}`);
}
function v3ScheduleTimeline(day){
 const entries=[];
 (day.conceptos||[]).filter(x=>['desayuno','comida','cena'].includes(x.tipo)).forEach(x=>{
  const pid=v3GooglePlaceId(x.nota),time=x.hora||V3_MEAL_TIMES[x.tipo]||'14:00';
  const name=pid?(TP31.status?.googleMealNames?.[pid]||'Consultando nombre del restaurante…'):x.nombre;
  entries.push({time,duration:x.tipo==='desayuno'?45:60,kind:'meal',icon:x.tipo==='desayuno'?'☕':x.tipo==='comida'?'🍽':'🌙',name,placeId:pid,pricePlaceId:pid,detail:pid?`Presupuesto personal: ${money(x.precio_unitario)}`:'Comida · '+money(x.total)});
 });
 (day.actividades||[]).forEach(a=>entries.push({time:a.hora_inicio||'10:00',duration:Number(a.duracion_min)||90,kind:'activity',icon:'🌿',name:a.nombre,detail:`${Number(a.duracion_min)||90} min · ${a.lugar||'Ubicación por definir'}`}));
 entries.sort((a,b)=>String(a.time).localeCompare(String(b.time)));
 if(!entries.length)return '<p class="v3-muted-box">Todavía no hay comidas ni actividades programadas.</p>';
 let previousEnd=-1;
 return `<div class="v502-timeline">${entries.map((x,i)=>{const [hh,mm]=String(x.time).split(':').map(Number);const start=(hh||0)*60+(mm||0),end=start+x.duration;const overlap=start<previousEnd;previousEnd=Math.max(previousEnd,end);const name=x.placeId?`<span data-google-place-name data-place-id="${esc(x.placeId)}">${esc(x.name)}</span>`:esc(x.name);const price=x.pricePlaceId?`<small data-google-place-price data-place-id="${esc(x.pricePlaceId)}">Consultando rango de Google Maps…</small>`:'';return `<div class="v502-timeline-item ${overlap?'has-overlap':''}"><div class="v502-timeline-time">${esc(x.time)}<small>${v3TimeEnd(x.time,x.duration)}</small></div><div class="v502-timeline-dot">${x.icon}</div><div class="v502-timeline-copy"><strong>${name}</strong><small>${x.kind==='meal'?'Comida':'Actividad'} · ${esc(x.detail)}</small>${price}${overlap?'<em>Posible cruce de horario</em>':''}</div></div>`}).join('')}</div>`;
}
function v3GroupItem(type,label,amount,id,detail='',amountLabel=''){const shown=amountLabel?`<span class="v3-pending-price">${esc(amountLabel)}</span>`:`<span>${money(amount)}</span>`;return `<div class="v3-cost-line"><div><strong>${esc(label)}</strong><small>${esc(detail)}</small></div>${shown}${type==='actividad'?`<button type="button" class="v3-planb-inline" data-action="planb" data-id="${id}" title="Buscar una alternativa para esta actividad">↗ Plan B</button>`:''}${type==='concepto'?`<button class="v3-icon-btn" data-action="v3-edit" data-id="${id}" aria-label="Editar">✎</button>`:''}${type==='actividad'?`<button class="v3-icon-btn" data-action="edit-activity" data-id="${id}" aria-label="Editar">✎</button>`:''}${type==='transporte'?`<button class="v3-icon-btn" data-action="edit-transport" data-id="${id}" aria-label="Editar transporte">✎ Editar</button>`:''}${type==='hospedaje'?`<button class="v3-icon-btn" data-action="edit-hostel" data-id="${id}" aria-label="Editar hospedaje" title="Editar hotel, fechas y costo">✎ Editar</button>`:''}${['actividad','hospedaje','transporte'].includes(type)?`<button class="v3-icon-btn" data-action="delete-item" data-table="${type}" data-id="${id}" aria-label="Eliminar">×</button>`:''}</div>`}
function v4BudgetTripNotice(notes){try{const raw=String(notes||'');if(!raw.startsWith('[TP4:'))return '';const end=raw.indexOf(']\n');if(end<0)return '';const meta=JSON.parse(raw.slice(5,end));const b=meta.presupuesto_recomendacion;if(!b)return '';const label=({avion:'Avión',autobus:'Autobús',auto:'Automóvil'})[b.modo_recomendado]||b.modo_recomendado;const status=b.dentro_presupuesto===true?'Dentro del presupuesto estimado':b.dentro_presupuesto===false?'La opción más económica supera tu presupuesto':'Tarifa por verificar';return `<div class=\"v510-budget-notice\"><strong>Plan generado con presupuesto de ${money(b.presupuesto_maximo)}</strong><span>Transporte recomendado: ${esc(label)} · ${esc(status)}</span><small>Estimación total para comparar: ${b.estimacion_total==null?'pendiente de calcular':money(b.estimacion_total)}. ${esc(b.mensaje||'Estimación orientativa; verifica tarifas y disponibilidad.')} ${esc((b.advertencias||[]).join(' '))}</small></div>`}catch(_){return ''}}
function v3Planner(){if(!trip()||!state.plan)return v3Landing();const p=state.plan,t=p.viaje,ds=v3Days(),day=v3Day(),n=Math.max(1,ds.length);
if(!day)return `<div class="v3-blank">No se pudieron crear los días del viaje. Revisa las fechas.</div>`;
const meals=day.conceptos.filter(x=>['desayuno','comida','cena'].includes(x.tipo));
const other=day.conceptos.filter(x=>!['desayuno','comida','cena'].includes(x.tipo));
const datePieces=dateES(day.fecha);
const municipalityChoices=['Todos','Boca del Río','Veracruz','Xalapa','Orizaba','Papantla','Coatepec','Córdoba','Tecolutla','Xico','Alvarado','Catemaco'];
const selectedMunicipality=t.destino==='Veracruz'?(state.v32PlanMunicipio||'Todos'):'Todos';
const suggestions=state.catalog.filter(l=>l.ciudad===t.destino&&classifyPlace(l)!=='Gastronomía')
 .filter(l=>selectedMunicipality==='Todos'||String(l.etiquetas||'').includes('Municipio '+selectedMunicipality))
 .filter(l=>!day.actividades.some(a=>a.lugar_id===l.id_lugar)).slice(0,6);
const otherLines=[...other.filter(x=>!x.vinculado).map(x=>v3GroupItem('concepto',x.nombre,x.total,x.id_concepto,PLANNER_TYPES[x.tipo]?.[0]||x.tipo,x.tarifa_pendiente?'Tarifa pendiente de verificar':'')),
 ...day.hospedajes.map(x=>v3HotelGroupItem(x)),
 ...day.transportes.map(x=>v3GroupItem('transporte','Transporte: '+x.origen+' → '+x.destino,x.costo,x.id_transporte,(x.fecha_hora_salida||'').slice(11,16)+' · Monto total del traslado'))];
return `<div class="v3-shell"><div class="v3-trip-heading"><div><button class="v3-back" data-nav="inicio">← Mis viajes</button><span class="v3-kicker">PLANIFICACIÓN DEL VIAJE</span><h1>${esc(t.nombre)}</h1><p>${esc(t.destino)} · ${dateES(t.fecha_inicio)} – ${dateES(t.fecha_fin)} · ${t.num_viajeros} viajeros</p></div><div class="v34-trip-buttons"><button class="btn outline" data-action="edit-trip" data-id="${t.id_viaje}">✎ Editar viaje</button><button class="btn outline" data-action="weather">☂ Verificar clima</button><button class="btn primary" data-nav="resumen">Ver resumen →</button></div></div>
${String(t.notas||'').startsWith('[TP4:')?'<div class="v4-info">Borrador de planificación: horarios y precios orientativos. Revisa campos pendientes y disponibilidad antes de viajar.</div>':''}<div class="v3-steps"><span class="active">1 · Organizar días</span><span>2 · Revisar costos</span><span>3 · Compartir PDF</span></div>
<div class="v3-day-tabs" role="tablist" aria-label="Días del viaje">${ds.map((d,i)=>`<button class="${state.dayIndex===i?'current':''}" data-action="v3-day" data-index="${i}" role="tab" aria-selected="${state.dayIndex===i}"><strong>Día ${i+1}</strong><small>${dateES(d.fecha)}</small></button>`).join('')}</div>
<div class="v3-plan-grid"><div class="v3-main-plan">
<section class="v3-panel"><div class="v3-section-header"><div><span class="v3-kicker">DÍA ${state.dayIndex+1} DE ${n}</span><h2>Plan para ${datePieces}</h2></div><strong class="v3-day-total">${money(day.subtotal)}</strong></div>
<div class="v3-miniheading"><h3>🍴 Alimentación</h3><small>Los tres importes son referencias editables</small></div>
<div class="v3-meals">${['desayuno','comida','cena'].map(type=>{let item=meals.find(x=>x.tipo===type);return item?v3MealRow(item):''}).join('')}</div>
<div class="v3-miniheading"><h3>🕒 Horario del día</h3><small>Comidas y actividades ordenadas por hora</small></div>
${v3ScheduleTimeline(day)}
<div class="v3-miniheading v43-tools-heading"><h3>✈ Transporte y hospedaje</h3><div class="v43-tools"><button class="btn sm outline" data-action="v43-flights">Vuelos reales</button><button class="btn sm outline" data-action="v43-hotels">Hoteles reales</button><button class="btn sm outline" data-action="v43-buses">Autobuses</button></div></div>
${otherLines.length?`<div class="v3-cost-list">${otherLines.join('')}</div>`:'<p class="v3-muted-box">Aún no agregas boletos, traslados o alojamiento a este día.</p>'}
<div class="v3-miniheading"><h3>🌿 Actividades</h3><small>${day.actividades.length} planeadas</small></div>
${day.actividades.length?`<div class="v3-cost-list">${[...day.actividades].sort((a,b)=>String(a.hora_inicio||'10:00').localeCompare(String(b.hora_inicio||'10:00'))).map(a=>v3ActivityGroupItem(a)).join('')}</div>`:'<p class="v3-muted-box">Este día está libre. Puedes añadir alguna de las ideas de la derecha.</p>'}
<button class="btn primary v3-add-button" data-action="v3-add-menu">+ Añadir al día ${state.dayIndex+1}</button>
</section></div>
<aside class="v3-right-plan"><section class="v3-budget-card"><span class="v3-kicker">PRESUPUESTO ESTIMADO</span><strong>${money(p.subtotal)}</strong><span>Más ${money(p.fondo_imprevistos)} para imprevistos</span><div class="v3-budget-line"></div><div class="v3-budget-bottom"><span>Dinero recomendado</span><b>${money(p.total_recomendado)}</b></div><button class="btn outline full" data-nav="resumen">Ver reparto y PDF</button></section>
<section class="v3-ideas"><div class="v3-section-header"><div><span class="v3-kicker">IDEAS PARA ESTE DÍA</span><h3>Descubre y añade</h3></div></div><p>Selecciona una experiencia y decide el día y horario.</p>${t.destino==='Veracruz'?`<label class="v32-ideas-label" for="v32-plan-municipio">Sugerencias por municipio</label><select id="v32-plan-municipio" aria-label="Municipio para sugerencias">${municipalityChoices.map(x=>`<option value="${esc(x)}" ${selectedMunicipality===x?'selected':''}>${esc(x)}</option>`).join('')}</select>`:''}${suggestions.map(l=>`<div class="v3-idea"><div class="v3-idea-photo">${placePhoto(l,'')}</div><div><strong>${esc(l.nombre)}</strong><small>${esc(l.categoria)} · ${Number(l.precio_estimado)>0?'Referencia '+money(l.precio_estimado):'Consultar tarifa'}</small><button data-action="v3-place" data-id="${esc(l.id_lugar)}">Añadir al plan →</button></div></div>`).join('')||'<div class="v3-muted-box">No hay más recomendaciones cargadas para este destino.</div>'}<button class="btn outline full" data-nav="explorar">Explorar más lugares</button></section></aside></div></div>`}
function v3Summary(){if(!trip()||!state.plan)return v3Landing();const p=state.plan,c=p.config,t=p.viaje;return `<div class="v3-shell"><div class="v3-trip-heading"><div><button class="v3-back" data-nav="planificar">← Volver al itinerario</button><span class="v3-kicker">RESUMEN DEL VIAJE</span><h1>Tu presupuesto completo</h1><p>${esc(t.nombre)} · ${p.dias.length} días · ${t.num_viajeros} viajeros</p></div><a class="btn primary" href="/api/viajes/${t.id_viaje}/plan/pdf" download>↓ Descargar PDF</a></div>
${v4BudgetTripNotice(t.notas)}<div class="v3-summary-grid"><section class="v3-panel"><span class="v3-kicker">DESGLOSE ESTIMADO</span><div class="v3-summary-categories">${Object.entries(p.categorias).map(([k,v])=>`<div class="v3-summary-line"><span>${CAT_LABELS[k]||k}</span><strong>${money(v)}</strong></div>`).join('')}</div><div class="v3-summary-total"><span>Total planeado</span><strong>${money(p.subtotal)}</strong></div>
 <div class="v33-scenarios"><strong>Escenarios de costo</strong><div><span>Mínimo</span><b>${money(p.escenarios?.minimo??p.subtotal)}</b></div><div><span>Elegido</span><b>${money(p.subtotal)}</b></div><div><span>Máximo</span><b>${money(p.escenarios?.maximo??p.subtotal)}</b></div><small>El mínimo y máximo incluyen rangos orientativos de hospedaje y transporte cuando existen. Son presupuestos estimados, no tarifas verificadas; los importes sin rango se mantienen constantes.</small></div>
 ${p.alertas_plan?.length?`<div class="v33-warnings"><strong>Revisa antes de descargar</strong>${p.alertas_plan.map(x=>`<p>⚠ ${esc(x.texto)}</p>`).join('')}</div>`:''}<p class="v3-explain">Se suma una sola vez: boletos, traslados, hotel por estancia, tres comidas diarias, actividades y otros gastos. Los pagos reales se registran aparte.</p><div class="v3-miniheading"><h3>Costos por día</h3></div>${p.dias.map((d,i)=>`<button class="v3-summary-day" data-action="v3-day-from-summary" data-index="${i}"><span>Día ${i+1} · ${dateES(d.fecha)}</span><b>${money(d.subtotal)}</b><span>→</span></button>`).join('')}</section>
<aside class="v3-panel v3-split-panel"><span class="v3-kicker">DISTRIBUCIÓN DEL DINERO</span><h2>¿Quiénes pagarán?</h2><p>Viajan ${t.num_viajeros} personas, pero puedes elegir cuántas aportan.</p><form id="v3-config-form"><label>Personas que aportan</label><select name="pagadores">${Array.from({length:t.num_viajeros},(_,i)=>`<option value="${i+1}" ${p.pagadores===i+1?'selected':''}>${i+1} ${i===0?'persona':'personas'}</option>`).join('')}</select><label>Reserva para imprevistos</label><select name="reserva_pct">${[0,5,10,15,20,25,30].map(v=>`<option value="${v}" ${Number(c.reserva_pct)===v?'selected':''}>${v}%</option>`).join('')}</select><button class="btn outline full" type="submit">Actualizar cálculo</button></form>
 ${p.viajeros?.length?`<form id="v33-payers-form"><label>O elige por nombre quiénes aportarán</label><div class="v33-payers">${p.viajeros.map(x=>`<label><input type="checkbox" name="aportante" value="${x.id_viajero}" ${(p.aportantes||[]).some(a=>a.id_viajero===x.id_viajero)?'checked':''}> ${esc(x.nombre)}</label>`).join('')}</div><button class="btn outline full" type="submit">Guardar aportantes elegidos</button></form>`:'<p class="v3-explain">Para identificar aportantes por nombre, agrégalos en Más → Viaje en grupo.</p>'}
 <div class="v3-summary-grand"><small>Dinero recomendado para el viaje</small><strong>${money(p.total_recomendado)}</strong><span>Incluye ${money(p.fondo_imprevistos)} de margen.</span></div><div class="v3-summary-each"><small>Por cada una de las ${p.pagadores} personas que pagan</small><strong>${money(p.aporte_por_pagador)}</strong></div><p class="v3-explain">El reparto es igual entre quienes aportan. No presupone que todos los viajeros paguen. Los importes son orientativos y deben verificarse.</p><a class="btn primary full" href="/api/viajes/${t.id_viaje}/plan/pdf" download>↓ Guardar itinerario en PDF</a></aside></div></div>`}
function v3Payments(){if(!trip()||!state.plan)return v3Landing();const p=state.plan;const gs=state.detail?.gastos||[];return `<div class="v3-shell"><div class="v3-trip-heading"><div><button class="v3-back" data-nav="resumen">← Presupuesto</button><span class="v3-kicker">CONTROL DE PAGOS</span><h1>Gastos que ya pagaste</h1><p>Registro separado del presupuesto previsto para evitar contar el mismo gasto dos veces.</p></div><button class="btn primary" data-action="add-expense">+ Registrar pago real</button></div><section class="v3-panel"><div class="v3-summary-total"><span>Total pagado y registrado</span><strong>${money(p.gastado_real)}</strong></div>${gs.length?gs.map(g=>`<div class="v3-cost-line"><div><strong>${esc(g.concepto)}</strong><small>${dateES(g.fecha)} · ${esc(g.categoria)}</small></div><span>${money(g.monto)}</span><button class="v3-icon-btn" data-action="edit-expense" data-id="${g.id_gasto}">✎</button></div>`).join(''):'<p class="v3-muted-box">Todavía no registras pagos reales. Puedes hacerlo cuando compres boletos, pagues hospedaje o realices un gasto.</p>'}<div class="v3-note">No se suman de nuevo los pagos al costo estimado; solo indican cuánto ya desembolsaste.</div></section></div>`}
function v3More(){return `<div class="v3-shell"><span class="v3-kicker">HERRAMIENTAS COMPLEMENTARIAS</span><h1>Más opciones</h1><p>Encuentra aquí las funciones avanzadas para mantener la planificación principal sencilla.</p><div class="v3-more-grid">${[['municipios','Por municipio','México · 32 entidades y municipios'],['experiencias','Por actividad','Pesca, senderismo, buceo y más'],['reservas','Reservaciones','Datos de hospedaje y transporte'],['finanzas','Gastos reales','Control de lo que ya pagaste'],['grupo','Viaje en grupo','Integrantes y votaciones'],['ajustes','Configuración','Cuenta y respaldo de datos']].map(([tab,title,sub])=>`<button class="v3-more-card" data-nav="${tab}"><strong>${esc(title)}</strong><small>${esc(sub)}</small><span>→</span></button>`).join('')}</div></div>`}
function v3Menu(){TP31.menu()}
function v3ConceptForm(type,old=null){const day=v3Day();const t=trip();if(!day)return;const food=type in FOOD_LABELS;const googlePlaceId=v3GooglePlaceId(old?.nota);const defaultTime=V3_MEAL_TIMES[type]||'10:00';const labels=food?[FOOD_LABELS[type],googlePlaceId?'Precio del menú por persona (MXN)':'Estimado por persona (MXN)','Puedes dejarlo pendiente hasta consultar el menú del establecimiento']:PLANNER_TYPES[type]||PLANNER_TYPES.otro;
const quantityDefault=type==='renta_auto'?v3NumDays(t):1;
const personsDefault=(food||type==='boleto_ida'||type==='boleto_regreso')?t.num_viajeros:1;
const countLabel=type==='renta_auto'?'Días de renta':(type==='boleto_ida'||type==='boleto_regreso'?'Boletos por persona':'Cantidad / viajes');
showModal((old?'Editar ':'Agregar ')+labels[0],`<form id="v3-concept-form" data-id="${old?.id_concepto||''}" data-type="${esc(type)}"><input type="hidden" name="google_place_id" value="${esc(googlePlaceId)}">${googlePlaceId?`<div class="v3-google-meal-note"><strong data-google-place-name data-place-id="${esc(googlePlaceId)}">${esc(TP31.status?.googleMealNames?.[googlePlaceId]||'Restaurante guardado desde Google Maps')}</strong><p data-google-place-price data-place-id="${esc(googlePlaceId)}">${esc(v3GooglePriceRangeLabel(TP31.status?.googleMealPrices?.[googlePlaceId]))}</p><p>El presupuesto guardado es tu estimación personal; el rango de Google Maps se consulta nuevamente en vivo.</p><button type="button" class="btn sm outline" data-action="v31-google-details" data-place-id="${esc(googlePlaceId)}">Consultar ficha y horarios</button></div>`:''}<div class="form-grid"><div class="field full"><label>Nombre o descripción</label><input name="nombre" value="${esc(googlePlaceId?(TP31.status?.googleMealNames?.[googlePlaceId]||old?.nombre||labels[0]):(old?.nombre||labels[0]))}" required maxlength="140"></div><div class="field"><label>Día del itinerario</label>${v3DaySelect(old?.fecha||day.fecha)}</div><div class="field"><label>Hora de ${food?labels[0].toLowerCase():'la actividad'}</label><input name="hora" type="time" value="${esc(old?.hora||defaultTime)}" required></div><div class="field"><label>${labels[1]}</label><input type="number" name="precio_unitario" value="${old?.precio_unitario??(food?({desayuno:100,comida:180,cena:140}[type]):0)}" min="0" step="0.01" required><small>${googlePlaceId?'Es tu presupuesto personal por persona. El rango de Google Maps se consulta en vivo y no se almacena.':'Puedes modificar el importe según tu presupuesto.'}</small></div><div class="field"><label>${countLabel}</label><input name="cantidad" type="number" min="1" step="1" value="${old?.cantidad??quantityDefault}" required></div><div class="field"><label>Personas incluidas en este costo</label><input name="personas" type="number" min="1" max="${t.num_viajeros}" step="1" value="${old?.personas??personsDefault}" required></div><div class="field"><label>¿Está cubierto por otra reserva?</label><select name="incluido"><option value="0" ${!old?.incluido?'selected':''}>No · contar el costo</option><option value="1" ${old?.incluido?'selected':''}>Sí · costo adicional $0</option></select></div><div class="field full"><label>Notas</label><textarea name="nota" maxlength="350">${esc(old?.nota||'')}</textarea></div></div><div class="v3-note">${esc(labels[2])}. Total = precio × cantidad × personas, salvo cuando esté incluido. Los horarios predeterminados son desayuno 08:30, comida 14:00 y cena 20:00; puedes cambiarlos.</div><div class="form-actions">${old&&!old.automatico?`<button type="button" class="btn warn" data-action="v3-remove" data-id="${old.id_concepto}">Eliminar</button>`:''}<button type="button" class="btn outline" data-action="close">Cancelar</button><button class="btn primary" type="submit">Guardar concepto</button></div></form>`,true)}
function v3RecommendPlace(placeId){return TP31.activities(placeId);}
function v3RecommendPlaceLegacy(placeId){const l=placeById(placeId);const p=state.plan;if(!l||!p)return;const perUnit=Number(l.precio_estimado)||0;const groupEstimate=perUnit*p.viaje.num_viajeros;
showModal('Añadir experiencia al itinerario',`<div class="v3-recommend-preview"><div>${placePhoto(l,'')}</div><div><strong>${esc(l.nombre)}</strong><p>${esc(l.categoria)} · ${esc(l.ciudad)}</p><small>Selecciona el día y ajusta el costo total para todo el grupo.</small></div></div><form id="v3-recommend-form" data-place="${esc(placeId)}"><div class="form-grid"><div class="field"><label>¿Qué día quieres visitarlo?</label>${v3DaySelect(v3Day()?.fecha)}</div><div class="field"><label>Hora</label><input type="time" name="hora" value="10:00" required></div><div class="field full"><label>Costo total estimado para el grupo (MXN)</label><input type="number" name="costo" min="0" step="0.01" value="${groupEstimate.toFixed(2)}" required><small>Referencia del catálogo × ${p.viaje.num_viajeros} viajeros; cámbiala según tu situación.</small></div></div><div class="form-actions"><button type="button" class="btn outline" data-action="close">Cancelar</button><button type="submit" class="btn primary">Añadir a ese día →</button></div></form>`,true)}
async function v3Refresh(){await loadTrips(state.tripId);state.dayIndex=Math.min(state.dayIndex,Math.max(0,v3Days().length-1));render()}
async function v3Action(action,el){const id=Number(el.dataset.id);if(action==='v3-day'){v3SelectDay(Number(el.dataset.index));return true}
 if(action==='v3-day-from-summary'){v3SelectDay(Number(el.dataset.index));go('planificar');return true}
 if(action==='v3-add-menu'){v3Menu();return true}
 if(action==='v3-add-concept'){if(['boleto_ida','boleto_regreso'].includes(el.dataset.kind)) TP31.ticket(el.dataset.kind);else TP31.transport(el.dataset.kind);return true}
 if(action==='v3-edit'){const old=v3Days().flatMap(d=>d.conceptos).find(x=>x.id_concepto===id);if(old){const placeId=v3GooglePlaceId(old.nota);const isGoogleMeal=Boolean(placeId);if(isGoogleMeal){try{const info=await api('/api/google-places/details?place_id='+encodeURIComponent(placeId));TP31.status.googleMealNames[placeId]=info.lugar?.nombre||'Restaurante guardado desde Google Maps';TP31.status.googleMealPrices[placeId]=info.lugar?.price_range||null;}catch(_){}}if(['desayuno','comida','cena'].includes(old.tipo)&&!isGoogleMeal&&!String(old.nota||'').includes('Referencia editable por persona.'))TP31.meals(old);else v3ConceptForm(old.tipo,old)}return true}
 if(action==='v3-remove'){if(!confirm('¿Eliminar este gasto previsto?'))return true;await api(`/api/viajes/${state.tripId}/plan/conceptos/${id}`,{method:'DELETE'});closeModal();await v3Refresh();return true}
 if(action==='v3-legacy'){const kind=el.dataset.kind;const d=v3Day();closeModal();if(kind==='actividad')TP31.activities();else if(kind==='hospedaje')TP31.hotels();return true}
 if(action==='v3-place'){TP31.activities(el.dataset.id);return true}
 return false}
async function v3Submit(form){if(form.id==='v3-concept-form'){
 const type=form.dataset.type, id=form.dataset.id, data=Object.fromEntries(new FormData(form).entries());const googlePlaceId=String(data.google_place_id||'').trim();delete data.google_place_id;if(googlePlaceId){const userNote=String(data.nota||'').replace(/Google Place ID:[A-Za-z0-9_-]{10,256}\.\s*/g,'').replace(/Rango estimado TP Flex:[^.]*MXN por persona\.?\s*/gi,'').trim();data.nota=(`Google Place ID: ${googlePlaceId}. `+userNote).slice(0,350);}data.tipo=type;data.incluido=Number(data.incluido);data.personas=Number(data.personas);data.cantidad=Number(data.cantidad);data.precio_unitario=Number(data.precio_unitario);
 const uri=`/api/viajes/${state.tripId}/plan/conceptos${id?'/'+id:''}`;
 await api(uri,{method:id?'PUT':'POST',body:data});closeModal();await v3Refresh();toast('Costo previsto actualizado.');return true;
 }
 if(form.id==='v3-config-form'){
 const p=Object.fromEntries(new FormData(form).entries());await api(`/api/viajes/${state.tripId}/plan/config`,{method:'PUT',body:{pagadores:Number(p.pagadores),reserva_pct:Number(p.reserva_pct)}});
 await v3Refresh();toast('Reparto actualizado.');return true;
 }
 if(form.id==='v3-recommend-form'){
 const p=Object.fromEntries(new FormData(form).entries());const l=placeById(form.dataset.place);if(!l)throw Error('Lugar no encontrado.');
 const answer=await api(`/api/viajes/${state.tripId}/lugares`,{method:'POST',body:{id_lugar:form.dataset.place,fecha:p.fecha,hora_inicio:p.hora}});
 if(answer.id_actividad){await api(`/api/actividad/${answer.id_actividad}`,{method:'PUT',body:{costo_estimado:Number(p.costo)}})}
 closeModal();await v3Refresh();const day=v3Days().findIndex(d=>d.fecha===p.fecha);if(day>=0)state.dayIndex=day;go('planificar');toast('Actividad añadida al día seleccionado.');return true;
 }
 return false;
}
// Nuevas acciones capturadas antes de los manejadores históricos.
document.addEventListener('click', async e=>{
 const b=e.target.closest('[data-action^="v3-"]');if(!b)return;e.preventDefault();e.stopImmediatePropagation();
 try{await v3Action(b.dataset.action,b)}catch(err){fail(err)}
},true);
document.addEventListener('submit',async e=>{
 const f=e.target;if(!['v3-concept-form','v3-config-form','v3-recommend-form'].includes(f.id))return;
 e.preventDefault();e.stopImmediatePropagation();const btn=f.querySelector('[type="submit"]');if(btn)btn.disabled=true;
 try{await v3Submit(f)}catch(err){fail(err);if(btn)btn.disabled=false}
},true);


// TravelPlanner 3.1: selección visual de alternativas para costos estimados.
document.addEventListener('click', async e=>{
 const node=e.target.closest('[data-action^="v31-"]');if(!node)return;
 e.preventDefault();e.stopImmediatePropagation();
 try{await TP31.handle(node.dataset.action,node)}catch(err){fail(err)}
},true);
document.addEventListener('submit',async e=>{
 if(e.target.id!=='v31-option-form')return;
 e.preventDefault();e.stopImmediatePropagation();
 const btn=e.target.querySelector('[type="submit"]');if(btn)btn.disabled=true;
 try{await TP31.save(e.target)}catch(err){fail(err);if(btn)btn.disabled=false}
},true);
document.addEventListener('input',e=>{
 const f=e.target.closest('#v31-option-form');if(f)TP31.recalc(f);
},true);
document.addEventListener('change',e=>{
 if(e.target.id==='v32-plan-municipio'){state.v32PlanMunicipio=e.target.value;render();return;}
 if(e.target.id==='v31-origin'){
   TP31.status.origin=e.target.value;
   TP31.ticket(TP31.status.kind);
 }
 const f=e.target.closest('#v31-option-form');if(f)TP31.recalc(f);
},true);

init();

// TravelPlanner Flex 4.0: automatic, editable trip drafts.
function v4ToggleBudgetFields(){
 const form=$('#v4-auto-form');if(!form)return;
 const mode=form.querySelector('input[name="modo_presupuesto"]:checked')?.value||'sin_presupuesto';
 const hasBudget=mode==='limite';
 const budgetField=$('#v4-budget-limit');if(budgetField)budgetField.classList.toggle('v4-budget-hidden',!hasBudget);
 const budgetInput=form.elements.presupuesto_maximo;if(budgetInput)budgetInput.required=hasBudget;
 const transportField=$('#v4-manual-transport');if(transportField)transportField.classList.toggle('v4-budget-hidden',hasBudget);
}
function v4AutoForm(){
 const opts=state.destinations.map(x=>`<option value="${esc(x)}" ${x===(state.exploreDestination||'Veracruz')?'selected':''}>${esc(x)}</option>`).join('');
 const start=new Date(Date.now()+86400000).toISOString().slice(0,10),end=new Date(Date.now()+4*86400000).toISOString().slice(0,10);
 const activityOptions=['Todas','Naturaleza','Cultura','Gastronomía','Pescar','Senderismo','Bucear','Kayak','Acampar','Playas','Compras','Museos','Artesanías','Fotografía','Ciclismo'].map(x=>`<option value="${esc(x)}">${esc(x)}</option>`).join('');
 const check=(name,label,help,checked=true)=>`<label class="v504-auto-check"><input type="checkbox" name="${name}" value="1" ${checked?'checked':''}><span><strong>${label}</strong><small>${help}</small></span></label>`;
 showModal('Generar itinerario automático',`<p class="modal-sub">Personaliza qué servicios quieres incluir. El resultado será un borrador editable: no compra boletos ni confirma hoteles o restaurantes.</p>
 <form id="v4-auto-form">
 <div class="form-grid">
 ${input('nombre','Nombre del viaje','text','Mi próxima aventura',true)}
 <div class="field"><label>Estado de destino</label><select id="v4-destino" name="destino" required>${opts}</select></div>
 <div class="field"><label>Municipio / alcaldía (opcional)</label><select name="municipio" id="v4-municipio"><option value="">Sin municipio específico</option></select><small id="v4-municipio-status">Consultando catálogo…</small></div>
 <div class="field"><label>Estado de origen</label><select name="origen_estado" required>${opts}</select></div>
 <div class="field"><label>Ciudad de origen (recomendado)</label><input name="origen_ciudad" type="text" placeholder="Ej. Guadalajara"><small>Se geocodificará la ciudad para estimar mejor la distancia. Si la dejas vacía o no se localiza, se usará el centro del estado y se mostrará un aviso.</small></div>
 ${input('fecha_inicio','Fecha de inicio','date',start,true)}
 ${input('fecha_fin','Fecha de regreso','date',end,true)}
 ${input('num_viajeros','Número de viajeros','number',1,true,'max="100"')}
 <div class="field v4-manual-transport" id="v4-manual-transport"><label>Transporte principal</label><select name="medio" id="v4-medio"><option value="autobus">Autobús</option><option value="avion">Avión</option><option value="auto">Automóvil</option></select><small>El costo generado será una estimación, no una tarifa real.</small></div>
 ${input('integrantes','Nombres de integrantes (uno por línea, opcional)','textarea','')}
 ${input('notas','Notas adicionales (opcional)','textarea','')}
 </div>
 <div class="v504-auto-options v510-budget-options">
 <h3>¿Cómo quieres manejar tu presupuesto?</h3>
 <label class="v510-budget-choice"><input type="radio" name="modo_presupuesto" value="sin_presupuesto" checked><span><strong>Sin presupuesto definido</strong><small>Generar como hasta ahora. Tú eliges si viajas en autobús, avión o automóvil.</small></span></label>
 <label class="v510-budget-choice"><input type="radio" name="modo_presupuesto" value="limite"><span><strong>Tengo un presupuesto máximo</strong><small>Indica cuánto dinero tienes para todo el viaje y TravelPlanner recomendará el transporte que mejor se ajuste.</small></span></label>
 <div class="field v510-budget-limit v4-budget-hidden" id="v4-budget-limit"><label>Presupuesto total para todo el grupo (MXN)</label><input type="number" name="presupuesto_maximo" min="1" max="100000000" step="100" placeholder="Ej. 20000"><small>Incluye transporte, hospedaje, comidas, actividades y un margen estimado del 15%. El sistema comparará avión, autobús y automóvil.</small></div>
 </div>
 <div class="v504-auto-options">
 <h3>¿Qué quieres que incluya tu itinerario?</h3>
 ${check('incluir_transporte','Transporte de ida y regreso','Agregar trayectos según el medio seleccionado. Costos orientativos.')}
 ${check('incluir_hospedaje','Hospedaje','Agregar un hotel sugerido de Google Maps o dejarlo pendiente de cotizar.')}
 <div class="field v504-auto-subfield"><label>Fuente para sugerir hospedaje</label><select name="fuente_hospedaje"><option value="google">Buscar establecimiento en Google Maps</option><option value="pendiente">Dejar hospedaje pendiente de elegir</option></select><small>Google Maps no confirma habitaciones, disponibilidad ni tarifas.</small></div>
 ${check('incluir_comidas','Desayuno, comida y cena','Agregar las tres comidas en cada día, con horario editable.')}
 <div class="field v504-auto-subfield"><label>¿De dónde tomar los restaurantes?</label><select name="fuente_restaurantes"><option value="google">Restaurantes reales de Google Maps</option><option value="catalogo">Restaurantes del catálogo de TravelPlanner</option></select><small>Google Maps puede devolver nombres y fichas; el precio solo aparece si el proveedor lo informa.</small></div>
 ${check('incluir_actividades','Actividades y lugares turísticos','Distribuir sugerencias del catálogo por día y horario.')}
 <div class="field v504-auto-subfield"><label>Tipo de actividades preferidas</label><select name="preferencia_actividades">${activityOptions}</select></div>
 </div>
 <div class="v4-info">Si Google Maps u otra fuente no responde, el generador intentará usar el catálogo local. Los hoteles quedan pendientes de cotizar; los vuelos y autobuses no son boletos comprados ni ofertas en tiempo real.</div>
 <div class="form-actions"><button type="button" class="btn outline" data-action="close">Cancelar</button><button type="submit" class="btn primary">✦ Generar itinerario</button></div>
 </form>`,true);
 v4AutoMunicipios($('#v4-destino').value);
 v4ToggleBudgetFields();
}

async function v41ManualMunicipios(region,selected=''){
 const field=$('#v41-manual-municipio'),status=$('#v41-manual-status');if(!field||!status)return;
 field.innerHTML='<option value="">Sin municipio específico</option>';status.textContent='Cargando municipios…';
 try{const d=await api('/api/municipios-mexico?estado='+encodeURIComponent(region));if($('#v41-manual-municipio')!==field||field.form?.elements.destino.value!==region)return;field.innerHTML='<option value="">Sin municipio específico</option>'+(d.municipios||[]).map(x=>`<option value="${esc(x)}">${esc(x)}</option>`).join('');field.value=selected;status.textContent=d.municipios.length+' opciones disponibles.';}catch(e){if($('#v41-manual-municipio')===field)status.textContent='No se pudo cargar el catálogo.';}
}
async function v4AutoMunicipios(region){
 const field=$('#v4-municipio');if(!field)return;field.innerHTML='<option value="">Sin municipio específico</option>';$('#v4-municipio-status').textContent='Consultando catálogo…';
 try{const d=await api('/api/municipios-mexico?estado='+encodeURIComponent(region));if($('#v4-destino')?.value!==region)return;field.innerHTML='<option value="">Sin municipio específico</option>'+(d.municipios||[]).map(x=>`<option value="${esc(x)}">${esc(x)}</option>`).join('');$('#v4-municipio-status').textContent=(d.municipios||[]).length+' municipios y alcaldías disponibles.';}catch(e){if($('#v4-destino')?.value===region)$('#v4-municipio-status').textContent='No se pudo cargar el catálogo; vuelve a abrir el formulario.';}
}
async function v4SubmitAuto(form){
 const btn=form.querySelector('[type=submit]');if(btn.disabled)return;
 const data=Object.fromEntries(new FormData(form).entries());
 data.num_viajeros=Number(data.num_viajeros);
 data.integrantes=String(data.integrantes||'').split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
 data.modo_presupuesto=data.modo_presupuesto||'sin_presupuesto';
 if(data.modo_presupuesto==='limite'){
  data.presupuesto_maximo=Number(data.presupuesto_maximo);
  if(!Number.isFinite(data.presupuesto_maximo)||data.presupuesto_maximo<=0){toast('Escribe un presupuesto máximo mayor que $0 MXN.',true);return;}
 }else{data.presupuesto_maximo=null;}
 for(const name of ['incluir_transporte','incluir_hospedaje','incluir_comidas','incluir_actividades']){
  data[name]=Boolean(form.elements[name]?.checked);
 }
 if(!Number.isInteger(data.num_viajeros)||data.num_viajeros<1||data.num_viajeros>100||data.integrantes.length>data.num_viajeros||!data.fecha_inicio||!data.fecha_fin||data.fecha_inicio>data.fecha_fin){toast('Revisa las fechas, el número de viajeros y los integrantes.',true);return;}
 if(!data.incluir_comidas&&!data.incluir_actividades&&!data.incluir_hospedaje&&!data.incluir_transporte){toast('Selecciona al menos un elemento para generar el itinerario.',true);return;}
 btn.disabled=true;btn.textContent='Generando itinerario…';
 try{
  const result=await api('/api/viajes/automatico',{method:'POST',body:data});
  closeModal();await loadTrips(result.id_viaje);state.dayIndex=0;go('planificar');
  const warnings=result.fuentes?.avisos||[];
  const originWarning=warnings.find(x=>/ciudad de origen|no se pudo localizar/i.test(x));
  const budgetInfo=result.fuentes?.presupuesto;
  if(budgetInfo){
   const modeLabel=({avion:'avión',autobus:'autobús',auto:'automóvil'})[budgetInfo.modo_recomendado]||budgetInfo.modo_recomendado;
   toast(`Itinerario creado. Transporte recomendado: ${modeLabel}. ${budgetInfo.mensaje||''}`);
  }else toast(originWarning|| (warnings.length?'Itinerario creado. '+warnings[0]:'Itinerario creado. Puedes editar comidas, actividades y servicios pendientes.'));
  if(warnings.length)console.warn('TravelPlanner Flex · avisos del generador:',warnings);
 }catch(e){fail(e);btn.disabled=false;btn.textContent='✦ Generar itinerario';}
}


function v4PlainNotes(value){const note=String(value||'');return note.startsWith('[TP4:')&&note.includes(']\n')?note.slice(note.indexOf(']\n')+2):note;}
function v4WeatherLabel(code){if(code==null)return 'Sin datos';if(code===0)return 'Despejado';if(code<=3)return 'Parcialmente nublado / nublado';if(code<=48)return 'Niebla';if(code<=57)return 'Llovizna';if(code<=67)return 'Lluvia';if(code<=77)return 'Nieve';if(code<=86)return 'Chubascos';return 'Tormenta';}
