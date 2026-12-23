/* base.js: DOM, datos, estado global, almacenamiento, formatos y nombres.
   Todo dato externo entra al DOM como texto; no se usa innerHTML.

   DOM
     h(etiqueta, props|null, ...hijos) -> Element   (props "onclick" etc. = eventos; null/false se omiten)
     s(etiqueta, props|null, ...hijos) -> SVGElement
   Almacenamiento
     leer(clave) -> string|null            guardar(clave, valor) -> void
     CLAVES = {formato, bankroll, umbralAlertas, metodoAlertas}
     bankroll() -> number|null             umbralAlertas() -> fracción (guardado en %, def. estado.ev_minimo)
     metodoAlertas() -> 'sharp'|'poisson'|'ponderado'
   Estado global
     app = {formato:'americano'|'decimal', estado:(GET /api/estado)|null, turno:number}
     METODOS = {sharp,poisson,ponderado: rótulo}
     cargarEstado() -> Promise<void>       alCambiarEstado(fn(estado)) -> void
     cambiarFormato('americano'|'decimal') -> void   (repinta la pantalla actual)
     alRedibujar(fn) -> void               redibujar() -> void   limpiarRedibujos() -> void
     actualizarDatos() -> Promise<resultado>  (POST /api/actualizar, avisa y recarga la ruta; lanza si falla)
     refrescarVivo()   -> Promise<resultado>  (POST /api/vivo, igual)
     mensaje(texto, esError=false) -> void
   Datos
     api(ruta, opciones?) -> Promise<json> (Error con .codigo y mensaje en español)
     publicar(ruta, datos) -> Promise<json>
     cargar(zona, pedir:()=>Promise, pintar(datos)) -> Promise  (cargando/error/reintentar; descarta viejas)
     cargando() -> Element   vacio(texto) -> Element   fallo(error, reintentar) -> Element
   Formatos
     americano(d) -> '+150'                momio(d, formato?=app.formato) -> string ('—' si no hay)
     leerMomio(texto, formato?) -> decimal|null      numero(texto) -> number>0|null
     porcentaje(x, dec=1) -> '10.0%'       formatoEV(x) -> '+10.0%'      dinero(x) -> MXN
     fechaHora(t)  hora(t)  dia(t)  diaHoraCorta(t)   (t = ISO; día local del navegador)
     claveDia(t) -> 'AAAA-MM-DD' local     rotuloDia(t) -> 'Hoy'|'Mañana'|'vie 25 dic'
     cuentaRegresiva(t) -> 'En 45 min'|null (solo si falta menos de 1 h)
   Alertas (campana)
     alertasNuevas() -> Promise<number>   (EV+ sobre el umbral aún no vistos)
     marcarAlertasVistas() -> Promise<void>
   Nombres
     datosCasa(clave) -> casa|undefined    nombreCasa(clave)    urlCasa(clave) -> url https|null
     nombreDeporte(clave)                  grupoDeporte(clave) -> 'futbol'|'americano'|'baloncesto'|'beisbol'|'tenis'|'otro'
     GRUPOS = {grupo: rótulo}
     tieneEmpate(evento) -> bool           enVivo(evento) -> bool
     claveMercado(mercado) -> 'h2h|'       nombreMercado(mercado, linea) -> 'Hándicap -1.5'
     nombreSeleccion(clave, evento?, linea?) -> string   (claves local, empate, visita, mas, menos, si, no;
        para hándicap pasar mercado como 4º argumento: nombreSeleccion('visita', ev, -1.5, 'handicap'))
*/

/* ---------- DOM ---------- */
export function h(etiqueta, props, ...hijos) {
  const el = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...limpiar(hijos));
  return el;
}
export function s(etiqueta, props, ...hijos) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', etiqueta);
  for (const [k, v] of Object.entries(props || {})) {
    if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v);
  }
  el.append(...limpiar(hijos));
  return el;
}
const limpiar = (hijos) => hijos.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false);

/* ---------- Almacenamiento ---------- */
export const CLAVES = {
  formato: 'momios.formato', bankroll: 'momios.bankroll',
  umbralAlertas: 'momios.alertas.umbral', metodoAlertas: 'momios.alertas.metodo',
};
export function leer(clave) { try { return localStorage.getItem(clave); } catch { return null; } }
export function guardar(clave, valor) { try { localStorage.setItem(clave, valor); } catch { /* sin almacenamiento */ } }

export const METODOS = { sharp: 'Línea sharp', poisson: 'Poisson', ponderado: 'Ponderado' };

export const app = {
  formato: leer(CLAVES.formato) === 'decimal' ? 'decimal' : 'americano',
  estado: null,
  turno: 0, // cambia con cada pantalla: descarta respuestas viejas
};

