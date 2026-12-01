# AI Library 开发说明

- 以 [Skill](skill/ai-library/SKILL.md) 为操作入口。真实预借前须有用户明确授权，配送前确认费用。使用官网保存的收货地址。
- 密码可在图书馆官网或本机受保护的输入窗口输入，验证码由用户在官网完成。会话与读者资料不得写进日志、示例或 Git。
- 提交结果不明时先查官网订单，避免重复提交。
- 离线测试运行 `PYTHONPATH=skill/ai-library/scripts python3 -m unittest discover -s tests -v`。
