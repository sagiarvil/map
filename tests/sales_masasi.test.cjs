'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {readFileSync}=require('node:fs'),{join}=require('node:path'),{gunzipSync}=require('node:zlib'),{createHash}=require('node:crypto');
const read=p=>readFileSync(join(__dirname,'..',p));
const src=p=>read('sales-kit/'+p).toString('utf8');
const data=p=>JSON.parse(src(p+'.json'));
const sectors=src('sectors.txt').trim().split(/\r?\n/).map(x=>x.split('|'));
const e=require('../sales-kit/engine.js')(sectors);
const manifest=data('manifest'),examples=data('examples');
const packs=manifest.map(([file])=>read('hosting/'+file));
const rows=packs.flatMap(buf=>JSON.parse(gunzipSync(buf)));
const matches=(fn,n)=>assert.equal(rows.filter(fn).length,n);

test('catalog and calendar have no dangling sectors',()=>{
 assert.equal(e.byId.size,32);assert.equal(sectors.length,32);
 for(const x of sectors){assert.equal(x.length,11);assert.ok(x.every(Boolean));assert.match(x[2],/^[123]{3}$/)}
 assert.equal(examples.length,35);assert.equal(data('events').length,15);
 for(const [a,b,,,city,id,task,url] of data('events')){
  assert.ok(Date.parse(a)<=Date.parse(b)&&city&&task&&e.byId.has(id)&&e.safe(url));
 }
 for(const r of examples)assert.ok(e.safe(r[7])&&r[8]&&r[0]==='WEB');
});
test('pinned sources, bytes, sha256, per-package row counts and compiled bundle',()=>{
 for(const {url,git_blob,length} of data('sources')){
  assert.match(url,/^https:\/\/raw\.githubusercontent\.com\/[^/]+\/[^/]+\/[0-9a-f]{40}\//);
  assert.match(git_blob,/^[0-9a-f]{40}$/);assert.ok(length>0)
 }
 const bundle=read('hosting/satis.js').toString();
 manifest.forEach(([name,sha,n,size],i)=>{
  const b=packs[i];assert.equal(name,'satis-'+sha.slice(0,12)+'.json.gz');
  assert.equal(b.length,size);assert.equal(createHash('sha256').update(b).digest('hex'),sha);
  assert.equal(JSON.parse(gunzipSync(b)).length,n);assert.ok(bundle.includes(sha))
 });
 for(const f of ['engine.js','worker.js','ui.js'])assert.ok(bundle.includes(src(f)));
 assert.equal(read('hosting/index.html').toString().split('src="/satis.js').length,2);
});
test('stable source keys, supported region and sector codes, bounded scores',()=>{
 const all=[...examples,...rows];assert.equal(new Set(all.map(e.key)).size,all.length);
 for(const r of all){
  assert.ok(r[1]&&r[2]&&r.every(v=>typeof v==='string'&&v.length<=4096));
  assert.ok(e.byId.has(r[3]));assert.match(r[4],/^[A-Z]{2}$/);
  assert.ok(!r[7]||e.safe(r[7]),r[7]);
  const scores=['Yeni','Görüşüldü','İhtiyaç teyitli','Teklif istendi','Sipariş'].map(stage=>e.score(r,{stage}));
  assert.ok(scores[0]<=75&&scores.at(-1)<=100&&scores.every((s,i)=>!i||s>scores[i-1]));
  assert.equal(e.score(r,{stage:'Uygun değil'}),0)
 }
});
test('coverage and private-sector breakout for this snapshot',()=>{
 assert.equal(rows.length,43782);assert.equal(new Set(rows.map(r=>r[4])).size,241);
 for(const [k,n] of Object.entries({TR:680,ROR:34252,ET:3038,EV:2542,OA:3270}))matches(r=>r[0]===k,n);
 matches(r=>r[3]==='pharma',1875);matches(r=>r[0]==='TR'&&r[6].startsWith('Özel '),484);
 matches(r=>r[0]==='TR'&&r[5]==='İstanbul',224);
 assert.equal(new Set(rows.filter(r=>r[0]==='TR').map(r=>r[5])).size,55);
 matches(r=>r[0]==='ET'&&['SA','AE','QA','KW','OM','BH'].includes(r[4]),267);
});
test('category matching, Turkish characters and rejection of ambiguous matches',()=>{
 assert.equal(e.norm('İZMİR, ŞİŞLİ, IĞDIR'),'izmir sisli igdir');
 assert.equal(e.identify('','diş kliniği'),'dent');assert.equal(e.identify('ACME İlaç Sanayi',''),'pharma');
 assert.equal(e.identify('Messebau GmbH',''),'exhibit');
 assert.equal(e.identify('','Eczane'),'');assert.equal(e.identify('','Bar'),'');
 for(const u of ['javascript:alert(1)','data:text/html,x','file:///etc','https://user:pass@example.org'])assert.equal(e.safe(u),'');
 assert.equal(e.url('example.org'),'https://example.org/');
});
test('city guard, ordering, malformed records, cancellation boundaries and output cap',()=>{
 const raw={city:'Ankara',cats:['Hastane','Company'],dists:['Çankaya'],rows:[['A',0,0,'a.example'],['B',0],['C Pharma',1,0,'c.example'],['',1],['D',5]]};
 const m={slug:'ankara',city:'Ankara',iso:'TR',count:5};
 assert.throws(()=>e.scan(raw,{...m,city:'Bursa'}));assert.throws(()=>e.scan(raw,{...m,count:4}));
 const r=e.scan(raw,m,'',false,1);
 assert.deepEqual([r.count,r.invalid,r.hits,r.data.length],[5,2,3,1]);
 assert.equal(e.scan(raw,m,'',true).hits,2);assert.equal(e.scan(raw,m,'health',true).hits,1);
 assert.equal(e.scan(raw,m,'pharma',true).data[0][2],'C Pharma');
 assert.equal(e.scan(raw,m,'',false,0).data.length,0);
 assert.equal(e.scan({...raw,rows:[]},{...m,count:0},'',false).hits,0)
});
