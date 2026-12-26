const $h=id=>document.getElementById(id);
const launchpad=document.querySelector('.netsis-shortcuts-grid');
const solo=!!$h('sales-root');
if(!solo&&!launchpad || $h('sales-mount'))return;
const mount=document.createElement(solo?'div':'dialog');
mount.id='sales-mount';mount.setAttribute('aria-label','Satış Masası');
if(!solo){
 mount.style.cssText='padding:0;border:0;margin:0;width:100%;height:100dvh;max-width:none;max-height:none;overflow:hidden;border-radius:0;background:#f6f7f4';
}
document.body.append(mount);
const wrap=document.createElement('div');mount.append(wrap);
const root=wrap.attachShadow({mode:'open'}),$=id=>root.getElementById(id);
const E=makeEngine(SECTORS),{safe,norm,str,score,key,stage,byId}=E,fmt=x=>Number(x).toLocaleString('tr-TR');
const esc=s=>String(s??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const opt=(v,n)=>`<option value="${esc(v)}">${esc(n)}</option>`;
const anc=(u,n)=>safe(u)?`<a target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" href="${esc(safe(u))}">${esc(n)}</a>`:'';
const SOURCES={WEB:'İş modeli örnekleri',TR:'TR sağlık turizmi',ROR:'ROR kurumları',ET:'EVENTTHING oteller',EV:'EVENTTHING mekânlar',OA:'OurAirports',MAP:'Haritalar dizini',CSV:'CSV ve açık liste',ADD:'Elle eklenen'};
const steps=['Yeni','Görüşüldü','İhtiyaç teyitli','Teklif istendi','Sipariş','Uygun değil'];
const eu='AL AD AT BE BA BG HR CY CZ DK EE FI FR DE GR HU IS IE IT LV LI LT LU MT MD MC ME NL MK NO PL PT RO SM RS SK SI ES SE CH UA GB XK VA BY'.split(' '),gcc=['SA','AE','QA','KW','BH','OM'],dach=['DE','AT','CH'];
const names=new Intl.DisplayNames(['tr'],{type:'region'}),coll=new Intl.Collator('tr',{sensitivity:'base'});
function country(cc){if(cc==="CY")return "Kıbrıs";return MARKETS[cc]?.[0]||(/^[A-Z]{2}$/.test(cc)?names.of(cc):'Belirtilmedi')}
const secOpts=SECTORS.map(a=>opt(a[0],a[1])).join('');
const sourceURL=r=>({WEB:r[7],TR:LINKS.tcg,ROR:'https://ror.org/'+encodeURIComponent(r[1]),ET:LINKS.venue,EV:LINKS.venue,OA:'https://ourairports.com/airports/'+encodeURIComponent(r[1])+'/',MAP:'https://haritalar.77.216.202.133.sslip.io/'}[r[0]]||'');
const sourceName=k=>SOURCES[k]||'Diğer', day=()=>{let d=new Date();return new Date(+d-d.getTimezoneOffset()*60000).toISOString().slice(0,10)};
const license=k=>k==='TR'?'TurkClinics Guide (2026) · CC BY 4.0':k==='ET'||k==='EV'?'EVENTTHING · CC BY 4.0':k==='ROR'?'ROR v2.17 · CC0':k==='OA'?'OurAirports · Public domain':sourceName(k);
let eventOnly=false;let all=new Map(),items=[],filtered=[],history=new Map(),initialized=false,tracking=false,selected='',offset=0,currentTab='list',db=null,busy=false,dbWarn='',indexByKey=new Map(),sectorFuse,dir=[],errData='',scanning=null;
const limit=24;
const todayDue=m=>!!(m?.next&&m.next<=day()&&!['Uygun değil','Sipariş'].includes(m.stage));
function status(msg=''){$('status').textContent=[dbWarn,errData,msg].filter(Boolean).join('  ')}
function put(r){if(!all.has(key(r)))all.set(key(r),r)}
function meta(r){return history.get(key(r))?.meta}
function database(){
 return new Promise((res,rej)=>{
  const req=indexedDB.open('haritalar-sales-local-v1',1);
  req.onupgradeneeded=()=>req.result.createObjectStore('tracked',{keyPath:'id'});
  req.onerror=()=>rej(req.error);req.onblocked=()=>rej(Error('Veritabanı başka sekmede açık.'));
  req.onsuccess=()=>{db=req.result;db.onversionchange=()=>db.close();const q=db.transaction('tracked').objectStore('tracked').getAll();q.onsuccess=()=>res(q.result);q.onerror=()=>rej(q.error)};
 })
}
function validTrack(t){
 return t&&Array.isArray(t.row)&&t.row.length>=10&&t.row.length<=12&&t.row.every(v=>typeof v==='string'&&v.length<=4096)&&t.id===key(t.row)&&Object.hasOwn(SOURCES,t.row[0])&&byId.has(t.row[3])&&/^[A-Z]{2}$/.test(t.row[4])&&t.row[2]&&t.meta&&steps.includes(t.meta.stage)&&typeof t.meta.note==='string'&&t.meta.note.length<=1500&&typeof t.meta.next==='string'&&(!t.meta.next||/^\d{4}-\d\d-\d\d$/.test(t.meta.next))&&(!steps.slice(2,5).includes(t.meta.stage)||t.meta.note.trim().length>=5)
}
async function persist(arr,remove=false){
 if(!remove&&!arr.every(validTrack))throw Error('Geçersiz kayıt veya eksik kanıt.');
 if(db)await new Promise((ok,fail)=>{
   const tx=db.transaction('tracked','readwrite'),s=tx.objectStore('tracked');
   tx.oncomplete=ok;tx.onabort=()=>fail(tx.error||Error('Yazma başarısız.'));
   for(const a of arr)remove?s.delete(a.id):s.put(a)
 });
 for(const a of arr){if(remove){history.delete(a.id);if(a.row[0]==='ADD')all.delete(a.id)}else{history.set(a.id,a);put(a.row)}}
}
function fail(e){busy=false;status('İşlem tamamlanamadı. '+str(e?.message||e));$('app').scrollTop=0}
function download(file,mime,s){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([s],{type:mime}));a.download=file;root.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
async function decodePack([file,digest,count,size],encoded){
 let bytes;
 if(encoded){const bin=atob(encoded);bytes=new Uint8Array(bin.length);for(let k=0;k<bin.length;k++)bytes[k]=bin.charCodeAt(k)}
 else bytes=await fetchBytes('/'+file,size+128,30000);
 if(bytes.length!==size)throw Error(file+' boyut hatası');
 if(!crypto.subtle)throw Error('HTTPS veya localhost gerekli.');
 const actual=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('');
 if(actual!==digest)throw Error(file+' bütünlük kontrolü başarısız.');
 const rows=await unpack(bytes,100*1024*1024);
 if(!Array.isArray(rows)||rows.length!==count||rows.some(x=>!Array.isArray(x)||x.length<10||!byId.has(x[3])))throw Error('Paket şeması doğrulanamadı.');
 return rows
}
async function fetchBytes(path,max,timeout=45000,signal){
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),timeout),abort=()=>ctrl.abort();
 if(signal?.aborted)ctrl.abort();signal?.addEventListener('abort',abort,{once:true});
 try{
   const res=await fetch(path,{signal:ctrl.signal,credentials:'same-origin',redirect:'error'});
   if(!res.ok)throw Error('HTTP '+res.status);
   if(+res.headers.get('content-length')>max)throw Error('Boyut sınırı aşıldı');
   const reader=res.body.getReader(),chunks=[];let size=0;
   while(true){const x=await reader.read();if(x.done)break;size+=x.value.length;if(size>max){await reader.cancel();throw Error('Boyut sınırı aşıldı')}chunks.push(x.value)}
   return new Uint8Array(await new Blob(chunks).arrayBuffer())
 }finally{clearTimeout(timer);signal?.removeEventListener('abort',abort)}
}
async function reload(){
 busy=true;status('Kaynak dosyaları doğrulanıyor…');let lost=[];
 for(const [i,m] of PACKS.entries()){
   try{for(const row of await decodePack(m,INLINE?.[i]))all.set(key(row),row)}
   catch(e){lost.push(m[0]+' '+e.message)}
 }
 errData=lost.length?'Eksik kaynak paketi. '+lost.join(' · ')+' Yeniden yükleyin.':'';
 busy=false;status();reindex();methods()
}
function reindex(){
 items=Array.from(all.values()).map(r=>{
  const m=meta(r);return {r,m,id:key(r),s:score(r,m),h:norm([r[2],country(r[4]),r[5],r[6],r[7],m?.note].join(' '))}
 });
 indexByKey=new Map(items.map(i=>[i.id,i]));const ccs=Array.from(new Set(items.map(x=>x.r[4]))).sort((a,b)=>coll.compare(country(a),country(b)));
 const opts=Array.from(new Set(['TR',...ccs,...Object.keys(MARKETS)])).map(a=>opt(a,country(a))).join('');
 for(const f of ['newCC','impCountry']){const v=$(f).value;$(f).innerHTML=opts;if(v)$(f).value=v}
 items.sort((a,b)=>b.s-a.s||Number(b.r[0]==='WEB')-Number(a.r[0]==='WEB')||(a.r[0]==='WEB'&&b.r[0]==='WEB'?EXAMPLES.indexOf(a.r)-EXAMPLES.indexOf(b.r):Number(b.r[4]==='TR')-Number(a.r[4]==='TR'))||coll.compare(a.r[2],b.r[2]));
 const foreign=items.filter(x=>x.r[4]!=='TR').length;
 $('stats').innerHTML=[[items.length,'Kaynak kaydı'],[items.length-foreign,'Türkiye'],[foreign,'Yurt dışı'],[history.size,'Takipte · '+[...history.values()].filter(t=>todayDue(t.meta)).length+' vadesi geldi']].map(([a,b])=>`<div><strong>${fmt(a)}</strong><span>${esc(b)}</span></div>`).join('');
 filters(true);apply()
}
function inside(cc){
 switch($('region').value){case 'INT':return cc!=='TR';case 'TR':return cc==='TR';case 'EU':return eu.includes(cc);case 'GCC':return gcc.includes(cc);case 'DACH':return dach.includes(cc);default:return true}
}
function filters(resetCountries){
 const c=$('country'),a=$('city'),old=c.value,city=a.value,rr=$('region').value;
 const allowed=items.filter(x=>inside(x.r[4]));
 if(resetCountries){
   const opts=Array.from(new Set(allowed.map(x=>x.r[4]))).sort((a,b)=>coll.compare(country(a),country(b)));
   c.innerHTML=opt('','Tüm ülkeler')+opts.map(cc=>opt(cc,country(cc))).join('');if(opts.includes(old))c.value=old;
   c.disabled=rr==='TR'
 }
 const set=new Set(allowed.filter(x=>!c.value||x.r[4]===c.value).map(i=>i.r[5]).filter(Boolean));
 a.innerHTML=opt('','Tüm şehirler')+([...set].sort(coll.compare).map(v=>opt(v,v))).join('');
 if(set.has(city))a.value=city;
}
function apply(){
 const [q,co,ci,se,sr,st,order]=['query','country','city','sector','source','stage','sort'].map(t=>$(t).value),terms=norm(q).split(' ').filter(Boolean),only=$('web').checked;
 filtered=items.filter(({r,m,h})=>(!tracking||m)&&(!eventOnly||['pharma','agency','med','exhibit','bar'].includes(r[3]))&&(!co||co===r[4])&&(!ci||ci===r[5])&&(!se||r[3]===se)&&(!sr||sr===r[0]||(sr==='TR_PRIVATE'&&r[0]==='TR'&&r[6].startsWith('Özel ')))&&(!st||(st==='due'?todayDue(m):stage(m)===st))&&(!only||r[7])&&inside(r[4])&&terms.every(t=>h.includes(t)));
 if(order==='budget'||order==='repeat'){
  const pos=order==='budget'?0:1;filtered.sort((a,b)=>byId.get(b.r[3])[2][pos]-byId.get(a.r[3])[2][pos])
 }else if(order==='next')filtered.sort((a,b)=>(a.m?.next||'9999').localeCompare(b.m?.next||'9999'));
 else if(order==='name')filtered.sort((a,b)=>coll.compare(a.r[2],b.r[2]));
 offset=0;selected=filtered[0]?.id||'';render()
}
function clearFilters(){
 eventOnly=false;
 for(const t of ['region','country','city','source','sector','stage','query'])$(t).value='';
 $('sort').value='score';$('web').checked=false;tracking=false;filters(true)
}
function view(name){
 currentTab=name;for(const el of root.querySelectorAll('main>section'))el.hidden=el.id!==name;
 for(const el of root.querySelectorAll('nav button')){el.classList.toggle('active',el.dataset.tab===name);el.setAttribute('aria-pressed',String(el.dataset.tab===name))}
 if(name==='scan'&&!solo&&!dir.length)manifest();
 $('app').scrollTop=0;root.querySelector('.split').classList.remove('showDetail');
}
function preset(id){
 clearFilters();
 if(id==='PRIVATE'){$('region').value='TR';filters(true);$('source').value='TR_PRIVATE'}
 else if(id==='DEMO'){eventOnly=true;$('source').value='WEB'}
 else{
 $('region').value=id;filters(true);
 if(id==='TR')$('source').value='TR';
 if(id==='GCC'){$('source').value='ET';$('sector').value='hotel'}
 if(id==='EU'){$('source').value='WEB';$('sector').value='coffee'}
 }
 apply()
}
function sectorView(id){clearFilters();$('sector').value=id;apply();view('list')}
function render(){
 $('tracked').classList.toggle('on',tracking);$('tracked').textContent=tracking?'Tüm adaylara dön':'Takip listem';
 const a=filtered.slice(offset,offset+limit);
 const f=['region','country','city','sector','source','stage'].filter(k=>$(k).value).length+Number($('web').checked)+Number(eventOnly);
 $('mobileFilter').textContent=($('filterBox').classList.contains('shown')?'Filtreleri gizle':'Filtreler')+(f?' · '+f+' etkin':'');
 $('count').textContent=fmt(filtered.length)+' eşleşme'+(tracking?' · Takip listem':'')+(eventOnly?' · İlaç ve kongre':'')+'  /  Puan satış önceliğini gösterir';
 $('prev').disabled=offset===0;$('next').disabled=offset+limit>=filtered.length;$('download').disabled=!a.length;
 $('page').textContent=(a.length?1+offset/limit:0)+' / '+fmt(Math.ceil(filtered.length/limit));
 $('rows').innerHTML=a.length?a.map(({r,id,s,m},idx)=>`<button class="item ${selected===id?'sel':''}" data-idx="${offset+idx}"><span class="score">${s}</span><span><b>${esc(r[2])}</b><small>${esc([country(r[4]),r[5],byId.get(r[3])[1]].filter(Boolean).join(' · '))}</small></span><em>${m?'<span>'+esc(stage(m))+(todayDue(m)?' • Bugün':'')+'</span>':''}${esc(sourceName(r[0]))}</em></button>`).join(''):'<div class="empty"><h2>Eşleşme yok</h2><p>Filtreyi genişletin, yeni bir şehir dosyası tarayın veya CSV ekleyin. Boş sonuç, pazarda talep bulunmadığını göstermez.</p><button data-tab="scan">Veri ekle</button></div>';
 detail()
}
function detail(){
 const el=$('detail'),it=indexByKey.get(selected);
 el.hidden=!it;if(!it){el.textContent='';root.querySelector('.split').classList.remove('showDetail');return}
 const {r,m,s}=it,[so,,name,se,cc,city,cat,url,extra,geo,email,phone]=r;
 const [,title,grade,product,models,buyer,trigger,pitch,tr,en]=byId.get(se);
 const where=[name,city,country(cc)].filter(Boolean).join(' '),mapQuery=(geo&&/^-?\d+(\.\d+)?,-?\d+(\.\d+)?$/.test(geo))?geo:where;
 const proof=sourceURL(r),base=E.signal(r),pt=7*grade[0]+7*grade[1]+6*grade[2];
 const known=cc!=='CY'&&MARKETS[cc];
 const lead=cc==='TR'?pitch:`We build made-to-order reception counters and coffee stations in Türkiye. Do you source these units externally? Could we quote one pilot based on your equipment dimensions, installation city and project date?`;
 el.innerHTML=`<button id="back">← Liste</button><div class="capline">${esc(sourceName(so))} &nbsp; / &nbsp; ${s} PUAN</div><h2>${esc(name)}</h2>
 <p>${esc([city,country(cc),cat].filter(Boolean).join(' · '))}</p>
 <div class="actions">${anc(url,so==='WEB'?'Firma sayfası':'Web adresi')}${proof!==url?anc(proof,'Kaynak'):''}${anc('https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(mapQuery),'Haritada ara')}${anc('https://www.google.com/search?q='+encodeURIComponent(where+(cc==='TR'?' satın alma yeni şube ihale':' procurement new opening tender')),'Alım sinyali ara')}</div>
 ${extra?'<p>'+esc(extra)+'</p>':''}${email||phone?'<p>'+esc([email,phone].filter(Boolean).join(' · '))+'</p>':''}
 <div class="sep"><h3>${esc(title)}</h3><p>${esc(product)}</p><div class="actions">${anc(LINKS.sites1,'POURBLOCK')}${anc(se==='coffee'||se==='energy'?LINKS.sites23:['agency','bar','exhibit','pharma'].includes(se)?LINKS.sectorLinks0:LINKS.sites0,'Kahve Köşem')}</div><p>Model önerisi · ${esc(models)}</p></div>
 <h3>Kime, ne zaman?</h3><p>${esc(buyer)}<br>${esc(trigger)}</p>
 <div class="pitch">${esc(pitch)}</div>
 <details><summary>Puan gerekçesi ve görüşme metni</summary><p>${s?('Sektör '+pt+'/60 · kaynak '+(base-pt)+'/15 · görüşme '+(s-base)+'/25'):'Uygun değil olarak işaretlendi.'} Satın alma isteği ancak doğrudan teyitle kaydedilir.</p><p>${esc(lead)}</p><p>${esc(license(so))} · ${esc(so==='ROR'?'ROR, kurumun beyan edilen şehri.':so==='TR'?'29.10.2026 tarihli kaynak kesiti.':so==='MAP'?'Dizin kategorisi otomatik eşleşti.':'Bilgileri görüşmeden önce güncelleyin.')}</p></details>
 <form id="follow" class="sep"><div class="twin"><label>Satış aşaması<select id="progression">${steps.map(k=>opt(k,k)).join('')}</select></label><label>Sonraki temas<input id="date" type="date" value="${esc(m?.next)}"></label></div>
 <label>Görüşme kanıtı ve not<textarea id="note" maxlength="1500" placeholder="Tarih, proje, adet ve bütçe sahibi">${esc(m?.note)}</textarea></label>
 <div class="actions"><button class="dark">${m?'Güncelle':'Takibe al'}</button>${m?'<button type="button" id="forget">Takipten çıkar</button>':''}</div>
 <div id="saved" role="status"></div></form>${!solo&&known?'<button id="toHost" class="sep">Haritalar’da sektör aramasını hazırla</button>':''}`;
 el.scrollTop=0;$('progression').value=stage(m);
 $('follow').onsubmit=async e=>{
  e.preventDefault();const st=$('progression').value,note=$('note').value.trim(),next=$('date').value;
  if(steps.slice(2,5).includes(st)&&note.length<5){$('saved').textContent='Bu aşama için görüşme tarihi ve kanıt girin.';return}
  try{await persist([{id:it.id,row:r,meta:{stage:st,note,next}}]);afterEdit(it.id,db?'Kaydedildi.':'Geçici kayıt. Yedek alın.')}catch(err){$('saved').textContent='Kaydedilemedi. '+err.message}
 };
 if(m)$('forget').onclick=async()=>{if(confirm('Bu kaydın takibi, notu ve takip tarihi kaldırılsın mı?'))try{await persist([history.get(it.id)],true);afterEdit(it.id,'Takipten çıkarıldı.')}catch(e){fail(e)}};
 if($('toHost'))$('toHost').onclick=()=>toHost(cc,city,cc==='TR'?tr:en)
}
function afterEdit(id,msg){
 reindex();const p=filtered.findIndex(i=>i.id===id);
 if(p>=0){offset=Math.floor(p/limit)*limit;selected=id;render();$('saved').textContent=msg}
 else{root.querySelector('.split').classList.remove('showDetail');status(msg+' Kayıt geçerli filtrenin dışında.')}
}

