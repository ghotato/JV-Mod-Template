#!/usr/bin/env python3
"""Build a JV+ mod pck from the mod/ directory.

usage:  python3 tools/build.py [--gdre /path/to/gdre_tools]

1. (optional, if --gdre given) compiles every .gd under mod/game to .gdc
   with the bytecode revision the game uses
2. packs everything under mod/ into an encrypted <id>.pck, ready to drop
   into the game's mods folder
"""
import argparse, ctypes, hashlib, json, os, shutil, struct, subprocess, sys, tempfile

# the game's pck encryption key, same one every JV+ pack uses
KEY = bytes.fromhex("a70ce17f5acc28c5b241f1b901ddc07fbb9d2679d9cda21c31865127914e25c6")
BYTECODE = "4.5.0"  # matches the stock game's scripts

lib = ctypes.CDLL("libcrypto.so.3")
lib.AES_set_encrypt_key.restype = ctypes.c_int
lib.AES_set_encrypt_key.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_void_p]
lib.AES_encrypt.restype = None
lib.AES_encrypt.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p]

class AES_KEY(ctypes.Structure):
    _fields_ = [("rd_key", ctypes.c_uint32 * 60), ("rounds", ctypes.c_int)]

def aes_cfb_encrypt(key, iv, data):
    aes = AES_KEY()
    assert lib.AES_set_encrypt_key(key, 256, ctypes.byref(aes)) == 0
    out = bytearray()
    chain = bytearray(iv)
    ks = ctypes.create_string_buffer(16)
    for off in range(0, len(data), 16):
        lib.AES_encrypt(bytes(chain), ks, ctypes.byref(aes))
        blk = bytearray(data[off:off + 16])
        blk += b"\0" * (16 - len(blk))
        for j in range(16):
            blk[j] ^= ks.raw[j]
        out += blk
        chain = bytes(blk)  # CFB: next IV is the ciphertext block
    return bytes(out)


