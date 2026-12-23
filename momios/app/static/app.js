'use strict';

// Todo dato externo entra al DOM como texto (createTextNode); no se usa innerHTML.
const $ = (sel) => document.querySelector(sel);

function h(etiqueta, props, ...hijos) {
  const el = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...hijos.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false));
  return el;
}

function s(etiqueta, props, texto) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', etiqueta);
  for (const [k, v] of Object.entries(props || {})) el.setAttribute(k, v);
  if (texto !== undefined) el.textContent = texto;
  return el;
}

function leer(clave) { try { return localStorage.getItem(clave); } catch { return null; } }
function guardar(clave, valor) { try { localStorage.setItem(clave, valor); } catch { /* sin almacenamiento */ } }

const global = {
  formato: leer('momios.formato') === 'decimal' ? 'decimal' : 'americano',
  estado: null,
  turno: 0,          // cambia con cada pantalla: descarta respuestas viejas
  redibujar: null,   // repinta la pantalla actual sin pedir datos
};

const filtros = { deporte: '', metodo: 'sharp', evMin: null, monto: '1000' };
const METODOS = { sharp: 'Línea sharp', poisson: 'Poisson', ponderado: 'Ponderado' };

/* ---------- Formatos ---------- */
function americano(d) {
  const a = d >= 2 ? Math.round((d - 1) * 100) : Math.round(-100 / (d - 1));
  return (a > 0 ? '+' : '') + a;
}
function momio(d, formato = global.formato) {
  if (!Number.isFinite(d) || d <= 1) return '—';
  return formato === 'decimal' ? d.toFixed(2) : americano(d);
}
// Texto en el formato dado -> decimal, o null si no es válido.
function leerMomio(texto, formato = global.formato) {
  const t = String(texto).trim().replace(',', '.').replace('−', '-');
  if (!/^[+-]?(\d+(\.\d*)?|\.\d+)$/.test(t)) return null;
  const n = Number(t);
  let d = n;
  if (formato === 'americano') {
    if (Math.abs(n) < 100) return null;
    d = n > 0 ? 1 + n / 100 : 1 + 100 / -n;
  }
  return d > 1 && d <= 1000 ? d : null;
}
function numero(texto) {
  const n = Number(String(texto).replace(/[$,\s]/g, ''));
  return String(texto).trim() && Number.isFinite(n) && n > 0 ? n : null;
}
const pct = (x, dec = 1) => (Number.isFinite(x) ? (x * 100).toFixed(dec) + '%' : '—');
const conSigno = (x) => (Number.isFinite(x) ? (x > 0 ? '+' : '') + pct(x) : '—');
const dinero = (x) => x.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' });
const fechaHora = (t) => new Date(t).toLocaleString('es-MX', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const hora = (t) => new Date(t).toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' });
const dia = (t) => new Date(t).toLocaleDateString('es-MX', { weekday: 'long', day: 'numeric', month: 'long' });
const diaHoraCorta = (t) => new Date(t).toLocaleString('es-MX', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

function datosCasa(clave) {
  return (global.estado?.casas || []).find((c) => c.clave === clave);
}
const nombreCasa = (clave) => datosCasa(clave)?.nombre || clave;
function enlaceCasa(clave) {
  const url = datosCasa(clave)?.url;
  if (typeof url === 'string' && /^https:\/\//i.test(url)) {
    return h('a', { href: url, target: '_blank', rel: 'noopener noreferrer sponsored' }, nombreCasa(clave));
  }
  return nombreCasa(clave);
}
function nombreSeleccion(clave, ev, linea) {
  if (clave === 'local') return ev?.local || 'Local';
  if (clave === 'visita') return ev?.visita || 'Visita';
  if (clave === 'empate') return 'Empate';
  return (clave === 'mas' ? 'Más de ' : 'Menos de ') + (linea ?? '');
}
const nombreMercado = (m, linea) => (m === 'h2h' ? 'Resultado' : `Total ${linea}`);

/* ---------- API ---------- */
async function api(ruta, opciones) {
  let r;
  try {
    r = await fetch(ruta, opciones);
  } catch {
    throw new Error('No hay conexión con el servidor. Revisa que la aplicación siga abierta.');
  }
  let cuerpo = null;
  try { cuerpo = await r.json(); } catch { /* cuerpo vacío o no JSON */ }
  if (!r.ok) {
    const d = cuerpo?.detail;
    const e = new Error(typeof d === 'string' ? d : `El servidor respondió con un error (${r.status}).`);
    e.codigo = r.status;
    throw e;
  }
  if (!cuerpo) throw new Error('El servidor respondió algo que no se entiende.');
  return cuerpo;
}
const publicar = (ruta, datos) => api(ruta, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(datos) });

const cargando = () => h('p', { class: 'estado', role: 'status' }, 'Cargando…');
const vacio = (texto) => h('p', { class: 'estado' }, texto);
const fallo = (e, reintentar) => h('div', { class: 'estado error', role: 'alert' },
  h('p', null, e.message),
  h('button', { type: 'button', class: 'boton', onclick: reintentar }, 'Reintentar'));

// Carga datos dentro de `zona`. Solo gana la petición más reciente de la pantalla actual.
async function cargar(zona, pedir, pintar) {
  const turno = global.turno;
  const pedido = (zona.pedido = (zona.pedido || 0) + 1);
  const vigente = () => turno === global.turno && pedido === zona.pedido;
  zona.replaceChildren(cargando());
  zona.setAttribute('aria-busy', 'true');
  try {
    const datos = await pedir();
    if (vigente()) pintar(datos);
  } catch (e) {
    if (vigente()) zona.replaceChildren(fallo(e, () => cargar(zona, pedir, pintar)));
  } finally {
    if (vigente()) zona.removeAttribute('aria-busy');
  }
}

function campo(id, etiqueta, control) {
  control.id = id;
  return h('div', { class: 'campo' }, h('label', { for: id }, etiqueta), control);
}
function segmentos(etiqueta, opciones, actual, alElegir) {
  const botones = opciones.map(([v, texto]) => h('button', {
    type: 'button', 'aria-pressed': String(v === actual),
    onclick: (e) => {
      botones.forEach((b) => b.setAttribute('aria-pressed', String(b === e.currentTarget)));
      alElegir(v);
    },
  }, texto));
  return h('div', { class: 'campo' }, h('span', { class: 'etiqueta' }, etiqueta),
    h('div', { class: 'segmentos', role: 'group', 'aria-label': etiqueta }, botones));
}

/* ---------- Partidos ---------- */
function pantallaPartidos(main) {
  const zona = h('div');
  let datos = null;
  const select = h('select', { onchange: () => { filtros.deporte = select.value; pedir(); } },
    h('option', { value: '' }, 'Todos'),
    (global.estado?.deportes || []).map((d) => h('option', { value: d.clave }, d.nombre)));
  select.value = filtros.deporte;

  const pintar = () => {
    if (!datos) return;
    if (!datos.length) {
      zona.replaceChildren(vacio('No hay partidos por jugarse con momios vigentes. Prueba con «Actualizar» o cambia de deporte.'));
      return;
    }
    const min = global.estado?.ev_minimo ?? 0;
    const grupos = [];
    for (const ev of datos) {
      const d = dia(ev.inicio);
      if (grupos.at(-1)?.d !== d) grupos.push({ d, eventos: [] });
      grupos.at(-1).eventos.push(ev);
    }
    zona.replaceChildren(...grupos.map((g) => h('section', null,
      h('h2', { class: 'dia' }, g.d),
      h('div', { class: 'hoja' }, g.eventos.map((ev) => {
        const claves = ['local', 'empate', 'visita'].filter((k) => k !== 'empate' || ev.mejores?.empate);
        const rotulos = { local: 'Local', empate: 'Empate', visita: 'Visita' };
        return h('a', { class: 'partido', href: `#/partido/${encodeURIComponent(ev.id)}` },
          h('div', null,
            h('div', { class: 'equipos' }, `${ev.local} vs ${ev.visita}`),
            h('div', { class: 'meta' },
              h('span', null, hora(ev.inicio)), h('span', null, ev.liga),
              h('span', null, `${ev.casas} ${ev.casas === 1 ? 'casa' : 'casas'}`),
              Number.isFinite(ev.mejor_ev) && ev.mejor_ev > 0 && ev.mejor_ev >= min
                ? h('span', { class: 'ev' }, `EV+ ${pct(ev.mejor_ev)}`) : null)),
          h('div', { class: 'mejores' }, claves.map((k) => {
            const m = ev.mejores?.[k];
            return h('div', { class: 'mejor' },
              h('span', { class: 'rotulo' }, rotulos[k]),
              h('span', { class: 'precio' }, m ? momio(m.decimal) : '—'),
              h('span', { class: 'casa' }, m ? nombreCasa(m.casa) : 'sin momio'));
          })));
      })))));
  };
  const pedir = () => {
    datos = null;
    const q = filtros.deporte ? `?deporte=${encodeURIComponent(filtros.deporte)}` : '';
    cargar(zona, () => api(`/api/eventos${q}`), (r) => { datos = r.eventos; pintar(); });
  };
  main.append(h('h1', null, 'Partidos'),
    h('div', { class: 'controles' }, campo('deporte', 'Deporte', select)),
    h('p', { class: 'tenue' }, 'Se muestra el mejor momio de cada resultado y la casa que lo paga.'), zona);
  global.redibujar = pintar;
  pedir();
}

/* ---------- Valor ---------- */
function pantallaValor(main) {
  const zona = h('div');
  const nota = h('p', { class: 'tenue' });
  let datos = null;
  if (filtros.evMin === null) filtros.evMin = String(+((global.estado?.ev_minimo ?? 0) * 100).toFixed(2));

  const evInput = h('input', { type: 'number', min: '0', step: '0.5', inputmode: 'decimal', value: filtros.evMin,
    onchange: () => { filtros.evMin = evInput.value; pedir(); } });
  const banca = h('input', { type: 'text', inputmode: 'decimal', placeholder: 'Opcional', value: leer('momios.bankroll') || '',
    oninput: () => {
      guardar('momios.bankroll', banca.value);
      banca.setAttribute('aria-invalid', String(banca.value.trim() !== '' && numero(banca.value) === null));
      pintar();
    } });

  const pintar = () => {
    if (!datos) return;
    if (!datos.length) {
      zona.replaceChildren(vacio('Ninguna apuesta supera ese EV mínimo con este método. Baja el mínimo o prueba otro método.'));
      return;
    }
    const bankroll = numero(banca.value);
    const td = (rotulo, clase, ...hijos) => h('td', { 'data-rotulo': rotulo, class: clase }, ...hijos);
    zona.replaceChildren(h('div', { class: 'hoja' }, h('table', { class: 'valor-tabla' },
      h('thead', null, h('tr', null, ['Apuesta', 'EV', 'Momio', 'Casa', 'Prob. implícita', 'Prob. estimada', 'Monto ¼ Kelly']
        .map((t, i) => h('th', { scope: 'col', class: i === 0 || i === 3 ? '' : 'num' }, t)))),
      h('tbody', null, datos.map((a) => h('tr', null,
        td('Apuesta', 'texto',
          h('a', { href: `#/partido/${encodeURIComponent(a.evento_id)}` },
            h('strong', null, a.seleccion_nombre || nombreSeleccion(a.seleccion, a, a.linea))),
          h('div', { class: 'tenue' }, `${nombreMercado(a.mercado, a.linea)} · ${a.local} vs ${a.visita}`),
          h('div', { class: 'tenue' }, `${a.liga} · ${fechaHora(a.inicio)}`)),
        td('EV', 'num', h('span', { class: 'ev' }, conSigno(a.ev))),
        td('Momio', 'num', h('strong', null, momio(a.decimal))),
        td('Casa', '', enlaceCasa(a.casa), a.manual ? h('div', { class: 'tenue' }, 'captura manual') : null),
        td('Prob. implícita', 'num', pct(a.p_implicita)),
        td('Prob. estimada', 'num', pct(a.p_real)),
        td('Monto ¼ Kelly', 'num', bankroll ? dinero(bankroll * a.kelly) : `${pct(a.kelly)} del bankroll`)))))));
  };
  const pedir = () => {
    datos = null;
    nota.textContent = filtros.metodo === 'sharp'
      ? `Probabilidad estimada: la línea de ${nombreCasa(global.estado?.casa_sharp || 'referencia')} sin comisión.`
      : 'Modelo orientativo: usa resultados pasados e ignora lesiones, alineaciones y noticias. No lo tomes como certeza.';
    const q = new URLSearchParams({ metodo: filtros.metodo });
    const min = Number(filtros.evMin);
    if (filtros.evMin !== '' && Number.isFinite(min)) q.set('ev_min', String(Math.max(0, min) / 100));
    cargar(zona, () => api(`/api/valor?${q}`), (r) => { datos = r.apuestas; pintar(); });
  };
  main.append(h('h1', null, 'Apuestas de valor'),
    h('div', { class: 'controles' },
      segmentos('Método', Object.entries(METODOS), filtros.metodo, (v) => { filtros.metodo = v; pedir(); }),
      campo('ev-min', 'EV mínimo (%)', evInput),
      campo('bankroll', 'Tu bankroll (MXN)', banca)),
    nota, zona,
    h('p', { class: 'tenue' }, 'El monto es ¼ del criterio de Kelly. El bankroll solo se guarda en este navegador.'));
  global.redibujar = pintar;
  pedir();
}

/* ---------- Arbitraje ---------- */
function pantallaArbitraje(main) {
  const zona = h('div');
  let datos = null;
  const monto = h('input', { type: 'text', inputmode: 'decimal', value: filtros.monto,
    oninput: () => {
      filtros.monto = monto.value;
      monto.setAttribute('aria-invalid', String(numero(monto.value) === null));
      pintar();
    } });
  const pintar = () => {
    if (!datos) return;
    if (!datos.length) {
      zona.replaceChildren(vacio('Ahora mismo no hay arbitrajes entre las casas. Son poco comunes y duran poco.'));
      return;
    }
    const total = numero(monto.value);
    zona.replaceChildren(h('div', { class: 'hoja' }, datos.map((a) => h('article', { class: 'bloque-arb' },
      h('h2', null, h('a', { href: `#/partido/${encodeURIComponent(a.evento_id)}` }, `${a.local} vs ${a.visita}`)),
      h('div', { class: 'tenue' }, `${a.liga} · ${fechaHora(a.inicio)} · ${nombreMercado(a.mercado, a.linea)}`),
      h('p', null, h('span', { class: 'ganancia' }, pct(a.ganancia, 2)), ' de ganancia',
        total ? `: ${dinero(total * a.ganancia)} sobre ${dinero(total)}` : ''),
      h('table', { class: 'comparativa' },
        h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Apuesta y casa'), h('th', { class: 'num', scope: 'col' }, 'Momio'),
          h('th', { class: 'num', scope: 'col' }, total ? 'Apuesta' : 'Reparto'), h('th', { class: 'num', scope: 'col' }, 'Cobras'))),
        h('tbody', null, a.piernas.map((p) => h('tr', null,
          h('th', { scope: 'row' }, nombreSeleccion(p.seleccion, a, a.linea), h('span', { class: 'sub' }, enlaceCasa(p.casa))),
          h('td', { class: 'num' }, momio(p.decimal)),
          h('td', { class: 'num' }, total ? dinero(total * p.reparto) : pct(p.reparto)),
          h('td', { class: 'num' }, total ? dinero(total * p.reparto * p.decimal) : '—')))))))));
  };
  const pedir = () => {
    datos = null;
    cargar(zona, () => api('/api/arbitrajes'), (r) => { datos = r.arbitrajes; pintar(); });
  };
  main.append(h('h1', null, 'Arbitraje'),
    h('div', { class: 'controles' }, campo('monto', 'Monto total a repartir (MXN)', monto)),
    h('p', { class: 'tenue' }, 'Antes de apostar confirma cada momio en la casa: si uno cambia, o la casa limita o anula la apuesta, puedes perder dinero.'),
    zona);
  global.redibujar = pintar;
  pedir();
}

