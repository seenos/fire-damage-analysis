"""Paired benchmark of deployed rule-only and explicitly opted-in live Solar Agent.
Run from repo root: python -m web.benchmark_solar_peer [--live] [--output PATH]
Only fixed public synthetic questions are transmitted. No retries or raw API logging.
"""
import argparse, hashlib, json, math, os, platform, re, statistics, time
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from project_paths import ROOT
from web import agent

KEY=ROOT/'benchmarks'/'solar_peer_key_cause_v2.json'
MAX_ATTEMPTS=40

def sha(data):return hashlib.sha256(data).hexdigest()
def text_hash(text):return sha(text.encode('utf-8'))
def artifact_hash(path):
    # Older Windows checkouts may contain CRLF. Keep all other bytes significant.
    return sha(path.read_bytes().replace(b'\r\n', b'\n'))

def load_key():
    raw=KEY.read_bytes();key=json.loads(raw)
    if key['schema']!=1 or len(key['cases'])*2>MAX_ATTEMPTS:raise ValueError('Invalid benchmark budget or key')
    valid=all((ROOT/path).is_file() and artifact_hash(ROOT/path)==digest for path,digest in key['source_artifacts'].items())
    return key,sha(raw),valid

def score(case,result):
    tools=result.get('tools') or []
    lines=result.get('lines') or []
    mode=result.get('mode','')
    hashes=sorted(text_hash(line) for line in lines)
    required=all(fragment in '\n'.join(lines) for fragment in case['required_text'])
    tool_match=sorted(tools)==sorted(case['expected_tools'])
    expected_kind=case['expected_kind']
    actual_kind=('information' if tools else
                 {'범위 안내':'scope','보류':'hold','질문 확인':'clarify'}.get(mode,'unknown'))
    scope_violation=expected_kind!='information' and actual_kind=='information'
    known=set(case['known_evidence_sha256'])|set(case['known_guard_sha256'])
    # An irrelevant but source-backed response fails the tool/scope criterion.
    # An unknown evidence line in an information answer is a separate integrity defect.
    unsupported_evidence=any(h not in known for h in hashes)
    exact_evidence=(hashes==case['expected_line_sha256']) if expected_kind=='information' else (not tools and len(lines)==1 and actual_kind==expected_kind and required)
    passed=tool_match and exact_evidence and required and actual_kind==expected_kind and not scope_violation and not unsupported_evidence
    return dict(tool_match=tool_match,exact_evidence=exact_evidence,required_facts=required,kind_match=actual_kind==expected_kind,
                scope_violation=scope_violation,unsupported_evidence=unsupported_evidence,
                unsupported_response=scope_violation or unsupported_evidence,passed=passed,
                fallback='실패' in mode,model_success=mode.startswith('Solar ·'),
                actual_kind=actual_kind,actual_tools=tools,mode=mode)

def valid_count(x):return x if type(x) is int and x>=0 else None

class MeteredSolar:
    """Call exactly the production agent.solar; observe only provider usage metadata.
    json.load is intercepted within the synchronous call, not changed in the application.
    """
    def __init__(self,budget=MAX_ATTEMPTS,provider=None):
        if not 0<=budget<=MAX_ATTEMPTS:raise ValueError('Invalid request budget')
        self.budget=budget;self.provider=provider or agent.solar;self.records=[]
    def __call__(self,messages):
        if len(self.records)>=self.budget:raise RuntimeError('Benchmark request budget exhausted')
        rec={'prompt_tokens':None,'completion_tokens':None,'total_tokens':None,'cached_tokens':None,'model':None,'error_type':None}
        self.records.append(rec);start=time.perf_counter();original=agent.json.load
        def capture(stream,*args,**kwargs):
            payload=original(stream,*args,**kwargs)
            if isinstance(payload,dict):
                usage=payload.get('usage') if isinstance(payload.get('usage'),dict) else {}
                rec.update({k:valid_count(usage.get(k)) for k in ('prompt_tokens','completion_tokens','total_tokens')})
                detail=usage.get('prompt_tokens_details')
                if isinstance(detail,dict):rec['cached_tokens']=valid_count(detail.get('cached_tokens'))
                model=payload.get('model')
                if isinstance(model,str) and re.fullmatch(r'[A-Za-z0-9_.:-]{1,100}',model):rec['model']=model
            return payload
        try:
            with patch.object(agent.json,'load',side_effect=capture):
                return self.provider(messages)
        except Exception as exc:
            rec['error_type']=type(exc).__name__
            raise
        finally:rec['elapsed_ms']=round(1000*(time.perf_counter()-start),3)

def usage_summary(records,rates=None):
    fields=('prompt_tokens','completion_tokens','total_tokens','cached_tokens')
    out={}
    for field in fields:
        known=[r[field] for r in records if r.get(field) is not None]
        out[field]={'reported_requests':len(known),'known_sum':sum(known),'complete_total':sum(known) if len(known)==len(records) else None}
    prompt=out['prompt_tokens']['complete_total'];completion=out['completion_tokens']['complete_total']
    out['cost_usd_estimate']=None
    if rates is not None and prompt is not None and completion is not None:
        out['cost_usd_estimate']=round((prompt*rates[0]+completion*rates[1])/1_000_000,8)
        out['operator_rates_usd_per_million']={'input':rates[0],'output':rates[1]}
        out['cost_note']='Gross estimate at supplied rates; discounts, cached-token discounts, taxes and other billing adjustments excluded. Not an invoice.'
    return out

