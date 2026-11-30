# AI Library

## 图书馆之城网点自取

使用 `python3 library.py pickup-search '书名或 ISBN'` 查深圳纸本目录，必要时加 `--page 2`。用返回的 `recordId` 查馆藏和取书点。

```sh
python3 library.py login --pickup
python3 library.py pickup-preview 书目编号
python3 library.py pickup-preview 书目编号 --point 取书点编号
```

登录依赖 Playwright 和 Chromium。已登录且会话仍有效，可以直接预览。预览分别显示可外借馆藏和官网为该版本提供的取书点。指定取书点后会校验它是否仍在可选名单中，停在正式预借前。
