// Conversor: momio decimal, americano y probabilidad implícita a la vez.
import { h, americano, leerMomio, numero, dinero } from '../base.js';
import { encabezadoPantalla, campo } from '../componentes.js';

export async function pantalla({ raiz }) {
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
  raiz.append(encabezadoPantalla('Conversor', { volver: '#/perfil' }),
    h('div', { class: 'tarjeta conversor' },
      h('div', { class: 'controles' },
        campo('conv-decimal', 'Momio decimal', campos.decimal),
        campo('conv-americano', 'Momio americano', campos.americano),
        campo('conv-prob', 'Probabilidad implícita (%)', campos.prob)),
      ayuda));
  escribir(2.5);
}
