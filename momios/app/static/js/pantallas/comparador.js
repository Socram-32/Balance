// Comparador de momios: aviso de valor, mercados, tabla por casa y captura manual.
import {
  h, app, api, publicar, cargar, cargarEstado, vacio, momio, leerMomio, porcentaje, formatoEV, dinero, hora,
  METODOS, nombreCasa, nombreMercado, nombreSeleccion, claveMercado, tieneEmpate, enVivo,
} from '../base.js';
import {
  encabezadoPantalla, encabezadoPartido, selectorPartido, segmentos, pildoras, campo, enlaceCasa, botonApostar,
  icono,
} from '../componentes.js';
import { bloqueMovimiento } from '../grafica.js';

// Lo elegido en cada partido se conserva al volver atrás.
const elegido = new Map();
const nombreDe = (x, ev, m) => x.nombre || nombreSeleccion(x.clave, ev, m.linea, m.mercado);
const COLUMNA = { local: 'Local (1)', empate: 'Empate (X)', visita: 'Visita (2)' };
const pestana = (m) => (m.mercado === 'h2h' ? (m.selecciones.some((x) => x.clave === 'empate') ? 'Ganador (1X2)' : 'Ganador') : nombreMercado(m.mercado, m.linea));

// La apuesta con más EV de todo el partido según el método, o null.
function mejorValor(mercados, ev, metodo) {
  const minimo = app.estado?.ev_minimo ?? 0;
  let mejor = null;
  mercados.forEach((m, indice) => m.casas.forEach((c) => m.selecciones.forEach((x) => {
    const q = c.momios[x.clave];
    const valor = q?.[`ev_${metodo}`];
    if (!(valor > 0 && valor >= minimo) || (mejor && mejor.valor >= valor)) return;
    mejor = { valor, indice, casa: c.casa, decimal: q.decimal, justo: x[`p_${metodo}`] > 0 ? 1 / x[`p_${metodo}`] : null, nombre: nombreDe(x, ev, m), mercado: m };
  })));
  return mejor;
}

function tablaMercado(m, ev, metodo) {
  const sels = m.selecciones;
  const mejores = Object.fromEntries(sels.map((x) => [x.clave, Math.max(...m.casas.map((c) => c.momios[x.clave]?.decimal || 0))]));
  const maximoEV = (c) => Math.max(-1e9, ...Object.values(c.momios).map((q) => q[`ev_${metodo}`]).filter(Number.isFinite));
  const casas = [...m.casas].sort((a, b) => maximoEV(b) - maximoEV(a));
  const filaProb = (rotulo, campoP) => (sels.some((x) => Number.isFinite(x[campoP]))
    ? h('tr', null, h('th', { scope: 'row' }, rotulo), sels.map((x) => h('td', null, porcentaje(x[campoP])))) : null);
  return h('div', { class: 'tarjeta momios-caja' },
    h('table', { class: 'momios-tabla' },
      h('caption', { class: 'oculto' }, `Momios por casa: ${nombreMercado(m.mercado, m.linea)}`),
      h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Casa'),
        sels.map((x) => h('th', { scope: 'col' }, m.mercado === 'h2h' ? COLUMNA[x.clave] : nombreDe(x, ev, m))))),
      h('tbody', null, casas.map((c) => h('tr', { class: maximoEV(c) > 0 ? 'con-valor' : null },
        h('th', { scope: 'row' }, h('span', { class: 'casa-nombre' }, enlaceCasa(c.casa)),
          h('span', { class: 'sub' }, [
            c.casa === app.estado?.casa_sharp ? 'referencia' : null,
            c.manual ? 'manual' : null,
            Number.isFinite(c.vig) ? `comisión ${porcentaje(c.vig)}` : 'incompleta',
          ].filter(Boolean).join(' · ')),
          h('span', { class: 'sub' }, `visto ${hora(c.visto)}`)),
        sels.map((x) => {
          const q = c.momios[x.clave];
          if (!q) return h('td', null, h('span', { class: 'caja sin' }, '—', h('span', { class: 'oculto' }, ' sin momio')));
          const esMejor = q.decimal === mejores[x.clave];
          const valor = q[`ev_${metodo}`];
          const cambio = q.cambio === 'sube' || q.cambio === 'baja' ? q.cambio : null;
          return h('td', null,
            h('span', { class: esMejor ? 'caja mejor' : 'caja' },
              h('span', { class: 'precio' }, momio(q.decimal),
                cambio ? icono(cambio, { clase: cambio, etiqueta: cambio === 'sube' ? 'subió' : 'bajó' }) : null),
              esMejor ? h('span', { class: 'mejor-marca' }, 'mejor') : null),
            Number.isFinite(valor) ? h('span', { class: valor > 0 ? 'ev-celda positivo' : 'ev-celda' }, `EV ${formatoEV(valor)}`) : null);
        })))),
      h('tfoot', null, filaProb('Prob. justa (sharp)', 'p_sharp'), filaProb('Poisson (orientativo)', 'p_poisson'), filaProb('Ponderado (orientativo)', 'p_ponderado'))));
}

