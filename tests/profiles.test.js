const {test} = require('node:test');
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
const games = require('../profiles/games.json');
const url = pathToFileURL(path.resolve(__dirname,'../profiles/index.html')).href;
const offline = {skip:!process.env.GUIDE_CHROME && 'Provide Chrome and playwright-core.'};
const route = (id,page='games') => '#gdt1='+encodeURIComponent(JSON.stringify({
  v:1,route:{page,id},items:[],draft:null
}));

async function open(t,width=1366,hash='',missing=false) {
  const browser = await require('playwright-core').chromium.launch({executablePath:process.env.GUIDE_CHROME});
  const p = await browser.newPage({offline:true,viewport:{width,height:850}});
  p.setDefaultTimeout(4500);
  const errors = [];
  p.on('pageerror',e => errors.push(e.message));
  p.on('request',r => { if (/^https?:/.test(r.url())) errors.push(r.url()); });
  t.after(async () => { await browser.close(); assert.deepEqual(errors,[]); });
  await p.addInitScript(() => {
    for (const key of ['localStorage','sessionStorage']) {
      Object.defineProperty(window,key,{get(){throw Error('blocked');}});
    }
  });
  if (missing) await p.route('**/profiles/catalog.js',r => r.abort());
  await p.goto(url+hash);
  return p;
}

test('Offline catalog ranks aliases, filters observations, pages and restores focus',offline,async t => {
  const p = await open(t);
  assert.equal(await p.textContent('#total'),games.length+' games');
  assert.equal(await p.locator('[data-id]').count(),24);
  await p.click('#next');
  assert.match(await p.textContent('#position'),/^Page 2 of /);
  const result = p.locator('[data-id]').nth(17);
  const id = await result.getAttribute('data-id');
  await result.focus();
  await p.keyboard.press('Enter');
  await p.waitForSelector('[data-id="'+id+'"][aria-current]');
  const scroll = await p.evaluate(() => document.querySelector('#results').scrollTop);
  assert.ok(scroll>0);
  await p.click('#back');
  assert.equal(await p.evaluate(() => document.activeElement.dataset.id),id);
  assert.equal(await p.evaluate(() => document.querySelector('#results').scrollTop),scroll);
  await p.fill('#search','Sekiro');
  assert.equal(await p.locator('[data-id]').first().getAttribute('data-id'),'814380');
  await p.selectOption('#area','combat');
  await p.selectOption('#genre','Action');
  await p.fill('#search','Guard timing');
  assert.ok(await p.locator('[data-id="814380"]').count());
  await p.fill('#search','nosuchgamezzz');
  assert.match(await p.textContent('#results'),/No games match/);
  assert.equal(await p.isVisible('#detail'),false);
  await p.click('#clear');
  assert.equal(await p.textContent('#total'),games.length+' games');
  assert.deepEqual(await p.evaluate(() => window.gameEvidence()),[]);
});

