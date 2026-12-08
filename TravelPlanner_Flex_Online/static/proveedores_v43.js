/* TravelPlanner Flex 4.3 — guarda cotizaciones elegidas en webs de proveedores.
   No raspa webs, no inventa tarifas y no realiza pagos ni reservas. */
'use strict';
window.TP43 = (() => {
  const currentTrip = () => trip();
  const mxn = n => money(Number(n) || 0);
  const destination = () => {
    const t = currentTrip(); if (!t) return '';
    const note = String(t.notas || '');
    if (note.startsWith('[TP4:') && note.includes(']\n')) {
      try { const ref=JSON.parse(note.slice(5,note.indexOf(']\n'))); if(ref.municipio)return `${ref.municipio}, ${ref.estado||t.destino}`; } catch (_) {}
    }
    return t.destino;
  };
  const openExternal = url => { if (!url || !url.startsWith('https://')) throw Error('No se pudo generar un enlace seguro del proveedor.'); window.open(url,'_blank','noopener,noreferrer'); };
  const googleFlightsURL = (origin,dest,depart,ret) => {
    const q=`Flights from ${origin} to ${dest} on ${depart}${ret?' through '+ret:''}`;
    return 'https://www.google.com/travel/flights?q='+encodeURIComponent(q);
  };
  const bookingURL = (dest,checkin,checkout,adults,rooms,children=0,ages='') => {
    const q=new URLSearchParams({ss:dest,checkin,checkout,group_adults:String(adults),no_rooms:String(rooms),group_children:String(children),selected_currency:'MXN',lang:'es-mx'});
    String(ages||'').split(',').map(x=>x.trim()).filter(Boolean).forEach(age=>q.append('age',age));
    return 'https://www.booking.com/searchresults.es.html?'+q.toString();
  };
  const actions = label => `<div class="form-actions"><button type="button" class="btn outline" data-action="close">Cancelar</button><button type="submit" class="btn primary">${label}</button></div>`;
  const priceNote = `<p class="v43-hint">La tarifa se consulta en el sitio del proveedor. Copia el total que aparece para los pasajeros, habitaciones y fechas seleccionados. TravelPlanner Flex guarda el precio y el enlace, pero no compra ni confirma la reserva.</p>`;

  function flightForm(){
    const t=currentTrip(); if(!t)return toast('Primero abre un viaje.',true);
    const defaultUrl=googleFlightsURL('',destination(),t.fecha_inicio,t.fecha_fin);
    showModal('Buscar y guardar un vuelo',`<p class="modal-sub">Abre Google Flights o la web de una aerolínea, elige el vuelo y registra aquí la tarifa publicada. El importe se guarda como total del grupo, sin multiplicarlo otra vez por pasajeros.</p>
      <form id="v43-flight-save"><div class="form-grid">
        <div class="field"><label>Ciudad / aeropuerto de origen</label><input name="origen" id="v43-flight-origin" placeholder="Ej. Veracruz (VER)" required></div>
        <div class="field"><label>Ciudad / aeropuerto de destino</label><input name="destino" id="v43-flight-dest" value="${esc(destination())}" required></div>
        <div class="field"><label>Fecha de ida</label><input type="date" name="fecha_ida" id="v43-flight-date" value="${esc(t.fecha_inicio)}" min="${esc(t.fecha_inicio)}" max="${esc(t.fecha_fin)}" required></div>
        <div class="field"><label>Fecha de regreso (opcional)</label><input type="date" name="fecha_regreso" id="v43-flight-return" value="${esc(t.fecha_fin)}" min="${esc(t.fecha_inicio)}" max="${esc(t.fecha_fin)}"></div>
        <div class="field"><label>Pasajeros</label><input value="${Number(t.num_viajeros)}" disabled></div>
        <div class="field"><label>Aerolínea</label><input name="aerolinea" placeholder="Ej. Aeroméxico, Viva, Volaris" required></div>
        <div class="field"><label>Número de vuelo(s)</label><input name="numero_vuelo" placeholder="Ej. VB 123 / AM 456"></div>
        <div class="field"><label>Salida de ida</label><input type="datetime-local" name="salida" value="${esc(t.fecha_inicio)}T08:00" min="${esc(t.fecha_inicio)}T00:00" max="${esc(t.fecha_fin)}T23:59" required></div>
        <div class="field"><label>Llegada de ida</label><input type="datetime-local" name="llegada"></div>
        <div class="field"><label>Salida de regreso (opcional)</label><input type="datetime-local" name="regreso_salida"></div>
        <div class="field"><label>Llegada de regreso (opcional)</label><input type="datetime-local" name="regreso_llegada"></div>
        <div class="field"><label>Proveedor</label><select name="proveedor"><option>Google Flights</option><option>Aeroméxico</option><option>Viva</option><option>Volaris</option><option>Otro proveedor</option></select></div>
        <div class="field"><label>Precio que muestra el proveedor (MXN)</label><input type="number" name="precio_publicado" min="0.01" step="0.01" required></div><div class="field"><label>El precio es</label><select name="tipo_precio"><option value="persona">Por persona</option><option value="grupo">Total del grupo (${Number(t.num_viajeros)} pasajeros)</option></select></div>
        <div class="field full"><label>Enlace exacto de la oferta o proveedor</label><input type="url" name="url_proveedor" id="v43-flight-url" value="${esc(defaultUrl)}" required></div>
      </div><div class="v43-provider-links"><button type="button" class="btn outline" data-action="v43-open-flight-link">Abrir búsqueda en Google Flights ↗</button></div>${priceNote}${actions('Guardar cotización de vuelo')}</form>`,true);
  }

  function hotelForm(){
    const t=currentTrip(); if(!t)return toast('Primero abre un viaje.',true);
    const url=bookingURL(destination(),t.fecha_inicio,t.fecha_fin,t.num_viajeros,1,0,'');
    showModal('Buscar y guardar un hotel',`<p class="modal-sub">Abre Booking.com o el sitio del hotel. Selecciona las fechas, ocupación y habitaciones que realmente necesitas. Copia el precio total de la estancia tal como aparece.</p>
      <form id="v43-hotel-save"><div class="form-grid">
        <div class="field full"><label>Destino</label><input name="destino" id="v43-hotel-dest" value="${esc(destination())}" required></div>
        <div class="field"><label>Entrada</label><input type="date" name="entrada" id="v43-hotel-in" value="${esc(t.fecha_inicio)}" min="${esc(t.fecha_inicio)}" max="${esc(t.fecha_fin)}" required></div>
        <div class="field"><label>Salida</label><input type="date" name="salida" id="v43-hotel-out" value="${esc(t.fecha_fin)}" min="${esc(t.fecha_inicio)}" max="${esc(t.fecha_fin)}" required></div>
        <div class="field"><label>Adultos</label><input type="number" name="adultos" id="v43-hotel-adults" min="1" max="${Number(t.num_viajeros)}" value="${Number(t.num_viajeros)}" required></div>
        <div class="field"><label>Niños</label><input type="number" name="ninos" id="v43-hotel-children" min="0" max="${Number(t.num_viajeros)-1}" value="0" required></div>
        <div class="field"><label>Edades de los niños (separadas por coma)</label><input name="edades_ninos" id="v43-hotel-ages" placeholder="Ej. 5, 9"></div>
        <div class="field"><label>Habitaciones</label><input type="number" name="habitaciones" id="v43-hotel-rooms" min="1" max="20" value="1" required></div>
        <div class="field"><label>Nombre del hotel</label><input name="nombre" placeholder="Nombre exacto del establecimiento" required></div>
        <div class="field"><label>Tipo de habitación</label><input name="tipo_habitacion" placeholder="Ej. Doble, king, familiar"></div>
        <div class="field full"><label>Dirección</label><input name="direccion" placeholder="Dirección o zona del hotel"></div>
        <div class="field"><label>Proveedor</label><select name="proveedor"><option>Booking.com</option><option>Expedia</option><option>Hotel directo</option><option>Otro proveedor</option></select></div>
        <div class="field"><label>Precio total de TODA la estancia (MXN)</label><input type="number" name="precio_total" min="0.01" step="0.01" required></div>
        <div class="field full"><label>Enlace exacto de la oferta o del hotel</label><input type="url" name="url_proveedor" id="v43-hotel-url" value="${esc(url)}" required></div>
      </div><div class="v43-provider-links"><button type="button" class="btn outline" data-action="v43-open-hotel-link">Abrir búsqueda en Booking.com ↗</button><a class="btn outline" href="https://www.expedia.mx/" target="_blank" rel="noopener noreferrer">Abrir Expedia ↗</a></div>
      <div class="v43-hint">El total que captures ya debe corresponder a las fechas, adultos, edades de niños y habitaciones seleccionados en la web. La app no lo multiplica por pasajeros ni noches. Se guarda como precio total de estancia.</div>${actions('Guardar cotización de hotel')}</form>`,true);
  }

  function busForm(){
    const t=currentTrip(); if(!t)return toast('Primero abre un viaje.',true);
    showModal('Consultar y guardar autobús',`<p class="modal-sub">Consulta la corrida en el sitio del operador. ADO publica horarios, precios y marcas después de elegir origen, destino y fecha; regresa y copia el total que aparece para tu grupo.</p>
      <div class="v43-provider-links"><a class="btn primary" href="https://www.ado.com.mx/home" target="_blank" rel="noopener noreferrer">Abrir ADO ↗</a><a class="btn outline" href="https://etn.com.mx/" target="_blank" rel="noopener noreferrer">Abrir ETN ↗</a><a class="btn outline" href="https://www.primeraplus.com.mx/" target="_blank" rel="noopener noreferrer">Primera Plus ↗</a></div>
      <form id="v43-bus-save"><div class="form-grid">
        <div class="field"><label>Proveedor</label><select name="proveedor"><option>ADO</option><option>ETN</option><option>Primera Plus</option><option>Otro</option></select></div>
        <div class="field"><label>Precio que muestra el proveedor (MXN)</label><input type="number" name="precio_publicado" min="0.01" step="0.01" required></div><div class="field"><label>El precio es</label><select name="tipo_precio"><option value="persona">Por persona</option><option value="grupo">Total del grupo (${Number(t.num_viajeros)} pasajeros)</option></select></div>
        <div class="field"><label>Origen / terminal</label><input name="origen" placeholder="Ej. Veracruz, TAPO" required></div>
        <div class="field"><label>Destino / terminal</label><input name="destino" value="${esc(destination())}" required></div>
        <div class="field"><label>Salida</label><input type="datetime-local" name="salida" value="${esc(t.fecha_inicio)}T08:00" min="${esc(t.fecha_inicio)}T00:00" max="${esc(t.fecha_fin)}T23:59" required></div>
        <div class="field"><label>Llegada (opcional)</label><input type="datetime-local" name="llegada"></div>
        <div class="field full"><label>Enlace de la corrida consultada</label><input type="url" name="url_proveedor" value="https://www.ado.com.mx/home" required></div>
      </div>${priceNote}${actions('Guardar tarifa de autobús')}</form>`,true);
  }

  async function submitFlight(form){
    const btn=form.querySelector('[type=submit]');btn.disabled=true;
    try{const p=Object.fromEntries(new FormData(form));if(p.fecha_ida&&p.salida){p.salida=p.fecha_ida+'T'+p.salida.slice(11,16)}if(p.fecha_regreso&&p.regreso_salida){p.regreso_salida=p.fecha_regreso+'T'+p.regreso_salida.slice(11,16)}const total=Number(p.precio_publicado)*(p.tipo_precio==='persona'?Number(currentTrip().num_viajeros):1);delete p.precio_publicado;delete p.tipo_precio;const result=await api('/api/proveedores/vuelos/guardar',{method:'POST',body:{...p,precio_total:total,viaje:currentTrip().id_viaje}});closeModal();await loadTrips(state.tripId);go('reservas');toast(`Cotización de vuelo guardada: ${mxn(result.precio_total)}. No se compró.`)}
    catch(e){fail(e);btn.disabled=false}
  }
  async function submitHotel(form){
    const btn=form.querySelector('[type=submit]');btn.disabled=true;
    try{const p=Object.fromEntries(new FormData(form));const result=await api('/api/proveedores/hoteles/guardar',{method:'POST',body:{...p,viaje:currentTrip().id_viaje}});closeModal();await loadTrips(state.tripId);go('reservas');toast(`Hotel guardado: ${mxn(result.precio_total)} por ${result.habitaciones} habitación(es). No se reservó.`)}
    catch(e){fail(e);btn.disabled=false}
  }
  async function submitBus(form){
    const btn=form.querySelector('[type=submit]');btn.disabled=true;
    try{const p=Object.fromEntries(new FormData(form));const total=Number(p.precio_publicado)*(p.tipo_precio==='persona'?Number(currentTrip().num_viajeros):1);delete p.precio_publicado;delete p.tipo_precio;const result=await api('/api/proveedores/autobuses/guardar',{method:'POST',body:{...p,precio_total:total,viaje:currentTrip().id_viaje}});closeModal();await loadTrips(state.tripId);go('reservas');toast(`Tarifa de autobús guardada: ${mxn(result.precio_total)}.`)}
    catch(e){fail(e);btn.disabled=false}
  }
  async function handleAction(action){
    if(action==='v43-flights')return flightForm();
    if(action==='v43-hotels')return hotelForm();
    if(action==='v43-buses')return busForm();
    if(action==='v43-open-flight-link'){
      const origin=$('#v43-flight-origin')?.value.trim(),dest=$('#v43-flight-dest')?.value.trim(),dep=$('#v43-flight-date')?.value,ret=$('#v43-flight-return')?.value;
      if(!origin||!dest||!dep)throw Error('Indica origen, destino y fecha para abrir la búsqueda.');
      const form=$('#v43-flight-save');if(form?.elements.salida?.value)form.elements.salida.value=dep+'T'+form.elements.salida.value.slice(11,16);if(ret&&form?.elements.regreso_salida?.value)form.elements.regreso_salida.value=ret+'T'+form.elements.regreso_salida.value.slice(11,16);
      const url=googleFlightsURL(origin,dest,dep,ret);$('#v43-flight-url').value=url;openExternal(url);return;
    }
    if(action==='v43-open-hotel-link'){
      const dest=$('#v43-hotel-dest')?.value.trim(),a=$('#v43-hotel-in')?.value,b=$('#v43-hotel-out')?.value,ad=$('#v43-hotel-adults')?.value,rooms=$('#v43-hotel-rooms')?.value,children=$('#v43-hotel-children')?.value||0,ages=$('#v43-hotel-ages')?.value||'';
      if(!dest||!a||!b||b<=a)throw Error('Indica destino y fechas válidas para buscar el hotel.');
      if(Number(ad)+Number(children)>Number(currentTrip().num_viajeros))throw Error('La ocupación no puede superar los viajeros del viaje.');
      if(Number(children)>0&&ages.split(',').filter(x=>x.trim()!=='').length!==Number(children))throw Error('Indica la edad de cada niño, separada por comas.');
      const url=bookingURL(dest,a,b,ad,rooms,children,ages);$('#v43-hotel-url').value=url;openExternal(url);return;
    }
    return false;
  }
  async function handleSubmit(form){
    if(form.id==='v43-flight-save')return submitFlight(form);
    if(form.id==='v43-hotel-save')return submitHotel(form);
    if(form.id==='v43-bus-save')return submitBus(form);
    return false;
  }
  return {handleAction,handleSubmit};
})();
