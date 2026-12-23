// Rendimiento: cómo les ha ido a las apuestas que la app marcó. Primero el veredicto, luego cifras y detalle.
import {
  h, api, cargar, vacio, momio, porcentaje, formatoEV, nombreMercado, nombreSeleccion,
  rotuloDia, hora, diaHoraCorta, metodoAlertas, METODOS, nombreCasa,
} from '../base.js';
import { encabezadoPantalla, segmentos, pildoras, tarjeta, tituloSeccion, escudo, icono, botonComparar } from '../componentes.js';

const POR_PAGINA = 20;
const vista = { metodo: null, lista: 'todas', visibles: POR_PAGINA };

const NIVELES = {
  insuficiente: { icono: 'info', titulo: 'Todavía no se puede saber' },
  favorable: { icono: 'check', titulo: 'Buena señal' },
  neutral: { icono: 'balanza', titulo: 'Sin señal clara' },
  desfavorable: { icono: 'alerta', titulo: 'Mala señal' },
};
const RESULTADOS = {
  ganado: ['Ganada', 'check', 'bien'],
  medio_ganado: ['Media ganada', 'check', 'bien'],
  devuelto: ['Devuelta', 'balanza', 'igual'],
  medio_perdido: ['Media perdida', 'cerrar', 'mal'],
  perdido: ['Perdida', 'cerrar', 'mal'],
};
const PENDIENTE = ['Pendiente', 'info', 'igual'];
const MUESTRA_MINIMA = 50; // misma regla que el veredicto

const unidades = (x) => (Number.isFinite(x) ? `${x > 0 ? '+' : ''}${x.toFixed(2)} u` : '—');
const cuantos = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

function veredicto(v) {
  const nivel = Object.hasOwn(NIVELES, v.nivel) ? v.nivel : 'insuficiente';
  return h('section', { class: `tarjeta rd-veredicto rd-${nivel}`, 'aria-labelledby': 'rd-titulo-veredicto' },
    icono(NIVELES[nivel].icono),
    h('div', null,
      h('h2', { id: 'rd-titulo-veredicto' }, NIVELES[nivel].titulo),
      h('p', null, v.texto)));
}

// Qué falta encender para que aparezcan datos.
function faltantes(r, demo) {
  if (demo) return [];
  const avisos = [];
  if (!r.picks) {
    avisos.push('Todavía no hay apuestas registradas con este método. Se anotan solas cuando una actualización de momios encuentra valor.',
      'Para saber después si fueron buenas, activa CIERRE_AUTO=1 (momio de cierre) y RESULTADOS_AUTO=1 (marcadores) en el archivo .env y reinicia la app.');
    return avisos;
  }
  if (!r.con_cierre) avisos.push('Aún no hay momios de cierre, así que no hay CLV. Activa CIERRE_AUTO=1 en el archivo .env (gasta cuota) y deja la app abierta.');
  if (!r.liquidados) avisos.push('Aún no hay resultados. Activa RESULTADOS_AUTO=1 en el archivo .env (gasta cuota); mientras no haya marcador, la apuesta queda pendiente.');
  return avisos;
}

function cifra(rotulo, valor, nota) {
  return h('div', { class: 'tarjeta rd-cifra' }, h('dt', null, rotulo), h('dd', { class: 'rd-valor' }, valor), h('dd', { class: 'tenue' }, nota));
}

