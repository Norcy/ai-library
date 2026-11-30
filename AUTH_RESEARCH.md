# 纯 API 登录可行性补充（2026-11-30）

目标：只配置一次账号信息，后续 AI 无需浏览器即可借书。当前尚未证明完全自动认证可行。

## 已核实
- 南图客户端采用 OAuth authorization_code：浏览器跳转深圳图书馆统一认证，回调后 POST /api/homePage/login/code（code、redirectUri），获得 access_token；后续查询和预借均走 API。已观察的南图前端无 refresh_token 使用或自动刷新逻辑，不能假定存在。
- 深圳统一认证 https://www.szlib.org.cn/auth/userLogin 多次从当前网络访问失败/超时，无法读取登录页面及其真实请求。不能凭空填写认证 POST 地址、grant_type=password 或 token 刷新接口。
- 福田网页版 https://wx.szftlib.org.cn/ 可达。实际读取 https://wx.szftlib.org.cn/resource/js/wx_login.js?i=0.1 ：前端要求账号、密码、四位图形验证码，点击登录的当前脚本直接显示“登录信息有误.”并 return，未发送认证请求。因此降级为不可依赖的候选入口，不能认为其可登录或支持全市预借。不要尝试绕过验证码。
- 另一个开源项目 https://github.com/66Leo66/SZLib-OPAC 的四个 Dart 文件已读取：main、search、search_results、book_details。只实现书目检索、详情及借阅状态展示，借书按钮代码被注释，没有直接认证/预借实现。
- https://51js.szlib.com/cloudils/login 是苏州图书馆（网站页脚明确标注），不是深圳入口，排除。
- 2026-10 南山馆公告深圳图书馆之城统一服务平台接口升级：https://www.nslib.cn/information/176055 。

## 下一步（优先级）
1. 在可正常访问深圳官网的合法网络中打开统一认证 OAuth 流程，观察普通登录的表单、请求方法、必要动态参数，以及服务端返回授权码的方式；确认是否强制验证码、是否存在官方允许的令牌续期方式。
2. 如无强制交互且允许直接调用认证接口，封装 HTTP 会话登录：保留服务端 cookie、CSRF/授权流程，凭证从本地安全存储取得；禁止记录密码。若服务端要求交互验证则回退到官方浏览器登录。
3. 现有可行的折中方式：首次官方登录，保存本地会话；借阅时先验证 token，仍有效就全程 API，不启动浏览器；失效则要求重新认证。不要承诺令牌永久有效。
4. 纯 HTTP 登录、续期、真实借书仍未实测。获得真实账号之前应先解决网络可达性和普通认证请求可观察性；随后按 HANDOFF.md 进行一次经用户授权的真实预借并核对订单。