def compile_sources(mod_dir, gdre):
    srcs = []
    for root, _, files in os.walk(os.path.join(mod_dir, "game")):
        for f in files:
            if f.endswith(".gd"):
                srcs.append(os.path.join(root, f))
    if not srcs:
        return
    out = tempfile.mkdtemp(prefix="jvmod_out_")
    r = subprocess.run([gdre, "--headless"] + sum([["--compile=" + s] for s in srcs], [])
                       + ["--bytecode=" + BYTECODE, "--output=" + out],
                      capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("gdre compile failed:\n" + (r.stdout + r.stderr)[-2000:])
    for s in srcs:
        gdc = os.path.join(out, os.path.basename(s).replace(".gd", ".gdc"))
        dst = s.replace(".gd", ".gdc")
        shutil.copy(gdc, dst)
        remap = dst.replace(".gdc", ".gd.remap")
        with open(remap, "w") as f:
            f.write('[remap]\n\npath="res://%s"\n' %
                    os.path.relpath(dst, mod_dir).replace(os.sep, "/"))
        os.remove(s)  # the shipped pck carries the compiled .gdc, not the source
    print("compiled %d scripts" % len(srcs))


def read_cfg(mod_dir):
    cfgs = [f for f in os.listdir(os.path.join(mod_dir, "jvplus")) if f.endswith(".cfg")]
    if len(cfgs) != 1:
        sys.exit("exactly one jvplus/<id>.cfg expected, found %d" % len(cfgs))
    cfg = {}
    with open(os.path.join(mod_dir, "jvplus", cfgs[0])) as f:
        for line in f:
            bits = line.split("=", 1)
            if len(bits) == 2:
                cfg[bits[0].strip()] = bits[1].strip()
    for req in ("id", "name"):
        if req not in cfg:
            sys.exit("cfg missing required '%s'" % req)
    return cfg


def pack(mod_dir, out_pck):
    # the shipped cfg must be named jvplus/<id>.cfg whatever the template file
    # was called, the loader reads tags from that exact path
    cfg_id = read_cfg(mod_dir)["id"]
    src_cfg = None
    for f in os.listdir(os.path.join(mod_dir, "jvplus")):
        if f.endswith(".cfg"):
            src_cfg = os.path.join(mod_dir, "jvplus", f)
            break
    dst_cfg = os.path.join(mod_dir, "jvplus", cfg_id + ".cfg")
    if src_cfg and os.path.basename(src_cfg) != os.path.basename(dst_cfg):
        shutil.move(src_cfg, dst_cfg)
    entries = []
    out = bytearray()
    out += b"GDPC"
    out += struct.pack("<5I", 4, 4, 7, 1, 3)
    out += struct.pack("<Q", 112)
    out += struct.pack("<Q", 0)
    out += b"\0" * (0x70 - len(out))
    for root, _, files in os.walk(mod_dir):
        for f in sorted(files):
            full = os.path.join(root, f)
            rel = os.path.relpath(full, mod_dir).replace(os.sep, "/")
            data = open(full, "rb").read()
            md5 = hashlib.md5(data).digest()
            iv = os.urandom(16)
            padded = data + b"\0" * ((-len(data)) % 16)
            ct = aes_cfb_encrypt(KEY, iv, padded)
            ofs_rel = len(out) - 0x70
            out += md5 + struct.pack("<Q", len(data)) + iv + ct
            entries.append((rel, ofs_rel, len(data), md5))
    dir_offset = len(out)
    d = bytearray()
    for path, ofs_rel, bloblen, md5 in entries:
        pb = path.encode("utf-8")
        d += struct.pack("<I", len(pb)) + pb
        d += struct.pack("<QQ", ofs_rel, bloblen) + md5 + struct.pack("<I", 1)
    dirplain = bytes(d)
    dmd5 = hashlib.md5(dirplain).digest()
    div = os.urandom(16)
    dct = aes_cfb_encrypt(KEY, div, dirplain + b"\0" * ((-len(dirplain)) % 16))
    out += struct.pack("<I", len(entries))
    out += dmd5 + struct.pack("<Q", len(dirplain)) + div + dct
    out[0x20:0x28] = struct.pack("<Q", dir_offset)
    open(out_pck, "wb").write(out)
    return len(entries)


def fetch_source(game_dir, gdre):
    """recover the game's scripts from YOUR OWN install into gamesource/,
    one command, no reverse-engineering: everything is plain .gd there"""
    pck = os.path.join(game_dir, "volleyball.pck")
    if not os.path.isfile(pck):
        sys.exit("no volleyball.pck in %s, pass your just volleyball folder" % game_dir)
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(here, "gamesource")
    r = subprocess.run([gdre, "--headless", "--recover=" + pck, "--scripts-only",
                       "--key=" + KEY.hex(), "--output=" + out],
                      capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("source recovery failed:\n" + (r.stdout + r.stderr)[-2000:])
    print("recovered game scripts to %s, browse them, copy what your mod" % out)
    print("changes into mod/game/ at the same path")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gdre", default="gdre_tools",
                    help="path to gdre_tools (compiles sources, recovers game scripts)")
    ap.add_argument("--mod", default=None, help="mod source dir (default: ./mod)")
    ap.add_argument("--out", default=None, help="output pck (default: ./<id>.pck)")
    ap.add_argument("--fetch-source", default=None, metavar="GAME_DIR",
                    help="recover the game's scripts from your own install into gamesource/")
    a = ap.parse_args()
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mod_dir = a.mod or os.path.join(here, "mod")
    if a.fetch_source:
        fetch_source(a.fetch_source, a.gdre)
        return
    if a.gdre:
        compile_sources(mod_dir, a.gdre)
    cfg = read_cfg(mod_dir)
    out_pck = a.out or os.path.join(here, cfg["id"] + ".pck")
    n = pack(mod_dir, out_pck)
    print("built %s (%d files, %d bytes)" % (out_pck, n, os.path.getsize(out_pck)))
    print("drop it into the game's mods folder to install, or submit it to the catalog")

    # also emit a submit/<id>/ folder, drag it onto the catalog upload page
    sub = os.path.join(here, "submit", cfg["id"])
    os.makedirs(sub, exist_ok=True)
    shutil.copy(out_pck, os.path.join(sub, cfg["id"] + ".pck"))
    json.dump({"kind": "addon", "name": cfg.get("name", cfg["id"]),
              "version": cfg.get("version", "1.0.0"),
              "author": cfg.get("author", ""), "description": cfg.get("description", "")},
             open(os.path.join(sub, cfg["id"] + ".json"), "w"), indent=2)
    icon = os.path.join(mod_dir, "icon.png")
    if os.path.isfile(icon):
        shutil.copy(icon, os.path.join(sub, cfg["id"] + ".png"))
    print("submit folder: %s, drag it into the catalog's mods folder on github" % sub)


if __name__ == "__main__":
    main()
