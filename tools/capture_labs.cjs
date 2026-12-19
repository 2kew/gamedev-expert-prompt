'use strict';

// Run with the offline desk test setup (playwright-core and GUIDE_CHROME).
// From the repository root: node tools/capture_labs.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright-core');

const desk = pathToFileURL(path.resolve(__dirname, '../labs/index.html')).href + '?focus=1';
const output = path.resolve(__dirname, '../assets/lab-pairs');

// The desk publishes both paused frames together, after replaying temporal history.
// Check the selected scene as hash navigation can leave the previous pair visible.
function ready(id) {
  const $ = selector => document.querySelector(selector);
  const i = LabScenes.findIndex(s => s.id === id);
  return location.hash === '#' + id && parseInt($('#index').textContent, 10) === i + 1 &&
    $('.stage').getAttribute('aria-busy') === 'false' && $('#seekStatus').hidden &&
    !$('#save').disabled && [...document.querySelectorAll('.views canvas')].every(
      canvas => canvas.offsetWidth && canvas.offsetHeight && !canvas.hidden);
}

function capture(id) {
  const $ = selector => document.querySelector(selector);
  if (!$('#recovery').hidden) throw Error(id + ' fell back to a diagram');
  const scene = LabScenes.find(s => s.id === id);
  const tick = Math.round($('#time').valueAsNumber * 60);
  // The nine original labs open on a hand-picked marker instead of a diagnostic tick.
  const marker = scene.markers[Math.floor(scene.markers.length / 2)];
  const expected = scene.diagnosticTick ?? Math.round(marker.t * 60);
  if (tick !== expected) throw Error(id + ' unexpected timeline position');
  const labels = ['A', 'B'].map((side, i) => {
    const name = $('[data-profile=' + side + '] span').textContent;
    if (!name || name !== scene.presets[i].name) throw Error(id + ' unexpected preset ' + side);
    return name;
  });

  const views = [...document.querySelectorAll('.views canvas')];
  const {width, height} = views[0];
  if (views.length !== 2 || views.some(c => c.width !== 384 || c.height !== 216)) {
    throw Error(id + ' unexpected comparison grid');
  }
  // Measure only the original rendered pixels, excluding the labels and margins.
  const [left, right] = views.map(c => c.getContext('2d').getImageData(0, 0, width, height).data);
  let changed = 0;
  for (let k = 0; k < left.length; k += 4) {
    const delta = Math.abs(left[k] - right[k]) + Math.abs(left[k+1] - right[k+1]) +
      Math.abs(left[k+2] - right[k+2]);
    if (delta > 15) changed++;
  }

  const sheet = document.createElement('canvas');
  const gap = 8, header = 44;
  sheet.width = 2 * (2 * width + 3 * gap);
  sheet.height = 2 * (header + height + gap);
  const ctx = sheet.getContext('2d');
  ctx.scale(2, 2);
  ctx.fillStyle = '#0c1726';
  ctx.fillRect(0, 0, sheet.width / 2, sheet.height / 2);
  ctx.imageSmoothingEnabled = false;
  views.forEach((view, i) => {
    const x = gap + i * (width + gap);
    ctx.drawImage(view, x, header);
    ctx.fillStyle = '#79e5cb';
    ctx.beginPath();
    ctx.roundRect(x, 9, 26, 26, 5);
    ctx.fill();
    ctx.fillStyle = '#0c1726';
    ctx.font = 'bold 17px Arial, sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText('AB'[i], x + 13, 28);
    ctx.fillStyle = '#f3f8ff';
    ctx.font = 'bold 20px Arial, sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText(labels[i], x + 36, 29, width - 36);
  });
  return {entry: {a: labels[0], b: labels[1], tick}, changed, jpeg: sheet.toDataURL('image/jpeg', 0.93)};
}

async function main() {
  assert(process.env.GUIDE_CHROME, 'Set GUIDE_CHROME to the Chrome executable');
  const browser = await chromium.launch({
    executablePath: process.env.GUIDE_CHROME,
    args: ['--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--disable-accelerated-2d-canvas']
  });
  try {
    const page = await browser.newPage({offline: true, viewport: {width: 1280, height: 900}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(desk);
    const ids = await page.evaluate(() => LabScenes.map(s => s.id));
    assert.equal(ids.length, 105);
    assert.equal(new Set(ids).size, ids.length);
    const index = {}, images = new Map();
    for (const id of ids) {
      assert.match(id, /^[a-z][a-z0-9-]*$/);
      await page.goto(desk + '#' + id);
      await page.waitForFunction(ready, id);
      const {entry, changed, jpeg} = await page.evaluate(capture, id);
      assert.deepEqual(errors, [], id + ': ' + errors.join(', '));
      assert.match(jpeg, /^data:image\/jpeg;base64,/);
      assert(changed > 100, id + ' has too few changed pixels (' + changed + ')');
      index[id] = entry;
      images.set(id, Buffer.from(jpeg.split(',')[1], 'base64'));
      console.log(id, entry.tick, changed, 'changed pixels');
    }
    fs.mkdirSync(output, {recursive: true});
    const stage = fs.mkdtempSync(path.join(output, '.capture-'));
    for (const [id, bytes] of images) {
      assert(bytes.length <= 256 * 1024, id + ' exceeds inline size limit');
      fs.writeFileSync(path.join(stage, id + '.jpg'), bytes);
    }
    fs.writeFileSync(path.join(stage, 'index.json'), JSON.stringify(index, null, 2) + '\n');
    for (const file of [...ids.map(id => id + '.jpg'), 'index.json']) {
      fs.renameSync(path.join(stage, file), path.join(output, file));
    }
    fs.rmdirSync(stage);
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
