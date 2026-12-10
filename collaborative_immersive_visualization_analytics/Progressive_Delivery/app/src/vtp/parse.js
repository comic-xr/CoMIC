// Reader for VTK XML PolyData (.vtp) files. Pure JavaScript, no DOM, so it
// runs in a Web Worker and in Node (tests).
//
// Supports: format ascii | binary (inline base64) | appended (raw or base64),
// header_type UInt32 | UInt64, byte_order Little/BigEndian, vtkZLibDataCompressor
// (or none), any number of <Piece>s, all numeric DataArray types, point data
// and cell data (cell values are averaged onto their points).
//
// Output (all Float32Array):
//   { n, positions[3n], arrays: [{name, data[n], source}], info }
// Vectors are split into name_x / name_y / name_z + name_magnitude; larger
// tuples keep their magnitude only. Points with non-finite coordinates are
// dropped (counted in info.droppedPoints).

const TYPES = {
  Int8: [Int8Array, 1], UInt8: [Uint8Array, 1], Int16: [Int16Array, 2], UInt16: [Uint16Array, 2],
  Int32: [Int32Array, 4], UInt32: [Uint32Array, 4], Int64: [BigInt64Array, 8], UInt64: [BigUint64Array, 8],
  Float32: [Float32Array, 4], Float64: [Float64Array, 8],
  Char: [Int8Array, 1], UChar: [Uint8Array, 1], Short: [Int16Array, 2], UShort: [Uint16Array, 2],
  Int: [Int32Array, 4], UInt: [Uint32Array, 4], Float: [Float32Array, 4], Double: [Float64Array, 8],
};
const CELL_KINDS = ['Verts', 'Lines', 'Polys', 'Strips']; // vtkPolyData cell order

export class VtpError extends Error {}

