"""2ª revisão de um vídeo montado (spec 051). Um comando, um relatório curto com OK/ATENÇÃO.

Uso:
  python revisar.py <video.mp4> [--roteiro partes.json|txt] [--data 1] [--hz 115] [--hook 8]
                    [--blueprint foto.jpg] [--rapido]
Saída: <pasta do vídeo>/_rev_<nome>/ com relatorio.md, relatorio.json, folha_hook.jpg, folha_video.jpg, folha_rosto.jpg.
--rapido: demucs só em 30 s e sem sotaque por janela (menos de 1 min).
--api: revisão de quadros pela API do Claude em paralelo (spec 057, api/quadros.py); o resumo entra no
       relatório. Sem chave ou sem crédito, o item diz "volta para a sessão" e o resto da revisão segue normal.
"""
import argparse, difflib, json, re, subprocess, sys, tempfile, warnings
from pathlib import Path
import numpy as np
warnings.filterwarnings('ignore')
sys.stdout.reconfigure(encoding='utf-8')
EDICAO = Path(__file__).resolve().parent
ORD = {'1st': 'first', '2nd': 'second', '3rd': 'third', '4th': 'fourth', '5th': 'fifth', '6th': 'sixth',
       '7th': 'seventh', '8th': 'eighth', '9th': 'ninth', '10th': 'tenth', '11th': 'eleventh', '12th': 'twelfth',
       '13th': 'thirteenth', '14th': 'fourteenth', '15th': 'fifteenth', '20th': 'twentieth', '21st': 'twenty first',
       '22nd': 'twenty second', '23rd': 'twenty third', '30th': 'thirtieth', '31st': 'thirty first'}
NUM_ORD = {v: int(re.match(r'\d+', k).group()) for k, v in ORD.items()}
TROCA = {"gonna": "going to", "wanna": "want to", "gotta": "got to", "ok": "okay"}
NUMS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve',
        'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen', 'twenty']
ATENCAO, OK = 'ATENÇÃO', 'OK'


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')


def pcm(src, ss=None, t=None, sr=16000):
    cmd = ['ffmpeg', '-v', 'error'] + (['-ss', str(ss)] if ss is not None else []) + \
          (['-t', str(t)] if t is not None else []) + ['-i', str(src), '-ac', '1', '-ar', str(sr), '-f', 's16le', '-']
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, np.int16).astype(np.float32) / 32768


def norm(texto):
    t = texto.lower().replace('%', ' percent').replace('-', ' ').replace(':', ' ')
    t = re.sub(r'\b([ap])\.\s?m\b\.?', r'\1m', t)
    t = re.sub(r'(\d)([ap]m)\b', r'\1 \2', t)
    t = re.sub(r"[^\w' ]", ' ', t).replace("'", '')
    t = re.sub(r'\b([ap]) m\b', r'\1m', t)
    out = []
    for w in t.split():
        w = ORD.get(w, w)
        w = TROCA.get(w, w)
        m4 = re.fullmatch(r'(\d\d)(\d\d)', w)
        if m4 and 0 < int(m4[1]) <= 20 and 0 < int(m4[2]) <= 20:
            out += [NUMS[int(m4[1])], NUMS[int(m4[2])]]; continue
        if w.isdigit() and int(w) <= 20 and w != '0':
            w = NUMS[int(w)]
        out += w.split()
    return out


def raiz(w):
    return w[:-1] if len(w) > 3 and w.endswith('s') else w


