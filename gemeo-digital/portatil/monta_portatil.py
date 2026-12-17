"""
Monta uma cópia portátil do Python com só o que o gêmeo precisa.

Copia o interpretador que está rodando este script (sem a pasta
site-packages, que numa máquina de desenvolvimento costuma ter gigabytes) e,
depois, só os pacotes listados em PACOTES. O resultado fica em
`portatil/python/` e roda em outro Windows de 64 bits sem instalar nada:
o python.exe acha a biblioteca padrão pela posição relativa a ele.

Não baixa nada da internet. Precisa ser rodado UMA vez, numa máquina que já
tenha o Python e os pacotes instalados:

    python portatil\\monta_portatil.py            (gerador + aplicativo 3D)
    python portatil\\monta_portatil.py --minimo   (só o gerador: numpy e scipy)
"""
import argparse
import importlib
import os
import shutil
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
DESTINO = os.path.join(AQUI, "python")

# o mínimo para o gerador de dados
MINIMO = ["numpy", "scipy"]
# o aplicativo 3D e a validação
COMPLETO = MINIMO + ["moderngl", "glcontext", "glfw", "PIL",
                     "pandas", "matplotlib", "dateutil", "pytz", "tzdata",
                     "six", "pyparsing", "cycler", "kiwisolver",
                     "contourpy", "fontTools", "packaging"]

# o que não vale a pena levar da biblioteca padrão
IGNORAR_LIB = {"site-packages", "test", "idlelib", "turtledemo", "ensurepip",
               "lib2to3", "__pycache__", "tkinter", "pydoc_data"}


def apaga(pasta, tentativas=8):
    """Apaga a pasta mesmo com bloqueio passageiro.

    Se o projeto estiver numa pasta sincronizada (OneDrive, Google Drive), o
    cliente segura arquivos enquanto os envia, e a remoção falha com "acesso
    negado". Espera e tenta de novo, tirando o atributo de somente leitura.
    """
    import stat
    import time

    def destrava(func, caminho, _):
        os.chmod(caminho, stat.S_IWRITE)
        func(caminho)

    for k in range(tentativas):
        try:
            shutil.rmtree(pasta, onerror=destrava)
            return
        except PermissionError:
            time.sleep(1.5 * (k + 1))
    raise SystemExit("não consegui apagar %s: feche o que estiver usando "
                     "a pasta (ou pause a sincronização) e rode de novo" % pasta)


def copia_base(origem):
    if os.path.exists(DESTINO):
        apaga(DESTINO)
    os.makedirs(DESTINO)
    for nome in os.listdir(origem):
        caminho = os.path.join(origem, nome)
        if os.path.isfile(caminho) and nome.lower().endswith((".exe", ".dll")):
            shutil.copy2(caminho, DESTINO)
    for pasta in ("DLLs",):
        o = os.path.join(origem, pasta)
        if os.path.isdir(o):
            shutil.copytree(o, os.path.join(DESTINO, pasta))
    lib_o = os.path.join(origem, "Lib")
    lib_d = os.path.join(DESTINO, "Lib")
    shutil.copytree(lib_o, lib_d, ignore=lambda d, nomes: [
        n for n in nomes if n in IGNORAR_LIB or n.endswith(".pyc")])
    os.makedirs(os.path.join(lib_d, "site-packages"))


def copia_pacote(nome, site_d):
    """Copia o pacote e as DLLs que vêm ao lado dele (numpy.libs etc.)."""
    try:
        mod = importlib.import_module(nome)
    except ImportError:
        print("  (não instalado, pulando) %s" % nome)
        return 0
    arquivo = getattr(mod, "__file__", None)
    if not arquivo:
        return 0
    if os.path.basename(arquivo) == "__init__.py":
        origem = os.path.dirname(arquivo)
        site_o = os.path.dirname(origem)
        alvo = os.path.join(site_d, os.path.basename(origem))
        if not os.path.exists(alvo):
            shutil.copytree(origem, alvo, ignore=shutil.ignore_patterns(
                "__pycache__", "tests", "test", "*.pyc"))
    else:                                   # módulo de um arquivo só
        site_o = os.path.dirname(arquivo)
        shutil.copy2(arquivo, site_d)
    # módulos binários soltos no topo do site-packages: o moderngl, por
    # exemplo, importa um _moderngl.pyd que não fica dentro da pasta dele
    for extra in os.listdir(site_o):
        caminho = os.path.join(site_o, extra)
        if os.path.isfile(caminho) and extra.lower().startswith(
                ("_" + nome.lower() + ".", "_" + nome.lower() + "_")) \
                and extra.endswith((".pyd", ".py")):
            shutil.copy2(caminho, site_d)
    # DLLs empacotadas ao lado (numpy.libs, scipy.libs, pillow.libs, ...)
    for extra in os.listdir(site_o):
        if extra.lower().startswith(nome.lower()) and extra.endswith(".libs"):
            alvo = os.path.join(site_d, extra)
            if not os.path.exists(alvo):
                shutil.copytree(os.path.join(site_o, extra), alvo)
    # os metadados, para quem consulta a versão por importlib.metadata
    for extra in os.listdir(site_o):
        if extra.lower().startswith(nome.lower().replace("pil", "pillow")) \
                and extra.endswith(".dist-info"):
            alvo = os.path.join(site_d, extra)
            if not os.path.exists(alvo):
                shutil.copytree(os.path.join(site_o, extra), alvo)
    return 1


def tamanho_mb(p):
    t = 0
    for d, _, fs in os.walk(p):
        for f in fs:
            t += os.path.getsize(os.path.join(d, f))
    return t / 1024 ** 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minimo", action="store_true")
    a = ap.parse_args()
    origem = sys.base_prefix
    print("copiando o interpretador de %s" % origem)
    copia_base(origem)
    site_d = os.path.join(DESTINO, "Lib", "site-packages")
    for nome in (MINIMO if a.minimo else COMPLETO):
        if copia_pacote(nome, site_d):
            print("  + %s" % nome)
    print("pronto: %s (%.0f MB)" % (DESTINO, tamanho_mb(DESTINO)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
