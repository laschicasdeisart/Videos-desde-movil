// Renderiza escena.html fotograma a fotograma y monta el MP4 con ffmpeg.
// Uso: node render.js [salida.mp4] [--hoja hoja.png]
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

(async () => {
  const args = process.argv.slice(2);
  const salida = path.resolve(args.find(a => a.endsWith('.mp4')) || 'reel-animaciones-claude.mp4');
  const hojaIdx = args.indexOf('--hoja');
  const hoja = hojaIdx >= 0 ? path.resolve(args[hojaIdx + 1]) : null;
  const voz = args.includes('--voz') ? path.resolve(args[args.indexOf('--voz') + 1]) : null;

  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });
  await page.goto('file://' + path.join(__dirname, 'escena.html'));
  const { TOTAL_FRAMES, FPS, FRAMES_POR_ESTILO } = await page.evaluate(() => window.listo());

  const grab = async f => {
    const b64 = await page.evaluate(f => { window.render(f); return document.getElementById('c').toDataURL('image/png').split(',')[1]; }, f);
    return Buffer.from(b64, 'base64');
  };

  if (hoja) {
    // Hoja de contacto: un fotograma de cada estilo
    const dir = path.dirname(hoja); fs.mkdirSync(dir, { recursive: true });
    const frames = [];
    for (let i = 0; i < TOTAL_FRAMES / FRAMES_POR_ESTILO; i++) {
      const p = path.join(dir, `estilo-${String(i + 1).padStart(2, '0')}.png`);
      fs.writeFileSync(p, await grab(i * FRAMES_POR_ESTILO + 15)); frames.push(p);
    }
    await new Promise((ok, ko) => {
      const ff = spawn('ffmpeg', ['-y', ...frames.flatMap(p => ['-i', p]), '-filter_complex',
        frames.map((_, i) => `[${i}]scale=324:576[s${i}]`).join(';') + ';' + frames.map((_, i) => `[s${i}]`).join('') + 'xstack=inputs=10:layout=0_0|w0_0|w0+w1_0|w0+w1+w2_0|w0+w1+w2+w3_0|0_h0|w0_h0|w0+w1_h0|w0+w1+w2_h0|w0+w1+w2+w3_h0',
        hoja], { stdio: 'inherit' });
      ff.on('exit', c => c ? ko(new Error('ffmpeg ' + c)) : ok());
    });
    console.log('Hoja:', hoja);
  }

  const ffArgs = ['-y', '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-'];
  if (voz) ffArgs.push('-i', voz);
  ffArgs.push('-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-preset', 'medium', '-movflags', '+faststart');
  if (voz) ffArgs.push('-c:a', 'aac', '-b:a', '160k', '-shortest');
  ffArgs.push(salida);
  const ff = spawn('ffmpeg', ffArgs, { stdio: ['pipe', 'inherit', 'pipe'] });
  let err = ''; ff.stderr.on('data', d => err += d);
  for (let f = 0; f < TOTAL_FRAMES; f++) {
    const buf = await grab(f);
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
  }
  ff.stdin.end();
  const code = await new Promise(r => ff.on('exit', r));
  await browser.close();
  if (code) { console.error(err.slice(-2000)); process.exit(1); }
  console.log('Vídeo:', salida);
})();