function attrs(s) {
  const out = {};
    for (const m of s.matchAll(/([A-Za-z_:][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)) out[m[1]] = m[2] ?? m[3];
  return out;
}

const B64 = new Uint8Array(128).fill(255);
'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'.split('').forEach((c, i) => { B64[c.charCodeAt(0)] = i; });

// Decode base64 starting at bytes[pos]; stops after `nBytes` decoded bytes
// (or at the end of the base64 run). Returns {data, next}.
function b64decode(bytes, pos, end, nBytes = Infinity) {
  const out = new Uint8Array(Math.min(nBytes === Infinity ? Math.ceil((end - pos) * 3 / 4) : nBytes, Math.ceil((end - pos) * 3 / 4) + 3));
  let o = 0, acc = 0, bits = 0, p = pos;
  while (p < end && o < out.length) {
    const c = bytes[p];
    if (c === 61) { p++; // '='
      // padding ends a base64 block; VTK may start a new block right after
      acc = 0; bits = 0; continue;
    }
    const v = c < 128 ? B64[c] : 255;
    if (v === 255) { p++; continue; } // whitespace / newlines
    acc = (acc << 6) | v; bits += 6; p++;
    if (bits >= 8) { bits -= 8; out[o++] = (acc >> bits) & 255; }
  }
  // skip trailing padding of this block
  while (p < end && bytes[p] === 61) p++;
  return { data: out.subarray(0, o), next: p };
}

// base64 decoding where we must know exactly how many base64 CHARACTERS a
// block of n bytes used (VTK encodes header and data as separate blocks).
function b64chars(nBytes) { return Math.ceil(nBytes / 3) * 4; }

function skipWs(bytes, p, end) { while (p < end && (bytes[p] <= 32)) p++; return p; }

function b64block(bytes, p, end, nBytes) {
  // read exactly b64chars(nBytes) non-whitespace characters
  const need = b64chars(nBytes);
  const chars = new Uint8Array(need);
  let k = 0;
  // fast path: copy runs between whitespace in one go
  while (p < end && k < need) {
    const c = bytes[p];
    if (c <= 32) { p++; continue; }
    let q = p;
    while (q < end && bytes[q] > 32 && q - p < need - k) q++;
    chars.set(bytes.subarray(p, q), k); k += q - p; p = q;
  }
  return { data: b64fast(chars.subarray(0, k), nBytes), next: p };
}

// base64 of one block with no whitespace: native decoder when the browser has
// one, else 4 characters at a time (several times faster than bit by bit)
function b64fast(chars, nBytes) {
  if (typeof Uint8Array.fromBase64 === 'function' && chars.length % 4 === 0) {
    try { return Uint8Array.fromBase64(new TextDecoder('latin1').decode(chars)).subarray(0, nBytes); } catch { /* fall back */ }
  }
  const n = chars.length, out = new Uint8Array(Math.min(nBytes, Math.floor(n / 4) * 3 + 3));
  let o = 0, i = 0;
  const lim = n - 4;
  while (i <= lim && chars[i + 3] !== 61) {
    const v = (B64[chars[i]] << 18) | (B64[chars[i + 1]] << 12) | (B64[chars[i + 2]] << 6) | B64[chars[i + 3]];
    if (o + 3 > out.length) break;
    out[o++] = v >> 16; out[o++] = (v >> 8) & 255; out[o++] = v & 255;
    i += 4;
  }
  if (i < n) {                                   // tail (padding) the slow way
    const { data } = b64decode(chars, i, n, out.length - o);
    out.set(data.subarray(0, out.length - o), o); o += Math.min(data.length, out.length - o);
  }
  return out.subarray(0, Math.min(o, nBytes));
}

async function inflate(u8) {
  if (typeof DecompressionStream === 'undefined') throw new VtpError('This environment cannot decompress zlib data');
  const ds = new DecompressionStream('deflate');
  const stream = new Blob([u8]).stream().pipeThrough(ds);
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

function readUint(dv, off, size, little) {
  return size === 8 ? Number(dv.getBigUint64(off, little)) : dv.getUint32(off, little);
}

function toTyped(u8, type, little) {
  const [Ctor, size] = TYPES[type];
  const n = Math.floor(u8.byteLength / size);
  const buf = new ArrayBuffer(n * size);
  const dst = new Uint8Array(buf);
  dst.set(u8.subarray(0, n * size));
  if (!little && size > 1) {
    for (let i = 0; i < dst.length; i += size) dst.subarray(i, i + size).reverse();
  }
  return new Ctor(buf);
}

function toFloat64(typed) {
  if (typed instanceof Float64Array) return typed;
  const out = new Float64Array(typed.length);
  if (typed instanceof BigInt64Array || typed instanceof BigUint64Array) {
    for (let i = 0; i < typed.length; i++) out[i] = Number(typed[i]);
  } else out.set(typed);
  return out;
}

// onPreview(Float32Array xyz): called once per piece as soon as its positions are
// decoded (before the other arrays), with an even sample of up to PREVIEW_MAX
// points, so the app can draw something while the rest is still being read.
const PREVIEW_MAX = 500_000;
export async function parseVTP(arrayBuffer, { maxPoints = Infinity, onProgress = () => {}, onPreview = null } = {}) {
  const bytes = new Uint8Array(arrayBuffer);
  // The XML part ends where raw appended data begins (if any).
  const headEnd = (() => {
    const tag = '<AppendedData';
    const probe = new TextDecoder('latin1').decode(bytes.subarray(0, Math.min(bytes.length, 64 * 1024 * 1024)));
    const i = probe.indexOf(tag);
    return i < 0 ? bytes.length : i;
  })();
  const head = new TextDecoder('latin1').decode(bytes.subarray(0, headEnd));

  const root = head.match(/<VTKFile\b([^>]*)>/);
  if (!root) throw new VtpError('Not a VTK XML file (no <VTKFile> tag)');
  const ra = attrs(root[1]);
  if (ra.type !== 'PolyData') throw new VtpError(`Expected a PolyData (.vtp) file, got type="${ra.type}"`);
  const little = (ra.byte_order || 'LittleEndian') === 'LittleEndian';
  const hsize = (ra.header_type || 'UInt32') === 'UInt64' ? 8 : 4;
  const compressor = ra.compressor || '';
  if (compressor && compressor !== 'vtkZLibDataCompressor') {
    throw new VtpError(`Compressor ${compressor} is not supported. Re-save the file in ParaView with no compression or ZLib.`);
  }
  const version = parseFloat(ra.version || '0.1');

  // Appended data block
  let app = null;
  if (headEnd < bytes.length) {
    const rest = new TextDecoder('latin1').decode(bytes.subarray(headEnd, Math.min(bytes.length, headEnd + 512)));
    const m = rest.match(/<AppendedData\b([^>]*)>/);
    const enc = attrs(m[1]).encoding || 'raw';
    const us = rest.indexOf('_', m.index + m[0].length);
    app = { start: headEnd + us + 1, encoding: enc };
  }

  // Walk the tags in the XML part.
  const pieces = [];
  let piece = null, section = null;
  const tagRe = /<(\/?)([A-Za-z]+)\b([^>]*?)(\/?)>/g;
  let m;
  while ((m = tagRe.exec(head))) {
    const [, close, name, rest, selfClose] = m;
    if (name === 'Piece' && !close) {
      const a = attrs(rest);
      piece = { a, n: +a.NumberOfPoints || 0, arrays: { PointData: [], CellData: [], Points: [], Verts: [], Lines: [], Polys: [], Strips: [] } };
      pieces.push(piece);
    } else if (['PointData', 'CellData', 'Points', ...CELL_KINDS].includes(name)) {
      section = close || selfClose ? null : name;
    } else if (name === 'DataArray' && !close && piece && section) {
      const a = attrs(rest);
      let text = null, contentStart = m.index + m[0].length;
      if (!selfClose) {
        const endTag = head.indexOf('</DataArray>', contentStart);
        text = [contentStart, endTag];
        tagRe.lastIndex = endTag + 12;
      }
      piece.arrays[section].push({ a, text });
    }
  }
  if (!pieces.length) throw new VtpError('No <Piece> found in the file');

  async function readArray({ a, text }) {
    const type = a.type;
    if (type === 'String') return null;
    if (!TYPES[type]) throw new VtpError(`Unsupported DataArray type "${type}" (${a.Name || 'unnamed'})`);
    const comps = +(a.NumberOfComponents || 1);
    const fmt = a.format || 'ascii';
    let raw; // Uint8Array of the uncompressed bytes
    if (fmt === 'ascii') {
      const s = head.slice(text[0], text[1]).trim();
      const parts = s.length ? s.split(/\s+/) : [];
      const out = new Float64Array(parts.length);
      for (let i = 0; i < parts.length; i++) out[i] = Number(parts[i]);
      return { data: out, comps, name: a.Name };
    }
    if (fmt === 'binary') {
      const start = text[0], end = text[1];
      const asBytes = bytes.subarray(0, end);
      let p = skipWs(bytes, start, end);
      if (!compressor) {
        // header + data encoded together in ONE base64 block
        const { data } = b64decode(asBytes, p, end);
        const dv = new DataView(data.buffer, data.byteOffset, data.byteLength);
        const nbytes = readUint(dv, 0, hsize, little);
        raw = data.subarray(hsize, hsize + nbytes);
      } else {
        // compressed: header block, then data block, encoded separately
        const first = b64block(asBytes, p, end, 3 * hsize);
        let dv = new DataView(first.data.buffer, first.data.byteOffset, first.data.byteLength);
        const nb = readUint(dv, 0, hsize, little);
        const hb = b64block(asBytes, p, end, (3 + nb) * hsize);
        dv = new DataView(hb.data.buffer, hb.data.byteOffset, hb.data.byteLength);
        const sizes = [];
        let total = 0;
        for (let i = 0; i < nb; i++) { const s = readUint(dv, (3 + i) * hsize, hsize, little); sizes.push(s); total += s; }
        const body = b64block(asBytes, hb.next, end, total);
        raw = await inflateBlocks(body.data, sizes, readUint(dv, hsize, hsize, little), readUint(dv, 2 * hsize, hsize, little), nb);
      }
    } else if (fmt === 'appended') {
      if (!app) throw new VtpError('DataArray says format="appended" but the file has no <AppendedData>');
      const off = app.start + (+a.offset || 0);
      if (app.encoding === 'raw') {
        const dv = new DataView(bytes.buffer, bytes.byteOffset);
        if (!compressor) {
          const nbytes = readUint(dv, off, hsize, little);
          raw = bytes.subarray(off + hsize, off + hsize + nbytes);
        } else {
          const nb = readUint(dv, off, hsize, little);
          const bs = readUint(dv, off + hsize, hsize, little), last = readUint(dv, off + 2 * hsize, hsize, little);
          const sizes = [];
          let total = 0;
          for (let i = 0; i < nb; i++) { const s = readUint(dv, off + (3 + i) * hsize, hsize, little); sizes.push(s); total += s; }
          const start = off + (3 + nb) * hsize;
          raw = await inflateBlocks(bytes.subarray(start, start + total), sizes, bs, last, nb);
        }
      } else { // base64 appended
        const end = bytes.length;
        if (!compressor) {
          const hdr = b64block(bytes, off, end, hsize);
          const nbytes = readUint(new DataView(hdr.data.buffer, hdr.data.byteOffset), 0, hsize, little);
          // header and data were encoded as ONE block: re-decode from the start
          const whole = b64block(bytes, off, end, hsize + nbytes);
          raw = whole.data.subarray(hsize);
        } else {
          const first = b64block(bytes, off, end, 3 * hsize);
          let dv = new DataView(first.data.buffer, first.data.byteOffset);
          const nb = readUint(dv, 0, hsize, little);
          const hb = b64block(bytes, off, end, (3 + nb) * hsize);
          dv = new DataView(hb.data.buffer, hb.data.byteOffset);
          const sizes = [];
          let total = 0;
          for (let i = 0; i < nb; i++) { const s = readUint(dv, (3 + i) * hsize, hsize, little); sizes.push(s); total += s; }
          const body = b64block(bytes, hb.next, end, total);
          raw = await inflateBlocks(body.data, sizes, readUint(dv, hsize, hsize, little), readUint(dv, 2 * hsize, hsize, little), nb);
        }
      }
    } else throw new VtpError(`Unknown DataArray format "${fmt}"`);
    return { data: toFloat64(toTyped(raw, type, little)), comps, name: a.Name };
  }

  async function inflateBlocks(u8, sizes, blockSize, lastSize, nb) {
    const total = nb === 0 ? 0 : blockSize * (nb - 1) + (lastSize || blockSize);
    const out = new Uint8Array(total);
    const starts = new Array(nb); let src = 0;
    for (let i = 0; i < nb; i++) { starts[i] = src; src += sizes[i]; }
    // blocks are independent: decompress many at once (each block is small)
    const GROUP = 64;
    for (let g = 0; g < nb; g += GROUP) {
      const parts = await Promise.all(Array.from({ length: Math.min(GROUP, nb - g) }, (_, j) => inflate(u8.subarray(starts[g + j], starts[g + j] + sizes[g + j]))));
      for (let j = 0; j < parts.length; j++) out.set(parts[j], (g + j) * blockSize);
    }
    return out;
  }

  // ---- read every piece and merge ------------------------------------------
  let totalN = 0;
  for (const p of pieces) totalN += p.n;
  if (totalN === 0) throw new VtpError('The file has no points');
  const pos64 = new Float64Array(totalN * 3);
  const pointCols = new Map(); // name -> {comps, data Float64Array(total*comps)}
  const cellCols = new Map();  // name -> {comps, perPiece: []}
  let base = 0;
  const cellInfo = { cells: 0 };
  const cellPointSum = new Map();

  for (let pi = 0; pi < pieces.length; pi++) {
    const p = pieces[pi];
    onProgress(`Reading piece ${pi + 1} of ${pieces.length}`);
    const pts = p.arrays.Points[0];
    if (!pts) throw new VtpError('A piece has no <Points> array');
    const P = await readArray(pts);
    if (P.data.length < p.n * 3) throw new VtpError('Points array is shorter than NumberOfPoints');
    pos64.set(P.data.subarray(0, p.n * 3), base * 3);
    if (onPreview && p.n) {
      const want = Math.max(1, Math.round(PREVIEW_MAX * p.n / totalN)), stride = Math.max(1, p.n / want);
      const m = Math.min(p.n, Math.floor(p.n / stride)), xyz = new Float32Array(m * 3);
      let k = 0;
      for (let j = 0; j < m; j++) {
        const i = Math.floor(j * stride), x = P.data[3 * i], y = P.data[3 * i + 1], z = P.data[3 * i + 2];
        if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) continue;
        xyz[k++] = x; xyz[k++] = y; xyz[k++] = z;
      }
      onPreview(k === xyz.length ? xyz : xyz.slice(0, k));
    }

    for (const arr of p.arrays.PointData) {
      const r = await readArray(arr);
      if (!r) continue;
      const name = r.name || `array${pointCols.size}`;
      if (!pointCols.has(name)) pointCols.set(name, { comps: r.comps, data: new Float64Array(totalN * r.comps) });
      const col = pointCols.get(name);
      if (col.comps === r.comps) col.data.set(r.data.subarray(0, p.n * r.comps), base * r.comps);
    }

    // cell data -> average onto points via the cell connectivity
    const cellArrays = [];
    for (const arr of p.arrays.CellData) { const r = await readArray(arr); if (r) cellArrays.push(r); }
    if (cellArrays.length) {
      let cellIndex = 0;
      const counts = new Float64Array(p.n);
      const sums = cellArrays.map(r => new Float64Array(p.n * r.comps));
      for (const kind of CELL_KINDS) {
        const list = p.arrays[kind];
        const conn = list.find(x => x.a.Name === 'connectivity'), offs = list.find(x => x.a.Name === 'offsets');
        if (!conn || !offs) continue;
        const C = (await readArray(conn)).data, O = (await readArray(offs)).data;
        const ncell = +(p.a[`NumberOf${kind}`] || 0);
        const newStyle = O.length === ncell + 1 && O[0] === 0;
        for (let c = 0; c < ncell; c++) {
          const s = newStyle ? O[c] : (c === 0 ? 0 : O[c - 1]);
          const e = newStyle ? O[c + 1] : O[c];
          for (let k = s; k < e; k++) {
            const pid = C[k];
            counts[pid]++;
            cellArrays.forEach((r, j) => {
              for (let q = 0; q < r.comps; q++) sums[j][pid * r.comps + q] += r.data[(cellIndex + c) * r.comps + q];
            });
          }
        }
        cellIndex += ncell;
      }
      cellInfo.cells += cellIndex;
      cellArrays.forEach((r, j) => {
        const name = `${r.name || 'cell' + j}`;
        if (!cellCols.has(name)) cellCols.set(name, { comps: r.comps, data: new Float64Array(totalN * r.comps) });
        const col = cellCols.get(name);
        for (let i = 0; i < p.n; i++) {
          if (!counts[i]) continue;
          for (let q = 0; q < r.comps; q++) col.data[(base + i) * r.comps + q] = sums[j][i * r.comps + q] / counts[i];
        }
      });
    }
    base += p.n;
  }

  // ---- drop non-finite points, subsample if needed ---------------------------
  let keep = null, dropped = 0;
  for (let i = 0; i < totalN; i++) {
    if (!Number.isFinite(pos64[3 * i]) || !Number.isFinite(pos64[3 * i + 1]) || !Number.isFinite(pos64[3 * i + 2])) dropped++;
  }
  const finiteN = totalN - dropped;
  const stride = finiteN > maxPoints ? finiteN / maxPoints : 1;
  if (dropped || stride > 1) {
    const idx = [];
    let k = 0, nextPick = 0;
    for (let i = 0; i < totalN; i++) {
      if (!Number.isFinite(pos64[3 * i]) || !Number.isFinite(pos64[3 * i + 1]) || !Number.isFinite(pos64[3 * i + 2])) continue;
      if (k >= nextPick) { idx.push(i); nextPick += stride; }
      k++;
    }
    keep = Uint32Array.from(idx);
  }
  const n = keep ? keep.length : totalN;
  const positions = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const s = keep ? keep[i] : i;
    positions[3 * i] = pos64[3 * s]; positions[3 * i + 1] = pos64[3 * s + 1]; positions[3 * i + 2] = pos64[3 * s + 2];
  }

  const arrays = [];
  const AX = ['x', 'y', 'z'];
  function addColumns(name, comps, data, source) {
    const pick = (q) => {
      const out = new Float32Array(n);
      for (let i = 0; i < n; i++) { const v = data[(keep ? keep[i] : i) * comps + q]; out[i] = Number.isFinite(v) ? v : 0; }
      return out;
    };
    if (comps === 1) { arrays.push({ name, data: pick(0), source }); return; }
    const mag = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      let s2 = 0; const s = keep ? keep[i] : i;
      for (let q = 0; q < comps; q++) { const v = data[s * comps + q]; s2 += Number.isFinite(v) ? v * v : 0; }
      mag[i] = Math.sqrt(s2);
    }
    if (comps <= 3) for (let q = 0; q < comps; q++) arrays.push({ name: `${name}_${AX[q]}`, data: pick(q), source });
    arrays.push({ name: `${name}_magnitude`, data: mag, source });
  }
  for (const [name, c] of pointCols) addColumns(name, c.comps, c.data, 'point');
  for (const [name, c] of cellCols) addColumns(pointCols.has(name) ? `${name}_cell` : name, c.comps, c.data, 'cell');
  if (!arrays.length) {
    // nothing to colour by: use the coordinates so colouring still works
    AX.forEach((a, q) => { const d = new Float32Array(n); for (let i = 0; i < n; i++) d[i] = positions[3 * i + q]; arrays.push({ name: a, data: d, source: 'coordinate' }); });
  }

  return {
    n, positions, arrays,
    info: {
      version, pieces: pieces.length, pointsInFile: totalN, droppedPoints: dropped,
      subsampled: stride > 1, cells: cellInfo.cells, compressor: compressor || 'none',
      headerType: hsize === 8 ? 'UInt64' : 'UInt32', byteOrder: little ? 'LittleEndian' : 'BigEndian',
      appended: app ? app.encoding : 'no',
    },
  };
}
