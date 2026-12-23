// Rutas, navegación, banda demo y avisos.
import {
  h, app, cargando, cargarEstado, alCambiarEstado, alRedibujar, limpiarRedibujos, redibujar,
  mensaje, fechaHora, fallo, marcarAlertasVistas,
} from './js/base.js';
import { icono, marca, encabezadoPantalla } from './js/componentes.js';
import { pantalla as partidos } from './js/pantallas/partidos.js';
import { pantalla as comparador } from './js/pantallas/comparador.js';
import { pantalla as valor } from './js/pantallas/valor.js';
import { pantalla as estadisticas } from './js/pantallas/estadisticas.js';
import { pantalla as rendimiento } from './js/pantallas/rendimiento.js';
import { pantalla as perfil } from './js/pantallas/perfil.js';
import { pantalla as arbitraje } from './js/pantallas/arbitraje.js';
import { pantalla as conversor } from './js/pantallas/conversor.js';

const $ = (sel) => document.querySelector(sel);

const PANTALLAS = {
  partidos: { fn: partidos, titulo: 'Partidos', seccion: 'partidos' },
  comparador: { fn: comparador, titulo: 'Comparador', seccion: 'comparador' },
  valor: { fn: valor, titulo: 'Value Bets', seccion: 'valor' },
  estadisticas: { fn: estadisticas, titulo: 'Estadísticas', seccion: 'estadisticas' },
  perfil: { fn: perfil, titulo: 'Mi Perfil', seccion: 'perfil' },
  arbitraje: { fn: arbitraje, titulo: 'Arbitraje', seccion: 'perfil' },
  conversor: { fn: conversor, titulo: 'Conversor', seccion: 'perfil' },
  rendimiento: { fn: rendimiento, titulo: 'Rendimiento', seccion: 'valor' },
};
const PESTANAS = ['partidos', 'comparador', 'valor', 'estadisticas', 'perfil'];

function pintarEstado(e) {
  $('#banda-demo').hidden = !e?.demo;
  const avisos = $('#avisos');
  avisos.hidden = !e?.avisos?.length;
  avisos.replaceChildren(...(e?.avisos || []).map((a) => h('li', null, a)));
  $('#vigencia').textContent = !e ? '' : [
    e.ultima_actualizacion ? `Actualizado: ${fechaHora(e.ultima_actualizacion)}` : 'Sin actualizar todavía',
    Number.isFinite(e.cuota_restante) ? `consultas restantes: ${e.cuota_restante}` : null,
  ].filter(Boolean).join(' · ');
}

// Posición de cada entrada del historial, para recuperarla con Atrás y «Volver».
const posiciones = new Map();
let actual = null;

function entrada() {
  const n = history.state?.n;
  if (Number.isInteger(n)) return { n, nueva: false };
  const siguiente = actual === null ? 0 : actual + 1;
  history.replaceState({ n: siguiente }, '');
  return { n: siguiente, nueva: true };
}

// Resuelve cuando la pantalla terminó de cargar sus datos.
const pintada = (raiz, vigente) => new Promise((listo) => {
  const limite = Date.now() + 10000;
  const mirar = () => {
    if (!vigente() || !raiz.querySelector('[aria-busy]') || Date.now() > limite) listo();
    else setTimeout(mirar, 30);
  };
  mirar();
});

