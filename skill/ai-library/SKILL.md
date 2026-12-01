---
name: ai-library
description: 在深圳公共图书馆查纸质书、从南山图书馆预借快递到家、预借到网点自取，以及查询或取消预借。用户提到深圳图书馆、图书馆之城、南图预借或指定深圳取书点时使用。
---

调用此 Skill 的 `scripts/ai-library`，本机安装后通常是 `"$HOME/.agents/skills/ai-library/scripts/ai-library"`。CLI 负责访问图书馆、校验取书点、提交和回查结果。复用它的输出，无需自己请求接口或读取会话文件。

- 查书用 `find '书名、作者或 ISBN'`。`cityCatalog` 用于自取，`nanshanDeliveryCatalog` 用于配送。书目命中只是目录记录。需要翻页时加 `--page`。
- 配送用 `borrow --record-id 编号` 预览，多个编号可合单。用户已经明确要求借这批书且配送时，加入 `--submit`，以逐册核对后的结果为准。
- 自取用 `pickup-preview 书目编号 --point '点位名称或编号'`。用户已经明确要求预借且取书点明确时，用 `pickup-submit 书目编号 --point '点位名称或编号'`。
- 查订单用 `orders`；指定自取订单时加 `--pickup`。用户明确要求取消且找到唯一订单时，用 `pickup-cancel 书目编号`。
- 书名撞名时优先用用户给出的作者、ISBN 或版本缩小范围。结果仍有不同作品、版本差异明显或取书方式不明确时再询问。用户只要求查书、比较版本或预览时，停在查询结果。
- 会话失效时，配送先试 `login --reuse`，自取先试 `login --pickup --reuse`。恢复时可能短暂打开官方页面。官网要求重新认证时，去掉 `--reuse` 打开官方页面，验证码由用户本人完成。首次登录缺浏览器时运行 `scripts/setup.sh`。
- 用户需要保存账号密码时，让用户在本机终端运行 `scripts/credentials.command`，以隐藏输入保存到 MyAPIKey。只有用户要求自动填写时才用 `login --keychain`（自取另加 `--pickup`）。禁止读取或展示钥匙串和会话原文。提交结果不明确时，用 `orders` 核对，再决定是否需要人工处理。
