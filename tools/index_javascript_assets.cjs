#!/usr/bin/env node
// Static Babel parsing only. Never require/import/eval a target bundle.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const os = require('node:os');

function parserModule() {
  const candidates = [process.env.RECON_BABEL_PARSER,
    path.join(process.env.APPDATA || path.join(os.homedir(), 'AppData', 'Roaming'),
      'npm', 'node_modules', 'rea-agents', 'node_modules', '@babel', 'parser')].filter(Boolean);
  for (const candidate of candidates) if (fs.existsSync(candidate)) return require(candidate);
  return require('@babel/parser');
}
const parser = parserModule();
const sha = value => crypto.createHash('sha256').update(value).digest('hex');
function write(target, data) {
  fs.mkdirSync(path.dirname(target), { recursive: true });
  if (fs.existsSync(target)) {
    if (!fs.readFileSync(target).equals(Buffer.from(data))) throw new Error(`Existing output differs: ${target}`);
  } else fs.writeFileSync(target, data, { flag: 'wx' });
}
function* nodes(root) {
  const stack = [root];
  while (stack.length) {
    const node = stack.pop();
    if (!node || typeof node.type !== 'string') continue;
    yield node;
    for (const key of Object.keys(node)) {
      if (['loc', 'extra', 'comments', 'tokens', 'errors'].includes(key)) continue;
      const child = node[key];
      if (Array.isArray(child)) {
        for (let i = child.length - 1; i >= 0; i--) if (child[i] && typeof child[i].type === 'string') stack.push(child[i]);
      } else if (child && typeof child.type === 'string') stack.push(child);
    }
  }
}
function calleeName(node) {
  if (!node) return '';
  if (node.type === 'Identifier') return node.name;
  if (node.type === 'ThisExpression') return 'this';
  if (node.type === 'MemberExpression' || node.type === 'OptionalMemberExpression') {
    const base = calleeName(node.object);
    const property = node.computed ? literal(node.property) : node.property?.name;
    return base && property != null ? `${base}.${property}` : '';
  }
  return '';
}
function literal(node) {
  if (!node) return null;
  if (['StringLiteral', 'NumericLiteral', 'BooleanLiteral'].includes(node.type)) return node.value;
  if (node.type === 'NullLiteral') return null;
  if (node.type === 'UnaryExpression' && node.operator === '-' && node.argument.type === 'NumericLiteral') return -node.argument.value;
  return undefined;
}
const isFactory = n => n && ['FunctionExpression', 'ArrowFunctionExpression'].includes(n.type);
function offsetTable(source) {
  const result = new Uint32Array(source.length + 1);
  let bytes = 0;
  for (let i = 0; i < source.length; i++) {
    result[i] = bytes;
    const code = source.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff && i + 1 < source.length && source.charCodeAt(i + 1) >= 0xdc00 && source.charCodeAt(i + 1) <= 0xdfff) {
      result[++i] = bytes;
      bytes += 4;
    } else bytes += code < 128 ? 1 : code < 2048 ? 2 : 3;
  }
  result[source.length] = bytes;
  return result;
}
function location(node, offsets) {
  return { utf16_range: [node.start, node.end], utf8_byte_range: [offsets[node.start], offsets[node.end]],
    line: node.loc?.start.line, column: node.loc?.start.column };
}
function endpointKind(value) {
  if (typeof value !== 'string' || /\s/.test(value)) return null;
  if (/^(?:https?|wss?):\/\//i.test(value)) return 'absolute_url_literal';
  if (/^\/[A-Za-z_][^\s]*$/.test(value)) return 'root_path_literal';
  if (/^(?:app\/v\d|healthapp|data|statistics|diet|relatives|thirdparty|smart_running|plan|watchface|dial|device)\//.test(value)) return 'relative_api_candidate';
  return null;
}
function parseSource(source, filename) {
  return parser.parse(source, { sourceType: 'unambiguous', sourceFilename: filename,
    attachComment: false, errorRecovery: false, allowReturnOutsideFunction: true,
    plugins: ['jsx', 'typescript'], tokens: false, ranges: false });
}

function indexBundle(input, output) {
  const raw = fs.readFileSync(input);
  const source = raw.toString('utf8');
  if (!Buffer.from(source).equals(raw)) throw new Error(`Invalid UTF-8: ${input}`);
  const ast = parseSource(source, input);
  const offsets = offsetTable(source);
  const factories = [];
  let visited = 0;
  for (const node of nodes(ast)) {
    visited++;
    if (node.type === 'CallExpression' && /(?:^|\.)(?:__d|__yrn_define__|define)$/.test(calleeName(node.callee)) && isFactory(node.arguments[0])) {
      const factory = node.arguments[0];
      const dependencies = node.arguments[2];
      factories.push({ system: '__d/define_candidate', id: literal(node.arguments[1]), factory, container: node,
        dependencies: dependencies?.type === 'ArrayExpression' ? dependencies.elements.map(n => literal(n) ?? null) : null,
        dependencies_range: dependencies ? location(dependencies, offsets) : null });
    }
    if (node.type === 'VariableDeclarator' && node.id.type === 'Identifier' && /webpack.*modules/i.test(node.id.name) && node.init?.type === 'ObjectExpression') {
      for (const property of node.init.properties) if (property.type === 'ObjectProperty' && isFactory(property.value)) {
        factories.push({ system: 'webpack_module_table', id: property.computed ? literal(property.key) : literal(property.key) ?? property.key.name,
          factory: property.value, container: property, dependencies: null, dependencies_range: null });
      }
    }
  }
  factories.sort((a, b) => a.factory.start - b.factory.start || a.factory.end - b.factory.end);
  fs.mkdirSync(output, { recursive: true });
  const moduleRows = [];
  const ids = new Map();
  for (let i = 0; i < factories.length; i++) {
    const entry = factories[i];
    const rawFactory = source.slice(entry.factory.start, entry.factory.end);
    const key = `${entry.system}:${entry.id ?? 'dynamic'}:${entry.factory.start}`;
    const keyHash = sha(key);
    const filename = `modules/${keyHash.slice(0, 2)}/${keyHash}.js`;
    const rawFilename = filename.replace(/\.js$/, '.source.txt');
    // Keep the exact original expression as well as a parenthesized standalone
    // expression suitable for analysis. Neither file is executed.
    write(path.join(output, rawFilename), rawFactory);
    const wrapped = `(${rawFactory});\n`;
    write(path.join(output, filename), wrapped);
    const dependencies = new Set();
    if (entry.system === 'webpack_module_table') {
      const requireParameter = entry.factory.params[2]?.name;
      if (requireParameter) for (const sub of nodes(entry.factory)) {
        if (sub.type === 'CallExpression' && sub.callee.type === 'Identifier' && sub.callee.name === requireParameter && sub.arguments.length) {
          const value = literal(sub.arguments[0]);
          if (value !== undefined) dependencies.add(value);
        }
      }
    }
    const row = { index: i, system: entry.system, id: entry.id ?? null,
      module: filename, original_fragment: rawFilename,
      original_range: location(entry.factory, offsets), container_range: location(entry.container, offsets),
      original_sha256: sha(rawFactory), module_sha256: sha(wrapped),
      dependencies: entry.dependencies ?? [...dependencies], dependencies_range: entry.dependencies_range,
      factory_parameters: entry.factory.params.map(n => source.slice(n.start, n.end)),
      limitations: 'Factory declaration and literal dependencies only; bindings/control flow were not resolved.' };
    moduleRows.push(row);
    const idKey = `${entry.system}:${JSON.stringify(row.id)}`;
    ids.set(idKey, (ids.get(idKey) || 0) + 1);
  }
  const prefixMaxEnd = [];
  for (let i = 0; i < factories.length; i++) prefixMaxEnd[i] = Math.max(factories[i].factory.end, prefixMaxEnd[i - 1] || 0);
  const locateModule = node => {
    // Factories in these bundles are separate declarations; prefer the
    // innermost containing factory if a nested declaration is encountered.
    let low = 0, high = factories.length - 1, best = -1;
    while (low <= high) {
      const mid = (low + high) >> 1;
      if (factories[mid].factory.start <= node.start) { best = mid; low = mid + 1; }
      else high = mid - 1;
    }
    for (let i = best; i >= 0; i--) {
      if (prefixMaxEnd[i] < node.end) break;
      if (factories[i].factory.end >= node.end) return i;
    }
    return null;
  };
  const endpointStream = fs.createWriteStream(path.join(output, 'endpoint-literals.jsonl'));
  const bridgeStream = fs.createWriteStream(path.join(output, 'native-bridge-candidates.jsonl'));
  let endpoints = 0, bridgeCalls = 0, strings = 0;
  for (const node of nodes(ast)) {
    if (node.type === 'StringLiteral') {
      strings++;
      const kind = endpointKind(node.value);
      if (kind) {
        endpoints++;
        endpointStream.write(JSON.stringify({ kind, value: node.value, module_index: locateModule(node),
          ...location(node, offsets), evidence_type: 'static literal; request use unverified' }) + '\n');
      }
    }
    if (node.type === 'CallExpression' || node.type === 'OptionalCallExpression') {
      const name = calleeName(node.callee);
      if (/(NativeModules|TurboModule|callNative|nativeBridge|invokeNative|JSBridge|__yrn|miwear|wearsdk|miot|sendDevice|sendMass|connectDevice|callMethod)/i.test(name)) {
        bridgeCalls++;
        bridgeStream.write(JSON.stringify({ callee: name, literal_arguments: node.arguments.map(arg => literal(arg) ?? null),
          module_index: locateModule(node), ...location(node, offsets),
          evidence_type: 'callee-name candidate; binding and runtime effect unverified' }) + '\n');
      }
    }
  }
  endpointStream.end(); bridgeStream.end();
  const summary = { source: path.resolve(input), source_sha256: sha(raw), source_bytes: raw.length,
    parser: '@babel/parser', parse_errors: 0, ast_nodes_visited: visited,
    factory_count: moduleRows.length, string_literals_visited: strings,
    endpoint_literal_count: endpoints, native_bridge_candidate_count: bridgeCalls,
    duplicate_literal_module_ids: [...ids].filter(([, count]) => count > 1).map(([id, count]) => ({ id, count })),
    range_units: 'UTF-16 code units and UTF-8 bytes; exclusive end, original file including wrappers',
    modules: moduleRows,
    limitations: ['Target JavaScript was only parsed, never executed.',
      'Factory discovery covers explicit __d/define function arguments and webpack module tables; dynamic registration remains unknown.',
      'Endpoint paths can be assets, documentation or navigation; literal presence is not a verified network contract.',
      'Native bridge calls are name-based static candidates; minified/dynamic aliases may be absent.',
      'Dependencies are literal registration maps / webpack parameter calls, not a full resolved call graph.'] };
  write(path.join(output, 'modules.json'), JSON.stringify(summary, null, 2));
  return { source: summary.source, source_bytes: raw.length, ast_nodes_visited: visited,
    factory_count: moduleRows.length, endpoint_literal_count: endpoints, native_bridge_candidate_count: bridgeCalls };
}

function recoverSourceMap(input, output) {
  const raw = fs.readFileSync(input);
  const map = JSON.parse(raw);
  const rows = [];
  for (let i = 0; i < (map.sources || []).length; i++) {
    const content = map.sourcesContent?.[i];
    if (typeof content !== 'string') continue;
    // Untrusted original paths are metadata only. Hash names cannot traverse
    // directories or turn a webpack:// URI into a filesystem/network request.
    const original = map.sources[i];
    const key = sha(`${i}:${original}`);
    const filename = `${key.slice(0, 2)}/${key}.js`;
    write(path.join(output, filename), content);
    let parseError = null, declarations = 0;
    try { for (const _ of nodes(parseSource(content, original))) declarations++; }
    catch (error) { parseError = error.message; }
    rows.push({ source_index: i, original_path: original, file: filename, size: Buffer.byteLength(content),
      sha256: sha(content), ast_nodes: declarations, parse_error: parseError });
  }
  write(path.join(output, 'source-map-index.json'), JSON.stringify({ source_map: path.resolve(input),
    source_map_sha256: sha(raw), version: map.version, sources_declared: map.sources?.length || 0,
    sources_restored: rows.length, files: rows, limitations: 'Only embedded sourcesContent restored; no source URL/path was read or fetched.' }, null, 2));
  return { source_map: input, sources_restored: rows.length };
}

function readableSource(source, ast) {
  // Add whitespace only at AST statement/property/block boundaries; never
  // split a string, regex, identifier, template segment or return/throw value.
  const points = new Set();
  for (const node of nodes(ast)) {
    if (/(Statement|Declaration)$/.test(node.type) || node.type === 'ObjectProperty') {
      points.add(node.start); points.add(node.end);
    }
    if (node.type === 'BlockStatement' || node.type === 'ClassBody') {
      points.add(node.start + 1); points.add(node.end - 1);
    }
  }
  const chunks = [];
  let start = 0;
  for (const point of [...points].sort((a, b) => a - b)) {
    chunks.push(source.slice(start, point));
    if (point > 0 && source[point - 1] !== '\n' && source[point] !== '\n') chunks.push('\n');
    start = point;
  }
  chunks.push(source.slice(start));
  return chunks.join('');
}
function formatIndex(input, output) {
  const index = JSON.parse(fs.readFileSync(input, 'utf8'));
  const root = path.dirname(path.resolve(input));
  const rows = [];
  for (const module of index.modules) {
    const source = fs.readFileSync(path.join(root, module.module), 'utf8');
    if (sha(source) !== module.module_sha256) throw new Error(`Module hash mismatch: ${module.module}`);
    const pretty = readableSource(source, parseSource(source, module.module));
    // Reparse the formatted result; a formatting syntax error fails this run.
    parseSource(pretty, module.module);
    const file = module.module.replace(/\.js$/, '.readable.js');
    write(path.join(output, file), pretty);
    rows.push({ id: module.id, original_module: module.module, readable: file,
      original_module_sha256: module.module_sha256, readable_sha256: sha(pretty) });
  }
  write(path.join(output, 'readable-index.json'), JSON.stringify({ source_index: path.resolve(input),
    formatting: 'Whitespace inserted at Babel AST boundaries; original fragments and ranges remain in modules.json.',
    modules: rows, target_executed: false }, null, 2));
  return { source_index: input, readable_modules: rows.length };
}

if (require.main === module) {
  try {
    const [mode, input, output] = process.argv.slice(2);
    if (!input || !output || !['bundle', 'source-map', 'format-index'].includes(mode)) throw new Error('Usage: node index_javascript_assets.cjs bundle|source-map|format-index INPUT OUTPUT');
    console.log(JSON.stringify(mode === 'bundle' ? indexBundle(input, output) : mode === 'source-map' ? recoverSourceMap(input, output) : formatIndex(input, output)));
  } catch (error) { console.error(error.stack); process.exitCode = 1; }
}
module.exports = { indexBundle, recoverSourceMap, endpointKind, offsetTable, readableSource };
