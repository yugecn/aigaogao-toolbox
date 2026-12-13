"""每日更新：python3 update.py  （在 data/ 目录运行）
1) sw.py 刷新申万成分  2) kl3.py 拉全部个股25日前复权K线(腾讯 proxy.finance.qq.com)；可选用同花顺官方数据(ths.py，需 HITHINK_FINANCE_API_KEY)
   校验收盘价/成交额并补齐腾讯缺失或落后的股票，结果写 ths_check.json；没设置 Key 就跳过，同花顺失败只打印警告
3) build_sec.py 生成 sec_data.json  4) build_screen.py 生成条件选股指标 screen_data.json
5) build_ah.py 刷新 A+H 对照表 ah_pairs.json（失败不影响其它步骤，沿用上一版）
6) ths_concepts.py 同花顺概念成分：ths_concepts.json 缺失或超过 7 天才重新拉取（约 391 次请求，需 Key），否则复用；
   生成 thc_data.json。失败保留旧文件、只打印 WARN
7) 把 ../index.html 里的 const SEC=...; const SCR=...; const AH=...; const THC=...; 替换为新数据"""
import subprocess,json,re,sys,os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
for s in ['sw.py','kl3.py','build_sec.py','build_screen.py','build_ah.py','ths_concepts.py']:
    try: r=subprocess.run([sys.executable,s],capture_output=True,text=True,timeout=1100)
    except subprocess.TimeoutExpired:
        if s in ('build_ah.py','ths_concepts.py'): print('WARN',s,'超时，沿用上一版');continue
        raise
    print(s,r.stdout.strip()[-300:],r.stderr.strip()[-300:])
    if r.returncode:
        if s in ('build_ah.py','ths_concepts.py'): print('WARN',s,'失败，沿用上一版');continue
        sys.exit(1)
if not os.environ.get('HITHINK_FINANCE_API_KEY','').strip(): print('THS 未设置 Key，本次未做同花顺校验（ths_check.json 为旧结果）')
else:
  try:
    c=json.load(open('ths_check.json',encoding='utf-8'))
    print('THS',c.get('ths_latest'),'close',c.get('close_match'),'amount',c.get('amount_match'),'filled',(c.get('fill') or {}).get('filled'),'calls',c.get('api_calls'))
  except Exception as e: print('WARN 无同花顺校验结果:',type(e).__name__)
d=json.load(open('sec_data.json'))
cov=sum(1 for x in d['all']['h'] if x is not None)
p='../index.html';h=open(p,encoding='utf-8').read()
def put(h,name,f):
    i=h.index('const '+name+'=');j=h.index(';\n',i)
    return h[:i]+'const '+name+'='+open(f,encoding='utf-8').read()+h[j:]
h=put(h,'SEC','sec_data.json')
if 'const SCR=' in h: h=put(h,'SCR','screen_data.json')
if 'const AH=' in h and os.path.exists('ah_pairs.json'): h=put(h,'AH','ah_pairs.json')
if 'const THC=' in h and os.path.exists('thc_data.json'): h=put(h,'THC','thc_data.json')
open(p,'w',encoding='utf-8').write(h)
s1=sorted([x for x in d['secs'] if x['lv']=='sw1'],key=lambda x:x['h'][-1] or 0)
print('DATE',d['built'],'AMT',round(d['all']['a'][-1]),'AVG',d['all']['h'][-1],'UP',d['all']['u'][-1],'DN',d['all']['d'][-1],'TOP',[(x['name'],x['h'][-1]) for x in s1[-3:]],'BOT',[(x['name'],x['h'][-1]) for x in s1[:3]])
