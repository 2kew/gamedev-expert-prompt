#!/usr/bin/env node
// Builds the demo into one file that also opens from disk, where browsers refuse to load modules.
// node skills/takes/demo/build.mjs <output.html>
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const target = process.argv[2];
if (!target) {
  console.error('Usage: node build.mjs <output.html>');
  process.exit(2);
}

// Each module becomes a function that returns its exports. Enough for the plain named imports used here, and it stops on others.
const names = new Map();
const parts = [];
function add(file) {
  if (names.has(file)) return names.get(file);
  const exported = [];
  const code = fs
    .readFileSync(file, 'utf8')
    .replace(/^import \{([^}]+)\} from '(\.[^']+)';$/gm, (_, list, from) => `const {${list}} = ${add(path.resolve(path.dirname(file), from))};`)
    .replace(/^export (const|class|function) (\w+)/gm, (_, kind, name) => (exported.push(name), `${kind} ${name}`));
  if (/^(import|export)\b/m.test(code)) throw new Error(`${file} has an import or export this script does not know.`);
  const name = `module${names.size}`;
  names.set(file, name);
  parts.push(`const ${name} = (() => {\n${code}\nreturn { ${exported.join(', ')} };\n})();`);
  return name;
}

const page = fs.readFileSync(path.join(here, 'index.html'), 'utf8');
const tag = '<script type="module" src="./main.js"></script>';
if (!page.includes(tag)) throw new Error('index.html does not load main.js the way this script expects.');
add(path.join(here, 'main.js'));
const code = parts.join('\n').replace(/<(?=\/script|!--)/gi, '\\x3C');
fs.writeFileSync(
  target,
  page.replace(tag, () => `<script type="module">\n${code}\n</script>`),
);
console.log(`Wrote ${path.resolve(target)}`);
