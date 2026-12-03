"""Baixa o ruído de carro dos takes quando ele está alto demais (fundo do vídeo final −23 em vez de −26,5).
Separa voz e ambiente com demucs e remixa o ambiente a no máximo VOZ − DIF LU. A voz não é alterada (sem pitch).
Uso: python rebaixar_ambiente.py <saida_dir> raw2/a.mp4 raw2/b.mp4 ...
"""
import re, subprocess, sys
from pathlib import Path
DIF = 12.0
out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
takes = [Path(t) for t in sys.argv[2:]]
tmp = out / '_dm'; tmp.mkdir(exist_ok=True)


def lufs(p):
    e = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(p), '-af', 'ebur128', '-f', 'null', '-'],
                       capture_output=True, text=True, errors='replace').stderr
    m = re.findall(r'^\s+I:\s+(-?[\d.]+) LUFS', e, re.M)
    return float(m[-1]) if m else -70.0


wavs = []
for t in takes:
    w = tmp / (t.stem + '.wav')
    if not w.exists():
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(t), '-vn', '-ac', '2', '-ar', '44100', str(w)])
    wavs.append(w)
falta = [w for w in wavs if not (tmp / 'htdemucs' / w.stem / 'vocals.wav').exists()]
if falta:
    subprocess.run([sys.executable, '-m', 'demucs', '--two-stems=vocals', '-n', 'htdemucs', '-o', str(tmp)] +
                   [str(w) for w in falta], capture_output=True)
for t in takes:
    d = tmp / 'htdemucs' / t.stem
    v, n = d / 'vocals.wav', d / 'no_vocals.wav'
    lv, ln = lufs(v), lufs(n)
    g = min(0.0, (lv - DIF) - ln)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(t), '-i', str(v), '-i', str(n), '-filter_complex',
                    f'[2:a]volume={g:.2f}dB[n];[1:a][n]amix=inputs=2:normalize=0,aresample=48000[a]',
                    '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', str(out / t.name)])
    print(f'{t.stem} voz {lv:.1f} carro {ln:.1f} -> ganho carro {g:+.1f} dB', flush=True)