/* ---------- Gráfica de movimiento ---------- */
function grafica(series, vistos) {
  const caja = h('div', { class: 'grafica' });
  const limpias = series.map((x) => ({
    casa: x.casa,
    puntos: x.puntos.map((p) => ({ t: Date.parse(p.t), d: p.decimal }))
      .filter((p) => Number.isFinite(p.t) && p.d > 1).sort((a, b) => a.t - b.t),
  })).filter((x) => x.puntos.length);
  if (!limpias.length) return { el: vacio('Todavía no hay historial para esta selección.'), pintar() {} };
  // El último precio se prolonga solo hasta la última vez que se vio.
  for (const x of limpias) x.fin = Math.max(x.puntos.at(-1).t, Date.parse(vistos[x.casa]) || 0);

  // Máximo tres casas en color (validadas entre sí); el resto en gris.
  const color = new Map();
  const sharp = limpias.find((x) => x.casa === global.estado?.casa_sharp);
  if (sharp) color.set(sharp.casa, 1);
  const mejor = limpias.filter((x) => x !== sharp).sort((a, b) => b.puntos.at(-1).d - a.puntos.at(-1).d)[0];
  if (mejor) color.set(mejor.casa, sharp ? 2 : 1);

  const leyenda = h('div', { class: 'leyenda', role: 'group', 'aria-label': 'Casas resaltadas (máximo tres)' });
  const lienzo = h('div');
  const globo = h('div', { class: 'globo', hidden: true });
  const tabla = h('div', { class: 'desliza' });
  caja.append(leyenda, lienzo, globo, h('details', null, h('summary', null, 'Ver cambios en tabla'), tabla));

  const alternar = (casa) => {
    if (color.has(casa)) color.delete(casa);
    else {
      const usados = new Set(color.values());
      let libre = [1, 2, 3].find((n) => !usados.has(n));
      if (!libre) { const [primera, n] = color.entries().next().value; color.delete(primera); libre = n; }
      color.set(casa, libre);
    }
    pintar();
    [...leyenda.children].find((b) => b.dataset.casa === casa)?.focus();
  };

  function pintar() {
    globo.hidden = true;
    leyenda.replaceChildren(...limpias.map((x) => {
      const n = color.get(x.casa);
      return h('button', { type: 'button', 'data-casa': x.casa, 'aria-pressed': String(Boolean(n)), onclick: () => alternar(x.casa) },
        h('span', { class: `clave ${n ? 'c' + n : ''}`, 'aria-hidden': 'true' }),
        `${nombreCasa(x.casa)} ${momio(x.puntos.at(-1).d)}`);
    }));
    const cambios = limpias.flatMap((x) => x.puntos.map((p) => ({ ...p, casa: x.casa }))).sort((a, b) => b.t - a.t);
    tabla.replaceChildren(h('table', null,
      h('thead', null, h('tr', null, h('th', null, 'Desde'), h('th', null, 'Casa'), h('th', { class: 'num' }, 'Momio'))),
      h('tbody', null, cambios.map((c) => h('tr', null, h('td', null, diaHoraCorta(c.t)), h('td', null, nombreCasa(c.casa)), h('td', { class: 'num' }, momio(c.d)))))));

    const W = Math.max(260, lienzo.clientWidth || 600), H = 240, m = { i: 46, d: 10, a: 10, b: 26 };
    const t0 = Math.min(...limpias.map((x) => x.puntos[0].t));
    let t1 = Math.max(...limpias.map((x) => x.fin));
    if (t1 <= t0) t1 = t0 + 3600e3;
    const ds = cambios.map((c) => c.d);
    let lo = Math.min(...ds), hi = Math.max(...ds);
    const holgura = Math.max((hi - lo) * 0.1, 0.02);
    lo = Math.max(1.001, lo - holgura); hi += holgura;
    const X = (t) => m.i + ((t - t0) / (t1 - t0)) * (W - m.i - m.d);
    const Y = (d) => m.a + (1 - (d - lo) / (hi - lo)) * (H - m.a - m.b);

    // La posición es lineal en decimal; las etiquetas usan el formato activo.
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, tabindex: '0', role: 'img',
      'aria-label': 'Movimiento del momio por casa. Usa las flechas para recorrer el tiempo; los datos también están en la tabla.' });
    for (let i = 0; i <= 3; i++) {
      const d = lo + ((hi - lo) * i) / 3;
      svg.append(s('line', { class: 'rejilla', x1: m.i, x2: W - m.d, y1: Y(d), y2: Y(d) }),
        s('text', { x: m.i - 6, y: Y(d) + 4, 'text-anchor': 'end' }, momio(d)));
    }
    const nTicks = W < 480 ? 1 : 4;
    for (let i = 0; i <= nTicks; i++) {
      const t = t0 + ((t1 - t0) * i) / nTicks;
      svg.append(s('text', { x: X(t), y: H - 8, 'text-anchor': i === 0 ? 'start' : i === nTicks ? 'end' : 'middle' }, diaHoraCorta(t)));
    }
    // Las casas resaltadas se dibujan al final para quedar encima.
    const orden = [...limpias].sort((a, b) => (color.has(a.casa) ? 1 : 0) - (color.has(b.casa) ? 1 : 0));
    for (const x of orden) {
      const n = color.get(x.casa);
      let d = `M${X(x.puntos[0].t)},${Y(x.puntos[0].d)}`;
      for (const p of x.puntos.slice(1)) d += `H${X(p.t)}V${Y(p.d)}`;
      d += `H${X(x.fin)}`;
      svg.append(s('path', { d, class: `serie ${n ? 's' + n : ''}`, 'data-casa': x.casa }));
      if (n) svg.append(s('circle', { class: `punto s${n}`, cx: X(x.fin), cy: Y(x.puntos.at(-1).d), r: 4 }));
    }
    const cruz = s('line', { class: 'cruz', y1: m.a, y2: H - m.b, visibility: 'hidden' });
    svg.append(cruz);

    const momentos = [...new Set([...cambios.map((c) => c.t), t1])].sort((a, b) => a - b);
    let indice = momentos.length - 1;
    const mostrar = (t) => {
      const x = X(t);
      cruz.setAttribute('x1', x); cruz.setAttribute('x2', x); cruz.setAttribute('visibility', 'visible');
      const filas = limpias.map((serie) => ({ casa: serie.casa, p: t <= serie.fin ? serie.puntos.findLast((p) => p.t <= t) : null }))
        .filter((f) => f.p).sort((a, b) => b.p.d - a.p.d);
      globo.replaceChildren(h('div', null, h('span', { class: 'tenue' }, diaHoraCorta(t))),
        ...filas.map((f) => h('div', null,
          h('span', { class: `clave ${color.has(f.casa) ? 'c' + color.get(f.casa) : ''}` }),
          h('strong', null, momio(f.p.d)), h('span', null, nombreCasa(f.casa)))));
      globo.hidden = false;
      const izquierda = x > W / 2 ? x - globo.offsetWidth - 2 : x + 20;
      globo.style.left = `${Math.max(4, Math.min(izquierda, caja.clientWidth - globo.offsetWidth - 4))}px`;
      globo.style.top = `${lienzo.offsetTop + 8}px`;
    };
    const ocultar = () => { globo.hidden = true; cruz.setAttribute('visibility', 'hidden'); };
    const apuntar = (e) => {
      const r = svg.getBoundingClientRect();
      const px = (e.clientX - r.left) * (W / r.width);
      mostrar(Math.max(t0, Math.min(t1, t0 + ((px - m.i) / (W - m.i - m.d)) * (t1 - t0))));
    };
    svg.addEventListener('pointermove', apuntar);
    svg.addEventListener('pointerdown', apuntar);
    svg.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') ocultar(); });
    svg.addEventListener('focus', () => mostrar(momentos[indice]));
    svg.addEventListener('blur', ocultar);
    svg.addEventListener('keydown', (e) => {
      const paso = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (e.key === 'Escape') ocultar();
      if (!paso) return;
      e.preventDefault();
      indice = Math.max(0, Math.min(momentos.length - 1, indice + paso));
      mostrar(momentos[indice]);
    });
    lienzo.replaceChildren(svg);
  }
  return { el: caja, pintar };
}

