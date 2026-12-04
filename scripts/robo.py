#!/usr/bin/env python3
"""Robô da Liga Transoeste.

Roda no GitHub Actions. Busca na API pública do Cartola:
  - status do mercado (rodada atual, aberto/fechado)
  - escalação de cada time em cada rodada já fechada (jogadores, capitão, esquema, pontos)
  - parciais ao vivo dos jogadores quando o mercado está fechado
e grava tudo em data/ para o site ler.

Regra: escalação de uma rodada só é gravada depois que o mercado dessa rodada FECHA.
"""
import json, os, sys, time, unicodedata, re, urllib.request, urllib.parse, urllib.error

API = "https://api.cartola.globo.com"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(ROOT, "data")
HDR = {"User-Agent": "Mozilla/5.0 (LigaTransoeste robo; github actions)", "Accept": "application/json"}
LOG = []


def log(*a):
    msg = " ".join(str(x) for x in a)
    print(msg, flush=True)
    LOG.append(msg)


def get(path, tries=3):
    url = API + path
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=HDR)
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            log(f"HTTP {e.code} em {path}")
            if e.code in (401, 403, 404):
                return None
        except Exception as e:  # rede instável: tenta de novo
            log(f"erro em {path}: {e}")
        time.sleep(1.5 * (k + 1))
    return None


def load(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    old = None
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            old = f.read()
    if old != txt:
        with open(p, "w", encoding="utf-8") as f:
            f.write(txt)
        log("gravado", os.path.relpath(p, ROOT))


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def resolver_ids(times):
    """Acha o time_id de cada time pelo nome (busca pública do Cartola)."""
    for t in times:
        if t.get("time_id"):
            continue
        res = get("/times?q=" + urllib.parse.quote(t["nome"]))
        time.sleep(0.3)
        if not isinstance(res, list):
            log("busca indisponível para", t["nome"])
            continue
        alvo = norm(t["nome"])
        achou = [r for r in res if norm(r.get("nome")) == alvo]
        if len(achou) == 1:
            t["time_id"] = achou[0]["time_id"]
            t["slug"] = achou[0].get("slug")
            log("time encontrado:", t["nome"], "->", t["time_id"])
        else:
            t["candidatos"] = [{"time_id": r.get("time_id"), "nome": r.get("nome"), "cartoleiro": r.get("nome_cartola"), "slug": r.get("slug")} for r in res[:5]]
            log("time NÃO resolvido:", t["nome"], "candidatos:", len(res))
    return times


def compacta(js):
    """Reduz a resposta de /time/id/{id}/{rodada} ao que o site usa."""
    if not js or not js.get("atletas"):
        return None
    def lista(xs):
        out = []
        for a in xs or []:
            out.append([a.get("atleta_id"), a.get("apelido"), a.get("posicao_id"), a.get("clube_id"),
                        a.get("pontos_num"), (a.get("foto") or "").replace("FORMATO", "140x140"),
                        1 if a.get("entrou_em_campo") else 0, a.get("preco_num")])
        return out
    tm = js.get("time") or {}
    return {"pontos": js.get("pontos"), "capitao": js.get("capitao_id"), "esquema": js.get("esquema_id"),
            "atletas": lista(js["atletas"]), "reservas": lista(js.get("reservas")), "luxo": js.get("reserva_luxo_id"),
            "escudo": tm.get("url_escudo_png"), "nome": tm.get("nome"), "v": 2}


def main():
    status = get("/mercado/status")
    if not status:
        log("Cartola fora do ar ou bloqueado; nada a fazer agora.")
        return 0
    rodada = int(status.get("rodada_atual") or 0)
    st = int(status.get("status_mercado") or 0)  # 1 aberto, 2 fechado (rodada rolando), 4 manutenção, 6 fim de temporada
    temporada = int(status.get("temporada") or time.gmtime().tm_year)
    save(os.path.join(DATA, "status.json"), {"rodada_atual": rodada, "status_mercado": st, "temporada": temporada,
                                              "fechamento": status.get("fechamento"), "atualizado": int(time.time())})

    times = resolver_ids(load(os.path.join(DATA, "times.json"), []))
    with open(os.path.join(DATA, "times.json"), "w", encoding="utf-8") as f:
        json.dump(times, f, ensure_ascii=False, indent=1)

    clubes_p = os.path.join(DATA, "clubes.json")
    if not os.path.exists(clubes_p):
        cl = get("/clubes")
        if cl:
            save(clubes_p, {k: {"nome": v.get("nome_fantasia") or v.get("nome"), "abrev": v.get("abreviacao"),
                                "escudo": (v.get("escudos") or {}).get("60x60")} for k, v in cl.items()})

    # rodadas cuja escalação já é pública: com mercado aberto, só as anteriores à atual
    ultima_publica = rodada if st in (2, 6) else rodada - 1
    esc_p = os.path.join(DATA, str(temporada), "escalacoes.json")
    esc = load(esc_p, {})
    limite = int(os.environ.get("MAX_REQ", "900"))  # trava de segurança por execução
    feitos = 0
    for r in range(1, ultima_publica + 1):
        rk = str(r)
        esc.setdefault(rk, {})
        for t in times:
            tid = t.get("time_id")
            if not tid:
                continue
            ja = esc[rk].get(str(tid))
            # rodada ao vivo: escalação já gravada não muda; pontos vêm das parciais
            if ja is not None and (ja.get("v") == 2 or ja.get("sem_escalacao")):
                continue
            if feitos >= limite:
                break
            js = get(f"/time/id/{tid}/{r}")
            feitos += 1
            time.sleep(0.2)
            c = compacta(js)
            if c:
                c["final"] = (st != 2 or r < rodada)
                if st == 2 and r == rodada:  # foto da escalação no fechamento do mercado: base para saber quem entrou/saiu
                    c["orig"] = [a[0] for a in c["atletas"]]
            esc[rk][str(tid)] = c if c else {"sem_escalacao": True}
    # rodada que acabou de terminar: atualiza pontos finais (eram parciais)
    if st == 1 and rodada > 1:
        rk = str(rodada - 1)
        for t in times:
            tid = t.get("time_id")
            cur = esc.get(rk, {}).get(str(tid))
            if tid and cur and not cur.get("final") and not cur.get("sem_escalacao"):
                c = compacta(get(f"/time/id/{tid}/{rodada - 1}"))
                if c:
                    c["final"] = True
                    if cur.get("orig"):
                        c["orig"] = cur["orig"]
                    esc[rk][str(tid)] = c
    save(esc_p, esc)

    if st == 2:
        p = get("/atletas/pontuados")
        if p and p.get("atletas"):
            save(os.path.join(DATA, "parciais.json"), {"rodada": p.get("rodada", rodada), "atualizado": int(time.time()),
                                                       "atletas": {k: round(v.get("pontuacao") or 0, 2) for k, v in p["atletas"].items()}})
    log(f"ok: temporada {temporada}, rodada {rodada}, mercado {st}, requisições {feitos}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
