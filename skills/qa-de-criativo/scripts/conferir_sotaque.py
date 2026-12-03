"""Trava de sotaque: classifica o sotaque do inglês de cada take (SpeechBrain CommonAccent ECAPA, 16 sotaques)
e reprova o que não for americano.

Uso:
  python conferir_sotaque.py <arquivo.mp4|pasta> [...] [--limiar 0.15]
Saída por take: rótulo, P(americano) = P(us) + P(canada), os 3 sotaques mais prováveis e OK/REPROVADO.
Um take passa quando o sotaque mais provável é us ou canada e P(americano) >= limiar (0,15).
Calibrado em 2026-11-25 com 18 takes do Zack 2 julgados de ouvido pelo usuário: irlandeses deram 0,11-0,13 com
top australia/england/wales; americanos deram 0,17-0,18 com top us (acerto 18/18).
O modelo fica em ferramentas/modelos/accent_ecapa (nao versionado) (baixado do Hugging Face na primeira vez).
"""
import argparse, subprocess, sys, warnings
from pathlib import Path
import numpy as np
warnings.filterwarnings('ignore')
import logging; logging.disable(logging.WARNING)
MODELO = Path(__file__).resolve().parent / 'modelos' / 'accent_ecapa'
AMERICANO = ('us', 'canada')
_clf = None


def classificador():
    global _clf
    if _clf is None:
        from speechbrain.inference.classifiers import EncoderClassifier
        from speechbrain.utils.fetching import LocalStrategy
        _clf = EncoderClassifier.from_hparams(source='Jzuluaga/accent-id-commonaccent_ecapa', savedir=str(MODELO),
                                              local_strategy=LocalStrategy.COPY)
    return _clf


def audio(arq):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(arq), '-af', 'highpass=f=100', '-f', 's16le', '-ac', '1',
                          '-ar', '16000', '-'], capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def sotaque(arq):
    import torch
    c = classificador()
    x = torch.from_numpy(audio(arq)).unsqueeze(0)
    out = c.classify_batch(x)
    p = torch.softmax(out[0], dim=-1).squeeze().numpy() if out[0].dim() > 1 else torch.softmax(out[0], -1).numpy()
    labs = c.hparams.label_encoder.ind2lab
    rank = sorted(((float(p[i]), labs[i]) for i in range(len(p))), reverse=True)
    am = sum(v for v, l in rank if l in AMERICANO)
    return am, rank[:3]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('alvos', nargs='+'); ap.add_argument('--limiar', type=float, default=0.15)
    a = ap.parse_args()
    arqs = []
    for t in a.alvos:
        t = Path(t)
        arqs += sorted(t.glob('*.mp4')) if t.is_dir() else [t]
    ruins = 0
    for f in arqs:
        am, top = sotaque(f)
        ok = am >= a.limiar and top[0][1] in AMERICANO
        ruins += not ok
        print(f"{f.name:28s} americano={am:.2f}  " + '  '.join(f"{l}={v:.2f}" for v, l in top)
              + ('  OK' if ok else '  REPROVADO'), flush=True)
    sys.exit(1 if ruins else 0)


if __name__ == '__main__':
    main()
