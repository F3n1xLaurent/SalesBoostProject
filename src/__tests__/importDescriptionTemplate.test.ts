import { afterEach, describe, expect, it, vi } from 'vitest';
import { inferImportConfig, normalizeDescriptionTemplate, renderDescriptionTemplate, templateSample,
  type DescriptionTemplate } from '../imports/descriptionTemplate';
import { handleAnalyzeImportSource, handlePreviewImportConfig } from '../imports/importManagement';
import { openai } from '../lib/openaiClient';

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });
const template: DescriptionTemplate = { version: 1, entityLabel: 'Автомобиль', fields: [
  { field: 'modification_id', label: 'Модификация', mode: 'value' },
  { field: 'price', label: 'Цена', mode: 'value', unitField: 'currency' },
  { field: 'description', label: 'Оснащение', mode: 'features', keywords: ['панорам', '360', 'круиз'] },
  { field: 'images.image', label: 'Фото', mode: 'presence' },
] };
const sample = { vin: 'private-vin', mark_id: 'Geely', folder_id: 'Coolray, I Рестайлинг 2',
  modification_id: '1.5 AMT (147 л.с.)', year: '2026', price: '2964990', currency: 'RUR',
  description: 'Панорамная крыша\nКамера 360°\nКруиз-контроль\nЗапасное колесо',
  images: { image: ['https://example.test/one.jpg', 'https://example.test/two.jpg'] } };
const fields = ['vin', 'mark_id', 'folder_id', 'modification_id', 'year', 'price', 'currency', 'description', 'images.image'];
const inferred = { externalIdField: 'vin', titleFields: ['mark_id', 'folder_id', 'year'], descriptionTemplate: template };
const entity = { entityType: 'car', entityLabel: 'Автомобиль' };

describe('one reusable description template per import source', () => {
  it('uses exactly two AI calls and renders another vehicle entirely from its own values', async () => {
    const ask = vi.fn().mockResolvedValueOnce(entity).mockResolvedValueOnce(inferred);
    const config = await inferImportConfig(sample, fields, ask);
    expect(ask).toHaveBeenCalledTimes(2);
    expect(JSON.stringify(ask.mock.calls)).not.toContain('private-vin');
    expect(JSON.stringify(ask.mock.calls)).not.toContain('https://example.test');
    const result = renderDescriptionTemplate('Toyota RAV4 2025', {
      modification_id: '2.0 CVT', price: '3500000', currency: 'RUB', description: 'Камера 360°',
      'images.image': ['https://example.test/other.jpg'],
    }, config.descriptionTemplate as DescriptionTemplate);
    expect(result).toBe('Toyota RAV4 2025\nМодификация: 2.0 CVT\nЦена: 3\u00a0500\u00a0000 ₽\nОснащение: Камера 360°\nФото: есть');
    expect(result).not.toContain('Geely');
    expect(result).not.toContain('2964990');
    expect(result).not.toContain('https:');
    expect(ask).toHaveBeenCalledTimes(2);
  });

  it('does not infer absence from an empty optional photo field or copy missing features', () => {
    const description = renderDescriptionTemplate('Другой автомобиль', { price: 0, currency: 'RUR', 'images.image': [] }, template);
    expect(description).toContain('Цена: 0 ₽');
    expect(description).not.toContain('Фото');
    expect(description).not.toContain('Оснащение');
  });

  it('caps equipment at three source lines and never emits a URL or raw JSON', () => {
    const result = renderDescriptionTemplate('Название https://example.test', {
      description: 'Панорамная крыша\nКамера 360°\nКруиз-контроль\nПанорамный люк\nhttps://example.test',
      'images.image': { link: 'https://example.test' }, price: { unexpected: 'object' },
    }, template);
    expect(result).toContain('Фото: есть');
    expect(result).not.toContain('http');
    expect(result).not.toContain('unexpected');
    expect(result).not.toContain('Панорамный люк');
  });

  it('does not repeat a field already included in the title', () => {
    expect(renderDescriptionTemplate('Geely 1.5 AMT', { modification_id: '1.5 AMT' }, template, ['modification_id']))
      .toBe('Geely 1.5 AMT');
  });

  it.each(['missing', '__proto__.x', 'vin', 'poi_id', 'password'])('rejects unsafe or unknown template field %s', field => {
    expect(() => normalizeDescriptionTemplate({ ...template, fields: [{ field, label: 'Поле', mode: 'value' }] }, fields)).toThrow();
  });

  it('does not silently replace a failed classifier with a raw dump', async () => {
    const ask = vi.fn().mockRejectedValue(new Error('AI unavailable'));
    await expect(inferImportConfig(sample, fields, ask)).rejects.toThrow('AI unavailable');
    expect(ask).toHaveBeenCalledTimes(1);
  });

  it('preserves field structure while hiding credentials and collapsing photo links', () => {
    expect(templateSample({ vin: 'secret', token: 'secret', images: sample.images })).toEqual({
      vin: '[скрыто]', token: '[скрыто]', images: { image: { linksPresent: true, count: 2 } },
    });
  });

  it('analyzes only the first XML item and previews all sample items using the same persisted template', async () => {
    const make = (model: string) => `<car><vin>private-vin</vin><mark_id>Geely</mark_id><folder_id>${model}</folder_id>`
      + '<year>2026</year><modification_id>1.5 AMT</modification_id><price>2964990</price><currency>RUR</currency>'
      + '<description>Камера 360°</description><images><image>https://example.test/one.jpg</image></images></car>';
    vi.stubGlobal('fetch', vi.fn(async () => new Response(`<data><cars>${make('Coolray')}${make('Preface')}</cars></data>`)));
    const ai = vi.spyOn(openai.chat.completions, 'create')
      .mockResolvedValueOnce({ choices: [{ finish_reason: 'stop', message: { content: JSON.stringify(entity) } }] } as any)
      .mockResolvedValueOnce({ choices: [{ finish_reason: 'stop', message: { content: JSON.stringify(inferred) } }] } as any);
    const res = { json: vi.fn(), status: vi.fn().mockReturnThis() };
    await handleAnalyzeImportSource({ body: { url: 'https://example.test/feed.xml' } } as any, res as any);
    const output = res.json.mock.calls[0][0];
    expect(ai).toHaveBeenCalledTimes(2);
    expect(JSON.stringify(ai.mock.calls)).not.toContain('Preface');
    expect(output.aiConfig.descriptionTemplate).toEqual(template);
    expect(output.previewItems[0].description).toContain('Geely Coolray 2026');
    expect(output.previewItems[1].description).toContain('Geely Preface 2026');
    const preview = { json: vi.fn() };
    await handlePreviewImportConfig({ body: { aiConfig: output.aiConfig, sampleItems: output.sampleItems } } as any, preview as any);
    expect(preview.json.mock.calls[0][0].previewItems).toEqual(output.previewItems);
    expect(ai).toHaveBeenCalledTimes(2);
  });
});