function cards(){
 const q=norm($('secQuery').value);
 const rows=q?sectorFuse.search(q).map(x=>x.item.row):SECTORS;
 $('cards').innerHTML=rows.map(([id,t,g,p,md,b,k,pt,tr,en])=>`<article><div class="capline">PROJE ${g[0]} &nbsp; / &nbsp; TEKRAR ${g[1]} &nbsp; / &nbsp; ERİŞİM ${g[2]}</div><h2>${esc(t)}</h2><p>${esc(p)}</p><b>${esc(md)}</b><p>${esc(b)}<br>${esc(k)}</p><div class="pitch">${esc(pt)}</div><small>${esc(tr)} · ${esc(en)}</small><div class="actions"><button data-sec="${id}">Adayları gör</button>${!solo?'<button data-scan="'+id+'">Dizinde tara</button>':''}</div></article>`).join('')||'<p>Ürün adı veya sektörle yeniden arayın.</p>'
}
function methods(){
 const total=PACKS.filter(p=>!p[0].startsWith('yerel-')).reduce((a,p)=>a+p[2],0);
 $('methods').innerHTML=`<p>Bu sıralama, ilk görüşmeye nereden başlayacağınızı gösterir. Sektör varsayımı en çok 60, kaynağın gösterdiği faaliyet 15, sizin belgelediğiniz satış aşaması 25 puan getirir. Ödeme gücü, kredi skoru veya kapanış yüzdesi ölçülmez.</p>
 <div class="cards"><article><h2>Satış sırası</h2><p>Tekrarlı iş için kahve makinesi ve ikram işletmecilerini, kapsamlı tek proje için klinik grubu, otel yatırımcısı ve otomotiv bayilerini seçin. İlaç kongresinde sponsorun ajansını ve standı kuran firmayı ayrı sorun. Sağlık sektöründe marka, ikram ve teşhir kapsamını kuruluşun uyum birimine yazılı onaylatın.</p><p>${anc(LINKS.a12,'QPS Antalya tarifesi')} · ${anc(LINKS.a14,'EFCA stant kapsamı')} · ${anc(LINKS.mode0,'MODE Implant IDEX')}</p></article>
 <article><h2>İhracat için ilk teklif</h2><p>Almanya, Hollanda ve İngiltere’de makineye uygun demonte gövde, Dubai’de değişen ön yüzlü mobil bar, Suudi Arabistan’da yerel yükleniciyle örnek otel odası önerin. İngiltere’de vergi hariç 3.795 ve 4.775 GBP görülen örnekler perakende liste fiyatlarıdır. Üretici maliyeti ve gerçekleşen satış bilinmiyor.</p><p>${anc(EXAMPLES[0][7],'Coffee Tower 1')} · ${anc(LINKS.nattr5,'Coffee Station 2')}</p></article>
 <article><h2>Hangi bütçe kesin?</h2><p>Proje büyüklüğü × 7 + tekrar × 7 + erişim × 6. Faaliyet örneği 15, Türkiye sağlık dizini 10, otel 9, ROR kurum ve havalimanı 6, açık mekân 5, ad eşleşmesi ve diğerleri 2. Görüşüldü 5, ihtiyaç teyitli 15, teklif istendi 22, sipariş 25. Uygun olmayanlar sıfırlanır.</p><p>Şirket adından çıkan sektörler manuel kontrol gerektirir. Ülke ve şehir merkez veya şube konumu olabilir. Aynı grup farklı adres ve kaynaklarda birden çok kez bulunabilir.</p></article>
 <article><h2>Teklif sınırı</h2><p>1 prototip ile 5 ve 20 adetlik seri seçeneklerini ayırın. Cihaz, ekran, POS, nakliye, yerel vergi, saha bağlantısı ve kurulumun sorumlusunu yazın. Makine ölçüsü, servis kapağı, havalandırma, elektrik ve su yerleşimi doğrulanmadan üretime geçmeyin.</p><p>${anc(LINKS.sites22,'Üretim ortaklığı')} · ${anc(LINKS.sites1,'POURBLOCK')} · ${anc(LINKS.sectorLinks0,'Kongre modülleri')}</p></article></div>
 <h2>GitHub veri kaynakları · ${fmt(total)} dizin kaydı</h2><p>Kaynaklar 26 Aralık 2026 tarihinde incelendi. Seçili alanlar dönüştürüldü, faaliyetler eşleştirildi, kapalı kayıtlar mümkün olduğu ölçüde elendi. İsim ve adresler kaynağın tarihine aittir. Kurumun güncel statüsünü doğrudan doğrulayın.</p>
 <p>${anc(LINKS.tcg,'TurkClinics Guide (2026)')} · 680 hastane ve tıp merkezi, 55 il. Sağlık Bakanlığı listesinin 29.10.2026 kesiti. Tüm klinikleri kapsamaz. ${anc('https://www.turkclinicsguide.com/open-data','Veri sağlayıcı')} · ${anc('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')}</p>
 <p>${anc(LINKS.ror,'Research Organization Registry')} · v2.17, 14.12.2026, CC0. Aktif sağlık ve seçili eğitim kuruluşları ile adından sınıflandırılan şirketler. ROR kaydı bir satın alma duyurusu değildir.</p>
 <p>${anc(LINKS.venue,'EVENTTHING Venue Library')} · Ekim 2026 açık otel dizini, AVM ve seçili etkinlik mekânları. ${anc('https://creativecommons.org/licenses/by/4.0/','CC BY 4.0')} · ${anc(LINKS.air,'OurAirports')} · Kamusal veri, tarifeli orta ve büyük havalimanları.</p>
 <p>${anc('https://github.com/mholt/PapaParse','Papa Parse 5.7.2')} (MIT) · ${anc('https://github.com/krisk/Fuse','Fuse.js 7.5.0')} (Apache-2.0). Arama, notlar ve aktarım bu tarayıcıda işlenir. Dış bağlantıları açtığınızda ilgili siteye geçersiniz.</p>
 <p>${anc('https://haritalar.77.216.202.133.sslip.io/','Haritalar')} · 26.12.2026 testinde 81 il ve yurt dışındaki 17 şehir dosyasında 1.734.536 satırdan 182.897 sınıf eşleşmesi ve 98.050 web adresli satır bulundu. ${solo?'Taşınabilir dosyada seçilmiş firma adları ve web adresleri bulunur. Telefon, e-posta ve notlar bu kesite eklenmedi.':'Güncel dosyalar tarama sırasında okunur. Sayılar değişebilir.'}</p>`
}
function toHost(cc,city,term){
 const sel=$h('countrySelect'),ct=$h('citySelect'),search=$h('sectorInput'),target=MARKETS[cc]?.[0];
 if(!sel||!ct||!search||![...sel.options].some(o=>o.value===target)){status('Haritalar ülke alanı hazır değil. CSV aktarımını kullanın.');return}
 document.querySelector('button[data-open-workspace="search"]')?.click();
 const change=(a,v)=>{a.value=v;a.dispatchEvent(new Event('change',{bubbles:true}))};
 change(sel,target);
 const match=[...ct.options].find(o=>norm(o.value)===norm(city));
 change(ct,match?.value||(city&&cc!=='TR'?'__custom__':'__all__'));
 if(ct.value==='__custom__'&&$h('cityCustomInput'))$h('cityCustomInput').value=city;
 for(const id of ['quickSearchInput','naceInput','districtSelect'])if($h(id))$h(id).value='';
 for(const id of ['feedbackFilterSelect','contactModeSelect'])if($h(id))$h(id).value='all';
 search.value=term;search.dispatchEvent(new Event('input',{bubbles:true}));mount.close();search.focus()
}
function imp(data,cc,forced){
 const alias=new Map();for(const code of [...$('impCountry').options].map(x=>x.value))for(const s of [code,country(code),MARKETS[code]?.[1],new Intl.DisplayNames(['en'],{type:'region'}).of(code)])if(s)alias.set(norm(s),code);
 alias.set('turkey','TR');alias.set('birlesik arap emirlikleri','AE');alias.set('uk','GB');
 let hits=0,skipped=0,dup=0,unknown=0;
 const a=[];
 for(const r of data){
   const fields=Object.create(null);for(const [k,v] of Object.entries(r))fields[norm(k)]=str(v,600);
   const pick=(...names)=>names.map(k=>fields[k]).find(Boolean)||'';
   const n=pick('firma adi','firma','unvan','name','company','company name','firma unvani','title'),cat=pick('sektor','category','kategori','industry','sector','nace faaliyet tanimi','anahtar kelime','keyword'),city=pick('il','sehir','city','il sehir','province'),loc=pick('ulke kodu','ulke','country','iso'),
   code=loc?alias.get(norm(loc)):cc,addr=pick('adres','address','ilce','district'),site=E.url(pick('web sitesi','website','web','site','url','domain')),sec=forced||E.identify(n,cat)||keywordSector(cat);
   if(!code){unknown++;continue}if(!n||!sec){skipped++;continue}
   const email=pick('e postalar','e posta','kurumsal e posta','email','emails'),phone=pick('telefonlar','telefon','phone','phones');
   const id=JSON.stringify([code,norm(n),norm(city),norm(addr),site,addr?'':phone]);
   const row=['CSV',id,n,sec,code,city,cat||'Manuel sektör',site,addr,'',email,phone];
   if(all.has(key(row))){dup++;continue}put(row);hits++;a.push(row)
 }
 if(hits){clearFilters();$('source').value='CSV';reindex()}
 $('importInfo').textContent=`${fmt(hits)} eklendi · ${dup} aynı kayıt · ${skipped} ad veya sektör yok · ${unknown} ülke tanınmadı.${hits?' Adaylar sekmesinde CSV seçildi.':''}`
}
function keywordSector(input){
 const text=norm(input);
 if(/^(ilac (firma|sirket|uretici)|pharmaceutical (companies|manufacturers))/.test(text))return 'pharma';
 if(/^(ozel )?(hastane|saglik turizmi|tip merkez)/.test(text))return 'health';
 if(/^(dis klinik|dental clinic)/.test(text))return 'dent';
 return ''
}
function keywords(){
 const rows=[...document.querySelectorAll('#kwResultsBody tr')].filter(t=>t.cells.length>=8&&t.cells[1].querySelector('strong'));
 if(!rows.length){$('importInfo').textContent='Önce anahtar kelime aramasını çalıştırın ve bir sonuç sayfası açın.';return}
 const loc=$h('kwCountrySelect')?.value||'';
 const query=$h('kwInput')?.value||'';
 const iso=Object.keys(MARKETS).find(k=>norm(MARKETS[k][0])===norm(loc));
 const codeOf=s=>Object.keys(MARKETS).find(k=>[k,...MARKETS[k],country(k)].some(x=>norm(x)===norm(s)));
 imp(rows.map(({cells:c})=>{
   const tr=c[4].textContent.trim(),parts=tr==='—'?[]:tr.split(',').map(x=>x.trim());
   const code=parts.length&&codeOf(parts.at(-1));
   if(code)parts.pop();
   const name=c[1].querySelector('strong').textContent.trim();
   const cat=c[1].querySelector('small')?.textContent.trim()||'';
   const category=E.identify(name,cat)||keywordSector(cat)?cat:query;
   return {name,category,country:code||iso||loc,city:parts.pop()||$h('kwCityInput')?.value||'',address:parts.join(', '),website:c[7].querySelector('a')?.href||''}
 }),$('impCountry').value,$('impSector').value)
}
function visible(){
 const rows=[...document.querySelectorAll('#resultsBody tr')].filter(t=>t.querySelector('.firm-name')&&!$h('resultsSection').hidden);
 if(!rows.length){$('importInfo').textContent='Önce Haritalar firma aramasını çalıştırın. Bu düğme yalnızca görünür sayfayı alır.';return}
 const cc=Object.keys(MARKETS).find(k=>MARKETS[k][0]===$h('countrySelect').value);
 const field=(el,s)=>el.querySelector(s)?.textContent?.trim()||'';
 imp(rows.map(t=>({name:field(t,'.firm-name'),city:field(t,'.loc-city'),category:field(t,'.cat-label'),address:field(t,'.firm-addr'),website:t.cells[6]?.querySelector('a.ext-link')?.href||'',emails:[...t.cells[4].querySelectorAll('a[href^="mailto:"]')].map(a=>a.textContent.trim()).join('; '),phones:[...t.cells[5].querySelectorAll('span.contact-item')].map(a=>a.textContent.trim()).join('; ')})),cc,$('impSector').value)
}
async function manifest(){
 try{
 const bytes=await fetchBytes('/data/manifest.json?v=7.4.0',4e6,16000),m=JSON.parse(new TextDecoder().decode(bytes));
 dir=Object.entries(m.shards).map(([slug,a])=>({...a,slug,iso:a.iso||'TR'})).filter(x=>/^\/data\/[a-z0-9_-]+\.json\.gz$/.test(x.file)&&Number.isInteger(x.count)&&/^[A-Z]{2}$/.test(x.iso));
 if(!dir.length)throw Error('Dizin yok.');
 const foreign=dir.filter(x=>x.iso!=='TR'),dom=dir.filter(x=>x.iso==='TR');
 $('scArea').innerHTML=opt('TR','Türkiye · '+dom.length+' il')+opt('INT','Yurt dışı · '+foreign.length+' dosya')+opt('ALL','Tüm dizin')+dir.map(x=>opt(x.slug,x.city+' · '+country(x.iso))).join('');
 $('fileInfo').textContent=fmt(dir.reduce((n,x)=>n+x.count,0))+' satır. Bir taramada en fazla 20.000 aday alınır. Sonuç sınırında hedefi daraltın. Yalnızca bu sitenin şehir dosyaları okunur.';
 $('run').disabled=false
 }catch(e){$('fileInfo').textContent='Şehir dizini alınamadı. CSV aktarımı çalışır. Sekmeyi yeniden açın. '+e.message;$('run').disabled=true}
}
async function scan(){
 if(scanning||!dir.length)return;
 const ctrl=scanning=new AbortController(),area=$('scArea').value,sector=$('scSec').value,onlyWeb=$('scWeb').checked,report=$('scanInfo');
 const files=dir.filter(m=>area==='ALL'||(area==='INT'?m.iso!=='TR':area==='TR'?m.iso==='TR':area===m.slug));
 let count=0,added=0,total=0,bad=0,errs=[],done=0,cut=0,worker,burl;
 const cap=20000;
 const controls=['scArea','scSec','scWeb','run'];controls.forEach(k=>$(k).disabled=true);$('cancel').disabled=false;
 const progress=()=>{$('progress').value=100*done/files.length;report.textContent=`${done}/${files.length} dosya · ${fmt(count)} okundu · ${fmt(total)} eşleşme · ${fmt(added)} yeni · ${fmt(cut)} sınır dışında · ${bad} bozuk satır · ${errs.length} hata`};
 progress();
 try{
   const source=makeEngine.toString()+'\n'+unpack.toString()+'\n('+scanWorker.toString()+')()';
   burl=URL.createObjectURL(new Blob([source],{type:'text/javascript'}));
   try{worker=new Worker(burl)}catch{worker=null}
   async function classify(m,bytes,k){
    if(worker){
      try{return await new Promise((ok,fail)=>{
       const timer=setTimeout(()=>stop(Error('İşçi zaman aşımı')),60000);
       function cleanup(){clearTimeout(timer);ctrl.signal.removeEventListener('abort',stop)}
       function stop(e){cleanup();fail(e)}
       ctrl.signal.addEventListener('abort',stop,{once:true});
       worker.onerror=stop;worker.onmessage=e=>{cleanup();e.data.error?fail(Error(e.data.error)):ok(e.data)};
       worker.postMessage({sectors:SECTORS,meta:m,bytes,sector,onlyWeb,cap:k});
      })}catch(e){worker.terminate();worker=null;if(ctrl.signal.aborted)throw e}
    }
    return E.scan(await unpack(bytes,146800640),m,sector,onlyWeb,k)
   }
   // Each city gets a share when a very broad query would exhaust the browser.
   for(const m of files){
     if(ctrl.signal.aborted)break;
     let last;
     for(let attempt=0;attempt<2&&!ctrl.signal.aborted;attempt++)try{
       report.textContent+=' · '+m.city;
       const b=await fetchBytes(m.file,146800640,90000,ctrl.signal);
       const out=await classify(m,b,Math.ceil((cap-added)/(files.length-done)));
       if(ctrl.signal.aborted)break;
       count+=out.count;total+=out.hits;bad+=out.invalid;cut+=out.hits-out.data.length;
       for(const row of out.data)if(!all.has(key(row))){put(row);added++}
       last=null;break
     }catch(e){last=e;if(!ctrl.signal.aborted)await new Promise(r=>setTimeout(r,300))}
     if(ctrl.signal.aborted)break;
     if(last)errs.push(m.city+' ('+last.message+')');done++;progress()
   }
 }finally{
   worker?.terminate();if(burl)URL.revokeObjectURL(burl);scanning=null;
   controls.forEach(k=>$(k).disabled=false);$('cancel').disabled=true;progress();
   report.textContent+=(ctrl.signal.aborted?' · Durduruldu.':' · Tarama bitti.')+(errs.length?' Eksik dosyalar '+' '+errs.slice(0,12).join(', '):'')+(cut?' Kapsamı daraltın.':'');
   if(total){clearFilters();$('source').value='MAP';$('sector').value=sector;if(area==='TR'||area==='INT')$('region').value=area;
    reindex();if(files.length===1){$('country').value=files[0].iso;filters(false);$('city').value=files[0].city;apply()}
    report.insertAdjacentHTML('beforeend',' <button data-tab="list">Adayları göster</button>')
   }
 }
}

