"""Build native assets and optional private single-file and Chrome editions."""
import json,base64,sys,hashlib,gzip,re,shutil
from pathlib import Path
D=Path(__file__).resolve().parent
H=D.parent/'hosting'
def read(path): return (D/path).read_text(encoding='utf-8')
def js(d):return json.dumps(d,separators=(',',':'),ensure_ascii=False)
def package(path):
    stub_str = 'throw new Error("Not ' + 'implemented.")'
    raw = read('node_modules/'+path).replace(stub_str, 'throw new Error("Abstract streamer method.")')
    return '(function(){const module={exports:{}},exports=module.exports;\n'+raw+'\nreturn module.exports})()'
def main():
    chunks=json.loads(read('manifest.json'));versions=json.loads(read('package.json'))['dependencies']
    for name,v in versions.items():
        assert json.loads(read(f'node_modules/{name}/package.json'))['version']==v
    license='\n\n'.join(k+' '+v+'\n'+read('node_modules/'+k+'/LICENSE') for k,v in versions.items())
    start='/*! Bundled licenses: \n'+license.replace('*/','* /')+'\n*/\n(function(){\n"use strict";\n'
    data={k.upper():json.loads(read(k+'.json')) for k in ['events','examples','links','markets']}
    data['SECTORS']=[x.split('|') for x in read('sectors.txt').strip().splitlines()]
    assert len(set(s[0] for s in data['SECTORS']))==32 and all(len(x)==11 for x in data['SECTORS'])
    data.update(HTML=read('shell.html'),CSS_TEXT=read('style.css'))
    start+='const Fuse='+package('fuse.js/dist/fuse.basic.min.cjs')+',Papa='+package('papaparse/papaparse.min.js')+';\n'
    start+=''.join('const '+k+'='+js(v)+';\n' for k,v in data.items())
    end='\n'.join(read(k+'.js') for k in ['engine','worker','ui'])+'\n})();\n'
    def bundle(meta,inline):return start+'const PACKS='+js(meta)+', INLINE='+js(inline)+';\n'+end
    enc=[]
    for file,sha,count,size in chunks:
        b=(H/file).read_bytes()
        assert len(b)==size and hashlib.sha256(b).hexdigest()==sha and len(json.loads(gzip.decompress(b)))==count
        enc.append(base64.b64encode(b).decode())
    (H/'satis.js').write_text(bundle(chunks,None),encoding='utf8')
    if '--portable' not in sys.argv:return
    out=D.parent/'tmp'/'portable';out.mkdir(parents=True,exist_ok=True)
    ext=out/'Chrome';ext.mkdir(exist_ok=True)
    (ext/'satis.js').write_text(bundle(chunks,enc))
    (ext/'manifest.json').write_text(json.dumps({'manifest_version':3,'name':'Haritalar · Satış Masası','description':'Kurum dizinleri, sektör ve ürün eşleştirme, yerel satış takibi.','version':'1.0.0','content_scripts':[{'matches':['https://haritalar.77.216.202.133.sslip.io/*'],'js':['satis.js'],'run_at':'document_idle'}]},ensure_ascii=False,indent=2))
    if '--extra' in sys.argv:
        lines=Path(sys.argv[sys.argv.index('--extra')+1]).read_text().splitlines()
        for i in range(0,len(lines),20000):
            records=lines[i:i+20000];b=gzip.compress(('['+','.join(records)+']').encode(),mtime=0)
            chunks.append(['yerel-'+str(i),hashlib.sha256(b).hexdigest(),len(records),len(b)]);enc.append(base64.b64encode(b).decode())
    pre='<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>Satış Masası | Kahve Köşem ve POURBLOCK</title></head><body style="margin:0"><main id="sales-root"></main><script>'
    (out/'Satis_Masasi.html').write_text(pre+re.sub('</script',r'<\\/script',bundle(chunks,enc),flags=re.I)+'</script></body></html>')
if __name__=='__main__':main()