function cifras(r) {
  const chica = r.partidos_liquidados < MUESTRA_MINIMA;
  const poca = chica && r.liquidados ? 'Muestra chica: no prueba nada.' : null;
  return h('dl', { class: 'rd-cifras' },
    cifra('CLV promedio', formatoEV(r.clv_promedio),
      r.con_cierre
        ? [`Mejor que el cierre en ${porcentaje(r.clv_positivos, 0)} de ${cuantos(r.con_cierre, 'apuesta', 'apuestas')}.`]
        : 'Sin momio de cierre todavía.'),
    cifra('Apuestas anotadas', String(r.picks),
      `En ${cuantos(r.partidos, 'partido', 'partidos')}. ${r.liquidados} resueltas (${cuantos(r.partidos_liquidados, 'partido', 'partidos')}), ${cuantos(r.pendientes, 'pendiente', 'pendientes')}.`),
    cifra('Unidades', unidades(r.unidades),
      [r.liquidados ? `${cuantos(r.ganados, 'ganada', 'ganadas')}, ${cuantos(r.perdidos, 'perdida', 'perdidas')}, ${cuantos(r.devueltos, 'devuelta', 'devueltas')}.` : 'Sin resultados todavía.', ' 1 u = una apuesta del mismo tamaño siempre.']),
    cifra('ROI', formatoEV(r.roi),
      r.liquidados ? [`Lo ganado o perdido por cada apuesta. `, poca && h('strong', { class: 'rd-poca' }, poca)] : 'Sin resultados todavía.'),
    cifra('EV esperado', formatoEV(r.ev_promedio),
      r.liquidados ? 'Lo que se esperaba ganar en esas mismas apuestas; compáralo con el ROI.' : 'Sin resultados todavía.'));
}

// Barras pareadas: probabilidad estimada contra porcentaje de aciertos, por tramo.
function calibracion(tramos) {
  if (!tramos.length) return vacio('Todavía no hay apuestas resueltas para comparar lo estimado con lo que pasó.');
  const barra = (clase, rotulo, v) => h('div', { class: 'rd-barra' },
    h('span', { class: 'rd-rotulo' }, rotulo),
    h('span', { class: 'rd-riel', 'aria-hidden': 'true' },
      h('span', { class: `rd-relleno ${clase}`, style: `width:${Math.max(0, Math.min(1, v)) * 100}%` })),
    h('strong', null, porcentaje(v, 0)));
  return h('div', { class: 'tarjeta' },
    h('ul', { class: 'rd-tramos' }, tramos.map((t) => h('li', null,
      h('p', null, h('strong', null, `Estimamos ${Math.round(t.desde * 100)}–${Math.round(t.hasta * 100)}%`),
        h('span', { class: 'tenue' }, ` · ${cuantos(t.n, 'apuesta', 'apuestas')}${t.n < 20 ? ', muy pocas' : ''}`)),
      barra('rd-estimado', 'Estimado', t.p_media),
      barra('rd-real', 'Real', t.acierto)))),
    h('p', { class: 'tenue' }, 'Si el método calcula bien, las dos barras se parecen. Con pocas apuestas la diferencia puede ser pura suerte. No cuenta devoluciones ni medios resultados.'));
}

function apuesta(p) {
  const [texto, ic, tono] = RESULTADOS[p.resultado] || PENDIENTE;
  const seleccion = p.seleccion_nombre || nombreSeleccion(p.seleccion, p, p.linea, p.mercado);
  const porJugar = !p.resultado && Date.parse(p.inicio) > Date.now();
  return h('li', { class: 'tarjeta rd-apuesta', tabindex: '-1' },
    h('div', { class: 'rd-cabeza' },
      h('h3', null,
        h('span', null, escudo(p.local, { tam: 22, url: p.escudos?.local }), p.local),
        h('span', null, escudo(p.visita, { tam: 22, url: p.escudos?.visita }), p.visita)),
      h('span', { class: `rd-resultado rd-${tono}` }, icono(ic), texto)),
    h('p', { class: 'tenue' }, `${p.liga} · ${rotuloDia(p.inicio)} ${hora(p.inicio)}`),
    h('p', null, `${nombreMercado(p.mercado, p.linea)}: `, h('strong', null, seleccion),
      ` · ${nombreCasa(p.casa)} @ `, h('strong', null, momio(p.decimal))),
    h('dl', { class: 'rd-datos' },
      h('div', null, h('dt', null, 'CLV'), h('dd', null, p.clv === null ? 'Sin cierre' : formatoEV(p.clv))),
      h('div', null, h('dt', null, 'EV al anotar'), h('dd', null, formatoEV(p.ev))),
      h('div', null, h('dt', null, 'Ganancia'), h('dd', null, unidades(p.ganancia)))),
    h('p', { class: 'tenue' }, `Anotada ${diaHoraCorta(p.registrado)}`),
    porJugar ? botonComparar(p.evento_id) : null);
}

