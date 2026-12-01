"""南图预借客户端：只使用公开前端已观察到的正常读者业务请求。"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from ctypes import CDLL, byref, c_char_p, c_int32, c_uint32, c_void_p, POINTER
from datetime import datetime, timedelta
from hashlib import sha256
from html import unescape
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.error import HTTPError, URLError
from zoneinfo import ZoneInfo

VERSION = '0.1.0'
BASE = 'https://yjk.nslib.cn:8988'
AUTH = 'https://www.szlib.org.cn/auth/oauth/authorize?client_id=nsapi&grant_type=authorization_code&scope=app&redirect_uri=https%3A%2F%2Fyjk.nslib.cn%3A8988%2FreserveLogin&response_type=code'
CITY = 'https://www.szlib.org.cn'
PICKUP_AUTH = CITY + '/auth/oauth/authorize?' + urlencode({
    'client_id': 't1', 'grant_type': 'authorization_code', 'scope': 'app',
    'redirect_uri': CITY + '/MyLibrary/Reader-Access.jsp', 'response_type': 'code',
    'eventsite': 'WWW-044005',
})
HOME = Path(os.environ.get('LIBRARY_STATE_DIR', Path.home()/'.shenzhen-library-ai'))
PICKUP_SESSION = HOME / 'pickup-session.json'
BROWSER_SESSION = HOME / 'browser-session.json'
KEYCHAIN = Path.home() / 'Library/Keychains/MyAPIKey.keychain-db'

class LibraryError(Exception): pass


class SessionExpired(LibraryError):
    pass

class BrowserSetupRequired(LibraryError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def private_write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as file:
        pending = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False)
            file.close()
            # 会话文件写完整后再替换，取消登录或并行读取时仍能用原来的状态。
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


def read_state():
    try: return json.loads((HOME/'session.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): raise SessionExpired('没有有效登录记录，请运行 login。') from None

def keychain_credentials():
    if sys.platform != 'darwin' or not KEYCHAIN.is_file():
        raise LibraryError('尚未配置 MyAPIKey 自动登录，可以使用官网登录。')
    security = CDLL('/System/Library/Frameworks/Security.framework/Security')
    foundation = CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    security.SecKeychainOpen.argtypes = [c_char_p, POINTER(c_void_p)]
    security.SecKeychainOpen.restype = c_int32
    security.SecKeychainGetStatus.argtypes = [c_void_p, POINTER(c_uint32)]
    security.SecKeychainGetStatus.restype = c_int32
    foundation.CFRelease.argtypes = [c_void_p]
    foundation.CFRelease.restype = None
    ref = c_void_p()
    if security.SecKeychainOpen(os.fsencode(KEYCHAIN), byref(ref)):
        raise LibraryError('无法打开 MyAPIKey 钥匙串。')
    status = c_uint32()
    try:
        # 先检查解锁状态，避免系统的 security 命令弹出钥匙串解锁窗口。
        if security.SecKeychainGetStatus(ref, byref(status)) or not status.value & 1:
            raise LibraryError('MyAPIKey 钥匙串当前锁定或不可用，未尝试读取密码。')
    finally:
        foundation.CFRelease(ref)
    values = []
    for name, legacy in (('AI_LIBRARY_ACCOUNT', 'NSLIB_READER_ID'), ('AI_LIBRARY_PASSWORD', 'NSLIB_PASSWORD')):
        try:
            # 只有新名称不存在时才读取旧名称，让旧版用户升级后仍可直接登录。
            for service in (name, legacy):
                entry = subprocess.run(
                    ['/usr/bin/security', 'find-generic-password', '-a', 'default', '-s', service, '-w', str(KEYCHAIN)],
                    capture_output=True, text=True, timeout=5,
                )
                if entry.returncode != 44:
                    break
        except subprocess.TimeoutExpired:
            raise LibraryError('MyAPIKey 未能免交互读取。') from None
        value = entry.stdout.rstrip('\n')
        if entry.returncode or not value:
            raise LibraryError(f'无法读取 {name}，可以使用官网登录。')
        values.append(value)
    return values


def login(use_keychain=False, pickup=False, reuse=False):
    if reuse or use_keychain:
        try:
            return check_login(pickup)
        except SessionExpired:
            if reuse and not BROWSER_SESSION.exists():
                raise SessionExpired('尚无可复用的浏览器会话，请在官网登录一次。') from None

    try:
        from playwright.sync_api import Error as PlaywrightError, sync_playwright
    except ImportError:
        raise BrowserSetupRequired from None

    with sync_playwright() as p:
        if not Path(p.chromium.executable_path).is_file():
            raise BrowserSetupRequired
        try:
            # 官网在本机的无头 Chromium 下返回空响应，自动恢复也使用普通浏览器。
            browser = p.chromium.launch(headless=False)
        except PlaywrightError:
            raise LibraryError('Chromium 无法启动，请确认当前设备能打开浏览器窗口。') from None
        try:
            context = browser.new_context(storage_state=BROWSER_SESSION if BROWSER_SESSION.is_file() else None)
            page = context.new_page()
            page.goto(PICKUP_AUTH if pickup else AUTH, wait_until='domcontentloaded', timeout=15000 if reuse else 60000)
            attempted_token = None
            prompted = False
            deadline = time.monotonic() + (12 if reuse else 300)
            while time.monotonic() < deadline:
                if page.is_closed():
                    raise LibraryError('登录页面已关闭。')
                parsed = urlparse(page.url)
                token = None
                if pickup:
                    token = next((cookie['value'] for cookie in context.cookies([CITY + '/opac/'])
                                  if cookie['name'] == 'accessToken_szlib' and cookie['value']), None)
                elif parsed.scheme == 'https' and parsed.netloc == 'yjk.nslib.cn:8988':
                    info = page.evaluate('JSON.parse(localStorage.getItem("userInfo") || "{}")')
                    if info.get('flag'):
                        token = info.get('token')
                if token and token != attempted_token:
                    attempted_token = token
                    try:
                        if pickup:
                            result = pickup_request('/opacservice/tokenLogin', {'token': token, 'client_id': 't1'})
                            if result.get('readerno'):
                                private_write(PICKUP_SESSION, {'token': token})
                                private_write(BROWSER_SESSION, context.storage_state())
                                return {'logged_in': True, 'service': '图书馆之城'}
                        else:
                            state = {'token': token, 'cookies': context.cookies([BASE])}
                            Client(state).reader()
                            private_write(HOME / 'session.json', state)
                            private_write(BROWSER_SESSION, context.storage_state())
                            return {'logged_in': True, 'service': '南图配送'}
                    except SessionExpired:
                        # 旧令牌可能仍在浏览器里，等待官网重新签发，且只验证一次旧令牌。
                        pass
                if (not reuse and not prompted and parsed.scheme == 'https' and parsed.netloc == 'www.szlib.org.cn'
                        and page.locator('#username').is_visible()):
                    if use_keychain:
                        username, password = keychain_credentials()
                        try:
                            page.locator('#username').fill(username)
                            page.locator('#password').fill(password)
                        finally:
                            del username, password
                        # 官网默认隐藏验证区域；出现身份验证时由用户完成，免重复填写凭据。
                        if page.locator('#code1:visible, input[name*="captcha" i]:visible, input[name*="verify" i]:visible').count():
                            print('官网要求本人验证，账号密码已填写。', file=sys.stderr)
                        else:
                            page.locator('#ff button[type="submit"]').click()
                            deadline = time.monotonic() + 20
                            print('已向官方登录表单提交一次，正在核对会话。', file=sys.stderr)
                    else:
                        print('请在官方页面登录，若出现验证码请本人完成。', file=sys.stderr)
                    prompted = True
                page.wait_for_timeout(800)
            if reuse:
                raise SessionExpired('官网未通过已保存的会话恢复登录，需要在官方页面认证。')
            raise LibraryError('登录未完成或认证超时。')
        except PlaywrightError:
            raise LibraryError('无法读取官方登录页面，请检查网络或稍后重试。') from None
        finally:
            browser.close()


class Client:
    def __init__(self, state=None): self.state=state or {}
    def request(self, path, *, method='GET', query=None, body=None):
        if not path.startswith('/') or path.startswith('//'): raise LibraryError('非法接口路径')
        url=BASE+'/api'+path
        if query: url+='?'+urlencode(query)
        headers={'Accept':'application/json','User-Agent':'ShenzhenLibraryAI/0.1'}
        if self.state.get('token'):
            headers['access_token']=self.state['token']
            headers['Cookie']='; '.join(c['name']+'='+c['value'] for c in self.state.get('cookies',[]) if c.get('domain','').lstrip('.') in {'yjk.nslib.cn','nslib.cn'})
        payload=None
        if body is not None:
            headers['Content-Type']='application/json'; payload=json.dumps(body,ensure_ascii=False).encode()
        req=Request(url,data=payload,headers=headers,method=method)
        # 禁止重定向，避免把认证信息转发到意外主机。
        try:
            with build_opener(NoRedirect).open(req,timeout=20) as response: result=json.load(response)
        except (OSError, ValueError, HTTPError, URLError) as exc:
            raise LibraryError(f'{method} 请求失败（{type(exc).__name__}）；写操作不自动重试。') from None
        if not isinstance(result,dict) or result.get('code')!=200:
            code=result.get('code') if isinstance(result,dict) else 'unknown'
            if self.state.get('token') and code == 502:
                raise SessionExpired('南图配送会话已过期，请运行 login 重新登录。')
            raise LibraryError(f'业务请求失败（code={code}）；如已登录，请核查会话或平台服务。')
        return result.get('data')
    def search(self, keyword, page=1, size=10):
        compact=re.sub(r'[-\s]','',keyword)
        q={'detailPage':'true', 'isbn' if re.fullmatch(r'\d{10}|\d{13}',compact) else 'keyWord':compact if re.fullmatch(r'\d{10}|\d{13}',compact) else keyword.strip()}
        return self.request(f'/homePage/book/opac/{page}/{size}',query=q)
    def detail(self, record_id): return self.request(f'/homePage/book/bookDetails/bibliosm/{int(record_id)}')
    def reader(self): return self.request('/mine/reader/Info')
    def addresses(self): return self.request('/mine/reader/address')
    def cart(self):
        rows=[]
        for page in range(1,101):
            data=self.request(f'/cart/shoppingCart/get/{page}/5')
            chunk=data['data']; rows.extend(chunk)
            if len(rows)>=data['total']: return rows
            if not chunk: break
        raise LibraryError('无法读取完整书车，停止以防重复下单。')
    def add(self, book): return self.request('/cart/shoppingCart/add',method='POST',body={'isbn':book['isbn'],'recordId':book['recordId']})
    def recent_orders(self):
        return self.request('/mine/order/itemList', query={'page': 1})['data'] or []

    def submit(self, reader, address, items):
        body = {
            'readerId': reader['readerId'], 'library': '044006', 'readerCardNo': reader['cardNo'],
            'addressId': address['addressId'],
            'data': [{'cartId': item['cartId'], 'recordId': item['recordId'], 'name': item['title']} for item in items],
        }
        return self.request('/mine/order/submit', method='POST', body=body)


def pickup_request(path, query):
    url = CITY + '/api' + path + '?' + urlencode(query)
    # 官网把读者令牌放在查询参数，只访问统一目录原站，并屏蔽可能包含 URL 的异常详情。
    request = Request(url, headers={'Accept': 'application/json', 'Referer': CITY + '/opac/', 'User-Agent': 'Mozilla/5.0'})
    try:
        with build_opener(NoRedirect).open(request, timeout=20) as response:
            return json.load(response)
    except HTTPError as error:
        if error.code in (401, 403):
            raise SessionExpired('图书馆之城会话无法使用，请运行 login --pickup。') from None
        raise LibraryError(f'图书馆之城请求失败（HTTP {error.code}）。') from None
    except (OSError, ValueError):
        raise LibraryError('图书馆之城请求失败，请核对官网状态。') from None


def pickup_search(keyword, page):
    compact = re.sub(r'[-\s]', '', keyword)
    query = {
        'v_index': 'all', 'v_value': keyword, 'library': 'all', 'v_tablearray': 'bibliosm,',
        'pageNum': 10, 'v_page': page, 'client_id': 't1',
    }
    if re.fullmatch(r'\d{13}|\d{9}[\dXx]', compact):
        # 统一目录的 ISBN 查询需要匹配度排序，否则结果可能包含全站书目总数。
        query.update(v_index='isbn', v_value=compact.upper(), sortfield='ptitle', sorttype='desc')
    result = pickup_request('/opacservice/getQueryResult', query)['data']
    return {
        'total': result['numFound'], 'page': page,
        'books': [
            {'recordId': row['recordid'], 'title': row['title'], 'author': row.get('author'), 'isbn': row.get('isbn')}
            for row in result.get('docs', [])
        ],
    }


def find_books(keyword, page):
    if not keyword.strip():
        raise LibraryError('请输入书名、作者或 ISBN。')
    def lookup(query):
        # 两个目录都有短暂请求失败的实测记录，只读检索可以重试一次。
        try:
            return query(keyword.strip(), page)
        except LibraryError:
            time.sleep(0.5)
        try:
            return query(keyword.strip(), page)
        except LibraryError as error:
            return {'error': str(error)}

    with ThreadPoolExecutor(max_workers=2) as pool:
        city = pool.submit(lookup, pickup_search)
        delivery = pool.submit(lookup, Client().search)
        result = {'cityCatalog': city.result(), 'nanshanDeliveryCatalog': delivery.result()}
    catalog = result['nanshanDeliveryCatalog']
    if 'error' not in catalog:
        result['nanshanDeliveryCatalog'] = {
            'total': catalog['total'], 'page': page,
            'books': [
                {key: row[key] for key in ('recordId', 'title', 'author', 'isbn', 'publish')}
                for row in catalog['data'] or []
            ],
        }
    if all('error' in catalog for catalog in result.values()):
        raise LibraryError('全市目录和南图配送目录都未返回结果，请稍后重试。')
    return result


def pickup_token():
    try:
        return json.loads(PICKUP_SESSION.read_text(encoding='utf-8'))['token']
    except (OSError, ValueError, KeyError):
        raise SessionExpired('请先运行 login --pickup 登录图书馆之城。') from None


def pickup_preview(record_id, point_id=None):
    query = {'metaTable': 'bibliosm', 'metaId': record_id, 'library': 'all', 'client_id': 't1'}
    detail = pickup_request('/opacservice/getBookDetail', query)
    holdings = pickup_request('/opacservice/getpreholding', query)
    if 'districtList' not in holdings:
        raise LibraryError('未能获取馆藏，无法核对可外借状态。')
    groups = holdings.get('CanLoanBook', [])
    if isinstance(groups, dict):
        # 官网将单个可外借网点返回为对象，多个网点返回为数组，统一按馆藏地点计数。
        groups = [groups]
    locations = Counter(
        (group['serviceaddrnotes'], item['local'])
        for group in groups for item in group['recordList']
        if '暂不外借' not in item['local']
    )
    token = pickup_token()
    availability = pickup_request('/requestservice/getReserveAddrList', {
        'metatable': '80000002', 'metaid': record_id, 'access_token': token, 'local': '', 'loanAddrList': '',
    })
    # 馆内可外借与配送到取书点由不同接口判断；只有官网返回的地点可进入自取预览。
    points = [
        {'id': point['id'], 'name': point['name'], 'district': area['name'],
         'address': point['address'], 'serviceTime': point['serviceTime']}
        for area in availability.get('selfLib', []) for point in area['serviceaddr']
    ]
    preview = {
        'book': {'recordId': record_id, 'title': detail['title'], 'author': detail['author'], 'isbn': detail['isbn']},
        'borrowableHoldings': [
            {'library': name, 'location': location, 'count': count} for (name, location), count in locations.items()
        ],
        'pickupAvailable': availability['result'] == 'success' and bool(points),
        'submitted': False,
    }
    if not preview['pickupAvailable']:
        preview['reason'] = availability.get('message', '官网没有返回可选取书点。')
        return preview
    if point_id is None:
        preview['pickupPoints'] = points
        return preview
    matches = [point for point in points if point_id in (point['id'], point['name'])]
    if not matches:
        matches = [point for point in points if point_id in point['name']]
    if len(matches) == 1:
        preview['selectedPickupPoint'] = matches[0]
        return preview
    if matches:
        raise LibraryError('取书点名称匹配多条，请指定编号：' + '、'.join(point['id'] for point in matches))
    raise LibraryError('该取书点不在官网为此书返回的可选名单中。')


def pickup_records(token, history=False):
    rows = []
    page = 1
    while True:
        result = pickup_request('/requestservice/getReserveRequest', {
            'access_token': token, 'allStatus': str(history).lower(), 'recordType': 'Y', 'curpage': page,
        })
        if result.get('result') != 'success' or not isinstance(result.get('record'), list):
            raise LibraryError('官网未返回可核验的预借列表。')
        batch = result['record']
        rows.extend(batch)
        if len(rows) >= int(result['totalno']):
            return rows
        if not batch:
            raise LibraryError('官网预借列表不完整，请先在官网核实。')
        page += 1


def pickup_submit(record_id, point_id):
    preview = pickup_preview(record_id, point_id)
    if not preview['pickupAvailable']:
        raise LibraryError(preview['reason'])
    point = preview['selectedPickupPoint']
    token = pickup_token()
    # 独占记录在预借结果不明确时保留，防止并发或者再次执行造成重复预借。
    pending = HOME / 'pickup-orders' / f'{record_id}.pending'
    pending.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise LibraryError('这本书有未核实的提交，请先检查官网预借记录。') from None
    os.close(fd)
    uncertain = False
    try:
        if any(str(row['metaid']) == str(record_id) for row in pickup_records(token)):
            raise LibraryError('这本书已有有效预借。')
        deadline = (datetime.now(ZoneInfo('Asia/Shanghai')).date() + timedelta(days=7)).strftime('%Y%m%d')
        uncertain = True
        try:
            result = pickup_request('/requestservice/Reservat', {
                'access_token': token, 'metatable': '80000002', 'metaid': record_id,
                'noteTypeValue': '00000000000', 'noteType': 'M', 'nEnddate': deadline, 'loanAddr': point['id'],
            })
        except LibraryError:
            # 请求超时也可能已经受理，接下来只查官网列表。
            result = {}
        if result.get('result') == 'fail':
            uncertain = False
            raise LibraryError(result.get('message') or '官网拒绝了预借。')
        # 选点列表显示简称，申请列表可能显示完整地址，两种都能确认同一取书点。
        for attempt in range(3):
            matches = [row for row in pickup_records(token) if str(row['metaid']) == str(record_id)
                       and row['loanaddr'] in (point['id'], point['name'], point['address'])]
            if len(matches) == 1:
                uncertain = False
                return {'book': preview['book'], 'selectedPickupPoint': point, 'submitted': True, 'status': matches[0]['status']}
            if attempt < 2:
                time.sleep(0.5)
        raise LibraryError('官网列表还未核实本次预借，请检查官网记录。')
    finally:
        if not uncertain:
            pending.unlink()


def pickup_cancel(record_id):
    token = pickup_token()
    matches = [row for row in pickup_records(token) if str(row['metaid']) == str(record_id)]
    if len(matches) != 1 or matches[0]['status'] not in ('待受理', '文献准备中'):
        raise LibraryError('没有找到唯一且可自助取消的预借。')
    request_no = matches[0]['requestNo']
    try:
        result = pickup_request('/requestservice/reserveCancel', {'access_token': token, 'requestNo': request_no})
    except LibraryError:
        # 回执丢失时依照最新的有效列表和历史状态判定取消结果。
        result = {}
    if result.get('result') == 'fail':
        raise LibraryError(result.get('message') or '官网拒绝了取消请求。')
    for attempt in range(3):
        active = any(row['requestNo'] == request_no for row in pickup_records(token))
        history = next((row for row in pickup_records(token, history=True) if row['requestNo'] == request_no), {})
        status = history.get('status', '')
        if not active and '取消' in status:
            return {'recordId': record_id, 'cancelled': True, 'status': status}
        if attempt < 2:
            time.sleep(0.5)
    raise LibraryError('暂未从官网列表核实取消结果，请检查官网记录。')


def select_book(data, keyword, record_id=None):
    rows=data.get('data',[])
    if record_id is not None: matches=[r for r in rows if str(r['recordId'])==str(record_id)]
    else:
        norm=lambda s: re.sub(r'[-\s]','',str(s)).casefold()
        matches=[r for r in rows if norm(r['title'])==norm(keyword) or norm(r['isbn'].split('#')[0])==norm(keyword)]
    if len(matches)!=1: raise LibraryError('未找到唯一精确匹配，请先 search 并用 --record-id 指定版本。')
    return matches[0]

def select_address(addresses):
    defaults=[a for a in addresses if a.get('isDefault') in (True,1,'1')]
    if len(defaults)==1: return defaults[0]
    if not defaults and len(addresses)==1: return addresses[0]
    raise LibraryError('没有唯一默认收货地址，请在南图预借平台设置。')

def borrow(client, keyword, record_id=None, execute=False, state_dir=HOME, *, record_ids=()):
    ids = (record_id,) if record_id is not None else record_ids
    if ids:
        if len(ids) > 6 or len(set(ids)) != len(ids):
            raise LibraryError('一次可预借最多 6 册，每个书目编号只填一次。')
        # 用详情确认书名和 ISBN，避免同名书或分卷选错。
        books = [client.detail(book_id)['bookInfo'] for book_id in ids]
    else:
        books = [select_book(client.search(keyword), keyword)]
    summary = [{key: book[key] for key in ('title', 'isbn', 'recordId')} for book in books]
    payload = {'book': summary[0]} if len(summary) == 1 else {'books': summary}
    if not execute:
        return {'mode': 'preview', **payload, 'submitted': False}

    def edition(book):
        # 书车和订单用同一版本的书名与 ISBN 核对，兼容订单中的实体编码和 ISBN 连字符。
        return unescape(book['title']), re.sub(r'[^0-9Xx]', '', book['isbn'].split('#')[0]).upper()

    expected = {edition(book): book for book in summary}
    if len(expected) != len(summary):
        raise LibraryError('选中的书目包含同一版本，请保留一个。')
    reader = client.reader()
    address = select_address(client.addresses())
    before = client.recent_orders()
    if any(edition(item) in expected for order in before if str(order['orderStatus']) in ('0', '1')
           for item in order['orderItemInfos']):
        raise LibraryError('选中的书已有待受理或已受理的订单，请先核对官网。')
    previous_bills = {order['billNo'] for order in before}
    journals = {}
    started = False
    folder = state_dir / 'orders'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        # 每册独占记录沿用单册的路径；合单与单册同时执行也不会重复提交同一本书。
        for book in summary:
            key = sha256(f"{reader['readerId']}:{book['recordId']}".encode()).hexdigest()
            journal = folder / f'{key}.json'
            try:
                fd = os.open(journal, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                raise LibraryError('选中的书已有提交记录，请先在官网核实，避免重复借阅。') from None
            journals[edition(book)] = journal
            with os.fdopen(fd, 'w', encoding='utf-8') as file:
                json.dump({'status': 'pending', 'book': book}, file, ensure_ascii=False)
        selected = {str(book['recordId']) for book in summary}
        cart = client.cart()
        present = {str(item['recordId']) for item in cart}
        if selected - present:
            for book in books:
                if str(book['recordId']) not in present:
                    client.add(book)
            cart = client.cart()
        items = [item for item in cart if str(item['recordId']) in selected]
        if len(items) != len(selected) or {str(item['recordId']) for item in items} != selected or any(
            item.get('status') in (0, '0') for item in items
        ):
            raise LibraryError('选中的书没有全部进入可提交的书车，预借已停止。')
        started = True
        try:
            result = client.submit(reader, address, items)
        except LibraryError:
            # 提交回执失败可能已受理，只查询官网订单，避免重复写入。
            result = {}
        if not isinstance(result, dict):
            result = {}
        outcome = result.get('result')
        verified = set()
        for attempt in range(3):
            try:
                orders = client.recent_orders()
            except LibraryError:
                orders = []
            verified.update(edition(item) for order in orders if order['billNo'] not in previous_bills
                            and str(order['orderStatus']) != '6' for item in order['orderItemInfos'])
            if expected.keys() <= verified or outcome in ('fail', 'failed'):
                break
            if attempt < 2:
                time.sleep(0.5)
        failures = result.get('failList') or []
        failed_names = Counter(unescape(row['name']) for row in failures if isinstance(row, dict) and row.get('name'))
        counts = Counter(name for name, code in expected)
        for key, journal in journals.items():
            if key not in verified and (outcome in ('fail', 'failed') or counts[key[0]] == failed_names[key[0]]):
                journal.unlink()
            else:
                status = 'confirmed' if key in verified else 'needs_review'
                private_write(journal, {'status': status, 'book': expected[key], 'result': outcome})
        response = {**payload, 'submitted': expected.keys() <= verified, 'result': outcome,
                    'message': result.get('message'), 'failList': failures}
        if len(summary) > 1:
            response['confirmedBooks'] = [book for key, book in expected.items() if key in verified]
        return response
    finally:
        if not started:
            for journal in journals.values():
                journal.unlink()


def order_summary(pickup=False):
    # 移动端和 Skill 只需要书目、状态与取书点，读者资料留在官方平台。
    if pickup:
        return {'orders': [
            {'recordId': row['metaid'], 'titles': [row['title']], 'status': row['status'], 'pickupPoint': row['loanaddr']}
            for row in pickup_records(pickup_token(), history=True)
        ]}
    labels = {'0': '待受理', '1': '已受理', '6': '已取消'}
    return {'orders': [
        {'titles': [item['title'] for item in row['orderItemInfos']], 'status': labels.get(str(row['orderStatus']), str(row['orderStatus']))}
        for row in Client(read_state()).recent_orders()
    ]}


def check_login(pickup=False):
    if pickup:
        reader = pickup_request('/opacservice/tokenLogin', {'token': pickup_token(), 'client_id': 't1'})
        if not reader.get('readerno'):
            raise SessionExpired('网点自取会话已过期，请运行 login --pickup。')
    else:
        Client(read_state()).reader()
    return {'logged_in': True}


def main(argv=None):
    parser=argparse.ArgumentParser(prog='ai-library', description='南图预借与深圳图书馆之城网点自取')
    parser.add_argument('--version', action='version', version=VERSION)
    sub=parser.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('search'); s.add_argument('keyword'); s.add_argument('--page',type=int,default=1)
    d=sub.add_parser('detail'); d.add_argument('record_id',type=int)
    login_args = sub.add_parser('login')
    login_mode = login_args.add_mutually_exclusive_group()
    login_mode.add_argument('--keychain', action='store_true', help='优先复用会话，必要时用 MyAPIKey 自动登录')
    login_mode.add_argument('--reuse', action='store_true', help='尝试复用官方会话，全程无需输入密码或验证码')
    login_args.add_argument('--pickup', action='store_true', help='登录深圳图书馆之城，查询自取网点')
    find_args = sub.add_parser('find', help='同时查询全市纸本馆藏和南图配送书目')
    find_args.add_argument('keyword')
    find_args.add_argument('--page', type=int, default=1)
    pickup_search_args = sub.add_parser('pickup-search', help='查询图书馆之城的纸本馆藏目录')
    pickup_search_args.add_argument('keyword')
    pickup_search_args.add_argument('--page', type=int, default=1)
    pickup_preview_args = sub.add_parser('pickup-preview', help='查询馆藏和取书点，预览自取')
    pickup_preview_args.add_argument('record_id', type=int)
    pickup_preview_args.add_argument('--point')
    pickup_submit_args = sub.add_parser('pickup-submit', help='按书目和取书点提交真实预借')
    pickup_submit_args.add_argument('record_id', type=int)
    pickup_submit_args.add_argument('--point', required=True)
    sub.add_parser('pickup-cancel', help='取消指定书目的一条待受理预借').add_argument('record_id', type=int)
    orders_args = sub.add_parser('orders', help='查询读者订单摘要')
    orders_args.add_argument('--pickup', action='store_true', help='查询网点自取记录')
    sub.add_parser('check-login').add_argument('--pickup', action='store_true', help='检查网点自取会话')
    b=sub.add_parser('borrow'); b.add_argument('keyword',nargs='?',default=''); b.add_argument('--record-id', type=int, action='append', help='可重复指定多个书目编号以合单'); b.add_argument('--submit',action='store_true',help='真实提交借阅订单；须获得用户明确授权')
    args=parser.parse_args(argv)
    try:
        if args.cmd=='login': result=login(args.keychain, args.pickup, args.reuse)
        elif args.cmd == 'find':
            result = find_books(args.keyword, args.page)
        elif args.cmd == 'pickup-search':
            result = pickup_search(args.keyword, args.page)
        elif args.cmd == 'pickup-preview':
            result = pickup_preview(args.record_id, args.point)
        elif args.cmd == 'pickup-submit':
            result = pickup_submit(args.record_id, args.point)
        elif args.cmd == 'pickup-cancel':
            result = pickup_cancel(args.record_id)
        elif args.cmd=='search': result=Client().search(args.keyword,args.page)
        elif args.cmd=='detail': result=Client().detail(args.record_id)
        elif args.cmd == 'orders':
            result = order_summary(args.pickup)
        elif args.cmd == 'check-login':
            result = check_login(args.pickup)
        else:
            if not args.keyword and args.record_id is None: raise LibraryError('必须提供书名、ISBN或书目ID。')
            result=borrow(Client(read_state()) if args.submit else Client(), args.keyword, execute=args.submit, record_ids=args.record_id or ())
        print(json.dumps(result,ensure_ascii=False,indent=2)); return 0
    except BrowserSetupRequired:
        return 78
    except (LibraryError,KeyError,TypeError,ValueError,OSError) as e:
        print(json.dumps({'error':str(e) if isinstance(e,LibraryError) else '响应格式或本地状态异常；请核实平台状态。'},ensure_ascii=False),file=sys.stderr); return 1

if __name__=='__main__': sys.exit(main())
