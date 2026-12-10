// Called by tools/test_parity.py: partition + features in the app's code.
import fs from 'node:fs';
import { partitionDataset } from '../src/compute/engine.js';
import { zoneFeatures } from '../src/ai/features.js';
import { zoneAccessor, globalStats } from '../src/ai/zoneview.js';
import { nodeEnv } from './node-env.mjs';

const [, , inDir] = process.argv;
const meta = JSON.parse(fs.readFileSync(`${inDir}/meta.json`, 'utf8'));
const pos = new Float32Array(fs.readFileSync(`${inDir}/pos.bin`).buffer.slice(0));
const featBuf = new Float32Array(fs.readFileSync(`${inDir}/feats.bin`).buffer.slice(0));
const N = pos.length / 3, A = meta.A;
const featureArrays = Array.from({ length: A }, (_, a) => ({ name: `f${a}`, data: featBuf.subarray(a * N, (a + 1) * N) }));
const Z = await partitionDataset({ positions: pos, featureArrays, zoneSize: meta.zoneSize, threads: 1, env: { ...nodeEnv, sharedOK: false } });
const st = meta.state;
const X = zoneFeatures(zoneAccessor(Z), globalStats(Z), meta.camera, st);
fs.writeFileSync(`${inDir}/zoneOf.bin`, Buffer.from(Z.zoneOf.buffer));
fs.writeFileSync(`${inDir}/X.bin`, Buffer.from(X.buffer));
console.log(JSON.stringify({ L: Z.L }));