function listaApuestas(picks, total) {
  const zona = h('div');
  const pintar = () => {
    const lista = picks.filter((p) => vista.lista === 'todas' || (vista.lista === 'pendientes') === !p.resultado);
    if (!lista.length) {
      zona.replaceChildren(vacio(vista.lista === 'pendientes' ? 'No hay apuestas pendientes.' : 'No hay apuestas resueltas todavía.'));
      return;
    }
    const ul = h('ul', { class: 'rd-lista' }, lista.slice(0, vista.visibles).map(apuesta));
    zona.replaceChildren(...[ul, lista.length > vista.visibles ? h('button', { type: 'button', class: 'boton secundario rd-mas', onclick: () => {
      const primera = vista.visibles;
      vista.visibles += POR_PAGINA;
      pintar();
      zona.querySelectorAll('.rd-apuesta')[primera]?.focus();
    } }, 'Ver más') : null].filter(Boolean));
  };
  pintar();
  return h('div', null,
    pildoras({ etiqueta: 'Mostrar apuestas', actual: vista.lista,
      opciones: [['todas', 'Todas'], ['resueltas', 'Resueltas'], ['pendientes', 'Pendientes']].map(([valor, texto]) => ({ valor, texto })),
      alElegir: (v) => { vista.lista = v; vista.visibles = POR_PAGINA; pintar(); } }),
    total > picks.length ? h('p', { class: 'tenue' }, `Se listan las ${picks.length} más recientes de ${total}.`) : null,
    zona);
}

export async function pantalla({ raiz, alRedibujar }) {
  const pedido = new URLSearchParams(location.hash.split('?')[1] || '').get('metodo');
  if (Object.hasOwn(METODOS, pedido ?? '')) {
    vista.metodo = pedido;
    history.replaceState(history.state, '', '#/rendimiento'); // que no pise la elección al repintar
  }
  vista.visibles = POR_PAGINA;
  const metodo = () => vista.metodo ?? metodoAlertas();
  const zona = h('div');
  let datos = null;

  const pintar = () => {
    if (!datos) return;
    const { resumen: r } = datos;
    const avisos = faltantes(r, datos.demo);
    zona.replaceChildren(...[
      datos.demo ? h('p', { class: 'rd-demo', role: 'note' }, 'Historial ficticio de demostración: no dice nada sobre apuestas reales.') : null,
      veredicto(datos.veredicto),
      avisos.length ? h('div', { class: 'tarjeta rd-faltan' }, avisos.map((a) => h('p', null, a))) : null,
      ...(r.picks ? [
        tituloSeccion('Las cifras'),
        h('p', { class: 'tenue' }, h('strong', null, 'CLV: '), 'si tu momio fue mejor que el precio justo al cierre. Es la señal más útil; ganar o perder pocas veces es casi suerte.'),
        cifras(r),
        tituloSeccion('¿Acertamos las probabilidades?'),
        calibracion(datos.calibracion),
        tituloSeccion('Apuestas anotadas'),
        listaApuestas(datos.picks, r.picks),
      ] : []),
    ].filter(Boolean));
  };
  const pedir = () => {
    datos = null;
    cargar(zona, () => api(`/api/rendimiento?metodo=${metodo()}`), (d) => { datos = d; pintar(); });
  };

  raiz.append(encabezadoPantalla('Rendimiento', { volver: '#/valor' }),
    h('p', null, '¿Han sido buenas las apuestas que marcó la app? Se anotan la primera vez que aparecen y no se borran.'),
    h('div', { class: 'controles' },
      segmentos('Método', Object.entries(METODOS), metodo(), (v) => { vista.metodo = v; vista.visibles = POR_PAGINA; pedir(); })),
    zona);
  alRedibujar(pintar);
  pedir();
}