/* ---------- Detalle ---------- */
function tablaMercado(m, ev, metodo) {
  const sels = m.selecciones;
  const mejores = Object.fromEntries(sels.map((x) => [x.clave, Math.max(...m.casas.map((c) => c.momios[x.clave]?.decimal || 0))]));
  const sharp = global.estado?.casa_sharp;
  const filaProb = (rotulo, campoP) => (sels.some((x) => Number.isFinite(x[campoP]))
    ? h('tr', null, h('th', { scope: 'row' }, rotulo), sels.map((x) => h('td', { class: 'num' }, pct(x[campoP])))) : null);
  const nombre = (x) => x.nombre || nombreSeleccion(x.clave, ev, m.linea);
  return h('div', { class: 'hoja' },
    h('table', { class: 'comparativa' },
      h('caption', { class: 'oculto' }, `Momios por casa: ${nombreMercado(m.mercado, m.linea)}`),
      h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Casa'), sels.map((x) => h('th', { scope: 'col', class: 'num' }, nombre(x))))),
      h('tbody', null, m.casas.map((c) => h('tr', null,
        h('th', { scope: 'row' }, enlaceCasa(c.casa),
          h('span', { class: 'sub' }, [
            c.casa === sharp ? 'referencia' : null,
            c.manual ? 'manual' : null,
            Number.isFinite(c.vig) ? `comisión ${pct(c.vig)}` : 'incompleta',
          ].filter(Boolean).join(' · ')),
          h('span', { class: 'sub' }, `visto ${hora(c.visto)}`)),
        sels.map((x) => {
          const q = c.momios[x.clave];
          if (!q) return h('td', { class: 'num' }, '—');
          const esMejor = q.decimal === mejores[x.clave];
          const valor = q[`ev_${metodo}`];
          return h('td', { class: esMejor ? 'num es-mejor' : 'num' },
            h('span', { class: 'precio' }, momio(q.decimal)),
            esMejor ? h('span', { class: 'oculto' }, ' mejor precio') : null,
            Number.isFinite(valor) ? h('span', { class: valor > 0 ? 'sub positivo' : 'sub' }, `EV ${conSigno(valor)}`) : null);
        })))),
      h('tfoot', null, filaProb('Prob. justa (sharp)', 'p_sharp'), filaProb('Poisson (orientativo)', 'p_poisson'), filaProb('Ponderado (orientativo)', 'p_ponderado'))));
}

