import * as z from 'zarrita';
import FileSystemStore from '@zarrita/storage/fs';
import fs from 'node:fs';

const [root, key, ...names] = process.argv.slice(2);
const raw = fs.readFileSync(root + '/expected.bin');
const expected = new Int16Array(raw.buffer, raw.byteOffset, raw.length / 2);
const unsupported = {
  fixed: 'numcodecs.fixedscaleoffset',
  pcodec: 'numcodecs.pcodec',
  dz: 'benchmark.dz',
  haar: 'benchmark.dz',
};

for (const name of names) {
  try {
    const store = new FileSystemStore(root + '/' + key + '-' + name);
    const arr = await z.open(store, {kind: 'array'});
    const r = await z.get(arr);
    let count = 0;
    const [n, w] = r.shape;
    if (r.shape.length !== 2 || n * w !== expected.length || w !== 384) {
      throw new Error('shape mismatch');
    }
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < w; j++) {
        if (r.data[i * r.stride[0] + j * r.stride[1]] !== expected[i * w + j]) count++;
      }
    }
    console.log(key, name, expected.length, count, 'mismatches');
    if (count) process.exitCode = 1;
  } catch (e) {
    if (!unsupported[name] || e.message !== 'Unknown codec: ' + unsupported[name]) throw e;
    console.log(key, name, e.message);
  }
}
