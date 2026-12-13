"""同花顺官方数据（fuyao.aicubes.cn）校验与兜底，可选。
需要 API Key：请求头 X-api-key，取自环境变量 HITHINK_FINANCE_API_KEY；没设置时直接跳过（抛 NoKey），不发请求。
- 全市场近 10 交易日未复权日K：/api/dump/market-dumps/daily-k-10d/download-url（返回短期下载链接，parquet）
- 全市场复权事件：/api/dump/market-dumps/adjustment-factors/download-url
每次运行只发 2 次 API 请求，parquet 只下载到临时目录，下载链接只在进程内使用、不打印不落盘。

用法：
  python3 ths.py            用当前 kl3.json 与同花顺对比，写 ths_check.json
  kl3.py 里调用 run(K, old, N)：先校验腾讯数据，再把缺失/落后的股票用同花顺补齐，结果一并写进 ths_check.json
腾讯 kl3 行格式：[日期, 开, 收, 高, 低, 量, 额]，量：科创板(sh688/689)为股、其余为手；额：万元；价格为前复权。"""
import json, os, sys, tempfile, urllib.request, datetime as dt

API = 'https://fuyao.aicubes.cn/api/dump/market-dumps/'
TZ = dt.timezone(dt.timedelta(hours=8))
TMP = os.path.join(tempfile.gettempdir(), 'aigaogao_ths')
CALLS = 0


class NoKey(Exception):
    """没有设置 HITHINK_FINANCE_API_KEY"""


def has_key():
    return bool(os.environ.get('HITHINK_FINANCE_API_KEY', '').strip())


def _day(ms):
    return dt.datetime.fromtimestamp(ms / 1000, TZ).strftime('%Y-%m-%d')


def _download(kind):
    """取签名链接并下载 parquet 到临时目录；同一天已下载过就复用。返回本地路径。"""
    global CALLS
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, kind + '.parquet')
    if os.path.exists(path) and dt.datetime.now().timestamp() - os.path.getmtime(path) < 1800:  # 半小时内复用，避免同一轮重复下载
        return path
    h = {'User-Agent': 'Mozilla/5.0'}
    if not has_key():
        raise NoKey()
    h['X-api-key'] = os.environ['HITHINK_FINANCE_API_KEY'].strip()
    CALLS += 1
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(API + kind + '/download-url', headers=h), timeout=30).read())
    except Exception as e:
        raise RuntimeError('签名请求失败 %s %s' % (kind, type(e).__name__)) from None
    if r.get('code') != 0:
        raise RuntimeError('签名请求返回 code=%s %s' % (r.get('code'), kind))
    url = r['data']['presigned_url']
    try:
        data = urllib.request.urlopen(url, timeout=120).read()
    except Exception as e:
        raise RuntimeError('下载失败 %s %s' % (kind, type(e).__name__)) from None
    finally:
        url = None
    tmp = path + '.part'
    open(tmp, 'wb').write(data); os.replace(tmp, path)
    return path


def _read(path):
    try:
        import pyarrow.parquet as pq
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'pyarrow'], check=True, capture_output=True)
        import pyarrow.parquet as pq
    return pq.read_table(path).to_pylist()


def tc2ths(s):
    return s[2:] + '.' + s[:2].upper()


def load():
    """返回 (D, E)：D[腾讯代码][日期]=原始行(未复权)；E[腾讯代码]=[(除权日, 事件)]（只含已发生的）。"""
    D = {}
    for r in _read(_download('daily-k-10d')):
        c, ex = r['thscode'].split('.')
        D.setdefault(ex.lower() + c, {})[_day(r['date_ms'])] = r
    last = max(d for v in D.values() for d in v)
    E = {}
    for r in _read(_download('adjustment-factors')):
        d = _day(r['ex_date_ms'])
        if d <= last:
            c, ex = r['thscode'].split('.')
            E.setdefault(ex.lower() + c, []).append((d, r))
    return D, E


def to_row(s, r):
    """同花顺原始行 -> kl3 行（未复权，作为最新日的前复权值即等于原价）。"""
    vol = r['volume'] if s.startswith(('sh688', 'sh689')) else r['volume'] / 100
    return [None, '%.3f' % r['open_price'], '%.3f' % r['close_price'], '%.3f' % r['high_price'],
            '%.3f' % r['low_price'], '%.2f' % vol, '%.2f' % (r['turnover'] / 1e4)]


