"""把官方 CLIP 權重(只載入權重,不執行檔案內容)轉成精簡的看圖模型,並先算好文字表示。
用法: python app/get_clip.py <下載資料夾> <輸出資料夾>。提示詞在 data/clip_prompts.json。"""
import json, os, sys
from pathlib import Path
os.environ['HF_HUB_OFFLINE'] = '1'
import numpy as np, torch
from safetensors.torch import save_file
src, out = Path(sys.argv[1]), Path(sys.argv[2])
P = json.loads((Path(__file__).resolve().parent.parent / 'data' / 'clip_prompts.json').read_text(encoding='utf8'))
sd = torch.load(src / 'pytorch_model.bin', map_location='cpu', weights_only=True)
v = {k.replace('vision_model.', ''): t.half().contiguous().clone() for k, t in sd.items() if k.startswith(('vision_model.', 'visual_projection.')) and 'position_ids' not in k}
save_file(v, str(out / 'vision.safetensors'))
from transformers import CLIPConfig, CLIPModel, CLIPTokenizerFast
m = CLIPModel(CLIPConfig.from_pretrained(src)); print(m.load_state_dict({k: t for k, t in sd.items() if 'position_ids' not in k}, strict=False)); m.eval()
tok = CLIPTokenizerFast.from_pretrained(src); O = {}
with torch.inference_mode():
    for g, opts in P.items():
        names = list(opts)
        E = []
        for n in names:
            i = tok(opts[n], padding=True, return_tensors='pt'); e = m.text_projection(m.text_model(**i).pooler_output)
            e = e / e.norm(dim=-1, keepdim=True); e = e.mean(0); E.append((e / e.norm()).numpy())
        O[g] = np.array(E, np.float32); O[g + '|names'] = np.array(names)
np.savez(out / 'clip_text.npz', **O); print(len(v), len(O) // 2, '組提示詞')
if len(sys.argv) > 3:                      # 和官方實作對照
    sys.path.insert(0, str(Path(__file__).parent)); import nets, cv2
    from transformers import CLIPImageProcessor
    from PIL import Image
    im = Image.open(sys.argv[3]).convert('RGB')
    with torch.inference_mode():
        x = CLIPImageProcessor.from_pretrained(src)(im, return_tensors='pt').pixel_values
        a = m.visual_projection(m.vision_model(x).pooler_output)[0]; a = (a / a.norm()).numpy()
    print('與官方相似度', float(a @ nets.clip()(np.asarray(im)[..., ::-1])))
