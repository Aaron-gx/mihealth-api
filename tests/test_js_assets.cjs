const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const { indexBundle, recoverSourceMap, endpointKind, offsetTable } = require('../tools/index_javascript_assets.cjs');
const sha = s => crypto.createHash('sha256').update(s).digest('hex');

function temporary() {
  const base = path.resolve(os.tmpdir());
  const dir = fs.mkdtempSync(path.join(base, 'mihealth-js-test-'));
  return { dir, async close() {
    // Streams created by the indexer must finish before deleting their files.
    await new Promise(resolve => setTimeout(resolve, 30));
    const resolved = path.resolve(dir);
    assert.equal(path.dirname(resolved), base);
    assert.ok(path.basename(resolved).startsWith('mihealth-js-test-'));
    fs.rmSync(resolved, { recursive: true });
  } };
}

test('UTF-8 ranges preserve non-ASCII and surrogate-pair prefixes', () => {
  const source = '中😀abc';
  const offsets = offsetTable(source);
  assert.equal(offsets[0], 0);
  assert.equal(offsets[1], 3);
  assert.equal(offsets[3], 7);
  assert.equal(offsets[source.length], Buffer.byteLength(source));
});

test('Metro and webpack factories preserve original fragments and dependencies without execution', async () => {
  const temp = temporary();
  try {
    const source = 'const title="中😀";__d(function(g,r,i,a,m,e,d){throw new Error("must not run");fetch("/app/v1/data/get_x");NativeModules.Bridge.sendDeviceData("query");},7,[1,"dep"]);(()=>{var __webpack_modules__={42:(module,exports,load)=>{module.exports=load(8)}}})();';
    const file = path.join(temp.dir, 'bundle.js');
    const output = path.join(temp.dir, 'indexed');
    fs.writeFileSync(file, source);
    const result = indexBundle(file, output);
    assert.equal(result.factory_count, 2);
    assert.equal(result.endpoint_literal_count, 1);
    assert.equal(result.native_bridge_candidate_count, 1);
    const index = JSON.parse(fs.readFileSync(path.join(output, 'modules.json')));
    assert.deepEqual(index.modules[0].dependencies, [1, 'dep']);
    assert.deepEqual(index.modules[1].dependencies, [8]);
    for (const module of index.modules) {
      const original = fs.readFileSync(path.join(output, module.original_fragment));
      const [start, end] = module.original_range.utf8_byte_range;
      assert.equal(sha(original), sha(Buffer.from(source).subarray(start, end)));
      assert.equal(sha(original), module.original_sha256);
    }
  } finally { await temp.close(); }
});

test('sourcemap paths stay metadata and embedded sources use safe hash names', async () => {
  const temp = temporary();
  try {
    const mapPath = path.join(temp.dir, 'map.json');
    const output = path.join(temp.dir, 'restored');
    fs.writeFileSync(mapPath, JSON.stringify({ version: 3, sources: ['../../outside.js', 'https://example.invalid/secret.js'],
      sourcesContent: ['throw new Error("not executed")', 'const x = 1;'], names: [], mappings: '' }));
    const result = recoverSourceMap(mapPath, output);
    assert.equal(result.sources_restored, 2);
    assert.equal(fs.existsSync(path.join(temp.dir, 'outside.js')), false);
    const index = JSON.parse(fs.readFileSync(path.join(output, 'source-map-index.json')));
    for (const row of index.files) {
      assert.match(row.file, /^[a-f0-9]{2}\/[a-f0-9]{64}\.js$/);
      assert.equal(sha(fs.readFileSync(path.join(output, row.file))), row.sha256);
    }
  } finally { await temp.close(); }
});

test('literal candidates distinguish data from a verified endpoint', () => {
  assert.equal(endpointKind('https://example.invalid/api'), 'absolute_url_literal');
  assert.equal(endpointKind('/app/v1/data/get_x'), 'root_path_literal');
  assert.equal(endpointKind('data/get_x'), 'relative_api_candidate');
  assert.equal(endpointKind('ordinary text'), null);
});
