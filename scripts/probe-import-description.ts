/** Builds a source template from one record, then renders the whole local fixture without further AI calls. */
import 'dotenv/config';
import OpenAI from 'openai';
import { access, mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { config } from '../src/config';
import { inferImportConfig, normalizeDescriptionTemplate, renderDescriptionTemplate, withoutLinks } from '../src/imports/descriptionTemplate';

const [inputFile, outputDirectory] = process.argv.slice(2);
if (!inputFile || !outputDirectory) throw new Error('Usage: probe-import-description <records.json> <output-directory>');

function flatten(value: unknown, prefix = '', out: Record<string, unknown> = {}): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) { if (prefix) out[prefix] = value; return out; }
  for (const [field, item] of Object.entries(value)) {
    const path = prefix ? prefix + '.' + field : field;
    if (item && typeof item === 'object' && !Array.isArray(item)) flatten(item, path, out);
    else out[path] = item;
  }
  return out;
}

async function main() {
  const parsed = JSON.parse(await readFile(resolve(inputFile), 'utf8'));
  const items = Array.isArray(parsed) ? parsed : [parsed];
  if (!items[0] || typeof items[0] !== 'object') throw new Error('Input must contain at least one object');
  const directory = resolve(outputDirectory);
  await mkdir(directory, { recursive: true, mode: 0o700 });
  if (await access(resolve(directory, 'result.json')).then(() => true, () => false)) throw new Error('Output already exists; choose a fresh directory');
  const client = new OpenAI({ apiKey: config.openaiApiKey, baseURL: config.openaiBaseUrl, maxRetries: 0, timeout: 30_000 });
  const calls: unknown[] = [];
  const inferred = await inferImportConfig(items[0], Object.keys(flatten(items[0])), async (system, payload, maxTokens) => {
    const start = Date.now();
    const response = await client.chat.completions.create({ model: config.openaiImportModel,
      response_format: { type: 'json_object' }, max_completion_tokens: maxTokens,
      messages: [{ role: 'system', content: system }, { role: 'user', content: JSON.stringify(payload) }] });
    if (response.choices[0]?.finish_reason !== 'stop') throw new Error('Incomplete AI response');
    const result = JSON.parse(response.choices[0]?.message?.content || '{}');
    calls.push({ stage: calls.length + 1, elapsedMs: Date.now() - start, model: response.model, usage: response.usage });
    console.log(JSON.stringify({ stage: calls.length, elapsedMs: Date.now() - start, result }));
    return result;
  });
  const template = normalizeDescriptionTemplate(inferred.descriptionTemplate)!;
  const titleFields = inferred.titleFields as string[];
  const previews = items.map((item, index) => {
    const flat = flatten(item);
    const title = titleFields.map(field => withoutLinks(flat[field])).filter(Boolean).join(' ');
    return { index, title, description: renderDescriptionTemplate(title, flat, template, titleFields) };
  });
  await writeFile(resolve(directory, 'result.json'), JSON.stringify({ model: config.openaiImportModel,
    sourceRecordCount: 1, renderedRecordCount: items.length, configuration: inferred, calls, previews }, null, 2), { mode: 0o600, flag: 'wx' });
  await writeFile(resolve(directory, 'description.txt'), previews[0].description + '\n', { mode: 0o600, flag: 'wx' });
  console.log(JSON.stringify({ resultFile: resolve(directory, 'result.json'), aiRequests: calls.length, renderedRecords: previews.length }));
}

main().catch(error => {
  const message = error instanceof Error ? error.message : 'Probe failed';
  console.error(JSON.stringify({ error: message.replace(/sk-[A-Za-z0-9_-]+/g, '[redacted]') }));
  process.exitCode = 1;
});