async function navegar({ conservar = false } = {}) {
  const hash = location.hash || '#/partidos';
  if (!hash.startsWith('#/')) return; // enlace "saltar al contenido"
  let [nombre, id] = hash.slice(2).split('?')[0].split('/');
  if (nombre === 'partido') { // ruta anterior
    location.replace(id ? `#/comparador/${id}` : '#/comparador');
    return;
  }
  if (!Object.hasOwn(PANTALLAS, nombre)) { nombre = 'partidos'; id = undefined; }
  if (id) {
    try { id = decodeURIComponent(id); } catch { /* id mal formado: el servidor responderá 404 */ }
  }
  const { fn, titulo, seccion } = PANTALLAS[nombre];
  const primera = actual === null;
  const contenido = $('#contenido');
  let y = 0, foco = null;
  if (conservar) {
    y = window.scrollY;
    const el = contenido.contains(document.activeElement) ? document.activeElement : null;
    foco = el?.dataset.k ? `[data-k="${CSS.escape(el.dataset.k)}"]` : el?.id ? `#${CSS.escape(el.id)}` : null;
    contenido.style.minHeight = `${contenido.offsetHeight}px`;
  } else {
    const { n, nueva } = entrada();
    if (!nueva) y = posiciones.get(n) ?? 0;
    actual = n;
  }
  const turno = ++app.turno;
  const vigente = () => turno === app.turno;
  limpiarRedibujos();
  // Cada pantalla pinta en su propio contenedor: lo que llegue tarde queda fuera del documento.
  const raiz = h('div', { class: `pantalla pantalla-${nombre}` });
  contenido.replaceChildren(raiz);
  $('#credito').hidden = true;
  document.querySelectorAll('.navegacion [data-seccion]').forEach((a) => {
    if (a.dataset.seccion === seccion) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  document.title = `${titulo} · OddsPulse`;
  if (!conservar) window.scrollTo(0, 0);
  const enfocarTitulo = () => {
    const t = raiz.querySelector('h1');
    if (!t) return;
    t.tabIndex = -1;
    t.focus({ preventScroll: true });
  };
  try {
    // Sin estado no se sabe si los datos son de demostración: no se muestra ninguno.
    if (!app.estado && nombre !== 'conversor') {
      raiz.append(cargando());
      await cargarEstado();
      if (!vigente()) return;
      if (app.estado) {
        mensaje('');
        raiz.replaceChildren();
      } else if (nombre === 'perfil') {
        raiz.replaceChildren();
      } else {
        mensaje('');
        raiz.replaceChildren(encabezadoPantalla(titulo), fallo(
          new Error('No se pudo leer el estado del servidor, así que no se muestran partidos ni momios.'), () => navegar()));
        if (!primera) enfocarTitulo();
        return;
      }
    } else if (!app.estado) cargarEstado();
    if (nombre === 'valor') marcarAlertasVistas();
    await fn({ raiz, id: id || null, vigente, alRedibujar: (f) => { if (vigente()) alRedibujar(f); } });
    if (!vigente()) return;
    if (!primera && !conservar) enfocarTitulo();
    await pintada(raiz, vigente);
    if (!vigente()) return;
    contenido.style.minHeight = '';
    if (y) window.scrollTo(0, y);
    if (conservar) {
      const el = foco && raiz.querySelector(foco);
      if (el) el.focus({ preventScroll: true });
      else enfocarTitulo();
    }
  } catch (e) {
    console.error(e);
    if (vigente()) raiz.replaceChildren(fallo(new Error('No se pudo mostrar esta pantalla.'), () => navegar()));
  }
}

function iniciar() {
  history.scrollRestoration = 'manual';
  const nav = $('.navegacion');
  nav.prepend(marca());
  nav.querySelector('ul').replaceChildren(...PESTANAS.map((n) => h('li', null,
    h('a', { href: `#/${n}`, 'data-seccion': n }, icono(n), h('span', null, PANTALLAS[n].titulo)))));
  $('.saltar').addEventListener('click', (e) => { e.preventDefault(); $('#contenido').focus(); });
  // «Volver» deshace la navegación interna; si se entró directo, sigue su enlace.
  document.addEventListener('click', (e) => {
    if (!e.target.closest('a[data-volver]') || e.ctrlKey || e.metaKey || e.shiftKey || !(history.state?.n > 0)) return;
    e.preventDefault();
    history.back();
  });
  let ancho = window.innerWidth, espera;
  window.addEventListener('resize', () => {
    if (window.innerWidth === ancho) return;
    ancho = window.innerWidth;
    clearTimeout(espera);
    espera = setTimeout(redibujar, 150);
  });
  window.addEventListener('hashchange', () => {
    if (actual !== null && location.hash.startsWith('#/')) posiciones.set(actual, window.scrollY);
    mensaje('');
    navegar();
  });
  window.addEventListener('momios:recargar', () => navegar({ conservar: true }));
  alCambiarEstado(pintarEstado);
  $('#contenido').replaceChildren(cargando());
  navegar();
}
iniciar();
