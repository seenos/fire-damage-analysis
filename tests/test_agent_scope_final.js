// Query the generated demo.html dispatcher rather than a mock route.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const root=path.resolve(__dirname,'..');
const script=fs.readFileSync(path.join(root,'demo.html'),'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
const prefix=script.slice(0,script.indexOf(';\n')+2);
const start=script.indexOf("$('compare').onclick=()=>");
const end=script.indexOf('async function load(',start);
if(start<0||end<0)throw Error('offline dispatcher not found');
const ctx=vm.createContext({$:()=>({})});
vm.runInContext(prefix+script.slice(start,end),ctx);
const cases=['agent_scope_final.json','agent_subtype_review28.json','agent_filter_review28.json','agent_contract_review29.json','agent_routing_review29b.json','agent_property_scope_review29.json','agent_phrasing_review29.json','agent_premise_review29.json'].flatMap(name=>JSON.parse(fs.readFileSync(path.join(root,'benchmarks',name),'utf8')));
(async()=>{const result=[];for(const row of cases)result.push(await vm.runInContext('api("/ask",'+JSON.stringify({source:'custom',attrs:row.attrs||['공동주택','철근콘크리트조',25],target:row.t,question:row.q})+')',ctx));console.log(JSON.stringify(result))})().catch(e=>{console.error(e);process.exitCode=1});
