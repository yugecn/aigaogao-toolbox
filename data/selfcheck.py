"""收盘数据自检（在 data/ 目录运行：python3 selfcheck.py）
1) 数据日期：kl3.json 里最新交易日；打印 DATE=YYYY-MM-DD，供工作流判断是否当天
2) 覆盖：最新交易日有数据的股票数，少于 MIN_COV 判失败
3) 成交额核对（可选）：新浪 hs_a 全部 A 股当前成交额，与 kl3 同一批股票最新日成交额求和对比，
   差 >= 0.5% 判失败；新浪访问失败、或新浪行情日期与数据日期对不上时只打印 WARN
退出码：0 通过，1 失败。"""
import json, os, sys, time, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor

os.chdir(os.path.dirname(os.path.abspath(__file__)))
MIN_COV = 5500
TZ = dt.timezone(dt.timedelta(hours=8))
SINA = 'https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.'


def get(u, tries=3):
    err = None
    for a in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=20).read().decode('gbk', 'ignore')
        except Exception as e:
            err = e; time.sleep(2 * (a + 1))
    raise err


def sina_amounts():
    n = int(json.loads(get(SINA + 'getHQNodeStockCount?node=hs_a')))
    pages = (n + 99) // 100

    def page(p):
        return json.loads(get(SINA + 'getHQNodeData?page=%d&num=100&sort=symbol&asc=1&node=hs_a' % p) or '[]')

    out = {}
    with ThreadPoolExecutor(6) as ex:
        for rows in ex.map(page, range(1, pages + 1)):
            for x in rows:
                out[x['symbol']] = float(x.get('amount') or 0) / 1e4  # 元 -> 万元
    return n, out


def main():
    K = json.load(open('kl3.json'))
    date = max((v[-1][0] for v in K.values() if v), default='')
    cov = sum(1 for v in K.values() if v and v[-1][0] == date)
    print('DATE=%s' % date)
    print('COV=%d' % cov, '总数', len(K))
    ok = True
    if cov < MIN_COV:
        print('FAIL 覆盖股票数 %d < %d' % (cov, MIN_COV)); ok = False
    try:
        t0 = time.time()
        n, S = sina_amounts()
        now = dt.datetime.now(TZ)
        # 新浪给的是“当前”行情：交易日盘后是当天，周末/节假日是上一交易日；盘中对不上，只作参考
        common = [s for s, v in K.items() if v and v[-1][0] == date and s in S and S[s] > 0]
        a = sum(float(K[s][-1][6] or 0) for s in common)
        b = sum(S[s] for s in common)
        diff = abs(a - b) / b if b else 1
        print('新浪 hs_a %d 只（取到 %d），共同 %d 只；本地 %.2f 亿，新浪 %.2f 亿，差 %.3f%%，用时 %.0fs' % (
            n, len(S), len(common), a / 1e4, b / 1e4, diff * 100, time.time() - t0))
        intraday = now.weekday() < 5 and now.strftime('%H%M') < '1505'
        if len(common) < 4000:
            print('WARN 新浪共同股票太少，跳过成交额核对')
        elif diff >= 0.005:
            if date == now.strftime('%Y-%m-%d') and not intraday:
                print('FAIL 成交额与新浪差 %.3f%% >= 0.5%%' % (diff * 100)); ok = False
            else:
                print('WARN 成交额与新浪差 %.3f%%（数据日期 %s 与新浪当前行情可能不是同一天，仅提示）' % (diff * 100, date))
    except Exception as e:
        print('WARN 新浪成交额核对跳过:', type(e).__name__, str(e)[:100])
    print('SELFCHECK', 'OK' if ok else 'FAIL')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