def check(K, D, E):
    """逐股对比最近 10 日：成交额、成交量全部比；收盘价只比该日之后没有除权事件的日子（前复权不受影响）。"""
    days = sorted({d for v in D.values() for d in v})
    nst = npx = okpx = namt = okamt = 0
    bad_px, bad_amt = [], []
    for s, rows in K.items():
        if s not in D or not rows: continue
        nst += 1
        exd = [d for d, _ in E.get(s, [])]
        for r in rows:
            t = D[s].get(r[0])
            if not t: continue
            try: c, v, a = float(r[2]), float(r[5]), float(r[6] or 0)
            except ValueError: continue
            if a:
                namt += 1; ta = t['turnover'] / 1e4
                if abs(a - ta) <= max(1.0, ta * 0.005): okamt += 1
                elif len(bad_amt) < 8: bad_amt.append([s, r[0], round(a, 2), round(ta, 2)])
            if not any(e > r[0] for e in exd):
                npx += 1
                if abs(c - t['close_price']) <= 0.0051: okpx += 1
                elif len(bad_px) < 8: bad_px.append([s, r[0], c, t['close_price']])
    kl = max((v[-1][0] for v in K.values() if v), default=None)
    return {'stocks_compared': nst, 'ths_stocks': len(D), 'ths_days': [days[0], days[-1]] if days else None,
            'ths_latest': days[-1] if days else None, 'kl3_latest': kl,
            'close_points': npx, 'close_match': round(okpx / npx, 5) if npx else None,
            'amount_points': namt, 'amount_match': round(okamt / namt, 5) if namt else None,
            'close_diff_samples': bad_px, 'amount_diff_samples': bad_amt,
            'note': '收盘价容差0.005元，仅比较其后无除权事件的日期；成交额容差0.5%或1万元'}


def fill(K, old, N, D, E, keep=25):
    """腾讯缺失或落后的股票：以腾讯行(或旧 kl3)为底，补上同花顺更新的交易日。
    底的最后一天之后若有除权事件，把事件日之前的价格按 (价-每股分红+配股比例×配股价)/(1+送股比例+配股比例) 换算（与腾讯前复权口径一致）；
    换算异常的不补，计入 skipped_exright。返回统计。"""
    last = max(d for v in D.values() for d in v)
    st = {'filled': 0, 'from_old': 0, 'skipped_exright': 0, 'samples': []}
    for s in sorted(N):
        base = K.get(s) or []
        src = 'tencent' if base else 'ths'
        if not base and old.get(s): base, src = [list(r) for r in old[s]], 'old'
        t = D.get(s)
        if not t: continue
        b_last = base[-1][0] if base else ''
        new = [d for d in sorted(t) if d > b_last]
        if not new:
            if src == 'old': K[s] = base; st['from_old'] += 1  # 腾讯失败但旧数据已是最新
            continue
        rows = [list(r) for r in base]
        for d in new:
            r = to_row(s, t[d]); r[0] = d; rows.append(r)
        ok = True
        for e, ev in sorted(E.get(s, []), key=lambda x: x[0]):
            if not (b_last and b_last < e <= last): continue
            b, ra, ap, dv = ev['per_share_bonus'] or 0, ev['allotment_ratio'] or 0, ev['allotment_price'] or 0, ev['dividend_per_share'] or 0
            if dv < 0 or b < 0 or ra < 0 or (1 + b + ra) <= 0: ok = False; break
            adj = lambda p: (p - dv + ra * ap) / (1 + b + ra)  # 与腾讯前复权一致：现金分红直接减，送配股按比例
            if any(adj(float(r[2])) <= 0 for r in rows if r[0] < e): ok = False; break
            for r in rows:
                if r[0] < e:
                    for i in (1, 2, 3, 4): r[i] = '%.3f' % adj(float(r[i]))
        if not ok:
            st['skipped_exright'] += 1; continue
        K[s] = rows[-max(keep, len(base)):]
        st['filled'] += 1
        if src == 'old': st['from_old'] += 1
        if len(st['samples']) < 8: st['samples'].append([s, src, b_last or None, new[-1], len(new)])
    return st


def write(res):
    res['api_calls'] = CALLS
    res['built'] = dt.datetime.now(TZ).strftime('%Y-%m-%d %H:%M')
    json.dump(res, open('ths_check.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


def run(K, old, N):
    """kl3.py 调用：先校验(腾讯原始结果)，再补齐。原地修改 K，返回结果字典。没有 Key 抛 NoKey。"""
    if not has_key():
        raise NoKey()
    D, E = load()
    res = check(K, D, E)
    res['tencent_ok'] = sum(1 for s in N if K.get(s))
    res['universe'] = len(N)
    res['fill'] = fill(K, old, N, D, E)
    write(res)
    return res


if __name__ == '__main__':
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    if not has_key():
        print('同花顺 Key 未设置（HITHINK_FINANCE_API_KEY），跳过校验'); sys.exit(0)
    K = json.load(open('kl3.json'))
    D, E = load()
    res = check(K, D, E)
    prev = {}
    try: prev = json.load(open('ths_check.json', encoding='utf-8'))
    except Exception: pass
    if 'fill' in prev: res['fill'] = prev['fill']
    write(res)
    print('THS', res['ths_latest'], 'kl3', res['kl3_latest'], 'stocks', res['stocks_compared'],
          'close', res['close_match'], 'amount', res['amount_match'], 'fill', res.get('fill', {}).get('filled'))