# ---------- RF-01 técnico ----------
def tecnico(v):
    p = json.loads(sh(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(v)]).stdout)
    vs = next(s for s in p['streams'] if s['codec_type'] == 'video')
    num, den = map(int, vs['r_frame_rate'].split('/'))
    r = {'res': f"{vs['width']}x{vs['height']}", 'fps': round(num / den, 2), 'dur': round(float(p['format']['duration']), 2),
         'audio': any(s['codec_type'] == 'audio' for s in p['streams'])}
    e = sh(['ffmpeg', '-hide_banner', '-i', str(v), '-af', 'ebur128=peak=true', '-f', 'null', '-']).stderr
    i = re.findall(r'^\s+I:\s+(-?[\d.]+) LUFS', e, re.M); pk = re.findall(r'^\s+Peak:\s+(-?[\d.]+) dBFS', e, re.M)
    r['lufs'] = float(i[-1]) if i else None; r['true_peak'] = float(pk[-1]) if pk else None
    d = sh(['ffmpeg', '-hide_banner', '-i', str(v), '-vf', 'blackdetect=d=0.3:pix_th=0.10,freezedetect=n=-60dB:d=1.5',
            '-an', '-f', 'null', '-']).stderr
    r['preto'] = [(float(a), float(b)) for a, b in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', d)]
    fs = [float(x) for x in re.findall(r'freeze_start: ([\d.]+)', d)]
    fe = [float(x) for x in re.findall(r'freeze_end: ([\d.]+)', d)]
    r['congelado'] = [(a, b) for a, b in zip(fs, fe + [r['dur']] * (len(fs) - len(fe)))]
    return r


# ---------- RF-02 transcrição ----------
def transcrever(v):
    from faster_whisper import WhisperModel
    m = WhisperModel('small.en', device='cpu', compute_type='int8')
    segs, _ = m.transcribe(pcm(v), language='en', word_timestamps=True)
    pal = []
    for s in segs:
        for w in s.words or []:
            for n in norm(w.word):
                pal.append({'w': n, 't': round(w.start, 2), 'f': round(w.end, 2), 'raw': w.word.strip()})
    return pal


def repeticoes(pal, rot_words):
    rot = ' '.join(rot_words)
    ws = [p['w'] for p in pal]; achados = []; i = 0
    while i < len(ws):
        hit = False
        for n in (4, 3, 2, 1):
            a, b = ws[i:i + n], ws[i + n:i + 2 * n]
            if len(b) == n and a == b:
                frase = ' '.join(a + b)
                if f' {frase} ' not in f' {rot} ':
                    achados.append({'t': pal[i]['t'], 'trecho': frase}); i += n; hit = True
                break
        if not hit:
            i += 1
    return achados


# ---------- RF-03 roteiro ----------
def ler_roteiro(arg, v):
    p = Path(arg) if arg else v.parent / 'takes' / 'v' / 'partes.json'
    if not p.exists():
        return None, None
    if p.suffix == '.json':
        d = json.load(open(p, encoding='utf-8'))
        txt = ' '.join(x['texto'] if isinstance(x, dict) else str(x) for x in d)
    else:
        txt = p.read_text(encoding='utf-8')
    return txt, p


def comparar(pal, rot_words):
    ws = [p['w'] for p in pal]
    sm = difflib.SequenceMatcher(None, [raiz(w) for w in ws], [raiz(w) for w in rot_words], autojunk=False)
    # o hook pode ter fala que não está no roteiro: ignora sobra antes do 1º trecho igual grande
    blocos = [b for b in sm.get_matching_blocks() if b.size >= 4]
    ini = blocos[0].a if blocos else 0
    dif = []
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        if op == 'equal' or a1 <= ini:
            continue
        t = pal[min(a0, len(pal) - 1)]['t'] if pal else 0
        dif.append({'t': t, 'tipo': op, 'falou': ' '.join(ws[a0:a1]), 'roteiro': ' '.join(rot_words[b0:b1])})
    return dif, (pal[ini]['t'] if pal and ini < len(pal) else 0)


# ---------- RF-04 data ----------
MESES = 'january|february|march|april|may|june|july|august|september|october|november|december'


def primeira_data(pal):
    ws = [p['w'] for p in pal]
    for i, w in enumerate(ws):
        if re.fullmatch(MESES, w) and i + 1 < len(ws):
            nxt = ws[i + 1] + (' ' + ws[i + 2] if i + 2 < len(ws) else '')
            for k, n in sorted(NUM_ORD.items(), key=lambda x: -len(x[0])):
                if nxt.startswith(k):
                    return w, n, pal[i]['t']
            if ws[i + 1].isdigit():
                return w, int(ws[i + 1]), pal[i]['t']
    return None


# ---------- RF-05 voz ----------
def f0(a, lo=70, hi=250):
    n = 640; out = []
    for i in range(0, len(a) - n, 320):
        x = a[i:i + n]
        if np.sqrt((x ** 2).mean()) < 0.02:
            continue
        x = x - x.mean(); c = np.correlate(x, x, 'full')[n - 1:]; c /= c[0] + 1e-9
        l0, l1 = int(16000 / hi), int(16000 / lo); k = l0 + np.argmax(c[l0:l1])
        if c[k] > 0.5:
            out.append(16000 / k)
    return float(np.median(out)) if len(out) > 20 else 0.0


def janelas(ini, fim, passo):
    t = ini; out = []
    while t < fim - 3:
        out.append((round(t, 1), round(min(t + passo, fim), 1))); t += passo
    return out


# ---------- RF-07 demucs ----------
def demucs(v, ss, t, pasta):
    wav = pasta / 'trecho.wav'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(ss), '-t', str(t), '-i', str(v), '-vn', '-ac', '2',
                    '-ar', '44100', str(wav)])
    subprocess.run([sys.executable, '-m', 'demucs', '--two-stems=vocals', '-n', 'htdemucs', '-o', str(pasta / 'dm'),
                    str(wav)], capture_output=True)
    base = pasta / 'dm' / 'htdemucs' / 'trecho'
    return base / 'vocals.wav', base / 'no_vocals.wav'


