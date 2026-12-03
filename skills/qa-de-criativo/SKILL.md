---
name: qa-de-criativo
description: Confere um vídeo de anúncio ou post antes de subir e devolve PASSA, ATENÇÃO ou NÃO PASSA por item - formato 9:16, duração, primeiro quadro preto, quadros pretos no meio, áudio quebrado no gancho (pacotes minúsculos e silêncio digital, defeito típico de gancho colado por IA), volume, pronúncia contra o roteiro pelo whisper, área segura do Reels, legenda, cartão final e checagem de política. Só lê, não altera o arquivo. Use quando o usuário disser "confere o vídeo", "QA do criativo", "pode subir?", "checa o áudio", "a fala saiu certa?", "revisa antes de publicar".
---

# QA de criativo

Um vídeo com gancho mudo ou palavra trocada perde o dinheiro do teste inteiro, e esses defeitos não
aparecem numa olhada rápida. Esta skill roda as checagens técnicas por script e as visuais por
amostra de quadros, antes de qualquer upload.

## Antes de começar
1. Pegue o arquivo final e, se houver fala, o roteiro (`falas.json` juntado em um `.txt`, na ordem).
   Onde fica a pasta da conta: primeiro `**/contas/<slug>/` na pasta de trabalho; se não achar, nas
   skills do negócio instaladas (ex.: `~/.claude/skills/appyon-producao/contas/<slug>/`). O negócio
   também pode ter regras de produção próprias (ex.: `appyon-producao`): leia antes de seguir.
2. Leia `contas/<slug>/marca.md` (o que não pode aparecer) e `criativo.md` (idioma, duração alvo).

## 1. Checagem técnica (script)
```
python scripts/qa_video.py video.mp4 --roteiro roteiro.txt --idioma es --max 90
```
| Item | Regra |
|---|---|
| Formato | 9:16, pelo menos 720 px de largura |
| Duração | dentro do alvo da conta |
| Primeiro quadro | brilho médio acima de 20 (não preto) |
| Quadros pretos no meio | nenhum trecho preto de 0,3 s ou mais |
| Áudio do gancho | no máximo 1 pacote de áudio < 0,01 s nos 3 primeiros segundos e nenhum silêncio digital (< -60 dB) de 1,2 s+ nos 5 primeiros |
| Volume | -14 LUFS (±3) nos vídeos com fala; no pre-hook, `--lufs` com o valor da referência |
| Pronúncia | palavras do roteiro que não aparecem na fala; número por extenso contra algarismo não conta como erro |

O script devolve código 1 quando algo NÃO PASSA. Rode também em cada cena gerada, antes da montagem:
é mais barato regerar uma cena do que remontar o vídeo.

## 2. Checagem visual (amostra de quadros)
Extraia um quadro a cada 2 a 3 s e o último (`ffmpeg -vf fps=0.5,scale=240:-1,tile=6x2`) e olhe:
- personagem igual em todas as cenas (rosto, roupa, tatuagem);
- nenhum texto, marca d'água ou selo de IA indesejado;
- física realista: pó ou líquido caindo forma monte ou poça, sem nuvem de poeira subindo (defeito comum do Flow); se um take exagera, procure o mesmo trecho em outro take antes de regerar;
- legenda legível e fora da área do botão e da legenda do post do Reels (faixa de baixo ~20% e lateral
  direita);
- faixa do topo sem cobrir rosto ou balão de fala;
- cartão final com o texto inteiro dentro dos limites e coerente com a oferta (mesmo preço, mesmo CTA).

## 2b. Sons de ação (pre-hook e vídeo sem fala)
Com o mapa de sons da referência (`pesquisa-de-referencias`), confira no espectrograma
(`ffmpeg -i video.mp4 -lavfi showspectrumpic=s=1200x400:scale=log:fscale=log esp.png`):
- cada ação visível tem o seu som, no quadro da ação (estalo = linha vertical);
- nenhum som forte encobre outro (snap e porta no mesmo instante, por exemplo);
- nada de chiado sintético no lugar de um som real.
Faltou som de ação que a referência tem: NÃO PASSA.

## 3. Checagem de conteúdo
- Nada proibido pelo `marca.md` (promessa, credencial, preço).
- Sem atributo pessoal nem alegação de saúde (régua do `mapa-de-angulos`).
- CTA do vídeo igual ao botão do anúncio e ao destino (quiz, link da bio).

