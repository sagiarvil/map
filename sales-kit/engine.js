/* Pure functions. The exact same classifier runs in the browser worker and in tests. */
function makeEngine(sectors){
 const byId=new Map(sectors.map(x=>[x[0],x])), tags=new Map();
 function norm(v){return String(v??'').toLowerCase().replaceAll('ı','i').normalize('NFKD').replace(/\p{M}/gu,'').replace(/[^\p{L}\p{N}]+/gu,' ').trim()}
 function str(v,n=300){return String(v??'').replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,n)}
 function safe(v){try{const u=new URL(str(v,1500));return /^https?:$/.test(u.protocol)&&!u.username&&!u.password?u.href:''}catch{return ''}}
 const url=v=>safe(v)||(/^[a-z\d.-]+\.[a-z]{2,}(?:\/|$)/i.test(v||'')?safe('https://'+v):'');
 for(const [id,title,,,,,,,,,terms] of sectors)for(const tag of [...terms.split(';'),title])tags.set(norm(tag),id);
 const patterns=[
  ['coffee',/\b(kahve makine\w*|kahve otomat\w*|ofis kahve\w*|vending machines?|coffee service|kaffeevollautomaten|kaffeepartner|koffiemachine\w*|coffee systems?)\b/],
  ['exhibit',/\b(fuar stand\w*|messebau|exhibition stand\w*|standbouw)\b/],
  ['bar',/\b(mobil kahve|coffee cart|coffee catering|mobile barista)\b/],
  ['agency',/\b(kongre organizasyon\w*|kongre turizm|mice agency|conference orga\w*|messeagentur|congress management)\b/],
  ['pharma',/\b(ila[cç] (san\w*|tic\w*|uretim)|pharma\w*|biyoteknoloji|biotech\w*|therapeutics)\b/],
  ['med',/\b(medikal (cihaz\w*|urun\w*|sistem\w*)|medical devices?|medizintechnik|dental (supply|depo\w*)|dis deposu|laboratuvar cihazlari)\b/],
  ['dent',/\b(dis (hastane\w*|klinigi|poliklinigi)|dental (hospital|clinic|center|centre)|agiz ve dis sagligi|zahnklinik)\b/],
  ['health',/\b(hastanesi|tip merkezi|klinikum|krankenhaus|hospital|hopital|hastaneleri)\b/],
  ['venue',/\b(kongre merkezi|convention cent(er|re)|kongresszentrum|messezentrum)\b/],
  ['hotel',/\b(hotel|oteli|tatil koyu|resort|otel)\b/],['stone',/\b(dogal tas|marble|mermer san\w*|seramik showroom)\b/],
  ['wellness',/\b(sac ekim\w*|hair transplant|estetik merkezi)\b/],
  ['auto',/\b(autohaus|otomotiv (san\w*|pazarlama)|car (dealer|showroom)|otomobil bayisi)\b/],
  ['chain',/\b(coffee franchise|kahve zinciri)\b/],['cowork',/\b(coworking|hazir ofis)\b/],
  ['interior',/\b(ic mimarlik|interior design|interior fit out|innenarchitektur)\b/],
  ['realty',/\b(proje satis ofisi|gayrimenkul gelistirme|real estate developer)\b/],
  ['energy',/\b(akaryakit istasyonu|petrol istasyonu|fuel station|tankstelle)\b/]
 ];
 function identify(name,cat,deep=true){
   const exact=tags.get(norm(cat));if(exact)return exact;
   if(!deep)return '';
   const n=norm(cat+' '+name);return patterns.find(([,rx])=>rx.test(n))?.[0]||''
 }
 function signal(r){
   // B: potential project value, R: repeatability, E: ease of entry. 60 + 15 + 25.
   const sec=byId.get(r[3]);if(!sec)return 0;
   const [b,t,e]=sec[2].split('').map(Number);
   const fit=7*b+7*t+6*e;
   const proof=r[0]==='WEB'?15:r[0]==='TR'?10:r[0]==='ET'?9:r[0]==='OA'?6:r[0]==='ROR'&&!r[6].includes('eşleşmesi')?6:r[0]==='EV'&&!r[6].includes('teyitsiz')?5:2;
   return fit+proof;
 }
 const key=r=>r[0]+':'+r[1];
 function stage(m){return m?.stage||'Yeni'}
 function score(r,m){
   const s=stage(m);if(s==='Uygun değil')return 0;
   return signal(r)+({'Görüşüldü':5,'İhtiyaç teyitli':15,'Teklif istendi':22,'Sipariş':25}[s]||0)
 }
 function scan(raw,m,sector,onlyWeb,cap=12000){
   if(!Array.isArray(raw.rows)||!Array.isArray(raw.cats)||raw.rows.length!==m.count||!m.city||norm(raw.city)!==norm(m.city))throw Error('Dosya ve şehir dizini uyuşmuyor');
   const cats=raw.cats.map(t=>identify('',t,false)),extra=new Set(['business','company','other','office','corporate office','local business','party and event planning','organization','business service','trade','establishment','hospitality','wholesale','industrial','commercial','medical','health','healthcare','coffee shop','building or construction service','event planner','']);
   const check=raw.cats.map(t=>extra.has(norm(t)));
   const data=[];let hits=0,invalid=0;
   for(const a of raw.rows){
     if(!Array.isArray(a)||typeof a[0]!=='string'||!a[0].trim()||!Number.isInteger(a[1])||typeof raw.cats[a[1]]!=='string'){invalid++;continue}
     const sec=cats[a[1]]||(check[a[1]]?identify(a[0],''):null);
     if(!sec||(sector&&sec!==sector))continue;
     const web=url(a[3]);if(onlyWeb&&!web)continue;
     hits++;if(data.length>=cap)continue;
     const district=str(raw.dists?.[a[2]]),addr=str(a[6]);
     const geo=typeof a[7]==='number'&&typeof a[8]==='number'&&Math.abs(a[7])<=90&&Math.abs(a[8])<=180&&(a[7]||a[8])?a[7]+','+a[8]:'';
     const list=v=>Array.isArray(v)?str(v.slice(0,4).join('; ')):'';
     const id=JSON.stringify([m.slug,norm(a[0]),norm(district),norm(addr),geo,web,list(a[5])]);
     data.push(['MAP',id,str(a[0]),sec,m.iso,m.city,str(raw.cats[a[1]]),web,[district,addr].filter(Boolean).join(' · '),geo,list(a[4]),list(a[5])]);
   }
   return {data,hits,invalid,count:raw.rows.length}
 }
 return {norm,str,url,safe,byId,identify,score,signal,scan,key,stage};
}
if(typeof module!=='undefined' && module.exports)module.exports=makeEngine;