function tarjetaArbitraje(m, ev) {
  const a = m.arbitraje;
  if (!a) return null;
  return h('div', { class: 'tarjeta arbitraje' },
    h('p', null, h('span', { class: 'insignia-ev' }, `Arbitraje ${porcentaje(a.ganancia, 2)}`), ' ',
      h('span', { class: 'tenue' }, `Repartiendo ${dinero(1000)}:`)),
    h('ul', null, a.piernas.map((p) => h('li', null,
      h('span', null, `${nombreSeleccion(p.seleccion, ev, m.linea, m.mercado)} · `, enlaceCasa(p.casa), ` @ ${momio(p.decimal)}`),
      h('strong', null, dinero(1000 * p.reparto))))),
    h('a', { href: '#/arbitraje' }, 'Calcular con otro monto'));
}

export async function pantalla({ raiz, id, vigente, alRedibujar }) {
  if (!id) {
    raiz.append(encabezadoPantalla('Comparador de momios'), selectorPartido('#/comparador'));
    return;
  }
  const zona = h('div');
  raiz.append(encabezadoPantalla('Comparador de momios', { volver: '#/partidos' }), zona);
  if (!elegido.has(id)) elegido.set(id, { mercado: 0, clave: '', metodo: 'sharp', capturaAbierta: false, graficaAbierta: false, altoGrafica: 0 });
  const sel = elegido.get(id);
  const captura = { casa: '', mercado: 'h2h', linea: null, valores: {}, formato: app.formato, mensaje: '', esError: false, enviando: false };
  let pintarActual = () => {};
  alRedibujar(() => pintarActual());

  const armar = (datos) => {
    const ev = datos.evento;
    const mercados = datos.mercados;
    sel.mercado = Math.max(0, mercados.findIndex((m) => claveMercado(m) === sel.clave));
    document.title = `${ev.local} vs ${ev.visita} · OddsPulse`;
    const estadisticas = h('a', { class: 'boton secundario ancho-boton', href: `#/estadisticas/${encodeURIComponent(ev.id)}` },
      icono('estadisticas'), 'Ver estadísticas del partido');
    if (enVivo(ev)) { // iniciado: sin EV ni momios (los precios son previos al partido)
      zona.replaceChildren(encabezadoPartido(ev, { nivel: 'h2' }), vacio('El partido ya empezó: no se muestran momios ni EV.'), estadisticas);
      pintarActual = () => {};
      return;
    }
    const aviso = h('div');
    const tabla = h('div');
    const barra = h('div');

    /* Gráfica: se pide solo al abrirla */
    let movimiento = null;
    const zonaGrafica = h('div', { style: `min-height:${sel.altoGrafica}px` });
    const abrirGrafica = () => {
      if (!movimiento) {
        movimiento = bloqueMovimiento(ev, mercados);
        if (sel.mercado) movimiento.elegirMercado(sel.mercado);
        zonaGrafica.replaceChildren(movimiento.el);
      }
      movimiento.pintar();
    };
    const grafica = h('details', { class: 'plegable tarjeta', open: sel.graficaAbierta, ontoggle: () => {
      sel.graficaAbierta = grafica.open;
      if (grafica.open) abrirGrafica();
    } }, h('summary', null, 'Movimiento de línea', icono('chevron')), zonaGrafica);

    const elegirMercado = (i) => {
      sel.mercado = i;
      sel.clave = claveMercado(mercados[i]);
      pintarMercado();
      movimiento?.elegirMercado(i);
    };
    const pintarAviso = () => {
      const v = mejorValor(mercados, ev, sel.metodo);
      if (!v) { aviso.replaceChildren(); return; }
      aviso.replaceChildren(h('div', { class: 'aviso-valor' }, icono('rayo'),
        h('div', null,
          h('strong', null, `Apuesta de valor · EV ${formatoEV(v.valor)}`),
          h('span', null, `${nombreCasa(v.casa)} paga ${momio(v.decimal)}${v.justo ? `; precio justo ${momio(v.justo)}` : ''}`),
          h('span', { class: 'tenue' }, `${v.nombre} · ${nombreMercado(v.mercado.mercado, v.mercado.linea)} · ${sel.metodo === 'sharp' ? 'según la línea sharp' : `modelo ${METODOS[sel.metodo]}, orientativo`}`),
          h('span', { class: 'aviso-acciones' },
            v.indice !== sel.mercado ? h('button', { type: 'button', class: 'boton secundario', onclick: () => elegirMercado(v.indice) }, 'Ver mercado') : null,
            botonApostar(v.casa)))));
    };
    const pintarMercado = () => {
      const m = mercados[sel.mercado];
      pintarAviso();
      const x = barra.firstChild?.scrollLeft;
      const enfocada = barra.contains(document.activeElement);
      barra.replaceChildren(...(mercados.length ? [pildoras({ etiqueta: 'Mercado',
        opciones: mercados.map((mm, i) => ({ valor: i, texto: pestana(mm) })), actual: sel.mercado, alElegir: elegirMercado })] : []));
      if (x !== undefined && barra.firstChild) barra.firstChild.scrollLeft = x;
      if (enfocada) barra.querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
      if (!m) { tabla.replaceChildren(vacio('Este partido no tiene momios vigentes.')); return; }
      tabla.replaceChildren(...[tablaMercado(m, ev, sel.metodo),
        h('p', { class: 'tenue' }, 'En verde, el mejor precio de cada columna. La flecha marca el último cambio. Los modelos son orientativos.'),
        tarjetaArbitraje(m, ev)].filter(Boolean));
    };

    /* Captura manual */
    const h2h = mercados.find((m) => claveMercado(m) === 'h2h|');
    const conEmpate = h2h ? h2h.selecciones.some((x) => x.clave === 'empate') : tieneEmpate(ev);
    const funciones = app.estado?.funciones || {};
    const tipos = [['h2h', 'Resultado'], ['totales', 'Totales (más/menos)'],
      funciones.ambos && String(ev.deporte).startsWith('soccer') ? ['ambos', 'Ambos anotan'] : null,
      funciones.handicap ? ['handicap', 'Hándicap'] : null].filter(Boolean);
    const lineaInicial = (tipo) => String(mercados.find((m) => m.mercado === tipo)?.linea ?? (tipo === 'handicap' ? -1.5 : 2.5));
    captura.linea ??= lineaInicial(captura.mercado);
    const zonaCaptura = h('div');

    const pintarCaptura = () => {
      // Si cambió el formato, se convierte lo ya escrito.
      if (captura.formato !== app.formato) {
        for (const [k, v] of Object.entries(captura.valores)) {
          const d = leerMomio(v, captura.formato);
          // Lo que no era válido se borra: en el otro formato significaría otro precio.
          captura.valores[k] = d ? momio(d) : '';
        }
        captura.formato = app.formato;
      }
      const claves = { h2h: conEmpate ? ['local', 'empate', 'visita'] : ['local', 'visita'], totales: ['mas', 'menos'], ambos: ['si', 'no'], handicap: ['local', 'visita'] }[captura.mercado];
      const conLinea = captura.mercado === 'totales' || captura.mercado === 'handicap';
      const rotuloHandicap = (k) => {
        const n = Number(captura.linea);
        return nombreSeleccion(k, ev, String(captura.linea).trim() !== '' && Number.isFinite(n) ? n : null, 'handicap');
      };
      const ejemplo = app.formato === 'decimal' ? '2.10' : '+110';
      const estado = h('p', { class: captura.esError ? 'error-texto' : '', role: 'status' }, captura.mensaje);
      const casa = h('input', { type: 'text', maxlength: '40', list: 'casas-locales', required: true, value: captura.casa,
        autocomplete: 'off', oninput: () => { captura.casa = casa.value; } });
      const tipo = h('select', { onchange: () => { captura.mercado = tipo.value; captura.linea = lineaInicial(tipo.value); captura.valores = {}; captura.mensaje = ''; pintarCaptura(); zonaCaptura.querySelector('#captura-mercado').focus(); } },
        tipos.map(([v, t]) => h('option', { value: v }, t)));
      tipo.value = captura.mercado;
      const linea = h('input', { type: 'number', step: '0.25', min: captura.mercado === 'totales' ? '0.25' : null, required: true, value: captura.linea,
        oninput: () => {
          captura.linea = linea.value;
          if (captura.mercado !== 'handicap') return;
          for (const k of claves) zonaCaptura.querySelector(`label[for="captura-${k}"]`).textContent = rotuloHandicap(k);
        } });
      const entradas = claves.map((k) => {
        const inp = h('input', { class: 'momio', type: 'text', placeholder: ejemplo, autocomplete: 'off', 'data-clave': k,
          inputmode: app.formato === 'decimal' ? 'decimal' : 'text', value: captura.valores[k] || '',
          oninput: () => { captura.valores[k] = inp.value; inp.removeAttribute('aria-invalid'); } });
        const rotulo = captura.mercado === 'totales' ? (k === 'mas' ? 'Más' : 'Menos')
          : captura.mercado === 'handicap' ? rotuloHandicap(k)
            : nombreSeleccion(k, ev);
        return campo(`captura-${k}`, rotulo, inp);
      });
      const boton = h('button', { type: 'submit', id: 'captura-guardar', class: 'boton', 'aria-disabled': captura.enviando ? 'true' : null }, captura.enviando ? 'Guardando…' : 'Guardar momios');
      const fallar = (texto) => { captura.mensaje = texto; captura.esError = true; estado.className = 'error-texto'; estado.textContent = texto; };
      const form = h('form', { class: 'captura', novalidate: true, onsubmit: async (e) => {
        e.preventDefault();
        if (captura.enviando) return;
        if (!captura.casa.trim()) return fallar('Escribe el nombre de la casa.');
        const momios = {};
        for (const k of claves) {
          const v = (captura.valores[k] || '').trim();
          if (!v) continue;
          const d = leerMomio(v);
          if (!d) {
            form.querySelector(`[data-clave="${k}"]`).setAttribute('aria-invalid', 'true');
            return fallar(app.formato === 'decimal'
              ? 'En decimal el momio va de más de 1 hasta 1000, por ejemplo 2.10.'
              : 'En americano usa +100 o más, o -100 o menos, por ejemplo +110 o -120.');
          }
          momios[k] = d;
        }
        if (!Object.keys(momios).length) return fallar('Escribe al menos un momio.');
        const valorLinea = conLinea ? Number(captura.linea) : null;
        if (conLinea && (String(captura.linea).trim() === '' || !Number.isFinite(valorLinea) || (captura.mercado === 'totales' && valorLinea <= 0))) {
          return fallar('Escribe una línea válida, por ejemplo 2.5.');
        }
        if (conLinea && !Number.isInteger(valorLinea * 4)) return fallar('La línea va en pasos de 0.25, por ejemplo 2.25 o 2.5.');
        const enfocado = document.activeElement?.id || 'captura-guardar';
        captura.enviando = true; boton.setAttribute('aria-disabled', 'true'); captura.mensaje = ''; estado.textContent = '';
        try {
          const r = await publicar('/api/momios', { evento_id: ev.id, casa: captura.casa.trim(), mercado: captura.mercado, linea: valorLinea, momios });
          if (!vigente()) return;
          captura.mensaje = `Listo: ${r.guardados} ${r.guardados === 1 ? 'momio guardado' : 'momios guardados'}.`;
          captura.esError = false; captura.valores = {}; captura.enviando = false;
          await cargarEstado(); // la casa nueva aparece en la lista de casas
          if (vigente()) await refrescar(enfocado);
        } catch (err) {
          if (!vigente()) return;
          captura.enviando = false; captura.mensaje = err.message; captura.esError = true;
          pintarCaptura();
          zonaCaptura.querySelector(`#${enfocado}`)?.focus({ preventScroll: true });
        }
      } },
        h('p', { class: 'tenue' }, 'Cópialos tal como aparecen, en el formato activo.'),
        h('datalist', { id: 'casas-locales' }, h('option', { value: 'Caliente' }), h('option', { value: 'Codere' })),
        h('div', { class: 'controles' }, campo('captura-casa', 'Casa', casa), campo('captura-mercado', 'Mercado', tipo),
          conLinea ? campo('captura-linea', captura.mercado === 'handicap' ? 'Línea del local' : 'Línea', linea) : null),
        h('div', { class: 'controles' }, entradas),
        boton, estado);
      zonaCaptura.replaceChildren(form);
    };
    const plegableCaptura = h('details', { class: 'plegable tarjeta', open: sel.capturaAbierta, ontoggle: () => { sel.capturaAbierta = plegableCaptura.open; } },
      h('summary', null, 'Agregar momios de Caliente o Codere', icono('chevron')), zonaCaptura);

    zona.replaceChildren(...[
      encabezadoPartido(ev, { nivel: 'h2' }),
      aviso, barra, tabla,
      mercados.length ? segmentos('EV según', [['sharp', 'Sharp'], ['poisson', 'Poisson'], ['ponderado', 'Ponderado']], sel.metodo,
        (v) => { sel.metodo = v; pintarMercado(); }) : null,
      estadisticas, mercados.length ? grafica : null, plegableCaptura].filter(Boolean));

    pintarMercado();
    pintarCaptura();
    if (sel.graficaAbierta) abrirGrafica();
    pintarActual = () => { pintarMercado(); if (sel.graficaAbierta) movimiento?.pintar(); pintarCaptura(); };
  };
  // Tras guardar se repinta sin pantalla de carga: no se pierden la posición, el foco ni el aviso.
  async function refrescar(enfocado) {
    let datos;
    try {
      datos = await api(`/api/eventos/${encodeURIComponent(id)}`);
    } catch (e) {
      captura.mensaje = `${captura.mensaje} No se pudo recargar la tabla: ${e.message}`;
      datos = null;
    }
    if (!vigente()) return;
    const y = window.scrollY;
    if (datos) {
      sel.altoGrafica = sel.graficaAbierta ? zona.querySelector('.plegable > div')?.offsetHeight || 0 : 0;
      armar(datos);
    } else zona.querySelector('.captura [role=status]').textContent = captura.mensaje;
    window.scrollTo(0, y);
    zona.querySelector(`#${enfocado}`)?.focus({ preventScroll: true });
  }
  const pedir = () => cargar(zona, () => api(`/api/eventos/${encodeURIComponent(id)}`), armar);
  pedir();
}
