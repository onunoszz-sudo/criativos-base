"""Folhas extras para o robô revisor (spec 053): hook a 6 fps, vídeo a 1 fps em partes, virada hook→fala,
1º quadro de cada bloco e LUFS do ambiente por bloco.
Uso: python folhas_robo.py <video.mp4> --hook 6.0 [--partes takes/v/partes.json]
Saída: <pasta>/_rev_<nome>/robo_*.jpg e robo_blocos.json
"""
import argparse, json, re, subprocess, sys
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')


def ff(*a):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *a], check=False)


def lufs(src, ss, t):
    e = subprocess.run(['ffmpeg', '-hide_banner', '-ss', str(ss), '-t', str(t), '-i', str(src), '-af', 'ebur128',
                        '-f', 'null', '-'], capture_output=True, text=True, errors='replace').stderr
    m = re.findall(r'^\s+I:\s+(-?[\d.]+) LUFS', e, re.M)
    return float(m[-1]) if m else None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('--hook', type=float, default=6.0)
    a = ap.parse_args()
    v = Path(a.video).resolve(); p = v.parent / f'_rev_{v.stem}'; p.mkdir(exist_ok=True)
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(v)],
                               capture_output=True, text=True).stdout)
    n = int(a.hook * 6); rows = (n + 11) // 12
    ff('-t', str(a.hook), '-i', str(v), '-vf', f'fps=6,scale=150:-1,tile=12x{rows}', '-frames:v', '1',
       str(p / 'robo_hook6fps.jpg'))
    ff('-ss', str(max(0, a.hook - 1.0)), '-t', '2.0', '-i', str(v), '-vf', 'fps=8,scale=150:-1,tile=8x2', '-frames:v', '1',
       str(p / 'robo_virada.jpg'))
    i = 0; t = a.hook
    while t < dur:
        ff('-ss', str(t), '-t', '30', '-i', str(v), '-vf', 'fps=1,scale=160:-1,tile=10x3', '-frames:v', '1',
           str(p / f'robo_1fps_{i}.jpg'))
        t += 30; i += 1
    # blocos: usa as palavras/tempos do relatorio.json (pausas entre frases) como aproximação das emendas
    rel = p / 'relatorio.json'; blocos = []
    if rel.exists():
        R = json.load(open(rel, encoding='utf-8'))
        janelas = R.get('voz', {}).get('janelas', [])
        for t0, hz in janelas:
            blocos.append({'t': t0, 'hz': hz, 'amb_lufs': None})
    # ambiente por janela de 10 s (stem no_vocals do revisar, se existir)
    nov = p / 'dm' / 'htdemucs' / 'trecho' / 'no_vocals.wav'
    if nov.exists():
        d2 = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0',
                                   str(nov)], capture_output=True, text=True).stdout)
        amb = [(round(s), lufs(nov, s, 10)) for s in range(0, int(d2) - 3, 10)]
        json.dump({'blocos_hz': blocos, 'ambiente_10s': amb}, open(p / 'robo_blocos.json', 'w', encoding='utf-8'), indent=1)
        print('ambiente por 10 s (LUFS do fundo, sem voz):', amb)
    print('folhas:', sorted(x.name for x in p.glob('robo_*.jpg')))


if __name__ == '__main__':
    main()
