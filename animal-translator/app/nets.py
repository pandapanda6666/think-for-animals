"""AST(聽)與 CLIP(看)的精簡推論,只用 torch,不需要載入 transformers。第一次用到才載入。"""
import threading
import numpy as np
from audio_in import MODELS, SR

_L = threading.Lock()
_C = {}


def lazy(k, f):
    with _L:
        if k not in _C:
            _C[k] = f()
        return _C[k]


def _block(F, t, x, w, names, heads, eps, act):
    """pre-norm 的 ViT 區塊"""
    n1, q, k, v, o, n2, f1, f2 = names
    d = x.shape[-1]
    lin = lambda n, z: F.linear(z, w[n + '.weight'], w[n + '.bias'])
    ln = lambda n, z: F.layer_norm(z, (d,), w[n + '.weight'], w[n + '.bias'], eps)
    z = ln(n1, x)
    a, b, c = (lin(n, z).view(len(z), heads, d // heads).transpose(0, 1) for n in (q, k, v))
    x = x + lin(o, F.scaled_dot_product_attention(a, b, c).transpose(0, 1).reshape(-1, d))
    return x + lin(f2, act(lin(f1, ln(n2, x))))


class AST:
    """MIT/ast-finetuned-audioset。短聲音只算有聲音的長度,省時間。"""
    P = 'audio_spectrogram_transformer.'

    def __init__(self):
        import json, torch
        from safetensors.torch import load_file
        torch.set_num_threads(2)
        self.t = torch
        self.w = load_file(str(MODELS / 'ast' / 'model.safetensors'))
        self.labels = {int(k): v for k, v in json.loads((MODELS / 'ast' / 'config.json').read_text(encoding='utf8'))['id2label'].items()}

    def __call__(self, x, max_s=5.):
        """回傳 (768 維表示, 527 類機率)"""
        t, w, F, P = self.t, self.w, self.t.nn.functional, self.P
        from torchaudio.compliance import kaldi
        with t.inference_mode():
            a = t.from_numpy(np.asarray(x[:int(max_s * SR)], np.float32).copy())[None]
            m = kaldi.fbank(a, sample_frequency=SR, window_type='hanning', num_mel_bins=128, htk_compat=True, use_energy=False, dither=0., frame_shift=10)
            T = max(96, min(1024, -(-len(m) // 10) * 10 + 6))
            m = F.pad(m, (0, 0, 0, max(0, T - len(m))))[:T]
            m = (m + 4.2677393) / (4.5689974 * 2)
            e = P + 'embeddings.'
            h = F.conv2d(m.T[None, None], w[e + 'patch_embeddings.projection.weight'], w[e + 'patch_embeddings.projection.bias'], stride=10)
            n = h.shape[3]; pos = w[e + 'position_embeddings'][0]
            grid = pos[2:].view(12, 101, 768)[:, :n].reshape(-1, 768)
            h = t.cat([w[e + 'cls_token'][0] + pos[:1], w[e + 'distillation_token'][0] + pos[1:2], h[0].flatten(1).T + grid])
            for i in range(12):
                q = f'{P}encoder.layer.{i}.'
                h = _block(F, t, h, w, [q + s for s in ('layernorm_before', 'attention.attention.query', 'attention.attention.key', 'attention.attention.value',
                                                        'attention.output.dense', 'layernorm_after', 'intermediate.dense', 'output.dense')], 12, 1e-12, F.gelu)
            h = F.layer_norm(h, (768,), w[P + 'layernorm.weight'], w[P + 'layernorm.bias'], 1e-12)
            v = (h[0] + h[1]) / 2
            z = F.linear(F.layer_norm(v, (768,), w['classifier.layernorm.weight'], w['classifier.layernorm.bias'], 1e-12), w['classifier.dense.weight'], w['classifier.dense.bias'])
            return v.numpy(), t.sigmoid(z).numpy()


class CLIP:
    """openai/clip-vit-base-patch32 的看圖部分。文字表示事先算好存在 clip_text.npz。"""

    def __init__(self):
        import torch
        from safetensors.torch import load_file
        torch.set_num_threads(2)
        self.t = torch
        self.w = {k: v.float() for k, v in load_file(str(MODELS / 'clip' / 'vision.safetensors')).items()}
        z = np.load(MODELS / 'clip' / 'clip_text.npz')
        self.text = {k: z[k] for k in z.files}

    def __call__(self, bgr):
        """BGR 圖片 → 長度 1 的 512 維表示"""
        from PIL import Image
        t, w, F = self.t, self.w, self.t.nn.functional
        im = Image.fromarray(bgr[..., ::-1].copy()); s = 224 / min(im.size)
        im = im.resize((max(224, int(im.width * s)), max(224, int(im.height * s))), Image.BICUBIC)
        a, b = (im.width - 224) // 2, (im.height - 224) // 2
        x = np.asarray(im.crop((a, b, a + 224, b + 224)), np.float32) / 255
        x = (x - np.array([.48145466, .4578275, .40821073], np.float32)) / np.array([.26862954, .26130258, .27577711], np.float32)
        with t.inference_mode():
            h = F.conv2d(t.from_numpy(x.transpose(2, 0, 1)[None]), w['embeddings.patch_embedding.weight'], stride=32)[0].flatten(1).T
            h = t.cat([w['embeddings.class_embedding'][None], h]) + w['embeddings.position_embedding.weight']
            ln = lambda n, z: F.layer_norm(z, (768,), w[n + '.weight'], w[n + '.bias'], 1e-5)
            h = ln('pre_layrnorm', h)
            for i in range(12):
                q = f'encoder.layers.{i}.'
                h = _block(F, t, h, w, [q + s for s in ('layer_norm1', 'self_attn.q_proj', 'self_attn.k_proj', 'self_attn.v_proj', 'self_attn.out_proj',
                                                        'layer_norm2', 'mlp.fc1', 'mlp.fc2')], 12, 1e-5, lambda z: z * t.sigmoid(1.702 * z))
            v = ln('post_layernorm', h[0]) @ w['visual_projection.weight'].T
            return (v / v.norm()).numpy()


ast = lambda: lazy('ast', AST)
clip = lambda: lazy('clip', CLIP)
