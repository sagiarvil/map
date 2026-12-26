async function unpack(bytes,limit){
  let arr=new Uint8Array(bytes);
  if(arr[0]===31&&arr[1]===139){
    const reader=new Blob([arr]).stream().pipeThrough(new DecompressionStream('gzip')).getReader();
    let size=0;const pieces=[];
    while(true){
      const {value,done}=await reader.read();if(done)break;
      size+=value.byteLength;if(size>limit){await reader.cancel();throw Error('Açılmış veri boyutu sınırı aşıldı.')}
      pieces.push(value);
    }
    arr=new Uint8Array(await new Blob(pieces).arrayBuffer());
  }
  if(arr.byteLength>limit)throw Error('Geçersiz dosya boyutu');
  return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(arr));
}
async function scanWorker(){
  let motor;
  self.onmessage=async({data:m})=>{
    try {
      if(m.sectors)motor=makeEngine(m.sectors);
      const data=await unpack(m.bytes,146800640);
      self.postMessage(motor.scan(data,m.meta,m.sector,m.onlyWeb,m.cap))
    } catch(e){self.postMessage({error:e.message})}
  }
}
