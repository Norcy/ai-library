# AI 开发交接（2026-11-30）

## 目标与验收
用户只想让 AI 按书名自动找书、预借并返回真实结果；优先减少用户配置，不做续借、提醒、UI 等无关功能。期望最终只需提供读者账户并完成必要的官方身份验证。不要把密码、验证码、OAuth token 或个人地址上传 GitHub；登录应走官方页面。验证码若出现必须由本人完成。用户授权实际借指定书后才提交真实订单。

**当前不是可验收的成品。** 南图快递预借仅完成搜索/详情联网验证；登录、书车、真实订单仍未端到端验证。深圳全市预借尚未实现。不能把书目存在当作可借库存，也不能把 HTTP 200 当作订单成功。

## 当前实现
- `library.py`：Python CLI（search/detail/login/check-login/borrow）。登录使用 Playwright，读取南图正常 OAuth 会话；请求用标准库。borrow 默认预览，--submit 才写入；单书、默认地址、书车去重、本地提交日志防止不确定时重复下单。
- README.md 有运行指令；AGENTS.md 有 AI 执行要求。
- `python -m unittest discover -s tests -v`：13 项本地模拟测试通过，不验证线上订单。
- 暂不额外开发 MCP server：CLI 已足够供具备终端的 AI 调用；先打通真实借书再决定封装。

## 已取得的南图真实接口
域名 https://yjk.nslib.cn:8988 ，请求前缀 /api；前端使用 access_token 请求头。网站内部业务接口，无已知官方第三方授权文档；上线前确认允许个人自动化调用。

| 接口（不含 /api） | 方法/参数 | 证据或结果 |
|---|---|---|
| /homePage/book/opac/1/10 | GET detailPage=true&keyWord=三体 或 isbn=9787559530820 | 实测 HTTP/业务 200，分别 9 条、1 条 |
| /homePage/book/bookDetails/bibliosm/4876742 | GET | 实测返回 bookInfo |
| /homePage/login/code | POST {code, redirectUri} | OAuth 交换 access_token，源码确认 |
| /mine/reader/Info | GET | 未登录实测 HTTP 200、业务 501；真实认证未验证 |
| /mine/reader/address | GET | 同上 |
| /cart/shoppingCart/get/1/5 | GET，分页 | 源码确认 |
| /cart/shoppingCart/add | POST {isbn,recordId} | 源码确认 |
| /mine/order/submit | POST {readerId,library:"044006",readerCardNo,addressId,data:[{cartId,recordId,name}]} | 结算源码确认；结果含 result/successList/failList；未实际提交 |
| /mine/order/itemList | GET | 源码确认；未登录实测 HTTP 200、业务 501；查询参数尚未核实 |

公开前端证据（文件名可能随部署变化）：[请求/OAuth](https://yjk.nslib.cn:8988/assets/request-CQ4x7pFg.js)、[登录](https://yjk.nslib.cn:8988/assets/LoginTransfer-CZxjMicj.js)、[书目](https://yjk.nslib.cn:8988/assets/books-B0Rw3QOh.js)、[书车](https://yjk.nslib.cn:8988/assets/cart-CK6h35GK.js)、[结算](https://yjk.nslib.cn:8988/assets/BookCartStep2-DUCHKsXm.js)、[订单](https://yjk.nslib.cn:8988/assets/order-Te36PbF6.js)。

OAuth：https://www.szlib.org.cn/auth/oauth/authorize?client_id=nsapi&grant_type=authorization_code&scope=app&redirect_uri=https%3A%2F%2Fyjk.nslib.cn%3A8988%2FreserveLogin&response_type=code 。前端 localStorage userInfo 含 flag/token；实际登录后检查读者接口，再保存会话。此前 Firecrawl 访问统一认证超时；不是密码错误，也不能断言官网故障。

## 深圳全市路径（未打通）
- 开源馆藏检索：[mcp_library_search](https://github.com/cnderrick/mcp_library_search)，深圳适配器使用 GET https://www.szlib.org.cn/api/opacservice/getQueryResult （v_value、v_index=all、pageNum、v_page、client_id=t1）和 /api/opacservice/getBookDetail。仅源码确认；当前网络连接失败；不支持预借写入。
- https://www.szlib.org.cn/opac/ 、https://szln.szlib.org.cn/ ：访问失败/超时。全市预借接口未知。
- https://wx.szftlib.org.cn/ ：实测 HTTP 200，出现通用读者证号、密码、验证码登录页，候选全市入口。登录后能否跨馆预借仍需验证，不假设覆盖全市。
- https://www.szgmlib.com.cn/ ：实测 HTTP 403，境外 IP 限制。
- 官方 AI 布小智存在预借服务，但未发现第三方调用接口，不作为现阶段主路径。

## 下一位 AI 按此顺序执行
1. 在能访问深圳图书馆域名的合法网络环境中重跑只读搜索、详情和 OAuth 登录入口，先解决网络问题，再要求用户登录；不要绕过验证码或访问限制。
2. 优先南图走一次正常登录，验证会话和 reader/address/cart 返回结构及默认地址、配送费。确认账户实际拥有预借资格。若用户需要全市馆藏，优先验证福田网页版登录后业务能力，或深圳统一平台，记录真实 XHR 请求，不猜接口。
3. 用用户明确选定的一本可借书做一次真实下单；不要用随机测试书。检查书车可选状态、费用、提交业务结果，并通过官网订单列表核对记录和状态。当前 CLI 仅根据提交响应判断成功，**需新增订单列表独立核对**。查询失败/超时不重试写请求，先人工核对订单。
4. 补齐真实响应 fixture（脱敏）、认证失效、不可借、订单结果不一致等测试；验证成功后才称为可用。确保用户只做确实必须的登录/验证动作。
5. 若要实现全市，另建 provider 或替换当前南图适配器；南图快递不是全市取书点预借。保留明确覆盖范围。

## 仓库交付
远程仓库为 Norcy/ai-library；原本地提交 cf0e674 与 49328a0。不要将状态目录、凭证或个人数据纳入版本控制。
