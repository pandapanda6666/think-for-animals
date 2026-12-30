# 從既有快取(只讀)抽出編碼器權重
import glob,os,sys,json,numpy as np
from safetensors import safe_open
from safetensors.torch import save_file
p=glob.glob(os.path.expanduser('~/.cache/huggingface/hub/models--openai--whisper-tiny/snapshots/*'))[0]
o=sys.argv[1]
with safe_open(p+'/model.safetensors','pt') as f:
    d={k.replace('model.encoder.',''):f.get_tensor(k).float() for k in f.keys() if k.startswith('model.encoder.')}
save_file(d,o+'/whisper_tiny_encoder.safetensors'); print(len(d))
j=json.load(open(p+'/preprocessor_config.json')); m=np.array(j['mel_filters'],np.float32); m=m if m.shape[0]==201 else m.T
np.savez(o+'/mel_filters.npz',f=m); print(m.shape)