test('Mobile detail exposes evidence and transfers only explicit selections',offline,async t => {
  const p = await open(t,360);
  assert.equal(await p.isVisible('#detail'),false);
  await p.fill('#search','814380');
  await p.click('[data-id="814380"]');
  await p.waitForSelector('#detail');
  assert.equal(await p.isVisible('#browser'),false);
  assert.equal(await p.evaluate(() => document.documentElement.scrollWidth),360);
  assert.match(await p.textContent('.analysis'),/Proposed adaptation/);
  const first = p.locator('#profile section').first();
  await first.locator('summary').click();
  assert.match(await first.locator('details').textContent(),/Deflection and Posture/);
  const experiment=first.locator('.experiment a');
  const href=await experiment.getAttribute('href');
  const envelope=JSON.parse(decodeURIComponent(href.split('#gdt1=')[1]));
  assert.equal(envelope.route.id,'combat');
  assert.equal(envelope.route.returnTo.id,'814380');
  assert.ok((await experiment.boundingBox()).height>=44);
  const [tab]=await Promise.all([p.context().waitForEvent('page'),experiment.click()]);
  await tab.waitForSelector('#profile-return button');
  assert.equal(await tab.evaluate(()=>Handoff.readLink().route.id),'combat');
  await tab.click('#next');
  assert.equal(await tab.evaluate(()=>Handoff.readLink().route.id),'light');
  await tab.reload();
  await tab.waitForSelector('#profile-return button');
  assert.equal(await tab.evaluate(()=>Handoff.readLink().route.id),'light');
  await Promise.all([tab.waitForEvent('close'),tab.click('#profile-return button')]);
  assert.equal(await p.inputValue('#search'),'814380');
  assert.equal(await p.evaluate(()=>document.activeElement.href),await experiment.evaluate(a=>a.href));
  assert.deepEqual(await p.evaluate(() => gameEvidence()),[]);
  await first.locator('[data-key]').click();
  await p.click('#back');
  assert.equal(await p.inputValue('#search'),'814380');
  await p.click('#clear');
  const other = games.find(g => g.appid!==814380);
  await p.fill('#search',String(other.appid));
  await p.click('[data-id="'+other.appid+'"]');
  await p.locator('#profile [data-key]').nth(2).click();
  assert.equal(await p.textContent('#count'),'2');
  await p.click('#brief');
  await p.locator('#items button').first().click();
  await p.click('#close');
  const expected = [{kind:'observation',id:'profile/'+other.appid,revision:1,config:{index:2}}];
  assert.deepEqual(await p.evaluate(() => gameEvidence()),expected);
  await p.click('#send-design');
  await p.waitForURL('**/designer/index.html#gdt1=*');
  assert.deepEqual(await p.evaluate(() => Handoff.readLink().items),expected);
});

test('Legacy and validated routes open a profile, bad destinations stay local',offline,async t => {
  const p = await open(t,390,'#814380');
  assert.match(await p.textContent('#profile h2'),/Sekiro/);
  for (const hash of ['#999999999','#gdt1=%','#https://example.org',route('','designer')]) {
    await p.goto(url+hash);
    await p.waitForSelector('#warning:not(:empty)');
    assert.equal(await p.isVisible('#browser'),true);
    assert.equal(await p.isVisible('#detail'),false);
    assert.equal(p.url().split('#')[0],url);
  }
  await p.goto(url+route('814380'));
  await p.waitForSelector('#profile h2');
  assert.match(await p.textContent('#profile h2'),/Sekiro/);
});

test('Missing profile bundle offers local recovery',offline,async t => {
  const p = await open(t,360,'',true);
  assert.match(await p.textContent('#warning'),/catalog unavailable/);
  assert.equal(await p.isDisabled('#send-design'),true);
  assert.equal(await p.isVisible('#warning button'),true);
});

test('Every bundled AppID resolves offline with its ordered facts and citations',offline,async t => {
  const p = await open(t);
  const {failed,links} = await p.evaluate(() => {
    const failed = [],links = [];
    for (const game of gameProfiles) {
      history.replaceState(null,'','#'+game.appid);
      window.dispatchEvent(new HashChangeEvent('hashchange'));
      const sections = document.querySelectorAll('#profile section');
      for(const section of sections){
        const a=section.querySelector('.experiment a');
        if(a) {
          const data=JSON.parse(decodeURIComponent(a.hash.slice(6)));
          if(data.route.returnTo.id!==String(game.appid)||data.items.length||data.draft||
              !section.querySelector('.experiment').textContent.includes('Design exercise'))failed.push(game.appid);
          links.push(data.route.id);
        }
      }
      if (document.querySelector('#profile h2')?.textContent !== game.game ||
          sections.length !== game.facts.length || game.facts.some((fact,i) =>
            !sections[i].querySelector('.experiment a[href*="#gdt1="]') ||
            sections[i].querySelector('p').textContent !== fact.observation ||
            sections[i].querySelector('details a')?.href !== fact.url ||
            sections[i].querySelector('details p').textContent !== fact.locator ||
            sections[i].querySelector('[data-key]').dataset.key !== game.appid+'/'+i)) {
        failed.push(game.appid);
      }
    }
    return {failed,links};
  });
  assert.deepEqual(failed,[]);
  assert.equal(links.length,games.reduce((n,g)=>n+g.facts.length,0));
  await p.goto(new URL('../labs/index.html#combat',url).href);
  const ids=await p.evaluate(()=>LabScenes.map(row=>row.id));
  assert.deepEqual([...new Set(links)].filter(id=>!ids.includes(id)),[]);
});
