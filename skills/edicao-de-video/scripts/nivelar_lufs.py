"""Nivela o volume (LUFS) de cada take de fala na mediana dos takes (um take mais alto ou mais baixo soa como "voz muda").
Uso: python nivelar_lufs.py <pasta_entrada> <pasta_saida>   (copia o vídeo sem recodificar, recodifica só o áudio)"""
import glob, os, re, subprocess, sys, statistics

def lufs(p):
    o = subprocess.run(["ffmpeg", "-nostats", "-i", p, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", o)[-1])

def main(ent, sai):
    os.makedirs(sai, exist_ok=True)
    fs = sorted(glob.glob(os.path.join(ent, "t*.mp4")))
    L = {f: lufs(f) for f in fs}
    alvo = statistics.median(L.values())
    for f, l in L.items():
        g = alvo - l
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f, "-c:v", "copy", "-af", f"volume={g:.2f}dB",
                        "-c:a", "aac", "-b:a", "192k", os.path.join(sai, os.path.basename(f))], check=True)
        print(f"{os.path.basename(f)} {l:.1f} -> {alvo:.1f} ({g:+.1f} dB)")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
