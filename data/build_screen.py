"""条件选股数据：从 kl3.json 按成本价(单股)同一口径（compute()）算出全市场最近 ND 个交易日的选股指标，
写 screen_data.json（update.py 再把它写回 ../index.html 的 const SCR=...;）
口径：成交额(估)=量×(开+高+低+收)/4（与页面 kline() 一致）；日均价=额/量；N天均=N天额合计/N天量合计；
升跌%N天=(今N天均-昨N天均)/昨N天均；钱流=当日额/近10日均额(含当日)；升跌均=最近10个升跌%10天的平均。
股票顺序与 SEC.names 相同（n/c0/c1 校验）。精度：钱流 1%，升跌均 0.01%，其余 0.1%（非零值不会被舍成 0）。
编码：每只股票每天 8 个整数，变长 base-90 打包成一串字符（见页面 scrDec）。"""
import json
from collections import Counter
ND=5
K=json.load(open('kl3.json'));SEC=json.load(open('sec_data.json'))
codes=list(SEC['names'].keys())
cnt=Counter(r[0] for v in K.values() for r in v)
days=sorted(d for d,c in cnt.items() if c>1000)[-ND:]
def comp(code,rows):
    R=[]
    for r in rows:
        try:o,c,h,l,v=map(float,r[1:6])
        except: continue
        vol=v*(1 if code.startswith(('sh688','sh689')) else 100)
        if vol<=0: continue
        R.append({'d':r[0],'c':c,'vol':vol,'amt':vol*(o+h+l+c)/4})
    def avgN(i,N):
        if i-N+1<0: return None
        a=sum(R[k]['amt'] for k in range(i-N+1,i+1));v=sum(R[k]['vol'] for k in range(i-N+1,i+1))
        return a/v if v else None
    for i,r in enumerate(R):
        for N in (1,3,5,10): r['a%d'%N]=avgN(i,N)
        for N in (1,3,5,10):
            p=R[i-1]['a%d'%N] if i else None;c=r['a%d'%N]
            r['g%d'%N]=(c-p)/p if (p and c) else None
        r['flow']=r['amt']/(sum(R[k]['amt'] for k in range(i-9,i+1))/10) if i>=9 else None
        g=[R[k]['g10'] for k in range(max(0,i-9),i+1) if R[k]['g10'] is not None]
        r['gavg']=sum(g)/10 if len(g)==10 else None
        r['ca1']=r['c']/r['a1']-1 if r['a1'] else None
        r['ca10']=r['c']/r['a10']-1 if r['a10'] else None
    return {r['d']:r for r in R}
# 8 fields, scale -> int ; None -> sentinel
F=[('flow',100),('ca1',1000),('ca10',1000),('g1',1000),('g3',1000),('g5',1000),('g10',1000),('gavg',10000)]
def q(x,s):
    # 四舍五入，但非零值至少保留一个最小单位，保证正负号不丢（三天转红等信号靠符号）
    n=int(round(x*s))
    if n==0 and x!=0: n=1 if x>0 else -1
    return n
A='0123456789ABCDEFGHIJLMNOPQRSTUVWXYZabcdefghijlmnopqrstuvwxyz!#$%&()*+-./:;=>?@[]^_`{|}~, '+"'"  # 90 字符：不含双引号、反斜杠和 <（避免在 <script> 里出现 </ 或 <!--），也不含字母 k/K（避免拼出无关单词）
assert len(A)==90 and len(set(A))==90
B=len(A);H=B//2  # 45: digit<45 = last digit, >=45 = continuation
def enc(n):
    # zigzag then base-45 groups; last group uses A[0..44], others A[45..89]
    z=-1 if n is None else (n<<1 if n>=0 else ((-n)<<1)-1)
    z+=1  # None->0
    out=[]
    while True:
        out.append(z%H);z//=H
        if not z: break
    s=''.join(A[H+x] for x in reversed(out[1:]))+A[out[0]]
    return s
def dec_check(s):
    vals=[];z=0
    for ch in s:
        x=A.index(ch)
        if x>=H: z=z*H+(x-H)
        else:
            z=z*H+x;z-=1;vals.append(None if z<0 else (z>>1 if z%2==0 else -((z+1)>>1)));z=0
    return vals
cols={d:[] for d in days};close={d:[] for d in days}
for c in codes:
    M=comp(c,K.get(c) or [])
    for d in days:
        r=M.get(d)
        vals=[None if (r is None or r[k] is None) else q(r[k],s) for k,s in F]
        cols[d].append(''.join(enc(v) for v in vals))
out={'days':days,'n':len(codes),'c0':codes[0],'c1':codes[-1],'f':[k for k,_ in F],'sc':[s for _,s in F],'v':{d:''.join(cols[d]) for d in days}}
# self check
v0=dec_check(out['v'][days[-1]]);assert len(v0)==8*len(codes),len(v0)
json.dump(out,open('screen_data.json','w'),ensure_ascii=False,separators=(',',':'))
cov=sum(1 for i in range(len(codes)) if v0[i*8+3] is not None)
print('screen',days,'codes',len(codes),'cov',cov,'bytes',len(json.dumps(out,separators=(',',':'))))
