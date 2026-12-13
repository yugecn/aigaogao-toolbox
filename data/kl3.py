import json,urllib.request,time,os
from concurrent.futures import ThreadPoolExecutor
N={s for v in json.load(open('sw.json')).values() for s,_ in v['cons']}
try: OLD=json.load(open('kl3.json'))
except Exception: OLD={}
def get(s):
    u=f'https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get?param={s},day,,,25,qfq'
    for a in range(4):
        try:
            d=json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=20).read())['data'][s]
            r=d.get('qfqday') or d.get('day') or []
            return s,[[x[0],x[1],x[2],x[3],x[4],x[5],x[8] if len(x)>8 else ''] for x in r]
        except Exception: time.sleep(1.5*(a+1))
    return s,[]
K={}
with ThreadPoolExecutor(12) as ex:
    for s,r in ex.map(get,sorted(N)): K[s]=r
tc=sum(1 for v in K.values() if v)
# 同花顺官方数据（可选）：校验腾讯结果，并补齐缺失/落后的股票；任何失败只打印警告
try:
    import ths
    res=ths.run(K,OLD,N)
    print('THS check close',res['close_match'],'amount',res['amount_match'],'latest',res['ths_latest'],'filled',res['fill']['filled'],'from_old',res['fill']['from_old'])
except ths.NoKey:
    print('同花顺 Key 未设置（HITHINK_FINANCE_API_KEY），跳过同花顺校验/兜底')
except Exception as e:
    print('WARN 同花顺校验/兜底跳过:',type(e).__name__,str(e)[:120])
if tc==0 and OLD:  # 腾讯全失败：同花顺没补上的股票沿用旧数据，不写空表
    K={s:(K.get(s) or OLD.get(s,[])) for s in N};print('WARN 腾讯全部失败，其余沿用旧 kl3.json')
json.dump(K,open('kl3.json','w'))
print('ok',sum(1 for v in K.values() if v),len(K), sum(1 for v in K.values() if v and v[-1][6]),'tencent',tc)
