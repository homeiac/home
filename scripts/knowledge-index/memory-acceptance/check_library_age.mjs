// Read a private served photo and exercise its age-tag links in an isolated browser.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
const [root, asset] = process.argv.slice(2);
const {default: puppeteer} = await import(process.env.PUPPETEER_MODULE || 'puppeteer');
const browser = await puppeteer.launch({executablePath:process.env.CHROME_BIN,headless:true});
try {
  const base = 'http://127.0.0.1:19482/';
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.setCookie({url:base,name:'library',value:await readFile(path.join(root,'reader.key'),'utf8'),httpOnly:true});
  const response = await page.goto(base+'?asset='+encodeURIComponent(asset),{waitUntil:'domcontentloaded'});
  assert.equal(response.status(),200);
  const result = await page.evaluate(() => {
    const item = JSON.parse(document.querySelector('#scenes').textContent)[0];
    const heading = [...document.querySelectorAll('h3')].find(h => h.textContent === 'Life stages');
    if (!heading) throw Error('No age tags on the served card');
    let row = heading.nextElementSibling;
    let checked = 0;
    const labels = [];
    while (row?.matches('p[data-subject]')) {
      const id = row.dataset.subject;
      const face = item.faces[id];
      const button = row.querySelector('button[data-immich-face-id]');
      if (!face || !button) throw Error('Missing face binding');
      const tag = face.age_tag;
      const expected = tag.effective_stage?.replaceAll('_',' ');
      if (expected && !row.textContent.includes(expected)) throw Error('Category missing');
      if (tag.visual_disagreement && !row.textContent.includes('visual estimate disagrees')) throw Error('Conflict missing');
      if (tag.status==='visual_only' && !row.textContent.includes('visual estimate')) throw Error('Visual estimate presented as fact');
      if (button.dataset.immichFaceId !== (face.immich_face_id || face.face_id)) throw Error('Wrong native face');
      button.click();
      if (button.getAttribute('aria-pressed')!=='true' || !document.querySelector('figure .box')) throw Error('Face highlight missing');
      checked++;
      labels.push(row.textContent);
      row = row.nextElementSibling;
    }
    if (checked!==Object.values(item.faces).filter(f=>f.age_tag).length) throw Error('Incomplete card');
    return {checked,labels};
  });
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify(result));
} finally { await browser.close(); }