function pantallaDetalle(main, id) {
  const zona = h('div');
  const volver = h('p', null, h('a', { href: '#/partidos' }, '← Partidos'));
  main.append(volver, zona);
  const sel = { mercado: 0, metodo: filtros.metodo, seleccion: null };
  const captura = { casa: '', mercado: 'h2h', linea: null, valores: {}, formato: global.formato, mensaje: '', esError: false, enviando: false };

  const armar = (datos) => {
    const ev = datos.evento;
    const mercados = datos.mercados;
    const tabla = h('div');
    const zonaGrafica = h('div');
    const selectorSel = h('div', { class: 'controles' });
    let actualGrafica = null;
    const clave = (m) => (m ? `${m.mercado}|${m.linea ?? ''}` : '');

    const pintarTabla = () => {
      const m = mercados[sel.mercado];
      if (!m) { tabla.replaceChildren(vacio('Este partido no tiene momios vigentes.')); return; }
      const arb = m.arbitraje;
      tabla.replaceChildren(...[tablaMercado(m, ev, sel.metodo),
        h('p', { class: 'tenue' }, 'Resaltado: mejor precio de cada selección. Los modelos son orientativos.'),
        arb ? h('p', null, h('span', { class: 'ev' }, `Arbitraje ${pct(arb.ganancia, 2)}`), ' ',
          h('a', { href: '#/arbitraje' }, 'Ver reparto')) : null].filter(Boolean));
    };
    const pedirGrafica = () => {
      const m = mercados[sel.mercado];
      actualGrafica = null;
      if (!m) { zonaGrafica.replaceChildren(vacio('Sin historial.')); return; }
      const q = new URLSearchParams({ mercado: m.mercado, seleccion: sel.seleccion, linea: m.linea ?? '' });
      if (m.linea === null || m.linea === undefined) q.delete('linea');
      cargar(zonaGrafica, () => api(`/api/eventos/${encodeURIComponent(id)}/historial?${q}`), (r) => {
        const vistos = Object.fromEntries(m.casas.map((c) => [c.casa, c.visto]));
        actualGrafica = grafica(r.series, vistos);
        zonaGrafica.replaceChildren(actualGrafica.el);
        actualGrafica.pintar();
      });
    };
    const elegirMercado = () => {
      const m = mercados[sel.mercado];
      if (!m) { selectorSel.replaceChildren(); return pedirGrafica(); }
      sel.seleccion = m.selecciones[0]?.clave;
      const select = h('select', { onchange: () => { sel.seleccion = select.value; pedirGrafica(); } },
        m.selecciones.map((x) => h('option', { value: x.clave }, x.nombre || nombreSeleccion(x.clave, ev, m.linea))));
      selectorSel.replaceChildren(campo('seleccion', 'Selección', select));
      pintarTabla();
      pedirGrafica();
    };

    const selectMercado = h('select', { onchange: () => { sel.mercado = Number(selectMercado.value); elegirMercado(); } },
      mercados.map((m, i) => h('option', { value: i }, m.mercado === 'h2h' ? 'Resultado del partido' : `Totales ${m.linea}`)));

    /* Captura manual */
    const h2h = mercados.find((m) => clave(m) === 'h2h|');
    const conEmpate = h2h ? h2h.selecciones.some((x) => x.clave === 'empate') : String(ev.deporte).startsWith('soccer');
    const lineas = [...new Set(mercados.filter((m) => m.mercado === 'totales').map((m) => m.linea))];
    captura.linea ??= String(lineas[0] ?? 2.5);
    const zonaCaptura = h('div');

    const pintarCaptura = () => {
      // Si cambió el formato, se convierte lo ya escrito.
      if (captura.formato !== global.formato) {
        for (const [k, v] of Object.entries(captura.valores)) {
          const d = leerMomio(v, captura.formato);
          // Lo que no era válido se borra: en el otro formato significaría otro precio.
          captura.valores[k] = d ? momio(d) : '';
        }
        captura.formato = global.formato;
      }
      const claves = captura.mercado === 'h2h' ? (conEmpate ? ['local', 'empate', 'visita'] : ['local', 'visita']) : ['mas', 'menos'];
      const ejemplo = global.formato === 'decimal' ? '2.10' : '+110';
      const aviso = h('p', { class: captura.esError ? 'error-texto' : '', role: 'status' }, captura.mensaje);
      const casa = h('input', { type: 'text', maxlength: '40', list: 'casas-locales', required: true, value: captura.casa,
        autocomplete: 'off', oninput: () => { captura.casa = casa.value; } });
      const tipo = h('select', { onchange: () => { captura.mercado = tipo.value; captura.valores = {}; captura.mensaje = ''; pintarCaptura(); zonaCaptura.querySelector('#captura-mercado').focus(); } },
        h('option', { value: 'h2h' }, 'Resultado'), h('option', { value: 'totales' }, 'Totales (más/menos)'));
      tipo.value = captura.mercado;
      const linea = h('input', { type: 'number', step: '0.5', min: '0.5', inputmode: 'decimal', required: true, value: captura.linea,
        oninput: () => { captura.linea = linea.value; } });
      const entradas = claves.map((k) => {
        const inp = h('input', { class: 'momio', type: 'text', placeholder: ejemplo, autocomplete: 'off', 'data-clave': k,
          inputmode: global.formato === 'decimal' ? 'decimal' : 'text', value: captura.valores[k] || '',
          oninput: () => { captura.valores[k] = inp.value; inp.removeAttribute('aria-invalid'); } });
        return campo(`captura-${k}`, nombreSeleccion(k, ev, captura.mercado === 'totales' ? 'línea' : null).replace(' de línea', ''), inp);
      });
      const boton = h('button', { type: 'submit', class: 'boton', disabled: captura.enviando }, captura.enviando ? 'Guardando…' : 'Guardar momios');
      const fallar = (texto) => { captura.mensaje = texto; captura.esError = true; aviso.className = 'error-texto'; aviso.textContent = texto; };
      const form = h('form', { class: 'captura hoja', novalidate: true, onsubmit: async (e) => {
        e.preventDefault();
        if (!captura.casa.trim()) return fallar('Escribe el nombre de la casa.');
        const momios = {};
        for (const k of claves) {
          const v = (captura.valores[k] || '').trim();
          if (!v) continue;
          const d = leerMomio(v);
          if (!d) {
            form.querySelector(`[data-clave="${k}"]`).setAttribute('aria-invalid', 'true');
            return fallar(global.formato === 'decimal'
              ? 'En decimal el momio va de más de 1 hasta 1000, por ejemplo 2.10.'
              : 'En americano usa +100 o más, o -100 o menos, por ejemplo +110 o -120.');
          }
          momios[k] = d;
        }
        if (!Object.keys(momios).length) return fallar('Escribe al menos un momio.');
        const valorLinea = captura.mercado === 'totales' ? Number(captura.linea) : null;
        if (captura.mercado === 'totales' && !(valorLinea > 0)) return fallar('Escribe una línea válida, por ejemplo 2.5.');
        const turno = global.turno;
        captura.enviando = true; boton.disabled = true; captura.mensaje = ''; aviso.textContent = '';
        try {
          const r = await publicar('/api/momios', { evento_id: ev.id, casa: captura.casa.trim(), mercado: captura.mercado, linea: valorLinea, momios });
          if (turno !== global.turno) return;
          captura.mensaje = `Listo: ${r.guardados} ${r.guardados === 1 ? 'momio guardado' : 'momios guardados'}.`;
          captura.esError = false; captura.valores = {}; captura.enviando = false;
          await cargarEstado(); // la casa nueva aparece en la lista de casas
          if (turno === global.turno) pedir();
        } catch (err) {
          if (turno !== global.turno) return;
          captura.enviando = false; captura.mensaje = err.message; captura.esError = true;
          pintarCaptura();
        }
      } },
        h('datalist', { id: 'casas-locales' }, h('option', { value: 'Caliente' }), h('option', { value: 'Codere' })),
        h('div', { class: 'controles' }, campo('captura-casa', 'Casa', casa), campo('captura-mercado', 'Mercado', tipo),
          captura.mercado === 'totales' ? campo('captura-linea', 'Línea', linea) : null),
        h('div', { class: 'controles' }, entradas),
        boton, aviso);
      zonaCaptura.replaceChildren(form);
    };

    zona.replaceChildren(
      h('h1', null, `${ev.local} vs ${ev.visita}`),
      h('p', { class: 'tenue' }, `${ev.liga} · ${fechaHora(ev.inicio)}`),
      mercados.length ? h('div', { class: 'controles' },
        campo('mercado', 'Mercado y línea', selectMercado),
        segmentos('EV según', [['sharp', 'Sharp'], ['poisson', 'Poisson'], ['ponderado', 'Ponderado']], sel.metodo,
          (v) => { sel.metodo = v; pintarTabla(); })) : null,
      tabla,
      h('h2', null, 'Movimiento de línea'), selectorSel, zonaGrafica,
      h('h2', null, 'Agregar momios de Caliente o Codere'),
      h('p', { class: 'tenue' }, 'Cópialos tal como aparecen, en el formato activo arriba.'), zonaCaptura);

    sel.mercado = mercados[sel.mercado] ? sel.mercado : 0;
    selectMercado.value = sel.mercado;
    pintarTabla();
    elegirMercado();
    pintarCaptura();
    global.redibujar = () => { pintarTabla(); actualGrafica?.pintar(); pintarCaptura(); };
    document.title = `${ev.local} vs ${ev.visita} · Momios`;
  };
  const pedir = () => cargar(zona, () => api(`/api/eventos/${encodeURIComponent(id)}`), armar);
  pedir();
}

