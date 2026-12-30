# 非人動物翻譯機

依研究推測貓、狗、雞可能的意思，也能判讀幾種動物園動物的叫聲，並從標記過的錄影學新的物種。只播放同種動物真的叫過的聲音。目前沒有技術能逐字翻譯。

- `web/`：網頁。運算伺服器的網址在 `web/config.js` 設定。
- `app/`：運算伺服器（Python 3.12、FastAPI、PyTorch），在自己的電腦執行，預設只聽 127.0.0.1。
- `data/signals.json`：每種訊號的意思、證據強度與出處。
- `說明.txt`：用法、測試結果、限制，以及以後放上網的步驟。

`index.html` 是官網上的介紹頁。官網上的 `web/` 會經由登入伺服器（`login-server/animal-proxy.js`）連到製作者的電腦，目前只有管理員登入後能用。

## 這裡沒有的檔案

模型（`models/`）、紀錄與通行碼（`records/`）都不放進來，所以只下載這裡的檔案還不能分析聲音。

1. 聽聲音：從 [MIT/ast-finetuned-audioset-10-10-0.4593](https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593) 下載模型，放進 `models/ast/`。
2. 看照片：下載 [openai/clip-vit-base-patch32](https://huggingface.co/openai/clip-vit-base-patch32)，用 `app/get_clip.py` 轉成 `models/clip/` 裡的檔案。
3. 分類：準備有授權的叫聲資料，先用 `app/nets.py` 的 AST 取出特徵，再執行 `python app/train2.py 特徵檔 標籤檔 --save`。

`app/get_encoder.py` 和 `app/train.py` 是第一版的做法，留作對照。

## 測試結果

自動判斷物種，619 段真實錄音（ESC-50）：第一版答對 51%，第二版答對 98%。照片認貓狗，600 張對 599 張。詳細數字、測法與限制在 `說明.txt`，資料與模型的授權在 `來源與授權.txt`。播放叫聲還沒有對真的動物測試過。

動物園動物：倭黑猩猩在沒聽過的動物園猜對約 75%（亂猜 50%）。山羊、馬、普氏野馬、野豬、斑馬只在同一批錄音裡考過。豬、牛、綿羊沒有通過，不採用。錄音來源與授權在 `來源與授權.txt`。