def lufs(arq):
    e = sh(['ffmpeg', '-hide_banner', '-i', str(arq), '-af', 'ebur128', '-f', 'null', '-']).stderr
    i = re.findall(r'^\s+I:\s+(-?[\d.]+) LUFS', e, re.M)
    return float(i[-1]) if i else None


# ---------- RF-08 folhas ----------
def folhas(v, pasta, hook, dur, blueprint):
    cols = 12; rows = max(1, int(np.ceil(hook * 3 / cols)))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-t', str(hook), '-i', str(v), '-vf',
                    f'fps=3,scale=110:-1,tile={cols}x{rows}', '-frames:v', '1', str(pasta / 'folha_hook.jpg')])
    n = int(np.ceil(dur / 3)); rows = int(np.ceil(n / 8))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(v), '-vf', f'fps=1/3,scale=150:-1,tile=8x{rows}',
                    '-frames:v', '1', str(pasta / 'folha_video.jpg')])
    from PIL import Image
    ims = []
    for frac in (0.12, 0.35, 0.6, 0.85):
        f = pasta / f'_q{int(frac * 100)}.png'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(dur * frac), '-i', str(v), '-frames:v', '1', str(f)])
        if f.exists():
            ims.append(Image.open(f).convert('RGB'))
    if blueprint and Path(blueprint).exists():
        ims.insert(0, Image.open(blueprint).convert('RGB'))
    if ims:
        h = 480; ims = [im.resize((int(im.width * h / im.height), h)) for im in ims]
        out = Image.new('RGB', (sum(i.width for i in ims), h))
        x = 0
        for im in ims:
            out.paste(im, (x, 0)); x += im.width
        out.save(pasta / 'folha_rosto.jpg', quality=85)
    for f in pasta.glob('_q*.png'):
        f.unlink()


# ---------- spec 057: revisão de quadros pela API, em paralelo ----------
API_DIR = Path(__file__).resolve().parent / 'api'   # opcional: sem a pasta api/, o item volta para a sessão


def api_iniciar(v, a):
    if not (API_DIR / 'quadros.py').exists():
        print('--api: pasta api/ ausente neste repositório; a revisão de quadros fica com a sessão.')
        return None
    cmd = [sys.executable, str(API_DIR / 'quadros.py'), str(v), '--hook', str(a.hook)]
    for op in ('blueprint', 'avatar', 'conta'):
        if getattr(a, op):
            cmd += [f'--{op}', str(getattr(a, op))]
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding='utf-8',
                            errors='replace')