/* ---------- Conversor ---------- */
function pantallaConversor(main) {
  const entrada = (extra) => h('input', { type: 'text', autocomplete: 'off', ...extra });
  const campos = {
    decimal: entrada({ inputmode: 'decimal' }),
    americano: entrada({ inputmode: 'text' }),
    prob: entrada({ inputmode: 'decimal' }),
  };
  const ayuda = h('p', { class: 'tenue', role: 'status' });
  const escribir = (d, salvo) => {
    const valores = { decimal: d ? String(+d.toFixed(3)) : '', americano: d ? americano(d) : '', prob: d ? String(+(100 / d).toFixed(2)) : '' };
    for (const [k, inp] of Object.entries(campos)) {
      if (k !== salvo) inp.value = valores[k];
      inp.removeAttribute('aria-invalid');
    }
  };
  const leerCampo = {
    decimal: (v) => leerMomio(v, 'decimal'),
    americano: (v) => leerMomio(v, 'americano'),
    prob: (v) => { const n = numero(v.replace(',', '.').replace('%', '')); return n && n < 100 && n >= 0.1 ? 100 / n : null; },
  };
  for (const [k, inp] of Object.entries(campos)) {
    inp.addEventListener('input', () => {
      const d = leerCampo[k](inp.value);
      escribir(d, k);
      const mal = !d && inp.value.trim() !== '';
      if (mal) inp.setAttribute('aria-invalid', 'true');
      ayuda.textContent = d ? `Si apuestas $100 y aciertas, cobras ${dinero(100 * d)} (ganancia ${dinero(100 * d - 100)}).`
        : mal ? 'Decimal: más de 1. Americano: +100 o más, o -100 o menos. Probabilidad: entre 0.1 y 99.9.' : '';
    });
  }
  main.append(h('h1', null, 'Conversor'),
    h('div', { class: 'conversor' },
      h('div', { class: 'controles' },
        campo('conv-decimal', 'Momio decimal', campos.decimal),
        campo('conv-americano', 'Momio americano', campos.americano),
        campo('conv-prob', 'Probabilidad implícita (%)', campos.prob)),
      ayuda));
  escribir(2.5);
  global.redibujar = null; // muestra los dos formatos a la vez
}

