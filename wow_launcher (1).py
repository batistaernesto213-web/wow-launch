"""
Lanzador WoW 3.3.5a - elige servidor (realmlist) y cuenta.
Colócalo en la carpeta de Wow.exe y ejecútalo (python wow_launcher.py)
o compílalo: pip install pyinstaller && pyinstaller --onefile --noconsole wow_launcher.py
Las contraseñas se guardan cifradas con DPAPI (solo tu usuario de Windows puede leerlas).
"""
import json, os, subprocess, sys, threading, time, base64
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import ctypes
from ctypes import wintypes as W

BASE = os.path.dirname(os.path.abspath(sys.argv[0]))
CFG = os.path.join(BASE, "launcher_config.json")
WOW = os.path.join(BASE, "Wow.exe")

# ---------- DPAPI ----------
class BLOB(ctypes.Structure):
    _fields_ = [("cbData", W.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

def _blob(b):
    return BLOB(len(b), ctypes.cast(ctypes.c_char_p(b), ctypes.POINTER(ctypes.c_char)))

def _run(fn, data):
    out = BLOB()
    if not fn(ctypes.byref(_blob(data)), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI error")
    res = ctypes.string_at(out.pbData, out.cbData)
    ctypes.windll.kernel32.LocalFree(out.pbData)
    return res

def protect(text):
    return base64.b64encode(_run(ctypes.windll.crypt32.CryptProtectData, text.encode())).decode()

def unprotect(s):
    return _run(ctypes.windll.crypt32.CryptUnprotectData, base64.b64decode(s)).decode()

# ---------- Teclado (SendInput) ----------
ULONG_PTR = ctypes.c_size_t
class MI(ctypes.Structure):
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("d", W.DWORD), ("f", W.DWORD), ("t", W.DWORD), ("e", ULONG_PTR)]
class KI(ctypes.Structure):
    _fields_ = [("vk", W.WORD), ("sc", W.WORD), ("f", W.DWORD), ("t", W.DWORD), ("e", ULONG_PTR)]
class IU(ctypes.Union):
    _fields_ = [("mi", MI), ("ki", KI)]
class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", IU)]

def _send(vk=0, sc=0, flags=0):
    i = INPUT(1, IU(ki=KI(vk, sc, flags, 0, 0)))
    ctypes.windll.user32.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))

def key(vk):
    _send(vk=vk); _send(vk=vk, flags=2); time.sleep(0.05)

def type_text(t):
    for ch in t:
        _send(sc=ord(ch), flags=4); _send(sc=ord(ch), flags=6); time.sleep(0.03)

def auto_login(user, pwd, delay):
    end = time.time() + 60
    hwnd = 0
    while time.time() < end and not hwnd:
        hwnd = ctypes.windll.user32.FindWindowW(None, "World of Warcraft")
        time.sleep(0.5)
    if not hwnd:
        return
    time.sleep(delay)
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    time.sleep(0.5)
    for _ in range(40): key(0x08)           # borra usuario recordado
    type_text(user)
    key(0x09)                                # TAB
    for _ in range(40): key(0x08)
    type_text(pwd)
    key(0x0D)                                # ENTER

# ---------- Config ----------
def load():
    if os.path.exists(CFG):
        with open(CFG, encoding="utf-8") as f:
            return json.load(f)
    return {"delay": 8, "servers": []}

def save(c):
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(c, f, indent=2, ensure_ascii=False)

def write_realmlist(ip):
    data = os.path.join(BASE, "Data")
    written = False
    if os.path.isdir(data):
        for d in os.listdir(data):
            p = os.path.join(data, d)
            if os.path.isdir(p) and len(d) == 4 and d[:2].islower():
                with open(os.path.join(p, "realmlist.wtf"), "w") as f:
                    f.write(f"set realmlist {ip}\nset patchlist {ip}\n")
                written = True
    if not written:
        raise FileNotFoundError("No encontré Data/<locale>/ (¿está en la carpeta del juego?)")

