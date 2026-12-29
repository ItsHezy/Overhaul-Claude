// Screenshots of a web game from the command line, for checks with frame_check.py.
//
//   npm i playwright-core
//   node web_shot.mjs http://localhost:5173 shots/start.png --size 1280x720 --wait 3000
//
// --size    window, default 1280x720. Phone upright: 390x844
// --dpr     pixel density, default 1. Phones have 2 to 3
// --wait    milliseconds after loading before the picture, default 3000
// --ready   or a JavaScript condition to wait for, e.g. "window.gameReady"
// --run     JavaScript to run before the picture, e.g. "game.openShop()"
// --series  number of pictures in a row: shots/start_0000.png ... (as fast as the machine can, so give the real rate to frame_check.py)
// --calm    the player asks for less motion (prefers-reduced-motion)
// --chrome  path to Chrome or Chromium if none is found
import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';

const words = process.argv.slice(2), free = [], options = {};
for (let i = 0; i < words.length; i++) {
	if (!words[i].startsWith('--')) free.push(words[i]);
	else if (words[i] === '--calm') options.calm = true;
	else options[words[i].slice(2)] = words[++i];
}
const [url, target = 'shot.png'] = free;
if (!url) { console.error('Usage: node web_shot.mjs URL picture.png'); process.exit(1); }

const places = [options.chrome, process.env.CHROME_PATH, '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
	'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', 'C:/Program Files/Google/Chrome/Application/chrome.exe',
	'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'];
const executablePath = places.find(p => p && fs.existsSync(p));
const [width, height] = (options.size || '1280x720').split('x').map(Number);
// SwiftShader draws without a graphics card. Slow, but the picture is right
const args = ['--ignore-gpu-blocklist', ...(process.platform === 'linux' && !fs.existsSync('/dev/dri') ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : [])];
if (process.getuid?.() === 0) args.push('--no-sandbox');
const browser = await chromium.launch({ executablePath, args });
const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: Number(options.dpr || 1), reducedMotion: options.calm ? 'reduce' : 'no-preference' });

const problems = new Set();
page.on('console', m => { if (m.type() === 'error' || /THREE\.|deprecated/i.test(m.text())) problems.add(m.text().slice(0, 200)); });
page.on('pageerror', e => problems.add('ERROR ' + e.message));
page.on('response', r => { if (r.status() >= 400 && !r.url().endsWith('favicon.ico')) problems.add(`${r.status()} ${r.url()}`); });

await page.goto(url, { waitUntil: 'load' });
if (options.ready) await page.waitForFunction(options.ready, null, { timeout: 60000 }).catch(() => problems.add(`NOT READY after 60 s: ${options.ready}`));
else await page.waitForTimeout(Number(options.wait ?? 3000));
if (options.run) { await page.evaluate(options.run); await page.waitForTimeout(500); }
fs.mkdirSync(path.dirname(path.resolve(target)), { recursive: true });
const count = Number(options.series || 0), { dir, name } = path.parse(target);
if (!count) await page.screenshot({ path: target });
const start = Date.now();
for (let i = 0; i < count; i++) await page.screenshot({ path: path.join(dir, `${name}_${String(i).padStart(4, '0')}.png`) });
const facts = await page.evaluate(() => {
	const c = [...document.querySelectorAll('canvas')].sort((a, b) => b.width * b.height - a.width * a.height)[0];
	return c ? `canvas ${c.width}x${c.height} pixels, shown at ${Math.round(c.getBoundingClientRect().width)}x${Math.round(c.getBoundingClientRect().height)}` : 'no canvas';
});
console.log(`== WEB == ${count ? `${count} pictures, ${(count / (Date.now() - start) * 1000).toFixed(1)} per second` : target}\n- ${facts}`);
for (const p of [...problems].filter(p => !/GPU stall|favicon|^Failed to load resource/.test(p))) console.log('- ' + p);
await browser.close();