export const bankroll = () => numero(leer(CLAVES.bankroll) ?? '');
export function umbralAlertas() {
  const t = leer(CLAVES.umbralAlertas);
  const n = Number(t);
  return t !== null && t !== '' && Number.isFinite(n) && n >= 0 ? n / 100 : app.estado?.ev_minimo ?? 0;
}
export const metodoAlertas = () => (Object.hasOwn(METODOS, leer(CLAVES.metodoAlertas) ?? '') ? leer(CLAVES.metodoAlertas) : 'sharp');

/* ---------- Repintado y avisos ---------- */
let repintados = [];
export function alRedibujar(fn) { repintados.push(fn); }
export function limpiarRedibujos() { repintados = []; }
export function redibujar() { for (const fn of repintados) fn(); }

export function cambiarFormato(formato) {
  app.formato = formato === 'decimal' ? 'decimal' : 'americano';
  guardar(CLAVES.formato, app.formato);
  redibujar();
}
let borrado;
export function mensaje(texto, esError = false) {
  clearTimeout(borrado);
  if (texto && !esError) borrado = setTimeout(() => mensaje(''), 6000);
  const m = document.querySelector('#mensaje');
  if (!m) return;
  m.textContent = texto;
  m.classList.toggle('error', Boolean(esError));
}

/* ---------- API ---------- */
export async function api(ruta, opciones) {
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
export const publicar = (ruta, datos) =>
  api(ruta, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(datos) });

export const cargando = () => h('p', { class: 'estado', role: 'status' }, 'Cargando…');
export const vacio = (texto) => h('p', { class: 'estado' }, texto);
export const fallo = (e, reintentar) => h('div', { class: 'estado error', role: 'alert' },
  h('p', null, e.message),
  h('button', { type: 'button', class: 'boton', onclick: reintentar }, 'Reintentar'));