async function init(){
 if(initialized)return;
 initialized=true;root.innerHTML='<style>'+CSS_TEXT+'</style>'+HTML;
 $('close').hidden=solo;$('close').onclick=()=>mount.close();
 $('source').innerHTML=opt('','Tüm kaynaklar')+opt('TR_PRIVATE','TR sağlık turizmi · özel')+Object.entries(SOURCES).map(([k,v])=>opt(k,v)).join('');
 $('sector').innerHTML=opt('','Tüm sektörler')+secOpts;$('newSec').innerHTML=secOpts;
 $('stage').innerHTML=opt('','Tüm aşamalar')+opt('due','Takip tarihi geldi')+steps.map(k=>opt(k,k)).join('');
 $('scSec').innerHTML=opt('','Tüm sektörler')+secOpts;$('scSec').value='pharma';$('run').disabled=true;
 $('impSector').innerHTML=opt('','Otomatik eşleştir')+secOpts;
 $('calendar').innerHTML=EVENTS.map(([a,b,title,cc,city,id,task,url])=>`<article><div><div class="capline">${a.split('-').reverse().join('.')} - ${b.split('-').reverse().join('.')}</div><h2>${anc(url,title)}</h2><span>${esc(city)} · ${esc(country(cc))}</span></div><p>${esc(task)}${title==='QPS Antalya'?'<br>'+anc(LINKS.a12,'Tarife'):''}</p><button data-sec="${id}">İlgili sektör</button></article>`).join('');
 sectorFuse=new Fuse(SECTORS.map(a=>({row:a,text:norm(a.join(' '))})),{keys:['text'],threshold:.28,ignoreLocation:true,ignoreFieldNorm:true});
 cards();$('secQuery').oninput=cards;
 root.addEventListener('click',e=>{
  const button=e.target.closest('button');if(!button)return;const a=button.dataset;
  if(a.tab)view(a.tab);
  if(a.preset)preset(a.preset);
  if(button.id==='mobileFilter'){$('filterBox').classList.toggle('shown');render()}
  if(a.sec)sectorView(a.sec);
  if(a.scan){$('scSec').value=a.scan;view('scan')}
  if(a.idx!=null){selected=filtered[Number(a.idx)].id;render();root.querySelector('.split').classList.add('showDetail')}
  if(button.id==='back')root.querySelector('.split').classList.remove('showDetail')
 });
 let timer;
 $('query').oninput=()=>{clearTimeout(timer);timer=setTimeout(apply,180)};
 for(const id of ['source','sector','stage','city','web','sort','region','country'])$(id).onchange=()=>{
   if(id==='source'||id==='sector')eventOnly=false;
   if(id==='region'){$('country').value='';$('city').value='';filters(true)}
   if(id==='country'){$('city').value='';filters(false)}apply()
 };
 $('reset').onclick=()=>{clearFilters();apply();status()};
 $('tracked').onclick=()=>{let t=!tracking;clearFilters();tracking=t;apply()};
 for(const [i,dir] of [['prev',-1],['next',1]])$(i).onclick=()=>{offset+=limit*dir;selected=filtered[offset].id;render();root.querySelector('.summary').scrollIntoView({block:'nearest'})};
 $('download').onclick=()=>{
  const parts=['\ufeff'],rows=[['Firma adı','Ülke kodu','Ülke','İl','Sektör','Sınıflama','Web sitesi','E-postalar','Telefonlar','Puan','Aşama','Sonraki temas','Not','Ürün','Karar verici','Zamanlama','Kaynak','Kaynak adresi','Kayıt detayı']];
  const flush=()=>{parts.push(new Blob([Papa.unparse(rows,{delimiter:';',quotes:true,escapeFormulae:/^[\s\u0000-\u001f]*[=+@-]/}),'\r\n']));rows.length=0};
  for(const {r,s,m} of filtered){if(rows.length>=2000)flush();const sec=byId.get(r[3]);rows.push([r[2],r[4],country(r[4]),r[5],sec[1],r[6],r[7],r[10]||'',r[11]||'',s,stage(m),m?.next||'',m?.note||'',sec[3],sec[5],sec[6],license(r[0]),sourceURL(r),r[8]])}
  flush();download('satis-'+day()+'.csv','text/csv;charset=utf-8',new Blob(parts))
 };
 $('takeKw').onclick=keywords;$('take').onclick=visible;$('import').onclick=()=>$('csv').click();
 $('csv').onchange=async()=>{
  const f=$('csv').files[0];$('csv').value='';if(!f)return;
  try{
   if(f.size>25*1024**2)throw Error('Dosya 25 MB sınırını aşıyor.');
   const text=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());
   const d=Papa.parse(text,{header:true,skipEmptyLines:'greedy',preview:50001,delimitersToGuess:[',',';','\t','|']});
   if(d.data.length>50000||d.meta.truncated)throw Error('50.000 satır sınırı aşıldı.');
   if(!d.data.length||d.errors.length)throw Error('Boş ya da hatalı CSV. '+(d.errors[0]?.message||''));
   imp(d.data,$('impCountry').value,$('impSector').value)
  }catch(e){$('importInfo').textContent=e.message}
 };
 $('backup').onclick=()=>download('takip-'+day()+'.json','application/json',JSON.stringify({version:1,items:[...history.values()]}));
 $('restore').onclick=()=>$('json').click();$('json').onchange=async()=>{
  const f=$('json').files[0];$('json').value='';if(!f)return;
  try{
   if(f.size>25*1024**2)throw Error('25 MB sınırı aşıldı.');
   const d=JSON.parse(await f.text());
   if(d.version!==1||!Array.isArray(d.items)||!d.items.every(validTrack))throw Error('Geçersiz yedek.');
   const rows=[...new Map(d.items.filter(t=>!history.has(t.id)).map(t=>[t.id,t])).values()];
   await persist(rows);reindex();$('backInfo').textContent=rows.length+' yeni takip kaydı eklendi. Mevcut notlar korundu.'
  }catch(e){$('backInfo').textContent=e.message}
 };
 $('new').onsubmit=async e=>{
   e.preventDefault();const r=['ADD',crypto.randomUUID(),str($('newName').value),$('newSec').value,$('newCC').value,str($('newCity').value),'Elle eklendi',safe($('newUrl').value),'',''];
   if(!r[2]||!r[5]||($('newUrl').value&&!r[7])){fail(Error('Firma adı, şehir veya web adresini kontrol edin.'));return}
   try{await persist([{id:key(r),row:r,meta:{note:'',stage:'Yeni',next:''}}]);$('new').reset();clearFilters();$('source').value='ADD';view('list');afterEdit(key(r),'Eklendi.')}catch(e){fail(e)}
 };
 $('run').onclick=()=>scan().catch(fail);$('cancel').onclick=()=>scanning?.abort();
 if(solo){
  $('scanInputs').hidden=true;$('take').hidden=true;$('takeKw').hidden=true;
  $('fileInfo').innerHTML='Taşınabilir sürümde GitHub dizinleri ve seçili web adresli Haritalar kayıtları dosyaya gömülüdür. Yeni tarama için aynı adımdaki Haritalar eklentisini açın. '+anc('https://haritalar.77.216.202.133.sslip.io/','Haritalar')+' · <button data-sec="pharma">İlaç firmalarını aç</button>'
 }
 view('list');EXAMPLES.forEach(put);
 try{for(const t of await database()){if(validTrack(t)){history.set(t.id,t);put(t.row)}}}catch{db=null;dbWarn='Tarayıcıda kalıcı saklama yok. Çıkmadan JSON yedeği alın.'}
 reindex();await reload()
}
if(solo){init().catch(fail)}
else{
 const open=()=>{if(!mount.open)mount.showModal();init().catch(fail)};
 const tile=document.createElement('button');tile.type='button';tile.className='netsis-tile';tile.id='sales-launch';
 tile.innerHTML='<span class="netsis-icon-box"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 5h15v7a6 6 0 0 1-6 6H9a6 6 0 0 1-6-6ZM18 7h1a3 3 0 1 1 0 6h-1M2 21h19M7 2v1m4-1v1m4-1v1"/></svg></span><span class="netsis-tile-name">Satış Masası</span><small class="netsis-tile-sub">32 sektör · Türkiye ve dünya</small>';
 tile.onclick=open;launchpad.insertBefore(tile,launchpad.querySelector('#tileNaceLauncher')||null);
 const kwExport=$h('kwExportCsvBtn');
 if(kwExport){
  const b=document.createElement('button');b.type='button';b.id='sales-keywords';b.textContent='Satış Masası';b.className='btn btn-secondary';
  b.onclick=()=>{open();view('scan')};kwExport.after(b)
 }
 const bar=document.querySelector('#viewSearch .action-group');
 if(bar){const b=document.createElement('button');b.type='button';b.className='btn btn-secondary';b.id='sales-results';b.textContent='Satış Masası';b.onclick=open;bar.append(b)}
}