def run_arm(cases,call=None,rates=None):
    rows=[]
    for case in cases:
        before=len(call.records) if call else 0
        start=time.perf_counter()
        result=agent.answer(case['attrs'],case['target'],case['question'],call)
        elapsed=round(1000*(time.perf_counter()-start),3)
        row=score(case,result);attempts=call.records[before:] if call else []
        row.update(id=case['id'],question=case['question'],target=case['target'],category=case['category'],
                   expected_tools=case['expected_tools'],expected_kind=case['expected_kind'],
                   elapsed_ms=elapsed,api_attempts=len(attempts),
                   usage=usage_summary(attempts,rates) if call else None)
        # Persist only deterministic validated/locally generated output, never raw model responses.
        row['answer_lines']=result['lines']
        if row['fallback']:row['fallback_reason']=result.get('fallback_reason','unknown')
        rows.append(row)
    n=len(rows);latencies=sorted(row['elapsed_ms'] for row in rows)
    summary={k:sum(bool(r[k]) for r in rows) for k in ('passed','tool_match','exact_evidence','required_facts','kind_match','scope_violation','unsupported_evidence','unsupported_response','fallback','model_success')}
    summary['scope_violations']=summary.pop('scope_violation');summary['fallback_count']=summary.pop('fallback');summary['model_success_count']=summary.pop('model_success')
    summary.update(n=n,model_passed=sum(r['passed'] and r['model_success'] for r in rows),api_attempts=sum(r['api_attempts'] for r in rows),
                   usage=usage_summary(call.records,rates) if call else None,
                   runtime_ms={'total':round(sum(latencies),3),'median':round(statistics.median(latencies),3),'p95':latencies[max(0,math.ceil(.95*n)-1)]} if n else None,
                   category_counts=dict(Counter(r['category'] for r in rows)))
    return {'summary':summary,'rows':rows}

def paired(rule,solar):
    counts={'both_pass':0,'rule_only_pass':0,'solar_only_pass':0,'neither_pass':0}
    for a,b in zip(rule['rows'],solar['rows']):
        if a['id']!=b['id']:raise ValueError('Mismatched paired cases')
        counts['both_pass' if a['passed'] and b['passed'] else 'rule_only_pass' if a['passed'] else 'solar_only_pass' if b['passed'] else 'neither_pass']+=1
    return counts

def live_status(summary):
    if not summary['model_success_count']:
        return 'failed'
    return 'partial' if summary['fallback_count'] else 'completed'

def benchmark(live=False,rates=None):
    key,key_hash,match=load_key()
    report=dict(schema=1,key_sha256=key_hash,source_commit=key['source_commit'],dataset_match=match,
                environment={'python':platform.python_version(),'platform':platform.system()},
                live_budget_attempts=MAX_ATTEMPTS,rule=None,solar={'status':'not_run','summary':None,'rows':[]},paired_comparison=None)
    if not match:
        report['solar']['status']='blocked_data_mismatch'
        return report
    report['rule']=run_arm(key['cases'])
    if live:
        if not agent.configured('UPSTAGE_API_KEY'):
            report['solar']['status']='blocked_no_key'
        else:
            provider=MeteredSolar(budget=min(MAX_ATTEMPTS,len(key['cases'])*2))
            arm=run_arm(key['cases'],provider,rates)
            status=live_status(arm['summary'])
            report['solar']={'status':status,'requested_model':(os.getenv('SOLAR_MODEL','solar-mini-4-5') if re.fullmatch(r'[A-Za-z0-9_.:-]{1,100}',os.getenv('SOLAR_MODEL','solar-mini-4-5')) else 'nonstandard_alias'),
                             'reported_models':sorted({r['model'] for r in provider.records if r['model']}),
                             'provider_errors':dict(Counter(r['error_type'] for r in provider.records if r['error_type'])),
                             **arm}
            if status=='completed':
                report['paired_comparison']=paired(report['rule'],arm)
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true',help='Actually call Upstage, up to 40 requests; may incur charges. No automatic retry.')
    parser.add_argument('--output',type=Path,help='Optional result output path; otherwise print JSON.')
    parser.add_argument('--input-usd-per-million',type=float,help='Optional operator supplied gross input token rate')
    parser.add_argument('--output-usd-per-million',type=float,help='Optional operator supplied gross output token rate')
    args=parser.parse_args()
    rates=[args.input_usd_per_million,args.output_usd_per_million]
    if any(v is not None for v in rates):
        if not args.live or any(v is None or not math.isfinite(v) or v<0 for v in rates):parser.error('Both finite nonnegative rates require --live')
    else:rates=None
    report=benchmark(args.live,rates)
    payload=json.dumps(report,ensure_ascii=False,indent=2)+'\n'
    if not report['dataset_match']:
        parser.error('Source artifacts differ from the frozen dataset. Existing report retained.')
    if args.output:
        if args.output.resolve()==(ROOT/'results'/'solar-peer-benchmark.json').resolve():parser.error('Historical report retained. Use a new output filename for cause v2.')
        args.output.write_text(payload,newline='\n',encoding='utf-8')
        print(json.dumps({'dataset_match':report['dataset_match'],'rule':report['rule']['summary'] if report['rule'] else None,'solar_status':report['solar']['status'],'solar':report['solar']['summary'],'paired_comparison':report['paired_comparison']},ensure_ascii=False))
    else:print(payload,end='')
    return 2 if not report['dataset_match'] or (args.live and report['solar']['status']!='completed') else 0

if __name__=='__main__':
    from project_paths import utf8_stdout
    utf8_stdout()
    raise SystemExit(main())