# ---------- GUI ----------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("WoW 3.3.5a Launcher")
        self.geometry("460x360")
        self.cfg = load()
        self.auto = tk.BooleanVar(value=True)

        ttk.Label(self, text="Servidor").pack(anchor="w", padx=10, pady=(10, 0))
        row = ttk.Frame(self); row.pack(fill="x", padx=10)
        self.srv = ttk.Combobox(row, state="readonly")
        self.srv.pack(side="left", fill="x", expand=True)
        self.srv.bind("<<ComboboxSelected>>", lambda e: self.refresh_acc())
        ttk.Button(row, text="+", width=3, command=self.add_server).pack(side="left", padx=2)
        ttk.Button(row, text="−", width=3, command=self.del_server).pack(side="left")

        ttk.Label(self, text="Cuentas").pack(anchor="w", padx=10, pady=(10, 0))
        row2 = ttk.Frame(self); row2.pack(fill="both", expand=True, padx=10)
        self.lb = tk.Listbox(row2, exportselection=False)
        self.lb.pack(side="left", fill="both", expand=True)
        col = ttk.Frame(row2); col.pack(side="left", padx=4)
        ttk.Button(col, text="+", width=3, command=self.add_acc).pack(pady=2)
        ttk.Button(col, text="−", width=3, command=self.del_acc).pack()

        ttk.Checkbutton(self, text="Login automático", variable=self.auto).pack(anchor="w", padx=10, pady=4)
        ttk.Button(self, text="JUGAR", command=self.play).pack(fill="x", padx=10, pady=(0, 10), ipady=8)
        self.refresh_srv()

    def cur_srv(self):
        i = self.srv.current()
        return self.cfg["servers"][i] if i >= 0 else None

    def refresh_srv(self):
        self.srv["values"] = [f'{s["name"]} ({s["ip"]})' for s in self.cfg["servers"]]
        if self.cfg["servers"]:
            self.srv.current(0)
        self.refresh_acc()

    def refresh_acc(self):
        self.lb.delete(0, "end")
        s = self.cur_srv()
        if s:
            for a in s["accounts"]:
                self.lb.insert("end", a["user"])
            if s["accounts"]:
                self.lb.selection_set(0)

    def add_server(self):
        name = simpledialog.askstring("Servidor", "Nombre:")
        ip = name and simpledialog.askstring("Servidor", "IP o dominio (realmlist):")
        if name and ip:
            self.cfg["servers"].append({"name": name, "ip": ip.strip(), "accounts": []})
            save(self.cfg); self.refresh_srv()
            self.srv.current(len(self.cfg["servers"]) - 1); self.refresh_acc()

    def del_server(self):
        s = self.cur_srv()
        if s and messagebox.askyesno("Borrar", f'¿Borrar "{s["name"]}"?'):
            self.cfg["servers"].remove(s); save(self.cfg); self.refresh_srv()

    def add_acc(self):
        s = self.cur_srv()
        if not s: return
        u = simpledialog.askstring("Cuenta", "Usuario:")
        p = u and simpledialog.askstring("Cuenta", "Contraseña:", show="*")
        if u and p:
            s["accounts"].append({"user": u, "pass": protect(p)})
            save(self.cfg); self.refresh_acc()

    def del_acc(self):
        s, i = self.cur_srv(), self.lb.curselection()
        if s and i:
            del s["accounts"][i[0]]; save(self.cfg); self.refresh_acc()

    def play(self):
        s = self.cur_srv()
        if not s:
            return messagebox.showwarning("Falta", "Añade un servidor primero.")
        if not os.path.exists(WOW):
            return messagebox.showerror("Error", "No encuentro Wow.exe junto al lanzador.")
        try:
            write_realmlist(s["ip"])
        except Exception as e:
            return messagebox.showerror("Error", str(e))
        subprocess.Popen([WOW], cwd=BASE)
        sel = self.lb.curselection()
        if self.auto.get() and sel:
            a = s["accounts"][sel[0]]
            threading.Thread(target=auto_login,
                             args=(a["user"], unprotect(a["pass"]), self.cfg.get("delay", 8)),
                             daemon=True).start()
            self.after(70000, self.destroy)  # espera a terminar el login
        else:
            self.destroy()

if __name__ == "__main__":
    App().mainloop()