## Saída
1. **Resultado:** PASSA, PASSA COM ATENÇÃO ou NÃO PASSA.
2. Lista item por item com o valor medido.
3. Para cada NÃO PASSA: o conserto e a skill que faz (regerar cena na `geracao-de-video-ia`, mudar a
   receita na `edicao-de-video`, reescrever fala na `roteiro-e-copy`).

## Guardrails
- Só lê. Não corrige o arquivo, não sobe nada.
- Vídeo com NÃO PASSA não vai para a `entrega-de-criativo` sem o "sim" explícito do usuário sabendo
  do defeito.

## Takes de fala gerados por IA (antes de montar)
Erros que passam numa conferência rápida e o cliente pega: palavra repetida no fim do take, ordem das
palavras trocada, palavra a mais ("if"), sotaque diferente num take, voz diferente no primeiro take,
segunda mão aparecendo na selfie.
```
python -I scripts/conferir_takes.py <pasta_takes> --falas falas.json --refs <pasta_imagens_base>
```
- Descobre de qual avatar/cena é cada take pelo primeiro quadro (o take começa na imagem base) e
  compara a transcrição com o roteiro palavra por palavra. Qualquer diferença: refazer o take.
- **Referência sempre do roteiro**, nunca da transcrição de um take (já deixou passar frase trocada).
- O Whisper junta a repetição na última palavra: última palavra com mais de 0,6 s ou dois picos de
  energia nela = repetição. No fim, depois de pausa, dá para cortar; no meio, refazer.
- Voz: distância do espectro médio de cada take contra os outros do mesmo vídeo; o take que fica bem
  acima dos demais soa como "outra voz". Sotaque não aparece nessa medida: pedir para o usuário ouvir.
- Folha de 8 quadros por take, um take por linha, para ver mão, roupa e tatuagem.

## Voz, sotaque e revisão de vídeo com avatar de IA
Com avatar falando, a voz e o sotaque variam entre takes e o ouvido só nota depois de postado.
Medir antes de montar:
- **Tom por take:** f0 mediano de cada take; fora de ±12% da mediana do vídeo (ou do alvo do avatar) =
  regerar. **Nunca** corrigir tom por software (pitch shift deixa a voz robótica). Diferença pequena
  (~1,5 semitom) aceita.
- **Sotaque:** `python scripts/conferir_sotaque.py take.mp4|pasta` (SpeechBrain CommonAccent, 16
  sotaques; passa se o top for US/Canadá e P(americano) ≥ 0,15, calibrado de ouvido em 18 takes). O
  classificador **não tem categoria espanhol/latino** e não mede timbre: onde isso importa, ouvir.
- **Volume por take** (LUFS) e piso de ruído: nivelar na mediana (`edicao-de-video`), nunca somar
  "cama de ruído". Ambiente igual em todos os takes: um take "seco" soa como outra voz.
- **Imagem de referência com cara de celular:** `python -I scripts/look_celular.py imagem.jpg` reprova
  saturação > 55 ou tom quente > 20; conferir no olho fundo nítido, pele com textura, ângulo de celular.
- **Vídeo montado:** `python scripts/revisar.py video.mp4 [--roteiro txt] [--data N] [--hz alvo]
  [--hook s]` mede roteiro × transcrição palavra por palavra, número de data, Hz e sotaque por janela de
  15 s, pausas (> 1,6 s), volume e fundo, e gera folhas de quadros (hook, vídeo, rosto × referência).
  `scripts/folhas_robo.py video.mp4 --hook 6` gera o hook a **6 fps**, que é a taxa em que o glitch de
  objeto (tampa que muda, pote que abre sozinho, nota que flutua) aparece; a 1 fps não.
- **Duas revisões** antes de ir para a fila: o script e um revisor separado que passa o checklist de
  defeitos já vistos. Toda correção nova do dono vira item do checklist na hora, com gravidade
  (reprova / corrige na edição / só anota).
- **Defeitos que quase passaram:** palavra repetida no fim (o Whisper engole a repetição: última
  palavra > 0,6 s ou dois picos de energia), rosto de outro avatar na imagem de cena, contagem errada de
  número falado ("two, two, two" virou "two" quatro vezes), tom local do take diferente da base.
- **Casos reprovados** valem ouro: guardar uma cópia leve com o motivo antes de corrigir; vira gabarito
  para testar o revisor (e, se usar modelo por API, para comparar modelos).
