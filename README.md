# AI Library — 深圳图书馆 AI 借书

**当前版本：南山图书馆快递预借，真实登录和下单尚未端到端验证。**

供 AI Agent 使用的最小 Python CLI。继续开发请先读 [HANDOFF.md](HANDOFF.md)，其中记录真实接口、源码证据、联网测试结果、阻碍和验收步骤。[AGENTS.md](AGENTS.md) 提供 AI 操作约束。

## 安装及使用

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium
python library.py login
python library.py check-login
python library.py search 三体
python library.py borrow --record-id 123
python library.py borrow --record-id 123 --submit
```

123 为示例，替换为实际书目 ID。默认仅预览；获得明确授权并确认配送费用后才使用 --submit。登录通过正常官方 OAuth 页面，验证码由本人完成。会话保存于本机 ~/.shenzhen-library-ai/session.json（可用 LIBRARY_STATE_DIR 自定义），不得上传仓库。使用现有默认收货地址。提交异常时不自动重试，需核对官网订单。

## 测试

```bash
python -m unittest discover -s tests -v
```

13 项本地模拟测试已通过。南图关键词、ISBN 检索及书目详情已联网测试成功；真实登录、书车、预借订单仍待验证。深圳全市预借不在当前版本覆盖范围。内部业务接口并非官方公开第三方 API，使用前应确认允许个人自动化调用。

详细接口与后续开发任务见 [交接文档](HANDOFF.md)。
