"""Refaz o áudio de um vídeo com trecho trocado (trocar_trecho.py) deixando a música/ambiente CONTÍNUOS.

O trocar_trecho --cama-original estica a música do trecho antigo para caber no take novo; com takes bem mais
longos que o trecho (x1,2-1,5) o ritmo quebra e a música parece "parar" no take. Aqui:
  - Demucs (htdemucs, 2 stems) no áudio do ORIGINAL inteiro: voz_orig + cama_orig;
  - voz: voz_orig[0:ini] + voz do take novo (Demucs) [0:dur_novo] + voz_orig[fim:];
  - cama: cama_orig contínua do início ao fim, sem corte nem esticamento (o vídeo fica dur_novo-(fim-ini) mais
    longo; o fim da cama é completado repetindo o final com crossfade);
  - fora do trecho, voz_orig + cama_orig reconstroem o áudio original.
Troca só a faixa de áudio do vídeo já montado (a imagem fica igual).

Uso: python cama_continua.py original.mp4 montado.mp4 take.mp4 ini fim dur_novo saida.mp4
"""
import subprocess, sys, tempfile
from pathlib import Path
import numpy as np

SR = 44100


def wav(src, dst, ss=None, to=None):
    cmd = ['ffmpeg', '-v', 'error', '-y'] + (['-ss', str(ss)] if ss is not None else []) + \
          (['-to', str(to)] if to is not None else []) + ['-i', str(src), '-vn', '-ac', '2', '-ar', str(SR), str(dst)]
    subprocess.run(cmd, check=True)


def ler(p):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(p), '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def separar(w, nome, src):
    subprocess.run([sys.executable, '-m', 'demucs', '--two-stems=vocals', '-n', 'htdemucs', '-o', str(w / 'sep'), str(src)],
                   check=True, capture_output=True)
    d = w / 'sep' / 'htdemucs' / nome
    return ler(d / 'vocals.wav'), ler(d / 'no_vocals.wav')


def rms(x):
    return float(np.sqrt(np.mean(x ** 2)) + 1e-9)


def fade(n):
    return np.linspace(0, 1, n, dtype=np.float32)[:, None]


def main():
    orig, montado, take, ini, fim, dur, saida = sys.argv[1:8]
    ini, fim, dur = float(ini), float(fim), float(dur)
    w = Path(tempfile.mkdtemp())
    __import__('atexit').register(__import__('shutil').rmtree, w, True)  # não deixar lixo no Temp (01/12: 27 GB acumulados)
    wav(orig, w / 'orig.wav'); wav(take, w / 'take.wav', 0, dur)
    vo, co = separar(w, 'orig', w / 'orig.wav')
    vt, _ = separar(w, 'take', w / 'take.wav')
    a, b = int(ini * SR), int(fim * SR)
    # volume da voz nova = volume da voz antiga no trecho (só as partes com fala)
    def fala(x):
        e = np.sqrt((x ** 2).mean(1)); return x[e > np.percentile(e, 60)]
    # trecho vazio (inserção, ini == fim): mede a voz antiga nos 6 s seguintes ao ponto de inserção
    ref = vo[a:b] if b - a > SR else vo[a:a + int(6 * SR)]
    g = rms(fala(ref)) / rms(fala(vt))
    vt = vt * g
    n = int(0.06 * SR)
    vt[:n] *= fade(n); vt[-n:] *= fade(n)[::-1]
    voz = np.concatenate([vo[:a], vt, vo[b:]])
    total = len(voz)
    cama = co
    if len(cama) < total:                       # completa o fim repetindo o final da cama com crossfade
        falta = total - len(cama); m = int(0.5 * SR)
        rabo = co[-(falta + m):].copy()
        cama = np.concatenate([co[:-m], co[-m:] * fade(m)[::-1] + rabo[:m] * fade(m), rabo[m:]])
    cama = cama[:total]
    mix = voz + cama
    pico = np.abs(mix).max()
    if pico > 0.98: mix *= 0.98 / pico
    (w / 'mix.raw').write_bytes(mix.astype(np.float32).tobytes())
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(montado), '-f', 'f32le', '-ac', '2', '-ar', str(SR),
                    '-i', str(w / 'mix.raw'), '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k',
                    '-shortest', str(saida)], check=True)
    print(f'{Path(saida).name}: voz nova {20*np.log10(g):+.1f} dB, cama contínua ({len(co)/SR:.1f} s) sob {total/SR:.1f} s')


if __name__ == '__main__':
    main()
