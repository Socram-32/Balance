// Arbitrajes con reparto del monto entre casas.
import {
  h, api, cargar, vacio, momio, porcentaje, dinero, numero, rotuloDia, hora, nombreMercado, nombreSeleccion,
} from '../base.js';
import { encabezadoPantalla, campo, escudo, enlaceCasa, botonApostar, botonComparar } from '../componentes.js';

let montoTexto = '1000';

export async function pantalla({ raiz, alRedibujar }) {
  const zona = h('div', { class: 'arb-lista' });
  let datos = null;
  const monto = h('input', { type: 'text', inputmode: 'decimal', autocomplete: 'off', value: montoTexto,
    oninput: () => {
      montoTexto = monto.value;
      monto.setAttribute('aria-invalid', String(numero(monto.value) === null));
      pintar();
    } });

  const ficha = (a) => {
    const total = numero(monto.value);
    return h('article', { class: 'tarjeta' },
      h('div', { class: 'arb-cabeza' },
        h('span', { class: 'arb-escudos' }, ['local', 'visita'].map((l) => escudo(a[l], { tam: 24, url: a.escudos?.[l] }))),
        h('h2', null, `${a.local} vs ${a.visita}`)),
      h('p', { class: 'tenue' }, `${a.liga} · ${rotuloDia(a.inicio)} ${hora(a.inicio)} · ${nombreMercado(a.mercado, a.linea)}`),
      h('p', null, h('span', { class: 'arb-ganancia' }, porcentaje(a.ganancia, 2)), ' de ganancia',
        total ? `: ${dinero(total * a.ganancia)} sobre ${dinero(total)}` : ''),
      h('ul', { class: 'arb-piernas' }, a.piernas.map((p) => h('li', null,
        h('div', { class: 'arb-fila' },
          h('span', null, h('strong', null, nombreSeleccion(p.seleccion, a, a.linea, a.mercado))),
          h('span', null, enlaceCasa(p.casa), ' @ ', h('strong', null, momio(p.decimal)))),
        h('div', { class: 'arb-fila tenue' },
          h('span', null, total ? `Apuesta ${dinero(total * p.reparto)}` : `Reparto ${porcentaje(p.reparto)}`),
          total ? h('span', null, `Cobras ${dinero(total * p.reparto * p.decimal)}`) : null),
        botonApostar(p.casa)))),
      botonComparar(a.evento_id));
  };

  const pintar = () => {
    if (!datos) return;
    const porJugar = datos.filter((a) => Date.parse(a.inicio) > Date.now());
    zona.replaceChildren(...(porJugar.length ? porJugar.map(ficha)
      : [vacio('Ahora mismo no hay arbitrajes entre las casas. Son poco comunes y duran poco.')]));
  };
  raiz.append(encabezadoPantalla('Arbitraje', { volver: '#/perfil' }),
    h('div', { class: 'controles' }, campo('arb-monto', 'Monto total a repartir (MXN)', monto)),
    h('p', { class: 'tenue' }, 'Antes de apostar confirma cada momio en la casa: si uno cambia, o la casa limita o anula la apuesta, puedes perder dinero.'),
    zona);
  alRedibujar(pintar);
  cargar(zona, () => api('/api/arbitrajes'), (r) => { datos = r.arbitrajes; pintar(); });
}
