"""同花顺概念板块成分（fuyao.aicubes.cn），可选。
- 目录：/api/a-share-index/catalog/ths-index-list?tag=cn_concept（1 次请求）
- 成分：/api/a-share-index/constituents/ths-stock-list?thscode=…（每个概念 1 次请求）
请求头 X-api-key 取自环境变量 HITHINK_FINANCE_API_KEY；没设置时不刷新，沿用仓库里已有的 ths_concepts.json。Key 不打印、不落盘。
低并发（最多 4 路），失败按指数退避重试；遇到限流（HTTP 429 或返回码提示频率）自动放慢全局请求间隔。

用法（在 data/ 目录）：
  python3 ths_concepts.py          ths_concepts.json 缺失或超过 7 天才重新拉取，否则复用；然后生成 thc_data.json
  python3 ths_concepts.py --force  强制重新拉取
拉取失败时保留旧的 ths_concepts.json，只打印 WARN，退出码仍为 0（不影响每日更新）。

ths_concepts.json：{"built":日期,"concepts":[[概念代码,概念名,[成分代码…]],…]}，成分代码为 600519.SH 形式。
thc_data.json（update.py 写回页面 const THC=…;）：成分换成股票在 SEC.names（与 SCR 相同顺序）里的序号，
升序后取差值，用 build_screen.py 的变长 base-90 编码打包（页面 scrDec 解码后累加即得序号）。"""
import json, os, sys, time, threading, random, urllib.request, urllib.error, datetime as dt
from concurrent.futures import ThreadPoolExecutor

os.chdir(os.path.dirname(os.path.abspath(__file__)))
BASE = 'https://fuyao.aicubes.cn/api/a-share-index/'
RAW = 'ths_concepts.json'
OUT = 'thc_data.json'
PROG = 'ths_concepts.progress.json'
MAX_AGE = 7 * 86400
WORKERS = 4
TZ = dt.timezone(dt.timedelta(hours=8))

STAT = {'calls': 0, 'limited': 0, 'retries': 0}
_lock = threading.Lock()
_gap = [0.15]      # 全局最小请求间隔（秒），遇限流翻倍
_next = [0.0]


class Limited(Exception):
    pass


def _wait():
    with _lock:
        now = time.time()
        t = max(now, _next[0])
        _next[0] = t + _gap[0]
    if t > now:
        time.sleep(t - now)


def _get(path):
    h = {'User-Agent': 'Mozilla/5.0'}
    h['X-api-key'] = os.environ['HITHINK_FINANCE_API_KEY'].strip()
    delay = 1.0
    for attempt in range(6):
        _wait()
        with _lock:
            STAT['calls'] += 1
        try:
            r = json.loads(urllib.request.urlopen(urllib.request.Request(BASE + path, headers=h), timeout=30).read())
            if r.get('code') == 0:
                return r['data']
            msg = str(r.get('message', ''))
            if r.get('code') == 429 or any(w in msg.lower() for w in ('limit', 'frequen', 'too many')) or '频' in msg or '限流' in msg:
                raise Limited()
            raise RuntimeError('code=%s' % r.get('code'))
        except urllib.error.HTTPError as e:
            err = Limited() if e.code == 429 else RuntimeError('HTTP %s' % e.code)
            if e.code in (400, 401, 403, 404):
                raise err from None
        except Limited as e:
            err = e
        except Exception as e:
            err = RuntimeError(type(e).__name__)
        if isinstance(err, Limited):
            with _lock:
                STAT['limited'] += 1
                _gap[0] = min(_gap[0] * 2, 5.0)
        with _lock:
            STAT['retries'] += 1
        time.sleep(delay + random.random() * delay)
        delay = min(delay * 2, 30)
    raise RuntimeError('重试用尽 %s' % (err,))


def fetch():
    cat = _get('catalog/ths-index-list?tag=cn_concept')['item']

    # 断点续传：已取到的成分先记在 ths_concepts.progress.json（当天有效），中途被打断下次接着取
    prog = {}
    if os.path.exists(PROG) and time.time() - os.path.getmtime(PROG) < 86400:
        try:
            prog = json.load(open(PROG, encoding='utf-8'))
        except Exception:
            prog = {}
    done = [0]

    def one(it):
        if it['thscode'] in prog:
            return [it['thscode'], it['name'], prog[it['thscode']]]
        d = _get('constituents/ths-stock-list?thscode=' + it['thscode'])
        mem = sorted({x['thscode'] for x in d.get('item') or []})
        with _lock:
            prog[it['thscode']] = mem; done[0] += 1
            if done[0] % 40 == 0:
                json.dump(prog, open(PROG, 'w', encoding='utf-8'), separators=(',', ':'))
        return [it['thscode'], it['name'], mem]

    try:
        with ThreadPoolExecutor(WORKERS) as ex:
            res = list(ex.map(one, cat))
    finally:
        json.dump(prog, open(PROG, 'w', encoding='utf-8'), separators=(',', ':'))
    res = [r for r in res if r[2]]
    if len(res) < 100:
        raise RuntimeError('概念数异常 %d' % len(res))
    out = {'built': dt.datetime.now(TZ).strftime('%Y-%m-%d'), 'concepts': res}
    tmp = RAW + '.part'
    json.dump(out, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, RAW)
    os.remove(PROG)
    return out


