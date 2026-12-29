const fs=require('fs');const R=__dirname+'/../src/';
const src=fs.readFileSync(R+'app/(public)/courts/[id]/page.js','utf8');
const fn=src.slice(src.indexOf('const toggle'),src.indexOf('const submit'));
const run=(sel,h)=>{let out;new Function('sel','setSel','h',fn+'toggle(h);')(sel,v=>out=v,h);return out;};
const u=fs.readFileSync(R+'lib/utils.js','utf8').replace(/export /g,'');
const U=new Function(u+'return {rupiah,pad,fmtShort,STATUS}')();
const C=[['toggle: klik jam ujung',run([10,11,12],12),[10,11]],['toggle: klik jam tengah',run([10,11,12],11),[11]],['toggle: belum ada pilihan',run([],9),[9]],['toggle: berdampingan sesudah',run([10,11],12),[10,11,12]],['toggle: berdampingan sebelum',run([10,11],9),[10,11,9]],['toggle: tidak berdampingan',run([10,11],15),[15]],['pad(8)',U.pad(8),'08:00'],['rupiah(150000)',U.rupiah(150000).replace(/\s/g,' '),'Rp 150.000'],['STATUS.rejected',U.STATUS.rejected.label,'Ditolak'],['fmtShort',U.fmtShort('2026-12-20'),'20 Des 2026']];
const out=C.map(([n,a,e],i)=>({id:'WB-'+String(i+5).padStart(2,'0'),input:n,expected:JSON.stringify(e),actual:JSON.stringify(a),passed:JSON.stringify(a)===JSON.stringify(e)}));
fs.writeFileSync('wb.json',JSON.stringify(out));console.log(out.length,out.filter(x=>x.passed).length,out.filter(x=>!x.passed));
