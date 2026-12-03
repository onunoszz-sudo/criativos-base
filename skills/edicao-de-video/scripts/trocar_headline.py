"""Troca a headline queimada no pré-hook de um vídeo pronto por outra (teste de headline sem regerar nada).
Apaga a antiga com removelogo (máscara dos pixels brancos fixos em vários quadros, dilatada; a versão com desfoque
deixava contorno cinza) e põe a nova, centrada na mesma altura. O áudio não é tocado.
titulo.png = PNG com alfa, 720x1280 ou 1080x1920 (proporção 9:16), só com o texto novo no lugar em que ele deve ficar.
Uso: python trocar_headline.py base.mp4 titulo.png x0 y0 x1 y1 fim saida.mp4
     (x0 y0 x1 y1 = caixa da headline velha em 720x1280; fim = segundo em que a headline some)"""
import subprocess, sys
from pathlib import Path
from PIL import Image
base, T, x0, y0, x1, y1, fim, saida = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:7]), float(sys.argv[7]), sys.argv[8]
im = Image.open(T).resize((720, 1280), Image.LANCZOS); bb = im.getbbox()  # caixa do texto novo
im = im.crop(bb); png = Path(saida).with_suffix('.hl.png'); im.save(png)
pad = 14; X0, Y0, W, H = max(0, x0 - pad) // 2 * 2, max(0, y0 - pad) // 2 * 2, ((x1 - x0) + 2 * pad) // 2 * 2, ((y1 - y0) + 2 * pad) // 2 * 2
# máscara = pixels brancos constantes da headline velha (vários quadros), dilatada para pegar o contorno preto
import numpy as np
from PIL import ImageFilter
acc = None
for t in (0.3, 1.0, 1.8, 2.6, max(0.4, fim - 0.6)):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(t), '-i', base, '-frames:v', '1', '-vf', f'scale=720:1280,crop={W}:{H}:{X0}:{Y0},format=gray',
                          '-f', 'rawvideo', '-'], capture_output=True).stdout
    m = np.frombuffer(raw, np.uint8).reshape(H, W) > 235
    acc = m if acc is None else (acc & m)
mk = Image.fromarray((acc * 255).astype('uint8')).filter(ImageFilter.MaxFilter(23))
full = Image.new('L', (720, 1280), 0); full.paste(mk.point(lambda v: 255 if v > 0 else 0), (X0, Y0))
mpng = Path(saida).with_suffix('.mask.png'); full.save(mpng)
cy = (y0 + y1) / 2; ny = int(cy - im.height / 2); nx = (720 - im.width) // 2
fc = (f"[0:v]scale=720:1280,format=yuv420p,split[a][b];[b]trim=0:{fim + 0.1},removelogo='{mpng.as_posix().replace(':', chr(92) + ':')}'[bl];"
      f"[a][bl]overlay=0:0:eof_action=pass:enable='between(t,0,{fim})'[c];[c][1:v]overlay={nx}:{ny}:enable='between(t,0,{fim})'[v]")
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', base, '-loop', '1', '-i', str(png), '-filter_complex', fc, '-map', '[v]', '-map', '0:a',
                '-shortest', '-c:v', 'libx264', '-crf', '16', '-preset', 'fast', '-pix_fmt', 'yuv420p', '-c:a', 'copy', saida], check=True)
print('pronto:', saida)