def api_terminar(proc, v, item, R):
    try:
        _, err = proc.communicate(timeout=600)
    except subprocess.TimeoutExpired:
        proc.kill(); item('quadros (API)', False, 'API demorou mais de 10 min — revisão de imagem volta para a sessão')
        return
    sys.path.insert(0, str(API_DIR))
    from quadros import pasta_rev
    js = pasta_rev(v) / 'api_quadros.json'
    if not js.exists():
        item('quadros (API)', False, 'falhou sem resposta — revisão de imagem volta para a sessão: ' + (err or '')[-200:])
        return
    d = json.load(open(js, encoding='utf-8')); R['api_quadros'] = str(js)
    if d.get('reserva'):
        item('quadros (API)', False, d['texto'])
        return
    ach = [(i['id'], x) for i in d['itens'] if i['status'] == 'ACHADO' for x in i['achados']]
    ndv = [i['id'] for i in d['itens'] if i['status'] == 'NAO_DEU_PARA_VER']
    txt = '; '.join(f"{i} {x['seg_ini']:.1f}–{x['seg_fim']:.1f}s [{x['gravidade']}] {x['o_que_vi']}" for i, x in ach[:6])
    item('quadros (API)', not ach and not ndv,
         (txt or 'nenhum achado') + (f' | não deu para ver: {", ".join(ndv)}' if ndv else '')
         + f" | {d['modelo']} US$ {d['usd']:.3f} — detalhe em {js.parent.name}/api_quadros.md")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video'); ap.add_argument('--roteiro'); ap.add_argument('--data', type=int)
    ap.add_argument('--hz', type=float); ap.add_argument('--hook', type=float, default=8.0)
    ap.add_argument('--blueprint'); ap.add_argument('--rapido', action='store_true')
    ap.add_argument('--fundo', type=float, default=-26.0)
    ap.add_argument('--api', action='store_true'); ap.add_argument('--avatar'); ap.add_argument('--conta')
    a = ap.parse_args()
    v = Path(a.video).resolve(); pasta = v.parent / f'_rev_{v.stem}'; pasta.mkdir(exist_ok=True)
    proc_api = api_iniciar(v, a) if a.api else None
    R = {'video': str(v)}; linhas = []

    def item(nome, ok, txt):
        linhas.append(f"[{OK if ok else ATENCAO}] {nome}: {txt}"); R.setdefault('itens', []).append(
            {'item': nome, 'ok': ok, 'detalhe': txt})

    tec = tecnico(v); R['tecnico'] = tec
    prob = []
    if tec['res'] not in ('720x1280', '1080x1920'): prob.append(f"resolução {tec['res']}")
    if not tec['audio']: prob.append('sem áudio')
    if tec['true_peak'] is not None and tec['true_peak'] > -0.5: prob.append(f"pico {tec['true_peak']} dBFS")
    if tec['preto']: prob.append(f"preto em {tec['preto']}")
    if tec['congelado']: prob.append(f"congelado em {[(round(x), round(y)) for x, y in tec['congelado']]}")
    item('técnico', not prob, f"{tec['res']} {tec['fps']}fps {tec['dur']}s {tec['lufs']} LUFS pico {tec['true_peak']}"
         + (' | ' + '; '.join(prob) if prob else ''))

    pal = transcrever(v); R['transcricao'] = ' '.join(p['raw'] for p in pal)
    (pasta / 'transcricao.txt').write_text(R['transcricao'], encoding='utf-8')
    rot_txt, rot_p = ler_roteiro(a.roteiro, v)
    rot_words = norm(rot_txt) if rot_txt else []
    rep = repeticoes(pal, rot_words); R['repeticoes'] = rep
    item('repetição', not rep, '; '.join(f"{x['t']}s \"{x['trecho']}\"" for x in rep) or 'nenhuma')
    ini_fala = 0
    if rot_words:
        dif, ini_fala = comparar(pal, rot_words); R['roteiro'] = {'arquivo': str(rot_p), 'diferencas': dif}
        item('roteiro', not dif, '; '.join(f"{d['t']}s falou \"{d['falou']}\" / roteiro \"{d['roteiro']}\""
                                         for d in dif[:8]) + (f' (+{len(dif) - 8})' if len(dif) > 8 else '')
             if dif else f'bate palavra por palavra ({len(rot_words)} palavras)')
    else:
        item('roteiro', False, 'roteiro não encontrado (use --roteiro)')
    pd = primeira_data(pal); R['primeira_data'] = pd
    if a.data:
        item('data', bool(pd) and pd[1] == a.data, f"1ª data falada: {pd[0]} {pd[1]} em {pd[2]}s" if pd else 'nenhuma data falada')
    gaps = [(pal[i]['f'], pal[i + 1]['t']) for i in range(len(pal) - 1)
            if pal[i + 1]['t'] - pal[i]['f'] > 1.6 and pal[i]['f'] > a.hook]
    item('pausas', not gaps, '; '.join(f"{x:.1f}–{y:.1f}s" for x, y in gaps) or 'nenhuma acima de 1,6 s')

    ini = max(a.hook, ini_fala); fim = tec['dur']
    if a.rapido:
        voc, nov = demucs(v, ini + 10, 30, pasta)
        vt0 = ini + 10
    else:
        voc, nov = demucs(v, ini, fim - ini, pasta)
        vt0 = ini
    fundo = lufs(nov); fala = lufs(voc); R['musica'] = {'fundo_lufs': fundo, 'voz_lufs': fala}
    item('música/fundo', fundo is not None and abs(fundo - a.fundo) <= 1.5,
         f"fundo {fundo} LUFS (alvo {a.fundo} ±1,5), voz {fala} LUFS")

    vo = pcm(voc)
    ws = janelas(0, len(vo) / 16000, 10)
    hz = [(t0 + vt0, f0(vo[int(t0 * 16000):int(t1 * 16000)])) for t0, t1 in ws]
    hz = [(t, h) for t, h in hz if h > 0]
    med = float(np.median([h for _, h in hz])) if hz else 0
    fora = [(round(t), round(h)) for t, h in hz if abs(h - med) / med > 0.12] if med else []
    alvo_ruim = a.hz and med and abs(med - a.hz) / a.hz > 0.10
    R['voz'] = {'mediana_hz': round(med, 1), 'janelas': [(round(t), round(h)) for t, h in hz]}
    item('voz (Hz)', not fora and not alvo_ruim, f"mediana {med:.0f} Hz" + (f" (alvo {a.hz:.0f})" if a.hz else '')
         + (f" | janelas fora: {fora}" if fora else ''))

    if not a.rapido:
        sys.path.insert(0, str(EDICAO))
        import logging; logging.disable(logging.WARNING)
        from conferir_sotaque import sotaque
        ruins = []; res = []
        for t0, t1 in janelas(0, len(vo) / 16000, 15):
            f = pasta / '_s.wav'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t0), '-t', str(t1 - t0), '-i', str(voc), str(f)])
            am, top = sotaque(f); res.append((round(t0 + vt0), round(am, 3), top[0][1]))
            if top[0][1] not in ('us', 'canada') or am < 0.15:
                ruins.append(res[-1])
        f.unlink(missing_ok=True); R['sotaque'] = res
        item('sotaque', not ruins, f"{len(res)} janelas" + (f" | reprovadas: {ruins}" if ruins else ' americanas'))

    folhas(v, pasta, a.hook, tec['dur'], a.blueprint)
    item('folhas', True, f"olhar {pasta.name}/folha_hook.jpg (glitch), folha_video.jpg (legenda/cena), folha_rosto.jpg (rosto x blueprint)")

    if proc_api is not None:
        api_terminar(proc_api, v, item, R)

    ok = all(x['ok'] for x in R['itens'])
    R['resultado'] = 'PASSA (falta só olhar as folhas)' if ok else 'TEM ATENÇÃO'
    md = [f"# Revisão {v.name}", '', *linhas, '', f"**{R['resultado']}**", '', '## Transcrição', R['transcricao']]
    (pasta / 'relatorio.md').write_text('\n'.join(md), encoding='utf-8')
    json.dump(R, open(pasta / 'relatorio.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"== {v.name}"); print('\n'.join(linhas)); print(f"=> {R['resultado']}  ({pasta})")


if __name__ == '__main__':
    main()