// Carga datos dentro de `zona`. Solo gana la petición más reciente de la pantalla actual.
export async function cargar(zona, pedir, pintar) {
  const turno = app.turno;
  const pedido = (zona.pedido = (zona.pedido || 0) + 1);
  const vigente = () => turno === app.turno && pedido === zona.pedido;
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

const oyentesEstado = [];
export function alCambiarEstado(fn) { oyentesEstado.push(fn); }
let pedidoEstado = 0;
export async function cargarEstado() {
  const n = ++pedidoEstado;
  try {
    const e = await api('/api/estado');
    if (n !== pedidoEstado) return;
    app.estado = e;
    for (const fn of oyentesEstado) fn(e);
  } catch (e) {
    if (n === pedidoEstado) mensaje(e.message, true);
  }
}

async function accionDatos(ruta, progreso, texto) {
  mensaje(progreso);
  try {
    const r = await publicar(ruta, {});
    await cargarEstado();
    mensaje(texto(r));
    window.dispatchEvent(new Event('momios:recargar'));
    return r;
  } catch (e) {
    mensaje(e.message, true);
    throw e;
  }
}
export const actualizarDatos = () => accionDatos('/api/actualizar', 'Actualizando momios…',
  (r) => `Actualizado: ${r.eventos} partidos, ${r.momios} momios.`);
export const refrescarVivo = () => accionDatos('/api/vivo', 'Actualizando marcadores…',
  (r) => `Marcadores al día: ${r.vivos} en vivo.`);

/* ---------- Alertas nuevas ---------- */
const VISTAS = 'momios.alertas.vistas';
async function clavesAlertas() {
  const q = new URLSearchParams({ metodo: metodoAlertas(), ev_min: String(umbralAlertas()) });
  const r = await api(`/api/valor?${q}`);
  return r.apuestas.map((a) => [a.evento_id, a.mercado, a.linea, a.seleccion, a.casa].join('|'));
}
export async function alertasNuevas() {
  let vistas = [];
  try { vistas = JSON.parse(leer(VISTAS)) || []; } catch { /* dato dañado: todo es nuevo */ }
  const ya = new Set(vistas);
  return (await clavesAlertas()).filter((c) => !ya.has(c)).length;
}
export async function marcarAlertasVistas() {
  try { guardar(VISTAS, JSON.stringify(await clavesAlertas())); } catch { /* sin datos: se reintenta luego */ }
}

/* ---------- Formatos ---------- */
export function americano(d) {
  const a = d >= 2 ? Math.round((d - 1) * 100) : Math.round(-100 / (d - 1));
  return (a > 0 ? '+' : '') + a;
}
export function momio(d, formato = app.formato) {
  if (!Number.isFinite(d) || d <= 1) return '—';
  return formato === 'decimal' ? d.toFixed(2) : americano(d);
}
// Texto en el formato dado -> decimal, o null si no es válido.
export function leerMomio(texto, formato = app.formato) {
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
export function numero(texto) {
  const n = Number(String(texto).replace(/[$,\s]/g, ''));
  return String(texto).trim() && Number.isFinite(n) && n > 0 ? n : null;
}
export const porcentaje = (x, dec = 1) => (Number.isFinite(x) ? (x * 100).toFixed(dec) + '%' : '—');
export const formatoEV = (x) => (Number.isFinite(x) ? (x > 0 ? '+' : '') + porcentaje(x) : '—');
export const dinero = (x) => (Number.isFinite(x) ? x.toLocaleString('es-MX', { style: 'currency', currency: 'MXN' }) : '—');

const fecha = (t, opciones) => {
  const d = new Date(t);
  return Number.isNaN(d.getTime()) ? '—' : d.toLocaleString('es-MX', opciones);
};
export const fechaHora = (t) => fecha(t, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
export const hora = (t) => fecha(t, { hour: '2-digit', minute: '2-digit' });
export const dia = (t) => fecha(t, { weekday: 'long', day: 'numeric', month: 'long' });
export const diaHoraCorta = (t) => fecha(t, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
export function claveDia(t) {
  const d = new Date(t);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
export function rotuloDia(t) {
  const manana = new Date();
  manana.setDate(manana.getDate() + 1);
  if (claveDia(t) === claveDia(Date.now())) return 'Hoy';
  if (claveDia(t) === claveDia(manana)) return 'Mañana';
  return fecha(t, { weekday: 'short', day: 'numeric', month: 'short' }).replace(/[.,]/g, '');
}
export function cuentaRegresiva(t) {
  const min = Math.ceil((Date.parse(t) - Date.now()) / 60000);
  return min > 0 && min < 60 ? `En ${min} min` : null;
}

/* ---------- Nombres ---------- */
export const datosCasa = (clave) => (app.estado?.casas || []).find((c) => c.clave === clave);
export const nombreCasa = (clave) => datosCasa(clave)?.nombre || clave;
export function urlCasa(clave) {
  const url = datosCasa(clave)?.url;
  return typeof url === 'string' && /^https:\/\//i.test(url) ? url : null;
}
const datosDeporte = (clave) => (app.estado?.deportes || []).find((d) => d.clave === clave);
export const nombreDeporte = (clave) => datosDeporte(clave)?.nombre || clave;
export const GRUPOS = { futbol: 'Fútbol', americano: 'Americano', baloncesto: 'Baloncesto', beisbol: 'Béisbol', tenis: 'Tenis', otro: 'Otros' };
export function grupoDeporte(clave) {
  const grupo = datosDeporte(clave)?.grupo;
  if (grupo) return grupo;
  const prefijos = { soccer: 'futbol', americanfootball: 'americano', basketball: 'baloncesto', baseball: 'beisbol', tennis: 'tenis' };
  return prefijos[String(clave).split('_')[0]] || 'otro';
}
export function tieneEmpate(evento) {
  if (typeof evento?.empate === 'boolean') return evento.empate;
  return datosDeporte(evento?.deporte)?.empate ?? String(evento?.deporte).startsWith('soccer');
}
export const enVivo = (evento) => evento?.estado === 'vivo';

const conSigno = (n) => (Number(n) > 0 ? `+${Number(n)}` : String(Number(n)));
export const claveMercado = (m) => (m ? `${m.mercado}|${m.linea ?? ''}` : '');
export function nombreMercado(mercado, linea) {
  if (mercado === 'h2h') return 'Resultado';
  if (mercado === 'totales') return `Total ${linea ?? ''}`.trim();
  if (mercado === 'ambos') return 'Ambos anotan';
  if (mercado === 'handicap') return linea === null || linea === undefined ? 'Hándicap' : `Hándicap ${conSigno(linea)}`;
  return mercado;
}
export function nombreSeleccion(clave, evento, linea, mercado) {
  if (clave === 'local' || clave === 'visita') {
    const nombre = evento?.[clave] || (clave === 'local' ? 'Local' : 'Visita');
    if (mercado !== 'handicap' || linea === null || linea === undefined) return nombre;
    return `${nombre} ${conSigno(clave === 'local' ? linea : -linea)}`;
  }
  if (clave === 'empate') return 'Empate';
  if (clave === 'si') return 'Sí';
  if (clave === 'no') return 'No';
  return `${clave === 'mas' ? 'Más de' : 'Menos de'} ${linea ?? ''}`.trim();
}
