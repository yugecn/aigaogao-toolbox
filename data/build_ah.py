"""A+H 对照表：从经济通 etnet AH 股页面整理全部 A+H 两地上市公司（H 股代码、A 股代码），
A 股简称优先用申万成分里的简体名；另取腾讯港元兑人民币（whHKDCNY）作页面备用汇率。写 ah_pairs.json。
抓取失败或对数明显偏少（<150）时保留上一版，不影响其它数据更新。"""
import json,re,html,urllib.request,datetime,sys,time
def get(u,enc='utf-8'):
    for a in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read().decode(enc,'ignore')
        except Exception as e: err=e;time.sleep(3*(a+1))
    raise err
try: old=json.load(open('ah_pairs.json'))
except Exception: old=None
names=json.load(open('sec_data.json'))['names']
try:
    s=get('https://www.etnet.com.hk/www/tc/stocks/ah.php');pairs=[];seen=set()
    for r in re.findall(r'<tr[^>]*>(.*?)</tr>',s,re.S):
        t=[html.unescape(re.sub(r'<[^>]+>','',c)).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>',r,re.S)]
        if len(t)<6 or not re.fullmatch(r'\d{5}',t[1]): continue
        m=re.search(r'([滬深])\s*(\d{6})',' '.join(t))
        if not m: continue
        a=('sh' if m.group(1)=='滬' else 'sz')+m.group(2)
        if (t[1],a) in seen: continue
        seen.add((t[1],a));pairs.append([names.get(a) or t[0],t[1],a])
except Exception as e:
    pairs=[];print('etnet 失败',e)
rate=None
try:
    f=get('https://qt.gtimg.cn/q=whHKDCNY','gbk').split('~');rate=float(f[3]);rdate=f[5][:8]
except Exception as e: print('汇率失败',e)
if len(pairs)<150:
    print('AH 对数异常(%d)，保留上一版'%len(pairs));sys.exit(0)
out={'built':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d'),'src':'etnet 經濟通 AH股','pairs':sorted(pairs,key=lambda x:x[1]),
     'rate':rate if rate else (old or {}).get('rate',0.85),'rate_date':(f'{rdate[:4]}-{rdate[4:6]}-{rdate[6:]}' if rate else (old or {}).get('rate_date',''))}
json.dump(out,open('ah_pairs.json','w'),ensure_ascii=False,separators=(',',':'))
print('AH',len(pairs),'rate',out['rate'],out['rate_date'])
