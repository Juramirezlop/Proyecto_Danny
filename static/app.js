(function(){
  const MES_ABR = ['Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic'];
  const mesLabel = m => `${MES_ABR[+m.slice(5,7)-1]} ${m.slice(0,4)}`;
  const DEFAULT_LEGEND_COLORS = { good:'#4fbd77', warn:'#e3a83f', crit:'#e06b52', none:'#7c8791' };
  const INACTIVO = '#5b6670';
  const EMPTY = { n:0, confiable:false, indice:null, pqrPct:null, efPct:null, sevDist:null, obst:[] };
  let legendColors = { ...DEFAULT_LEGEND_COLORS };

  let DATA = null;
  const state = { roleFilter:'todos', filtroLocalidad:'__all', months:[], selectedTramo:null, selectedSegmento:null, selectedRole:'todos' };

  // ---------- datos ----------
  async function loadData(fresh){
    const q = new URLSearchParams();
    if(state.months.length) q.set('meses', state.months.join(','));
    if(fresh) q.set('fresh', 'true');
    const r = await fetch('/api/data?' + q.toString());
    if(!r.ok) throw new Error('HTTP ' + r.status);
    DATA = await r.json();
    return DATA;
  }
  const tramoById = id => DATA.tramos.find(t => t.id === id);
  const segById = id => DATA.frentes.find(f => f.id === id);
  const tramosDe = fid => DATA.tramos.filter(t => t.frente === fid);
  const segStats = (f, rol) => (f.activo && f.stats && f.stats[rol]) || EMPTY;
  const rolesConDatosSeg = f => DATA.roles.map(r => r.id).filter(r => segStats(f, r).n > 0);
  const tema = () => document.documentElement.getAttribute('data-theme');
  const statsOf = (t, rol) => (t.activo && t.stats && t.stats[rol]) || EMPTY;
  const tieneDatos = s => s.n > 0 && s.indice !== null;
  const rolLabel = r => r === 'todos' ? 'Todos los roles' : ((DATA.roles.find(x => x.id === r) || {}).label || r);
  const rolesConDatos = t => DATA.roles.map(r => r.id).filter(r => statsOf(t, r).n > 0);
  const periodoTexto = () => {
    if(!state.months.length) return 'Todo el periodo';
    const s = [...state.months].sort();
    return s.length > 1 ? `${mesLabel(s[0])} – ${mesLabel(s[s.length-1])}` : mesLabel(s[0]);
  };
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const hora = iso => new Date(iso).toLocaleTimeString('es-CO', {hour:'2-digit', minute:'2-digit'});

  function indiceColor(s){
    if(!tieneDatos(s)) return legendColors.none;
    if(s.indice >= 70) return legendColors.good;
    if(s.indice >= 45) return legendColors.warn;
    return legendColors.crit;
  }
  const centroide = ring => { const p = ring.slice(0, -1); return [p.reduce((a,c)=>a+c[0],0)/p.length, p.reduce((a,c)=>a+c[1],0)/p.length]; };
  const boundsDe = tramos => L.latLngBounds(tramos.flatMap(t => t.anillo));

  // ---------- mapa ----------
  const map = L.map('map', { zoomControl:false, attributionControl:false }).setView([4.66, -74.085], 12);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom:19, subdomains:'abc' }).addTo(map);
  const polyLayer = L.layerGroup().addTo(map);
  const dotLayer = L.layerGroup().addTo(map);
  const labelLayer = L.layerGroup();
  document.getElementById('zoomIn').addEventListener('click', () => map.zoomIn());
  document.getElementById('zoomOut').addEventListener('click', () => map.zoomOut());

  const segLabelLayer = L.layerGroup().addTo(map);
  function syncLabels(){
    const z = map.getZoom();
    if(z >= 15){ if(!map.hasLayer(labelLayer)) labelLayer.addTo(map); } else if(map.hasLayer(labelLayer)) map.removeLayer(labelLayer);
    if(z < 15){ if(!map.hasLayer(segLabelLayer)) segLabelLayer.addTo(map); } else if(map.hasLayer(segLabelLayer)) map.removeLayer(segLabelLayer);
  }
  map.on('zoomend', () => { if(DATA) drawMap(); });

  // El segmento (proyecto completo) manda: brilla entero con su color. Los tramos se insinúan con líneas finas
  // y solo toman su propio color cuando se enfoca el segmento o se hace zoom cercano.
  function drawMap(){
    polyLayer.clearLayers(); dotLayer.clearLayers(); labelLayer.clearLayers(); segLabelLayer.clearLayers();
    const zoom = map.getZoom();
    const borde = tema() === 'light' ? 'rgba(20,28,36,0.75)' : 'rgba(255,255,255,0.7)';
    DATA.frentes.forEach(f => {
      const ts = tramosDe(f.id);
      const ss = segStats(f, state.roleFilter);
      const locOk = state.filtroLocalidad === '__all' || f.localidad === state.filtroLocalidad;
      const segOk = locOk && (state.roleFilter === 'todos' || ss.n > 0);
      const detalle = f.activo && (state.selectedSegmento === f.id || state.selectedTramo && tramoById(state.selectedTramo).frente === f.id || zoom >= 16);
      const segColor = f.activo ? indiceColor(ss) : INACTIVO;

      ts.forEach(t => {
        const s = statsOf(t, state.roleFilter);
        const color = detalle ? (f.activo ? indiceColor(s) : INACTIVO) : segColor;
        const dim = (segOk && (!detalle || state.roleFilter === 'todos' || s.n > 0)) ? 1 : 0.22;
        const sel = state.selectedTramo === t.id;
        const pequena = detalle && f.activo && s.n > 0 && !s.confiable;
        // brillo: se dibuja con el color del segmento para que se lea como una sola pieza
        L.polygon(t.anillo, { color:segColor, weight:16, opacity:0.10*dim, fillOpacity:0, interactive:false }).addTo(polyLayer);
        L.polygon(t.anillo, { color:segColor, weight:7, opacity:0.22*dim, fillOpacity:0, interactive:false }).addTo(polyLayer);
        const poly = L.polygon(t.anillo, {
          color: sel ? '#ffffff' : borde, weight: sel ? 2.5 : 0.8, opacity: (sel ? 1 : 0.55) * dim,
          fillColor: color, fillOpacity: (f.activo ? 0.6 : 0.28) * dim, dashArray: pequena ? '4 3' : null
        });
        const resumenSeg = !f.activo ? 'En espera: aún sin formulario' : ss.n === 0 ? 'Sin respuestas' : `Segmento: índice ${ss.indice === null ? '—' : ss.indice} · ${ss.n} resp.`;
        const resumenTramo = f.activo && s.n > 0 ? `<br>${esc(t.corto)}: índice ${s.indice === null ? '—' : s.indice} · ${s.n} resp.${pequena ? ' (muestra pequeña)' : ''}` : '';
        poly.bindTooltip(`<b>${esc(f.nombre)}</b><br>${resumenSeg}${resumenTramo}`, { direction:'top', sticky:true });
        poly.on('click', () => (state.selectedSegmento === f.id || state.selectedTramo && tramoById(state.selectedTramo).frente === f.id || zoom >= 16) ? selectTramo(t.id) : selectSegmento(f.id));
        poly.addTo(polyLayer);
        const c = centroide(t.anillo);
        const lb = L.marker(c, { icon: L.divIcon({ className:'tramo-label', html:esc(t.corto), iconSize:null }), interactive:false });
        lb.addTo(labelLayer); lb.setOpacity(dim);
      });

      // un solo punto pulsante por segmento (el tramo más cercano al centro)
      const cs = ts.map(t => centroide(t.anillo));
      const m = [cs.reduce((a,c)=>a+c[0],0)/cs.length, cs.reduce((a,c)=>a+c[1],0)/cs.length];
      const centro = cs.reduce((best, c) => (Math.hypot(c[0]-m[0], c[1]-m[1]) < Math.hypot(best[0]-m[0], best[1]-m[1]) ? c : best), cs[0]);
      const dim = segOk ? 1 : 0.22;
      const pulso = f.activo && ss.n > 0 ? `<span class="pulse-ring" style="background:${segColor}55;"></span>` : '';
      const dot = L.marker(centro, { icon: L.divIcon({ className:'', iconSize:[16,16], iconAnchor:[8,8],
        html:`<div style="position:relative;">${pulso}<span class="marker-dot" style="background:${segColor}; display:block;"></span></div>` }) });
      dot.on('click', () => selectSegmento(f.id));
      dot.addTo(dotLayer); dot.setOpacity(dim);
      const sl = L.marker(centro, { icon: L.divIcon({ className:'tramo-label', html:esc(f.nombre), iconSize:null, iconAnchor:[-14, 10] }), interactive:false });
      sl.addTo(segLabelLayer); sl.setOpacity(dim);
    });
    syncLabels();
  }

  // ---------- filtros: localidad -> proyecto -> tramo -> rol ----------
  const localidadSelect = document.getElementById('localidadSelect');
  const proyectoSelect = document.getElementById('proyectoSelect');
  const tramoSelect = document.getElementById('tramoSelect');
  const roleSelect = document.getElementById('roleSelect');

  const frentesDeLocalidad = loc => DATA.frentes.filter(f => loc === '__all' || f.localidad === loc);
  function fillLocalidades(){
    const locs = [...new Set(DATA.frentes.map(f => f.localidad))];
    localidadSelect.innerHTML = '<option value="__all">Todas</option>' + locs.map(l => `<option value="${esc(l)}">${esc(l)}</option>`).join('');
    localidadSelect.value = state.filtroLocalidad;
  }
  function fillProyectos(){
    proyectoSelect.innerHTML = frentesDeLocalidad(localidadSelect.value).map(f => `<option value="${f.id}">${esc(f.nombre)}${f.activo ? '' : ' (en espera)'}</option>`).join('');
    fillTramos();
  }
  function fillTramos(){
    const ts = DATA.tramos.filter(t => t.frente === proyectoSelect.value);
    tramoSelect.innerHTML = '<option value="">Todos los tramos</option>' + ts.map(t => `<option value="${t.id}">${esc(t.corto)} · ${esc(t.nombre.replace(/^tramo\s*\d+\s*/i, '').slice(0, 34))}</option>`).join('');
  }
  function fillRoles(){
    roleSelect.innerHTML = '<option value="todos">Todos</option>' + DATA.roles.map(r => `<option value="${r.id}">${esc(r.label)}</option>`).join('');
    roleSelect.value = state.roleFilter;
  }
  function syncSelectsSeg(fid){
    const f = segById(fid);
    localidadSelect.value = f.localidad; fillProyectos();
    proyectoSelect.value = fid; fillTramos(); tramoSelect.value = '';
  }
  function syncSelects(tramoId){
    const t = tramoById(tramoId);
    const f = DATA.frentes.find(x => x.id === t.frente);
    localidadSelect.value = f.localidad; fillProyectos();
    proyectoSelect.value = f.id; fillTramos();
    tramoSelect.value = tramoId;
  }
  localidadSelect.addEventListener('change', () => {
    state.filtroLocalidad = localidadSelect.value;
    fillProyectos(); updateRailIndicators(); drawMap(); renderPanel();
    const ts = DATA.tramos.filter(t => state.filtroLocalidad === '__all' || t.localidad === state.filtroLocalidad);
    if(ts.length) map.flyToBounds(boundsDe(ts), { padding:[80,80], maxZoom:16, duration:0.8 });
  });
  proyectoSelect.addEventListener('change', () => selectSegmento(proyectoSelect.value));
  tramoSelect.addEventListener('change', () => tramoSelect.value ? selectTramo(tramoSelect.value) : selectSegmento(proyectoSelect.value));
  roleSelect.addEventListener('change', () => { state.roleFilter = roleSelect.value; updateRailIndicators(); drawMap(); renderPanel(); });

  // ---------- riel lateral ----------
  const railBtns = [...document.querySelectorAll('.rail-btn[data-section]')];
  const railPanel = document.getElementById('railPanel');
  const rpTitle = document.getElementById('rpTitle');
  const rpSections = [...document.querySelectorAll('.rp-section')];
  const SECTION_LABEL = { loc:'Localizar', rol:'Tipología de usuario', mes:'Meses', buscar:'Buscar', leyenda:'Leyenda', ajustes:'Ajustes' };
  let activeSection = null;
  function openSection(sec){
    if(activeSection === sec){ activeSection = null; railPanel.classList.remove('open'); }
    else{ activeSection = sec; railPanel.classList.add('open'); rpTitle.textContent = SECTION_LABEL[sec]; }
    railBtns.forEach(b => b.classList.toggle('active', b.dataset.section === activeSection));
    rpSections.forEach(s => s.classList.toggle('active', s.dataset.section === activeSection));
  }
  railBtns.forEach(b => b.addEventListener('click', () => openSection(b.dataset.section)));
  railPanel.addEventListener('click', e => e.stopPropagation());

  function updateRailIndicators(){
    const mark = (sec, on) => railBtns.find(b => b.dataset.section === sec).classList.toggle('has-value', on);
    mark('loc', !!state.selectedTramo || !!state.selectedSegmento || state.filtroLocalidad !== '__all');
    mark('rol', state.roleFilter !== 'todos');
    mark('mes', state.months.length > 0);
  }

  // ---------- meses (vienen de los datos reales) ----------
  const monthList = document.getElementById('monthList');
  function renderMonthList(){
    if(!DATA.meses.length){ monthList.innerHTML = '<div class="search-empty">Aún no hay respuestas con fecha.</div>'; return; }
    monthList.innerHTML = DATA.meses.map(m => `<label class="mrow"><input type="checkbox" data-m="${m}" ${state.months.includes(m) ? 'checked' : ''}> ${mesLabel(m)}</label>`).join('');
    monthList.querySelectorAll('input').forEach(cb => cb.addEventListener('change', async () => {
      const m = cb.dataset.m;
      state.months = cb.checked ? [...new Set([...state.months, m])] : state.months.filter(x => x !== m);
      await refrescar(false);
    }));
  }
  document.getElementById('clearMonths').addEventListener('click', async () => { state.months = []; await refrescar(false); });

  async function refrescar(fresh){
    try{
      await loadData(fresh);
      renderMonthList(); updateRailIndicators(); drawMap(); renderPanel();
    }catch(e){ avisoError(e); }
  }
  function avisoError(e){
    document.getElementById('drawer').insertAdjacentHTML('afterbegin',
      `<div class="aviso">No se pudo actualizar los datos (${esc(e.message)}). Se muestra lo último cargado.</div>`);
  }

  // ---------- buscar ----------
  const searchInput = document.getElementById('searchInput');
  const searchResults = document.getElementById('searchResults');
  const sinAcentos = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  function renderSearchResults(q){
    const query = sinAcentos(q.trim());
    if(!query){ searchResults.innerHTML = '<div class="search-empty">Escribe para buscar un tramo o proyecto.</div>'; return; }
    const segs = DATA.frentes.filter(f => sinAcentos(`${f.nombre} ${f.localidad}`).includes(query));
    const hits = DATA.tramos.filter(t => sinAcentos(`${t.nombre} ${t.corto} ${t.frenteNombre} ${t.localidad}`).includes(query));
    searchResults.innerHTML = (segs.length || hits.length)
      ? segs.map(f => `<button class="search-hit" data-seg="${f.id}"><b>Segmento:</b> ${esc(f.nombre)}<small>${esc(f.localidad)} · ${tramosDe(f.id).length} tramos</small></button>`).join('')
        + hits.map(t => `<button class="search-hit" data-tramo="${t.id}">${esc(t.nombre)}<small>${esc(t.frenteNombre)} · ${esc(t.localidad)}</small></button>`).join('')
      : '<div class="search-empty">Sin resultados.</div>';
    searchResults.querySelectorAll('.search-hit').forEach(b => b.addEventListener('click', () => b.dataset.seg ? selectSegmento(b.dataset.seg) : selectTramo(b.dataset.tramo)));
  }
  searchInput.addEventListener('input', () => renderSearchResults(searchInput.value));

  // ---------- leyenda editable y tema ----------
  const colorInputs = { good:document.getElementById('colorGood'), warn:document.getElementById('colorWarn'), crit:document.getElementById('colorCrit'), none:document.getElementById('colorNone') };
  function applyLegendColor(key, value){
    legendColors[key] = value;
    document.documentElement.style.setProperty(`--${key}`, value);
    drawMap(); renderPanel();
  }
  Object.entries(colorInputs).forEach(([key, input]) => input.addEventListener('input', () => applyLegendColor(key, input.value)));
  document.getElementById('resetColors').addEventListener('click', () => {
    Object.entries(DEFAULT_LEGEND_COLORS).forEach(([key, value]) => { colorInputs[key].value = value; applyLegendColor(key, value); });
  });
  const themeToggle = document.getElementById('themeToggle');
  const applyTheme = isDark => document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
  themeToggle.addEventListener('change', () => { applyTheme(themeToggle.checked); if(DATA) drawMap(); });
  applyTheme(true);

  // ---------- panel derecho ----------
  function gaugeSvg(s){
    const color = indiceColor(s);
    const r = 40, cx = 50, cy = 50, circ = 2*Math.PI*r;
    const pct = tieneDatos(s) ? Math.max(0, Math.min(100, s.indice)) / 100 : 0;
    const dash = circ * pct;
    return `<svg width="100" height="100" viewBox="0 0 100 100">
      <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="var(--d-border)" stroke-width="9"/>
      <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${color}" stroke-width="9" stroke-linecap="round" stroke-dasharray="${dash} ${circ-dash}" transform="rotate(-90 ${cx} ${cy})"/>
      <text x="${cx}" y="${cy+7}" text-anchor="middle" font-family="'IBM Plex Mono',monospace" font-size="22" font-weight="700" fill="var(--d-text)">${tieneDatos(s) ? s.indice : '—'}</text>
    </svg>`;
  }
  function barChart(items){
    return `<div class="barchart">${items.map(it => `
      <div class="bar-col">
        <span class="bar-val" style="color:${it.color}">${it.pct}%</span>
        <div class="bar-track"><div class="bar" style="height:${Math.max(it.pct, 2)}%; background:${it.color};"></div></div>
        <span class="bar-label" title="${esc(it.title || it.label)}">${esc(it.label)}</span>
      </div>`).join('')}</div>`;
  }
  const dash = v => v === null || v === undefined ? '—' : v + '%';
  const corta = (t, n) => t.length > n ? t.slice(0, n - 1) + '…' : t;

  function renderPanel(){ state.selectedTramo ? renderDrawer() : state.selectedSegmento ? renderSegmento() : renderOverview(); }

  function renderOverview(){
    const el = document.getElementById('drawer');
    let total = 0, suma = 0, cuenta = 0;
    const ranking = DATA.frentes.filter(f => f.activo).map(f => {
      const ss = segStats(f, state.roleFilter);
      total += ss.n; if(tieneDatos(ss)){ suma += ss.indice; cuenta++; }
      return { f, n:ss.n, idx: tieneDatos(ss) ? ss.indice : null };
    }).sort((a, b) => (a.idx === null ? 999 : a.idx) - (b.idx === null ? 999 : b.idx));
    const prom = cuenta ? Math.round(suma / cuenta) : null;
    const nTramos = DATA.tramos.length, activos = DATA.tramos.filter(t => t.activo).length;
    const color = i => i === null ? 'var(--d-muted)' : i >= 70 ? 'var(--good)' : i >= 45 ? 'var(--warn)' : 'var(--crit)';
    const fuentes = DATA.frentes.filter(f => f.activo).map(f =>
      `<div class="fuente-row"><span>${esc(f.nombre)}</span><span class="${f.fuente === 'hoja de Google' ? 'ok' : 'warnc'}">${f.fuente === 'hoja de Google' ? 'en vivo' : esc(f.fuente)}</span></div>`).join('');

    el.innerHTML = `
      <div class="d-head"><div>
        <h2>Resumen general</h2>
        <div class="sub">${DATA.frentes.length} segmentos · ${nTramos} tramos (${activos} con formulario)</div>
        <div class="sub">${periodoTexto()}${state.roleFilter !== 'todos' ? ' · ' + rolLabel(state.roleFilter) : ''}</div>
      </div></div>
      <div class="d-body">
        <div class="big-stat">
          <div class="big-tile"><div class="v mono">${total}</div><div class="k">Respuestas totales</div></div>
          <div class="big-tile"><div class="v mono">${prom === null ? '—' : prom}</div><div class="k">Índice promedio</div></div>
        </div>
        <div class="block"><h3>Segmentos por índice de conformidad</h3>
          ${ranking.map(r => `<div class="rank-row" data-seg="${r.f.id}" style="cursor:pointer"><span>${esc(r.f.nombre)} <small style="color:var(--d-muted)">· ${esc(r.f.localidad)} · ${r.n} resp.</small></span><span class="rank-idx" style="color:${color(r.idx)}">${r.idx === null ? '—' : r.idx}</span></div>`).join('')}
          <p style="font-size:0.74rem; color:var(--d-muted); margin-top:8px;">De peor a mejor percepción. Haz clic en un segmento (en el mapa o aquí) para ver sus tramos.</p>
        </div>
        <div class="block"><h3>Fuente de los datos</h3>${fuentes}</div>
      </div>
      <div class="d-foot">actualizado ${hora(DATA.actualizado)}</div>`;
    el.querySelectorAll('.rank-row[data-seg]').forEach(r => r.addEventListener('click', () => selectSegmento(r.dataset.seg)));
  }

  // bloque de métricas compartido por segmento y tramo
  function statsBody(s, roles, unidad){
    const color = indiceColor(s);
    const avisoMuestra = s.n === 0 ? `<div class="insuf">Aún no hay respuestas para este ${unidad} en el periodo seleccionado.</div>`
      : !s.confiable ? `<div class="insuf">Muestra pequeña: ${s.n} respuesta${s.n === 1 ? '' : 's'} (se recomiendan al menos ${DATA.minRespuestas}). Tómalo como indicio, no como resultado.</div>` : '';
    const nivel = !tieneDatos(s) ? 'Sin datos' : 'Índice ' + (s.indice >= 70 ? 'Alto' : s.indice >= 45 ? 'Medio' : 'Bajo');
    return `
      <div class="metrics">
        <div class="gauge-wrap">${gaugeSvg(s)}<span class="gauge-label">Conformidad</span>
          <span class="pill" style="margin-top:4px; color:${color}; border-color:${color}; background:${color}22;">${nivel}</span></div>
        <div class="stat-row">
          <div><div class="v mono">${s.n}</div><div class="k">Total respuestas</div></div>
          <div><div class="v mono">${dash(s.pqrPct)}</div><div class="k">Presentó PQR</div></div>
          <div><div class="v mono">${dash(s.efPct)}</div><div class="k">PQR con solución efectiva</div></div>
        </div>
      </div>
      ${avisoMuestra}
      <div class="block"><h3>Rol</h3><div class="role-tabs">
        <button class="role-tab ${state.selectedRole === 'todos' ? 'active' : ''}" data-role="todos">Todos</button>
        ${roles.map(r => `<button class="role-tab ${state.selectedRole === r ? 'active' : ''}" data-role="${r}">${esc(rolLabel(r))}</button>`).join('')}
      </div></div>
      ${s.obst.length ? `<div class="block"><h3>Problemas más mencionados</h3>${barChart(s.obst.map(o => ({ label:corta(o.text, 56), title:o.text, pct:o.pct, color:'var(--accent)' })))}</div>` : ''}
      ${s.sevDist ? `<div class="block"><h3>Severidad de los problemas</h3>${barChart(s.sevDist.map(d => ({ label:d.label, pct:d.pct, color:`var(--${d.key})` })))}</div>` : ''}
      ${s.pqrPct !== null ? `<div class="block"><h3>Atención de PQRs</h3>${barChart([
        { label:'Presentó PQR', pct:s.pqrPct, color:'var(--warn)' },
        ...(s.efPct !== null ? [{ label:'Solución efectiva', pct:s.efPct, color:'var(--good)' }] : [])
      ])}</div>` : ''}`;
  }
  const cop = v => typeof v === 'number' ? '$ ' + v.toLocaleString('es-CO') : v;
  const fechaLarga = iso => { if(!iso) return null; const [y,m,d] = String(iso).split('-'); return `${+d} ${MES_ABR[+m-1]} ${y}`; };
  function contratoBlock(c){
    const campo = v => (v || v === 0) ? esc(v) : '<span style="color:var(--d-muted)">Por definir</span>';
    const i = c.interventoria || {};
    const metas = (c.metas || []).map(m => `<div class="meta-row"><span>${esc(m.nombre)}</span><b>${esc(m.cantidad)}</b></div>`).join('');
    return `<div class="block"><h3>Información del contrato</h3>
      ${c.proyecto ? `<p class="proy-nombre">${esc(c.proyecto)}</p>` : ''}
      <dl class="contrato-grid">
        <dt>Contrato</dt><dd>${campo(c.radicado)}</dd>
        <dt>Contratista</dt><dd>${campo(c.contratista)}</dd>
        <dt>Valor</dt><dd>${campo(cop(c.valor))}</dd>
        <dt>Empleos</dt><dd>${campo(c.empleos)}</dd>
        <dt>Interventoría</dt><dd>${i.radicado ? esc(i.radicado) + ' · ' + esc(i.contratista) : campo(null)}</dd>
        <dt>Entidad</dt><dd>${campo(c.entidad)}</dd>
        <dt>Alcance</dt><dd>${campo(c.objeto)}</dd>
      </dl>
      ${metas ? `<h3 style="margin-top:14px;">Metas físicas</h3>${metas}` : ''}
      <p class="fuente-nota">Fuente: IDU – VALO (información pública)</p></div>`;
  }
  function cronogramaBlock(c){
    if(!c.inicio || !c.fin) return `<div class="block"><h3>Cronograma de la obra</h3><div class="fechas"><span>Inicio: <b>pendiente</b></span><span>Fin: <b>pendiente</b></span></div></div>`;
    const t0 = Date.parse(c.inicio), t1 = Date.parse(c.fin);
    const pct = Math.max(0, Math.min(100, Math.round((Date.now() - t0) / (t1 - t0) * 100)));
    return `<div class="block"><h3>Cronograma de la obra</h3>
      <div class="fechas"><span>Inicio: <b>${fechaLarga(c.inicio)}</b></span><span>Finalización: <b>${fechaLarga(c.fin)}</b></span></div>
      <div class="plazo-bar"><div style="width:${pct}%"></div></div>
      <div class="plazo-txt">${pct}% del plazo contractual transcurrido</div></div>`;
  }
  // Encuesta: del tramo (con el tramo ya marcado en el formulario) o, si no se puede, del proyecto.
  function formUrlTramo(f, t){
    const pre = f && f.prefill && f.prefill[t.id];
    if(!f || !f.formUrl || !pre) return null;
    const q = new URLSearchParams({ usp:'pp_url', ...pre });
    return f.formUrl + (f.formUrl.includes('?') ? '&' : '?') + q.toString();
  }
  function formBtn(f, t){
    if(!f || !f.formUrl) return '';
    const url = t && formUrlTramo(f, t);
    const abre = u => `href="${esc(u)}" target="_blank" rel="noopener"`;
    if(t) return `<div class="vota">
      ${url ? `<a class="btn-form" ${abre(url)}>Votar por este tramo <span>↗</span></a>` : ''}
      <a class="btn-form ${url ? 'sec' : ''}" ${abre(f.formUrl)}>Votar por el proyecto completo <span>↗</span></a></div>`;
    return `<div class="vota"><a class="btn-form" ${abre(f.formUrl)}>Votar por este proyecto <span>↗</span></a></div>`;
  }
  function descargaBtn(fid, tid){
    const q = new URLSearchParams({ frente: fid });
    if(tid) q.set('tramo', tid);
    if(state.months.length) q.set('meses', state.months.join(','));
    return `<a class="btn-xls" href="/api/export?${q}" download>⬇ Descargar Excel ${tid ? 'del tramo' : 'del proyecto'}</a>`;
  }

  // Galería horizontal (como Google Fotos): se desplaza de lado; clic abre la foto grande.
  function galeria(fotos, vacio){
    if(!fotos.length) return `<div class="block"><h3>Fotos</h3><div class="foto-vacio">${esc(vacio)}</div></div>`;
    return `<div class="block"><h3>Fotos <small>(${fotos.length})</small></h3>
      <div class="galeria"><button class="gal-nav izq" aria-label="Anterior">‹</button>
        <div class="gal-strip">${fotos.map((u, i) => `<img src="${esc(u.thumb)}" loading="lazy" decoding="async" data-i="${i}" alt="Foto ${i+1}">`).join('')}</div>
        <button class="gal-nav der" aria-label="Siguiente">›</button></div></div>`;
  }
  function wireGaleria(el, fotos){
    const strip = el.querySelector('.gal-strip'); if(!strip) return;
    el.querySelector('.gal-nav.izq').addEventListener('click', () => strip.scrollBy({ left:-strip.clientWidth * 0.8, behavior:'smooth' }));
    el.querySelector('.gal-nav.der').addEventListener('click', () => strip.scrollBy({ left: strip.clientWidth * 0.8, behavior:'smooth' }));
    strip.querySelectorAll('img').forEach(im => im.addEventListener('click', () => abrirVisor(fotos, +im.dataset.i)));
  }
  function abrirVisor(fotos, i){
    const v = document.createElement('div'); v.className = 'visor';
    const pintar = () => { v.innerHTML = `<button class="v-x" aria-label="Cerrar">×</button><button class="v-n izq">‹</button><img src="${esc(fotos[i].full)}" alt=""><button class="v-n der">›</button><div class="v-c">${i+1} / ${fotos.length}</div>`;
      v.querySelector('.v-x').onclick = cerrar; v.querySelector('.izq').onclick = e => { e.stopPropagation(); i = (i - 1 + fotos.length) % fotos.length; pintar(); };
      v.querySelector('.der').onclick = e => { e.stopPropagation(); i = (i + 1) % fotos.length; pintar(); }; };
    const tecla = e => { if(e.key === 'Escape') cerrar(); if(e.key === 'ArrowLeft') v.querySelector('.izq').click(); if(e.key === 'ArrowRight') v.querySelector('.der').click(); };
    function cerrar(){ document.removeEventListener('keydown', tecla); v.remove(); }
    v.addEventListener('click', e => { if(e.target === v) cerrar(); });
    document.addEventListener('keydown', tecla); pintar(); document.body.appendChild(v);
  }

  function renderSegmento(){
    const el = document.getElementById('drawer');
    const f = segById(state.selectedSegmento);
    if(!f){ state.selectedSegmento = null; return renderOverview(); }
    const ts = tramosDe(f.id);
    const roles = f.activo ? rolesConDatosSeg(f) : [];
    if(state.selectedRole !== 'todos' && !roles.includes(state.selectedRole)) state.selectedRole = 'todos';
    const s = segStats(f, state.selectedRole);
    const cuerpo = !f.activo ? `<div class="insuf">Este segmento está en espera: todavía no tiene formulario de percepción.</div>` : statsBody(s, roles, 'segmento');
    const fotosSeg = f.fotos || [];
    const lista = ts.map(t => {
      const st = statsOf(t, state.selectedRole);
      const col = f.activo ? indiceColor(st) : INACTIVO;
      return `<div class="rank-row" data-tramo="${t.id}" style="cursor:pointer"><span><span class="dot" style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${col};margin-right:8px;"></span>${esc(t.corto)} <small style="color:var(--d-muted)">· ${st.n} resp.${f.activo && st.n > 0 && !st.confiable ? ' · muestra pequeña' : ''}</small></span><span class="rank-idx" style="color:${col}">${tieneDatos(st) ? st.indice : '—'}</span></div>`;
    }).join('');
    el.innerHTML = `
      <div class="d-head"><div>
        <button class="d-back" id="backOverview">← Resumen general</button>
        <h2>${esc(f.nombre)}</h2>
        <div class="sub">Segmento · ${ts.length} tramos</div>
        <div class="sub">${esc(f.localidad)} · ${esc(rolLabel(state.selectedRole))} · ${periodoTexto()}</div>
      </div></div>
      <div class="d-body">
        ${formBtn(f)}
        ${descargaBtn(f.id)}
        ${cuerpo}
        <div class="block"><h3>Tramos del segmento</h3>${lista}
          <p style="font-size:0.74rem; color:var(--d-muted); margin-top:8px;">Haz clic en un tramo para ver su detalle.</p></div>
        ${galeria(fotosSeg, 'Aún no hay fotos de este proyecto.')}
        ${contratoBlock(f.contrato || {})}
        ${cronogramaBlock(f.contrato || {})}
      </div>
      <div class="d-foot">${esc(f.id)} · actualizado ${hora(DATA.actualizado)}</div>`;
    document.getElementById('backOverview').addEventListener('click', volverResumen);
    el.querySelectorAll('.role-tab').forEach(b => b.addEventListener('click', () => { state.selectedRole = b.dataset.role; renderSegmento(); }));
    el.querySelectorAll('.rank-row[data-tramo]').forEach(r => r.addEventListener('click', () => selectTramo(r.dataset.tramo)));
    wireGaleria(el, fotosSeg);
  }
  function volverResumen(){
    state.selectedTramo = null; state.selectedSegmento = null; updateRailIndicators(); drawMap(); renderOverview();
    map.flyToBounds(boundsDe(DATA.tramos), { padding:[80,80], maxZoom:13, duration:0.8 });
  }

  function renderDrawer(){
    const el = document.getElementById('drawer');
    const t = tramoById(state.selectedTramo);
    if(!t){ state.selectedTramo = null; return renderOverview(); }
    const roles = t.activo ? rolesConDatos(t) : [];
    if(state.selectedRole !== 'todos' && !roles.includes(state.selectedRole)) state.selectedRole = 'todos';
    const s = statsOf(t, state.selectedRole);
    const cuerpo = !t.activo ? `<div class="insuf">Este proyecto está en espera: todavía no tiene formulario de percepción.</div>` : statsBody(s, roles, 'tramo');
    el.innerHTML = `
      <div class="d-head"><div>
        <button class="d-back" id="backOverview">← ${esc(t.frenteNombre)}</button>
        <h2>${esc(t.corto)}</h2>
        <div class="sub">${esc(t.nombre)}</div>
        <div class="sub">${esc(t.localidad)} · ${esc(rolLabel(state.selectedRole))} · ${periodoTexto()}</div>
      </div></div>
      <div class="d-body">
        ${formBtn(segById(t.frente), t)}
        ${descargaBtn(t.frente, t.id)}
        ${cuerpo}
        ${galeria(segById(t.frente).fotos || [], 'Aún no hay fotos de este proyecto.')}
        ${contratoBlock(t.contrato || {})}
        ${cronogramaBlock(t.contrato || {})}
      </div>
      <div class="d-foot">${esc(t.id)} · actualizado ${hora(DATA.actualizado)}</div>`;
    document.getElementById('backOverview').addEventListener('click', () => selectSegmento(t.frente, false));
    el.querySelectorAll('.role-tab').forEach(b => b.addEventListener('click', () => { state.selectedRole = b.dataset.role; renderDrawer(); }));
    wireGaleria(el, segById(t.frente).fotos || []);
  }

  // ---------- selección: al hacer clic se vuelve a leer la información actual ----------
  function selectSegmento(fid, refetch = true){
    state.selectedSegmento = fid; state.selectedTramo = null;
    syncSelectsSeg(fid); updateRailIndicators(); renderSegmento(); drawMap();
    map.flyToBounds(boundsDe(tramosDe(fid)), { maxZoom:16, padding:[90,90], duration:0.9 });
    if(refetch) loadData(true).then(() => { if(state.selectedSegmento === fid && !state.selectedTramo){ renderSegmento(); drawMap(); } }).catch(avisoError);
  }
  function selectTramo(id){
    const t = tramoById(id);
    state.selectedTramo = id; state.selectedSegmento = t.frente;
    syncSelects(id); updateRailIndicators(); renderDrawer(); drawMap();
    map.flyToBounds(L.polygon(t.anillo).getBounds(), { maxZoom:17, padding:[90,90], duration:0.9 });
    loadData(true).then(() => { if(state.selectedTramo === id){ renderDrawer(); drawMap(); } }).catch(avisoError);
  }

  // ---------- inicio ----------
  loadData(false).then(() => {
    fillLocalidades(); fillProyectos(); fillRoles(); renderMonthList(); renderSearchResults('');
    updateRailIndicators(); drawMap(); renderOverview();
    map.fitBounds(boundsDe(DATA.tramos), { padding:[80,80], maxZoom:13 });
  }).catch(e => {
    document.getElementById('drawer').innerHTML = `<div class="d-body"><div class="aviso">No se pudo cargar la información (${esc(e.message)}). Recarga la página.</div></div>`;
  });
})();