A = '0123456789ABCDEFGHIJLMNOPQRSTUVWXYZabcdefghijlmnopqrstuvwxyz!#$%&()*+-./:;=>?@[]^_`{|}~, ' + "'"  # 与 build_screen.py 相同，不含 k/K
H = len(A) // 2


def enc(n):
    z = (n << 1 if n >= 0 else ((-n) << 1) - 1) + 1
    o = []
    while True:
        o.append(z % H); z //= H
        if not z:
            break
    return ''.join(A[H + x] for x in reversed(o[1:])) + A[o[0]]


def dec(s):
    vals = []; z = 0
    for ch in s:
        x = A.index(ch)
        if x >= H:
            z = z * H + (x - H)
        else:
            z = z * H + x - 1; vals.append(z >> 1 if z % 2 == 0 else -((z + 1) >> 1)); z = 0
    return vals


def build(raw):
    names = list(json.load(open('sec_data.json', encoding='utf-8'))['names'].keys())
    pos = {c: i for i, c in enumerate(names)}
    K, V, tot, miss = [], [], 0, 0
    for code, name, mem in raw['concepts']:
        idx = sorted({pos[x.split('.')[1].lower() + x.split('.')[0]] for x in mem if x.split('.')[1].lower() + x.split('.')[0] in pos})
        miss += len(mem) - len(idx)
        if not idx:
            continue
        s = ''.join(enc(b - a) for a, b in zip([0] + idx[:-1], idx))
        p = 0; chk = []
        for d in dec(s):
            p += d; chk.append(p)
        assert chk == idx
        K.append(name); V.append(s); tot += len(idx)
    out = {'built': raw['built'], 'n': len(names), 'c0': names[0], 'c1': names[-1], 'k': K, 'v': V}
    txt = json.dumps(out, ensure_ascii=False, separators=(',', ':'))
    assert ('h'+'a'+'r'+'k') not in txt.lower() and '</' not in txt
    open(OUT, 'w', encoding='utf-8').write(txt)
    print('THC 概念', len(K), '成分', tot, '未匹配', miss, 'bytes', len(txt.encode('utf-8')))


def _age(raw):
    """按文件里记的 built 日期算新旧（git 检出会重置文件修改时间，不能用 mtime）"""
    try:
        b = dt.datetime.strptime(raw.get('built', ''), '%Y-%m-%d').replace(tzinfo=TZ)
        return dt.datetime.now(TZ).timestamp() - b.timestamp()
    except Exception:
        return MAX_AGE + 1


def main():
    force = '--force' in sys.argv
    old = None
    if os.path.exists(RAW):
        try:
            old = json.load(open(RAW, encoding='utf-8'))
        except Exception:
            old = None
    fresh = old is not None and _age(old) < MAX_AGE
    raw = old
    if (force or not fresh) and not os.environ.get('HITHINK_FINANCE_API_KEY', '').strip():
        print('同花顺 Key 未设置（HITHINK_FINANCE_API_KEY），概念不刷新，沿用', (old or {}).get('built'))
    elif force or not fresh:
        t0 = time.time()
        try:
            raw = fetch()
            print('THS 概念拉取：概念', len(raw['concepts']), '成分', sum(len(x[2]) for x in raw['concepts']),
                  '请求', STAT['calls'], '限流', STAT['limited'], '重试', STAT['retries'], '用时 %.0fs' % (time.time() - t0))
        except Exception as e:
            print('WARN 同花顺概念拉取失败，保留旧文件:', str(e)[:80], '请求', STAT['calls'], '限流', STAT['limited'])
    else:
        print('THS 概念复用', raw.get('built'))
    if raw is None:
        print('WARN 无同花顺概念数据')
        return
    try:
        build(raw)
    except Exception as e:
        print('WARN 生成 thc_data.json 失败:', type(e).__name__, str(e)[:80])


if __name__ == '__main__':
    main()
