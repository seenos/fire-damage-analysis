// Exercise the actual embedded offline dispatcher, not a separate mock route.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.resolve(__dirname,'..');
const html=fs.readFileSync(path.join(root,'demo.html'),'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const prefix=script.slice(0,script.indexOf(';\n')+2);
const start=script.indexOf("$('compare').onclick=()=>");
const end=script.indexOf('async function load(',start);
if(start<0||end<0)throw Error('offline dispatcher not found');
const ctx=vm.createContext({$:()=>({})});
vm.runInContext(prefix+script.slice(start,end),ctx);
const cases=JSON.parse(fs.readFileSync(path.join(root,'benchmarks/intent_sixth.json'),'utf8'));
(async()=>{const result=[];for(const row of cases)result.push(await vm.runInContext('api("/ask",'+JSON.stringify({source:'custom',attrs:['공장시설','철골조',2],target:row.t,question:row.q})+')',ctx));console.log(JSON.stringify(result))})().catch(e=>{console.error(e);process.exitCode=1});