/* ---------- Estado global y navegación ---------- */
function pintarEstado() {
  const e = global.estado;
  $('#banda-demo').hidden = !e?.demo;
  const avisos = $('#avisos');
  avisos.hidden = !e?.avisos?.length;
  avisos.replaceChildren(...(e?.avisos || []).map((a) => h('li', null, a)));
  $('#vigencia').textContent = !e ? '' : [
    e.ultima_actualizacion ? `Actualizado: ${fechaHora(e.ultima_actualizacion)}` : 'Sin actualizar todavía',
    Number.isFinite(e.cuota_restante) ? `consultas restantes: ${e.cuota_restante}` : null,
  ].filter(Boolean).join(' · ');
}
let pedidoEstado = 0;
async function cargarEstado() {
  const n = ++pedidoEstado;
  try {
    const e = await api('/api/estado');
    if (n === pedidoEstado) { global.estado = e; pintarEstado(); }
  } catch (e) {
    if (n === pedidoEstado) mensaje(e.message, true);
  }
}
function mensaje(texto, esError) {
  const m = $('#mensaje');
  m.textContent = texto;
  m.classList.toggle('error', Boolean(esError));
}

function navegar() {
  const hash = location.hash || '#/partidos';
  if (!hash.startsWith('#/')) return; // enlace "saltar al contenido"
  const [seccion, id] = hash.slice(2).split('/');
  const pantallas = { partidos: pantallaPartidos, valor: pantallaValor, arbitraje: pantallaArbitraje, conversor: pantallaConversor };
  global.turno += 1;
  global.redibujar = null;
  const main = $('#contenido');
  main.replaceChildren();
  const activa = seccion === 'partido' ? 'partidos' : pantallas[seccion] ? seccion : 'partidos';
  document.querySelectorAll('.pestanas a').forEach((a) => {
    if (a.dataset.seccion === activa) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  document.title = `${activa[0].toUpperCase()}${activa.slice(1)} · Momios`;
  if (seccion === 'partido' && id) {
    let limpio = id;
    try { limpio = decodeURIComponent(id); } catch { /* id mal formado: el servidor responderá 404 */ }
    pantallaDetalle(main, limpio);
  } else pantallas[activa](main);
  window.scrollTo(0, 0);
}

function marcarFormato() {
  document.querySelectorAll('[data-formato]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.formato === global.formato)));
}

async function iniciar() {
  marcarFormato();
  document.querySelectorAll('[data-formato]').forEach((b) => b.addEventListener('click', () => {
    global.formato = b.dataset.formato;
    guardar('momios.formato', global.formato);
    marcarFormato();
    global.redibujar?.();
  }));
  $('.saltar').addEventListener('click', (e) => { e.preventDefault(); $('#contenido').focus(); });
  const boton = $('#actualizar');
  boton.addEventListener('click', async () => {
    boton.disabled = true;
    boton.setAttribute('aria-busy', 'true');
    mensaje('Actualizando momios…');
    try {
      const r = await publicar('/api/actualizar', {});
      mensaje(`Actualizado: ${r.eventos} partidos, ${r.momios} momios.`);
      await cargarEstado();
      navegar();
    } catch (e) {
      mensaje(e.message, true);
    } finally {
      boton.disabled = false;
      boton.removeAttribute('aria-busy');
    }
  });
  let ancho = window.innerWidth, espera;
  window.addEventListener('resize', () => {
    if (window.innerWidth === ancho) return;
    ancho = window.innerWidth;
    clearTimeout(espera);
    espera = setTimeout(() => global.redibujar?.(), 150);
  });
  window.addEventListener('hashchange', () => { mensaje(''); navegar(); });
  $('#contenido').replaceChildren(cargando());
  await cargarEstado();
  navegar();
}
iniciar();
