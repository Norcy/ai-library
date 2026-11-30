"""南图预借客户端：只使用公开前端已观察到的正常读者业务请求。"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

BASE = 'https://yjk.nslib.cn:8988'
AUTH = 'https://www.szlib.org.cn/auth/oauth/authorize?client_id=nsapi&grant_type=authorization_code&scope=app&redirect_uri=https%3A%2F%2Fyjk.nslib.cn%3A8988%2FreserveLogin&response_type=code'
HOME = Path(os.environ.get('LIBRARY_STATE_DIR', Path.home()/'.shenzhen-library-ai'))

class LibraryError(Exception): pass

def private_write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    if os.name != 'nt': path.chmod(0o600)

def read_state():
    try: return json.loads((HOME/'session.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): raise LibraryError('没有有效登录记录，请运行 login。') from None

def login(use_keychain=False):
    try: from playwright.sync_api import Error as PlaywrightError, sync_playwright
    except ImportError: raise LibraryError('请先安装 playwright 和 Chromium（见 README）。') from None
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        try:
            context = browser.new_context()
            page = context.new_page()
            page.goto(AUTH, wait_until='domcontentloaded', timeout=60000)
            if use_keychain:
                # 只在统一认证站点填写钥匙串凭据，避免页面跳转后把读者密码交给其他站点。
                target = urlparse(page.url)
                if target.scheme != 'https' or target.netloc != 'www.szlib.org.cn':
                    raise LibraryError('未打开深圳图书馆官方认证页，未读取钥匙串。')
                keychain = Path.home() / 'Library/Keychains/MyAPIKey.keychain-db'
                fields = [('NSLIB_READER_ID', '#username'), ('NSLIB_PASSWORD', '#password')]
                for name, selector in fields:
                    entry = subprocess.run(
                        ['/usr/bin/security', 'find-generic-password', '-a', 'default', '-s', name, '-w', str(keychain)],
                        capture_output=True, text=True,
                    )
                    if entry.returncode or not entry.stdout.strip():
                        raise LibraryError(f'无法读取 MyAPIKey 条目 {name}，请确认已保存并解锁钥匙串。')
                    try:
                        page.locator(selector).fill(entry.stdout.rstrip('\n'))
                    except PlaywrightError:
                        # 自动填写失败时，浏览器的错误详情可能包含填写值，只提示失败字段。
                        raise LibraryError(f'无法在官方登录页填写 {name}。') from None
                print('已填写读者证和密码，请在官方页面完成验证码并登录。', file=sys.stderr)
            else:
                print('请在打开的官方登录页输入读者证和密码，若出现验证码请本人完成。', file=sys.stderr)
            deadline = time.monotonic()+300
            while time.monotonic()<deadline:
                if page.is_closed(): raise LibraryError('登录页面已关闭。')
                parsed = urlparse(page.url)
                if parsed.scheme=='https' and parsed.netloc=='yjk.nslib.cn:8988':
                    try: info = page.evaluate('JSON.parse(localStorage.getItem("userInfo") || "{}")')
                    except Exception: info = {}
                    if info.get('flag') and info.get('token'):
                        state = {'token':info['token'], 'cookies':context.cookies([BASE])}
                        # 验证会话确实可用再保存，不把账号或密码写进文件。
                        Client(state).reader()
                        private_write(HOME/'session.json', state)
                        return {'logged_in':True}
                page.wait_for_timeout(800)
            raise LibraryError('登录未完成或认证超时。')
        finally: browser.close()

class Client:
    def __init__(self, state=None): self.state=state or {}
    def request(self, path, *, method='GET', query=None, body=None):
        from urllib.parse import urlencode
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
        from urllib.request import build_opener, HTTPRedirectHandler
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs): return None
        try:
            with build_opener(NoRedirect).open(req,timeout=20) as response: result=json.load(response)
        except (OSError, ValueError, HTTPError, URLError) as exc:
            raise LibraryError(f'{method} 请求失败（{type(exc).__name__}）；写操作不自动重试。') from None
        if not isinstance(result,dict) or result.get('code')!=200:
            code=result.get('code') if isinstance(result,dict) else 'unknown'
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

    def submit(self, reader, address, item):
        body={'readerId':reader['readerId'],'library':'044006','readerCardNo':reader['cardNo'],'addressId':address['addressId'],'data':[{'cartId':item['cartId'],'recordId':item['recordId'],'name':item['title']}]}
        return self.request('/mine/order/submit',method='POST',body=body)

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

def borrow(client, keyword, record_id=None, execute=False, state_dir=HOME):
    # 显式书目ID可从搜索结果取得；再从详情读取书名及ISBN，避免误借同名书。
    book=client.detail(record_id)['bookInfo'] if record_id is not None else select_book(client.search(keyword),keyword)
    summary={'title':book['title'],'isbn':book['isbn'],'recordId':book['recordId']}
    if not execute: return {'mode':'preview','book':summary,'submitted':False}
    reader=client.reader(); address=select_address(client.addresses())
    previous_orders = {order['billNo'] for order in client.recent_orders()}
    # 持久化防重复；提交前独占创建。任何不确定结果均保留记录，不自动再次提交。
    import hashlib
    key=hashlib.sha256(f"{reader['readerId']}:{book['recordId']}".encode()).hexdigest()
    journal=state_dir/'orders'/f'{key}.json'; journal.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    try:
        fd=os.open(journal,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError: raise LibraryError('已有该图书提交记录或未确认请求，请在官方订单中核实，避免重复借阅。') from None
    with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump({'status':'pending','book':summary},f,ensure_ascii=False)
    try:
        items=[r for r in client.cart() if str(r['recordId'])==str(book['recordId'])]
        if not items:
            client.add(book)
            items=[r for r in client.cart() if str(r['recordId'])==str(book['recordId'])]
        if len(items)!=1 or items[0].get('status') in (0,'0'):
            raise LibraryError('书车中没有唯一可选图书，停止提交。')
        result=client.submit(reader,address,items[0])
        if not isinstance(result,dict): raise LibraryError('订单返回格式异常，请核实官网订单。')
        outcome=result.get('result'); success=result.get('successList') or []
        confirmed = False
        if outcome == 'success' and len(success) == 1:
            # 提交回执只显示成功书目，需从官网订单列表找到新增的同版本订单，避免把旧订单当成本次结果。
            matches = [
                order for order in client.recent_orders()
                if order['billNo'] not in previous_orders and any(
                    item['title'] == book['title'] and item['isbn'].split('#')[0] == book['isbn'].split('#')[0]
                    for item in order['orderItemInfos']
                )
            ]
            confirmed = len(matches) == 1
        private_write(journal,{'status':'confirmed' if confirmed else 'needs_review','book':summary,'result':outcome})
        return {'book':summary,'submitted':confirmed,'result':outcome,'message':result.get('message'),'failList':result.get('failList',[])}
    except Exception:
        # 不删除 pending：网络超时也可能已受理。
        raise

def main(argv=None):
    parser=argparse.ArgumentParser(description='AI 南图预借工具')
    sub=parser.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('search'); s.add_argument('keyword'); s.add_argument('--page',type=int,default=1)
    d=sub.add_parser('detail'); d.add_argument('record_id',type=int)
    sub.add_parser('login').add_argument('--keychain', action='store_true', help='从 macOS MyAPIKey 读取南图登录凭据')
    sub.add_parser('check-login')
    b=sub.add_parser('borrow'); b.add_argument('keyword',nargs='?',default=''); b.add_argument('--record-id',type=int); b.add_argument('--submit',action='store_true',help='真实提交借阅订单；须获得用户明确授权')
    args=parser.parse_args(argv)
    try:
        if args.cmd=='login': result=login(args.keychain)
        elif args.cmd=='search': result=Client().search(args.keyword,args.page)
        elif args.cmd=='detail': result=Client().detail(args.record_id)
        elif args.cmd=='check-login': Client(read_state()).reader(); result={'logged_in':True}
        else:
            if not args.keyword and args.record_id is None: raise LibraryError('必须提供书名、ISBN或书目ID。')
            result=borrow(Client(read_state()) if args.submit else Client(),args.keyword,args.record_id,args.submit)
        print(json.dumps(result,ensure_ascii=False,indent=2)); return 0
    except (LibraryError,KeyError,TypeError,ValueError,OSError) as e:
        print(json.dumps({'error':str(e) if isinstance(e,LibraryError) else '响应格式或本地状态异常；请核实平台状态。'},ensure_ascii=False),file=sys.stderr); return 1

if __name__=='__main__': sys.exit(main())
