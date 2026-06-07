'use strict';

/*
 * Мини-генератор QR-кодов: byte mode, ECC уровень L, версии 1–5 (до ~106 байт),
 * фиксированная маска 0. Без внешних зависимостей — код приглашения не покидает
 * приложение (никаких CDN и сторонних QR-сервисов).
 */
window.QR = (function () {
  // Кодовые слова данных и коррекции (ECC L, один блок) для версий 1–5.
  const DATA_CW = [19, 34, 55, 80, 108];
  const EC_CW = [7, 10, 15, 20, 26];

  /* ── GF(256), порождающий полином 0x11d ── */
  const EXP = new Uint8Array(510);
  const LOG = new Uint8Array(256);
  let x = 1;
  for (let i = 0; i < 255; i++) {
    EXP[i] = x;
    LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 510; i++) EXP[i] = EXP[i - 255];
  const mul = (a, b) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);

  /* ── Кодовые слова Рида–Соломона ── */
  function ecBytes(data, ecLen) {
    let gen = [1]; // старшая степень — первой
    for (let i = 0; i < ecLen; i++) {
      const next = new Array(gen.length + 1).fill(0);
      for (let j = 0; j < gen.length; j++) {
        next[j] ^= gen[j];
        next[j + 1] ^= mul(gen[j], EXP[i]);
      }
      gen = next;
    }
    const buf = data.concat(new Array(ecLen).fill(0));
    for (let i = 0; i < data.length; i++) {
      const factor = buf[i];
      if (!factor) continue;
      for (let j = 0; j < gen.length; j++) buf[i + j] ^= mul(gen[j], factor);
    }
    return buf.slice(data.length);
  }

  /* ── Битовый поток byte mode → кодовые слова ── */
  function codewords(bytes, version) {
    const dlen = DATA_CW[version - 1];
    const bits = [];
    const push = (val, n) => {
      for (let i = n - 1; i >= 0; i--) bits.push((val >> i) & 1);
    };
    push(0b0100, 4); // режим: байтовый
    push(bytes.length, 8); // длина (версии 1–9 — 8 бит)
    for (const b of bytes) push(b, 8);
    push(0, Math.min(4, dlen * 8 - bits.length)); // терминатор
    while (bits.length % 8) bits.push(0);
    const cw = [];
    for (let i = 0; i < bits.length; i += 8) {
      let v = 0;
      for (let j = 0; j < 8; j++) v = (v << 1) | bits[i + j];
      cw.push(v);
    }
    for (let p = 0; cw.length < dlen; p ^= 1) cw.push(p ? 0x11 : 0xec);
    return cw.concat(ecBytes(cw, EC_CW[version - 1]));
  }

  /* ── Формат-информация: BCH(15,5), ECC L = 0b01, маска 0 ── */
  function formatBits() {
    const data = (0b01 << 3) | 0;
    const digit = (n) => 31 - Math.clz32(n);
    let d = data << 10;
    while (d && digit(d) >= 10) d ^= 0x537 << (digit(d) - 10);
    return ((data << 10) | d) ^ 0x5412;
  }

  /* ── Сборка матрицы ── */
  function matrix(version, cw) {
    const size = 17 + version * 4;
    const M = Array.from({ length: size }, () => new Array(size).fill(null));

    // Поисковые узоры с разделителями.
    const finder = (r0, c0) => {
      for (let r = -1; r <= 7; r++) {
        for (let c = -1; c <= 7; c++) {
          const rr = r0 + r;
          const cc = c0 + c;
          if (rr < 0 || rr >= size || cc < 0 || cc >= size) continue;
          const dark =
            r >= 0 && r <= 6 && c >= 0 && c <= 6 &&
            (r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4));
          M[rr][cc] = dark ? 1 : 0;
        }
      }
    };
    finder(0, 0);
    finder(0, size - 7);
    finder(size - 7, 0);

    // Синхронизирующие линии.
    for (let i = 8; i < size - 8; i++) {
      if (M[6][i] === null) M[6][i] = i % 2 === 0 ? 1 : 0;
      if (M[i][6] === null) M[i][6] = i % 2 === 0 ? 1 : 0;
    }

    // Выравнивающий узор (для версий 2–5 он один, в правом нижнем углу).
    if (version >= 2) {
      const ctr = size - 7;
      for (let r = -2; r <= 2; r++) {
        for (let c = -2; c <= 2; c++) {
          M[ctr + r][ctr + c] = Math.max(Math.abs(r), Math.abs(c)) !== 1 ? 1 : 0;
        }
      }
    }

    M[size - 8][8] = 1; // тёмный модуль

    // Формат-информация (две копии).
    const fmt = formatBits();
    for (let i = 0; i < 15; i++) {
      const bit = (fmt >> i) & 1;
      if (i < 6) M[i][8] = bit;
      else if (i < 8) M[i + 1][8] = bit;
      else M[size - 15 + i][8] = bit;
      if (i < 8) M[8][size - 1 - i] = bit;
      else if (i === 8) M[8][7] = bit;
      else M[8][14 - i] = bit;
    }

    // Размещение данных «змейкой» + маска 0: (row + col) % 2 == 0.
    let byteIdx = 0;
    let bitIdx = 7;
    let row = size - 1;
    let dir = -1;
    for (let col = size - 1; col > 0; col -= 2) {
      if (col === 6) col--;
      for (;;) {
        for (const c of [col, col - 1]) {
          if (M[row][c] !== null) continue;
          let bit = byteIdx < cw.length ? (cw[byteIdx] >> bitIdx) & 1 : 0;
          if ((row + c) % 2 === 0) bit ^= 1;
          M[row][c] = bit;
          if (--bitIdx < 0) {
            byteIdx++;
            bitIdx = 7;
          }
        }
        row += dir;
        if (row < 0 || row === size) {
          row -= dir;
          dir = -dir;
          break;
        }
      }
    }
    return M;
  }

  /* ── Отрисовка на canvas. Возвращает false, если текст не помещается. ── */
  function draw(canvas, text, scale = 5) {
    const bytes = [...new TextEncoder().encode(text)];
    let version = 0;
    for (let v = 1; v <= 5; v++) {
      if (bytes.length <= DATA_CW[v - 1] - 2) {
        version = v;
        break;
      }
    }
    if (!version) return false;

    const M = matrix(version, codewords(bytes, version));
    const size = M.length;
    const quiet = 4; // тихая зона
    const px = (size + quiet * 2) * scale;
    canvas.width = px;
    canvas.height = px;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, px, px);
    ctx.fillStyle = '#243530';
    for (let r = 0; r < size; r++) {
      for (let c = 0; c < size; c++) {
        if (M[r][c]) ctx.fillRect((c + quiet) * scale, (r + quiet) * scale, scale, scale);
      }
    }
    return true;
  }

  return { draw };
})();
