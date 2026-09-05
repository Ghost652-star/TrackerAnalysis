import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { compileTemplate, parse } from '@vue/compiler-sfc';

const frontendRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

function read(relativePath) {
  return fs.readFileSync(path.join(frontendRoot, relativePath), 'utf8');
}

function collectVueFiles(directory) {
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const fullPath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      return collectVueFiles(fullPath);
    }
    return entry.isFile() && entry.name.endsWith('.vue') ? [fullPath] : [];
  });
}

function assert(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

const uploadModalPath = 'src/components/Upload/src/components/UploadModal.vue';
const uploadModal = read(uploadModalPath);
const { descriptor, errors } = parse(uploadModal, { filename: uploadModalPath });
assert(errors.length === 0, `UploadModal SFC parse failed: ${errors.join(', ')}`);

const compiled = compileTemplate({
  source: descriptor.template.content,
  filename: uploadModalPath,
  id: 'component-registration-check',
});
assert(compiled.errors.length === 0, `UploadModal template compile failed: ${compiled.errors.join(', ')}`);
assert(
  !compiled.code.includes('_createElementVNode("template"'),
  '节次选择器被编译进浏览器原生 <template>，内容不会显示。',
);

for (const fullPath of collectVueFiles(path.join(frontendRoot, 'src'))) {
  const relativePath = path.relative(frontendRoot, fullPath).replaceAll('\\', '/');
  const content = fs.readFileSync(fullPath, 'utf8');
  assert(
    !content.includes('<a-select') || content.includes('Select as ASelect'),
    `${relativePath} 使用了 <a-select>，但没有注册 ASelect。`,
  );
}

const viteConfig = read('vite.config.ts');
assert(
  viteConfig.includes("'/results':"),
  '开发服务器必须将 /results 静态分析图片代理到后端，否则人工配对页的球员截图无法加载。',
);

console.log('Component registration checks passed.');
