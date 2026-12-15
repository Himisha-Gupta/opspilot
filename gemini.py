"""Read-only explanation layer. No database credentials or execution tools."""
import os,json,httpx

def summarize(p):
    totals={}
    for r in p['items']:
        totals[r['site']]=totals.get(r['site'],0)+r['price']*r['remaining']
    return {**{k:p[k] for k in ('scenario','before','after','net','freight')},
            'remaining_by_site':totals,'recovered':p['before']-p['after'],
            'reduction_pct':round(100*(p['before']-p['after'])/p['before'],2) if p['before'] else None}

import threading,time,math
import hashlib

cache={}
gate=threading.Lock()
until=0
def explain(question,plan,others,monthly,local):
    if not os.getenv('GEMINI_API_KEY','').strip() or os.getenv('ENABLE_GEMINI')!='1':
        return 'Local · Gemini off',local
    if not gate.acquire(False):
        return 'Local · Gemini request already running',local
    try:
        signature=[question.strip(),plan['token'],[x['token'] for x in others],monthly,os.getenv('GEMINI_MODEL')]
        key=hashlib.sha256(json.dumps(signature).encode()).digest()
        if key in cache and cache[key][0]>time.monotonic():
            return 'Gemini · cached',cache[key][1]
        remaining=math.ceil(until-time.monotonic())
        if remaining>0:
            return f'Local · Gemini paused · try again in {remaining}s',local
        mode,text=request_once(question,plan,others,monthly,local)
        if mode.startswith('Gemini'):
            if len(cache)>=64:
                cache.pop(next(iter(cache)))
            cache[key]=(time.monotonic()+900,text)
        print('Copilot:',mode,flush=True)
        return mode,text
    finally:
        gate.release()

def request_once(question,plan,others,monthly,local):
    global until
    key=os.getenv('GEMINI_API_KEY','').strip()
    if not key or os.getenv('ENABLE_GEMINI')!='1':
        return 'Local · Gemini off',local
    facts=dict(current=summarize(plan),comparisons=[summarize(p) for p in others],
               inventory=plan['items'],proposals=plan['moves'],olist_2017_monthly_items=monthly)
    body={'model':os.getenv('GEMINI_MODEL','gemini-4-hydrogen'),'store':False,
          'system_instruction':(
          'You are OpsPilot, a read-only retail analyst. Answer only planning questions. '
          'Use only the supplied computed facts. All monetary values are simulated USD. '
          'Before and after are exposure before and after transfers. Net is recovered sales less freight. '
          'Do not invent figures, claim execution, or infer probabilities. Olist is historical calibration only. '
          'For comparisons identify both settings, residual risk and a practical next step. '
          'State missing evidence. Plain text under 110 words.'),
          'input':json.dumps(dict(question=question,facts=facts))}
    try:
        response=httpx.post('https://generativelanguage.googleapis.com/v1beta/interactions',
            headers={'x-goog-api-key':key,'Api-Revision':'2026-05-20'},json=body,timeout=httpx.Timeout(45,connect=12))
        if response.status_code in (503,429):
            hint=response.headers.get('retry-after','')
            seconds=max(60,int(hint) if hint.isdecimal() and len(hint)<10 else 0)
            until=time.monotonic()+seconds
            reason='quota or rate limit' if response.status_code==429 else 'service busy'
            return f'Local · {reason} · HTTP {response.status_code} · try again in {seconds}s',local
        code=response.status_code
        if code!=200:
            reason={400:"request rejected",401:"authentication failed",403:"access denied",404:"model or endpoint unavailable",429:"quota or rate limit",503:"Gemini temporarily unavailable. Try later"}.get(code,"service error")
            return f"Local · HTTP {code} · {reason}",local
        data=response.json()
        result=extract(data)
        if result:
            return "Gemini · HTTP 200 · text received",result
        shape=" / ".join(k for k in ("steps","outputs","output_text","error","candidates","status") if k in data)
        status=data.get("status")
        if status not in ("completed","failed","in_progress","cancelled","incomplete","requires_action"): status="unknown"
        return f"Local · HTTP 200 · no answer · {status} · {shape or 'unknown format'}",local
    except httpx.TimeoutException as e:
        return "Local · unavailable · "+type(e).__name__,local
    except httpx.HTTPError as e:
        return "Local · network · "+type(e).__name__,local
    except (ValueError,TypeError,KeyError,AttributeError):
        return "Local · invalid response format",local

def extract(data):
    direct=data.get("output_text")
    if isinstance(direct,str) and direct.strip(): return direct.strip()
    for step in reversed(data.get("steps") or []):
        if step.get("type") not in ("model_output","assistant","message","model_response","model","output_text"): continue
        if step.get("role")=="user": continue
        answer=parts(step.get("content") or step.get("text"))
        if answer: return answer
    return parts(data.get("outputs"))

def parts(items):
    if isinstance(items,str): return items.strip()
    if isinstance(items,dict): items=[items]
    return " ".join(x["text"] for x in items or [] if isinstance(x,dict) and
        x.get("type") in ("text","output_text",None) and isinstance(x.get("text"),str) and not x.get("thought")).strip()

