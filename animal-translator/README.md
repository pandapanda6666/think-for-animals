# 非人動物翻譯機

依研究推測貓、狗、雞可能的意思，也能用聲音或動畫對牠們表達。目前沒有技術能逐字翻譯。

- `web/`：網頁。運算伺服器的網址在 `web/config.js` 設定。
- `app/`：運算伺服器（Python 3.12、FastAPI、PyTorch），在自己的電腦執行，預設只聽 127.0.0.1。
- `data/signals.json`：每種訊號的意思、證據強度與出處。
- `說明.txt`：用法、測試結果、限制，以及以後放上網的步驟。

`index.html` 是官網上的介紹頁。運算伺服器沒有對外開放，所以直接打開官網上的 `web/` 不能分析。

## 這裡沒有的檔案

模型（`models/`）、紀錄與通行碼（`records/`）都不放進來，所以只下載這裡的檔案還不能分析聲音。

1. 建立 `models` 資料夾，執行 `python app/get_encoder.py models`，從電腦裡已有的 Whisper-tiny 取出編碼器。
2. 準備有授權的叫聲資料，執行 `python app/train.py 樣本資料夾 --save` 訓練分類。
