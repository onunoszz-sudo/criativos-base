"""Confere se uma imagem/quadro tem 'cara de celular' (spec 036, RF-04).
Uso: python -I look_celular.py img1.jpg [img2 ...]   (aceita .mp4: usa o quadro em 3 s)
Limites tirados das 10 referencias do usuario (2026-11-26) contra os nossos v2 da spec 035."""
import sys, subprocess, tempfile, os
import numpy as np
from PIL import Image
from scipy import ndimage

SAT_MAX = 55      # refs do usuario: 27-53 (noite em Dallas 58) | nossos 035: 57-69
QUENTE_MAX = 20   # vermelho-azul; refs: 0-19 | nossos 035: 17-26 (golden hour)
ESTOURO_MIN = 1.0 # so aviso: refs de carro 3-5% (janela estourada), varanda 0,1-0,4%

def carregar(p):
    if p.lower().endswith(('.mp4', '.mov')):
        t = os.path.join(tempfile.gettempdir(), 'look_q.png')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '3', '-i', p, '-frames:v', '1', t], check=True)
        p = t
    return Image.open(p).convert('RGB').resize((540, 960))

ok_geral = True
for p in sys.argv[1:]:
    im = carregar(p); a = np.asarray(im).astype(float); g = a.mean(2)
    sat = np.asarray(im.convert('HSV'))[..., 1].mean()
    quente = a[..., 0].mean() - a[..., 2].mean()
    estouro = (g >= 245).mean() * 100
    falhas = []
    if sat > SAT_MAX: falhas.append(f'saturacao {sat:.0f}>{SAT_MAX}')
    if quente > QUENTE_MAX: falhas.append(f'quente {quente:.0f}>{QUENTE_MAX} (golden hour/grade)')
    aviso = f' (aviso: luz perfeita, {estouro:.1f}% estourado)' if estouro < ESTOURO_MIN else ''
    ok_geral &= not falhas
    print(f"{'OK ' if not falhas else 'REFAZER'} {os.path.basename(p)}: sat {sat:.0f} quente {quente:.0f} estouro {estouro:.1f}%  {'; '.join(falhas)}{aviso}")
print('\nConferir tambem no olho: fundo nitido (sem bokeh), pele com textura, angulo de celular.')
sys.exit(0 if ok_geral else 1)
