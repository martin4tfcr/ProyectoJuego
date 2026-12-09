import json
import os
import random
import socket
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, simpledialog

from client import ClienteTCP
from game_logic import (
    BARCOS_ARCHIVOS,
    C_AGUA,
    C_BARCO,
    C_HUNDIDO,
    C_OCULTO,
    C_PREVIEW_BAD,
    C_PREVIEW_OK,
    C_TOCADO,
    C_VACIO,
    ESTILO_JUGADOR,
    GESTOS_ARCHIVOS,
    GESTOS_ORDEN,
    LARGOS,
    MAX_GESTOS_CHAT,
    N,
    ORDEN_PODERES,
    PODERES_COLORES,
    PODERES_DESCRIPCION,
    PODERES_ICONOS,
    PODERES_NOMBRES,
    PODERES_TEXTO_COLOR,
    TAM_CASILLA_PX,
    TAM_DOCK_PX,
    TAM_GESTO_PX,
    TAM_MINI_PX,
    GameLogic,
    inventario_vacio,
)
from server import ServidorTCP

try:
    from PIL import Image, ImageChops, ImageEnhance, ImageOps, ImageTk  # type: ignore

    PIL_OK = True
    PIL_ERROR = ""
    RESAMPLE = getattr(Image, "Resampling", Image).LANCZOS
except Exception as _e:
    PIL_OK = False
    PIL_ERROR = repr(_e)
    RESAMPLE = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CARPETA_GESTOS_MARINO = os.path.join(BASE_DIR, "gestos marino")
CARPETA_GESTOS_PIRATA = os.path.join(BASE_DIR, "gestos pirata")
CARPETA_BARCOS_MARINOS = os.path.join(BASE_DIR, "barcos marinos")
CARPETA_BARCOS_PIRATAS = os.path.join(BASE_DIR, "barcos piratas")
RUTA_TEXTURA_AGUA = os.path.join(BASE_DIR, "textura_agua.png")
RUTA_TEXTURA_EXPLOSION = os.path.join(BASE_DIR, "textura_explosion.png")


class BatallaNaval(GameLogic, ServidorTCP, ClienteTCP):
    def __init__(self, root):
        self.root = root
        root.title("Ships Madness - Batalla Naval 10x10")
        root.resizable(False, False)

        self.modo = None
        self.sock = None
        self.server_sock = None
        self.conexion_activa = False
        self.after_transicion = None

        self.nombres_jugadores = {1: "Jugador 1", 2: "Jugador 2"}
        self.mi_nombre = "Jugador"
        self.nombre_rival = "Rival"
        self.linea_fuego_dir_pendiente = None

        self.barcos_colocados_idx = set()
        self.barco_seleccionado_idx = 0
        self.arrastrando_idx = None
        self.preview_celdas = []
        self.preview_valida = True
        self.drag_ghost = None
        self.widgets_barco_dock = {}
        self._preview_clave = None
        self.barcos_hundidos_enemigo = []
        self._mini_empaquetado = False
        self._errores_texturas = {}
        self._aviso_texturas_mostrado = False

        self._base = [[(C_OCULTO, "", "black", None)] * N for _ in range(N)]
        self._visible = [[None] * N for _ in range(N)]
        self._mini_visible = [[None] * N for _ in range(N)]

        self._refs_imagenes = []
        self.imagenes_gestos = self._cargar_todos_los_gestos()
        self.botones_gesto = {}

        self._cache_base_barco = {}
        self._cache_lienzo = {}
        self._cache_segmentos_tk = {}
        self._cache_dock_tk = {}
        self._cache_ghost_tk = {}

        self.img_agua = self._cargar_textura(RUTA_TEXTURA_AGUA, TAM_CASILLA_PX)
        self.img_explosion = self._cargar_textura(RUTA_TEXTURA_EXPLOSION, TAM_CASILLA_PX)

        # ---------------- PANTALLA DE INICIO ----------------
        self.pantalla_inicio = tk.Frame(root, padx=40, pady=35, bg="#eaf2f8")
        self.pantalla_inicio.pack(fill="both", expand=True)

        tk.Label(
            self.pantalla_inicio,
            text="SHIPS MADNESS",
            font=("Arial", 32, "bold"),
            fg="#154360",
            bg="#eaf2f8",
        ).pack(pady=(5, 6))

        tk.Label(
            self.pantalla_inicio,
            text="Batalla Naval 10x10 con Poderes",
            font=("Arial", 12, "italic"),
            fg="#2e4053",
            bg="#eaf2f8",
        ).pack(pady=(0, 22))

        for texto_btn, bg_btn, active_btn, modo_btn, pad_y in (
            ("Modo Local", "#1f618d", "#154360", "local", 5),
            ("Multijugador - Servidor", "#2874a6", "#1b4f72", "servidor", 5),
            ("Multijugador - Cliente", "#922b21", "#78281f", "cliente", 5),
            ("Tutorial", "#117864", "#0e6251", "tutorial", (5, 10)),
        ):
            tk.Button(
                self.pantalla_inicio,
                text=texto_btn,
                font=("Arial", 12, "bold"),
                width=28,
                pady=8,
                bg=bg_btn,
                fg="white",
                activebackground=active_btn,
                activeforeground="white",
                cursor="hand2",
                command=lambda m=modo_btn: self._elegir_modo_inicio(m),
            ).pack(pady=pad_y)

        # ---------------- PANTALLA PRINCIPAL DEL JUEGO ----------------
        self.pantalla_juego = tk.Frame(root, padx=14, pady=10, bg="#f8fafc")

        self.titulo = tk.Label(
            self.pantalla_juego,
            text="SHIPS MADNESS",
            font=("Arial", 18, "bold"),
            fg="#154360",
            bg="#f8fafc",
        )
        self.titulo.pack(pady=(0, 0))

        self.subtitulo_red = tk.Label(
            self.pantalla_juego,
            text="Modo: Sin seleccionar",
            font=("Arial", 10, "italic"),
            bg="#f8fafc",
        )
        self.subtitulo_red.pack()

        self.lbl_ip = tk.Label(
            self.pantalla_juego,
            text="",
            font=("Consolas", 9, "bold"),
            fg="#154360",
            bg="#eaf2f8",
            justify="right",
            padx=6,
            pady=2,
            relief="groove",
        )

        self.info = tk.Label(
            self.pantalla_juego,
            text="",
            font=("Arial", 10, "bold"),
            wraplength=980,
            height=2,
            bg="#f8fafc",
        )
        self.info.pack(pady=4)

        cuerpo_frame = tk.Frame(self.pantalla_juego, bg="#f8fafc")
        cuerpo_frame.pack(padx=6)

        col_izq = tk.Frame(cuerpo_frame, bg="#f8fafc")
        col_izq.grid(row=0, column=0, padx=(0, 10), sticky="n")

        self.panel_poderes = tk.LabelFrame(
            col_izq,
            text="Tabla de Poderes",
            font=("Arial", 10, "bold"),
            fg="#1b2631",
            bg="#ffffff",
            padx=8,
            pady=8,
            relief="ridge",
            bd=2,
        )
        self.panel_poderes.pack()

        self.botones_poder_izq = {}
        for idx, clave in enumerate(ORDEN_PODERES):
            color_bg = PODERES_COLORES[clave]
            fg_btn = PODERES_TEXTO_COLOR[clave]
            icono = PODERES_ICONOS[clave]
            nombre = PODERES_NOMBRES[clave]
            btn_p = tk.Button(
                self.panel_poderes,
                text=f"{icono}  {nombre}\nCantidad: 0",
                font=("Arial", 9, "bold"),
                width=19,
                height=2,
                bg=color_bg,
                fg=fg_btn,
                disabledforeground=fg_btn,
                activebackground=color_bg,
                activeforeground=fg_btn,
                relief="raised",
                bd=2,
                cursor="hand2",
                state="disabled",
                command=lambda p=clave: self.activar_poder_directo(p),
            )
            btn_p.grid(row=idx, column=0, pady=3)
            self.botones_poder_izq[clave] = btn_p

        self.panel_mini = tk.LabelFrame(
            col_izq,
            text="Mi flota",
            font=("Arial", 9, "bold"),
            fg="#1b2631",
            bg="#ffffff",
            padx=4,
            pady=4,
            relief="ridge",
            bd=2,
        )
        self.canvas_mini = tk.Canvas(
            self.panel_mini,
            width=N * TAM_MINI_PX,
            height=N * TAM_MINI_PX,
            bg="#ffffff",
            highlightthickness=0,
        )
        self.canvas_mini.pack()
        self._mini_rect = [[None] * N for _ in range(N)]
        self._mini_img = [[None] * N for _ in range(N)]
        for f in range(N):
            for c in range(N):
                x0, y0 = c * TAM_MINI_PX, f * TAM_MINI_PX
                self._mini_rect[f][c] = self.canvas_mini.create_rectangle(
                    x0, y0, x0 + TAM_MINI_PX, y0 + TAM_MINI_PX, fill=C_OCULTO, outline="#ffffff"
                )
                self._mini_img[f][c] = self.canvas_mini.create_image(x0, y0, anchor="nw")

        self.grid_frame = tk.Frame(cuerpo_frame, bg="#f8fafc")
        self.grid_frame.grid(row=0, column=1)

        for c in range(N):
            tk.Label(
                self.grid_frame,
                text=str(c + 1),
                font=("Arial", 9, "bold"),
                bg="#f8fafc",
            ).grid(row=0, column=c + 1)

        self.botones = []
        self.celdas_frames = []
        for f in range(N):
            tk.Label(
                self.grid_frame,
                text=str(f + 1),
                font=("Arial", 9, "bold"),
                bg="#f8fafc",
            ).grid(row=f + 1, column=0, padx=3)
            fila = []
            fila_frames = []
            for c in range(N):
                marco = tk.Frame(
                    self.grid_frame,
                    width=TAM_CASILLA_PX,
                    height=TAM_CASILLA_PX,
                    bg="#f8fafc",
                )
                marco.grid(row=f + 1, column=c + 1, padx=1, pady=1)
                marco.pack_propagate(False)
                b = tk.Button(
                    marco,
                    bg=C_OCULTO,
                    font=("Arial", 11, "bold"),
                    bd=0,
                    padx=0,
                    pady=0,
                    relief="flat",
                    highlightthickness=0,
                    takefocus=0,
                    compound="center",
                    command=lambda f=f, c=c: self.clic(f, c),
                )
                b.pack(fill="both", expand=True)
                b.bind("<Enter>", lambda e, ff=f, cc=c: self._on_enter_celda(ff, cc))
                b.bind("<Leave>", lambda e, ff=f, cc=c: self._on_leave_celda(ff, cc))
                b.bind("<ButtonRelease-1>", lambda e, ff=f, cc=c: self._on_soltar_en_celda(e, ff, cc))
                fila.append(b)
                fila_frames.append(marco)
            self.botones.append(fila)
            self.celdas_frames.append(fila_frames)

        self.panel_chat_gestos = tk.LabelFrame(
            cuerpo_frame,
            text="Gestos",
            font=("Arial", 10, "bold"),
            fg="#1b2631",
            bg="#ffffff",
            padx=8,
            pady=8,
            relief="ridge",
            bd=2,
        )
        self.panel_chat_gestos.grid(row=0, column=2, padx=(10, 0), sticky="ns")

        historial_container = tk.Frame(self.panel_chat_gestos, bg="#f4f6f7", relief="sunken", bd=1)
        historial_container.pack(fill="both", expand=True)

        self.canvas_chat = tk.Canvas(
            historial_container,
            width=165,
            height=225,
            bg="#f4f6f7",
            highlightthickness=0,
        )
        scrollbar_chat = tk.Scrollbar(historial_container, orient="vertical", command=self.canvas_chat.yview)
        self.frame_mensajes_chat = tk.Frame(self.canvas_chat, bg="#f4f6f7")

        self.frame_mensajes_chat.bind(
            "<Configure>",
            lambda e: self.canvas_chat.configure(scrollregion=self.canvas_chat.bbox("all")),
        )
        self.canvas_chat.create_window((0, 0), window=self.frame_mensajes_chat, anchor="nw")
        self.canvas_chat.configure(yscrollcommand=scrollbar_chat.set)

        self.canvas_chat.pack(side="left", fill="both", expand=True)
        scrollbar_chat.pack(side="right", fill="y")

        self.grid_botones_gesto = tk.Frame(self.panel_chat_gestos, bg="#ffffff")
        self.grid_botones_gesto.pack(pady=(6, 0))
        self._construir_botones_gesto()

        # ---------------- GUÍA DE PODERES (MODO TUTORIAL) ----------------
        self.guia_tutorial = tk.LabelFrame(
            self.pantalla_juego,
            text="Guía de Poderes — Selecciona un poder y pruébalo en el tablero (barco central de 3 casillas)",
            font=("Arial", 9, "bold"),
            fg="#0e6251",
            bg="#ffffff",
            padx=10,
            pady=6,
            relief="ridge",
            bd=2,
        )
        resumen_guia = " | ".join(
            f"{PODERES_ICONOS[k]} {PODERES_NOMBRES[k]}: {PODERES_DESCRIPCION[k]}"
            for k in ORDEN_PODERES
        )
        self.lbl_guia_poderes = tk.Label(
            self.guia_tutorial,
            text=resumen_guia,
            font=("Arial", 8),
            fg="#1c2833",
            bg="#ffffff",
            wraplength=960,
            justify="left",
        )
        self.lbl_guia_poderes.pack()

        # ---------------- ASTILLERO INFERIOR DE BARCOS ----------------
        self.dock_barcos = tk.LabelFrame(
            self.pantalla_juego,
            text="Astillero de Barcos — Selecciona o arrastra un barco al tablero",
            font=("Arial", 10, "bold"),
            fg="#154360",
            bg="#ffffff",
            padx=10,
            pady=6,
            relief="ridge",
            bd=2,
        )
        self.dock_barcos.pack(pady=(8, 2), fill="x")

        self.contenedor_fichas_barcos = tk.Frame(self.dock_barcos, bg="#ffffff")
        self.contenedor_fichas_barcos.pack()
        self._construir_dock_barcos()

        controles = tk.Frame(self.pantalla_juego, bg="#f8fafc")
        controles.pack(pady=(6, 2))

        self.btn_orient = tk.Button(
            controles,
            text="Orientación: Horizontal",
            font=("Arial", 10, "bold"),
            bg="#2e86c1",
            fg="white",
            activebackground="#21618c",
            activeforeground="white",
            disabledforeground="#d6eaf8",
            relief="flat",
            padx=14,
            pady=5,
            cursor="hand2",
            command=self.cambiar_orient,
        )
        self.btn_orient.grid(row=0, column=0, padx=8)

        self.btn_reiniciar = tk.Button(
            controles,
            text="Volver al menú",
            font=("Arial", 10, "bold"),
            bg="#27ae60",
            fg="white",
            activebackground="#1e8449",
            activeforeground="white",
            disabledforeground="#d5f5e3",
            relief="flat",
            padx=14,
            pady=5,
            cursor="hand2",
            state="disabled",
            command=self.volver_a_elegir_modo,
        )
        self.btn_reiniciar.grid(row=0, column=1, padx=8)

        # ---------------- PANTALLA FINAL ----------------
        self.pantalla_final = tk.Frame(root, padx=45, pady=35, bg="#eaf2f8")

        tk.Label(
            self.pantalla_final,
            text="FIN DE LA PARTIDA",
            font=("Arial", 26, "bold"),
            fg="#154360",
            bg="#eaf2f8",
        ).pack(pady=(5, 10))

        self.lbl_ganador_final = tk.Label(
            self.pantalla_final,
            text="",
            font=("Arial", 16, "bold"),
            fg="#1e8449",
            bg="#eaf2f8",
            wraplength=460,
        )
        self.lbl_ganador_final.pack(pady=(0, 20))

        self.frame_marcador_final = tk.Frame(
            self.pantalla_final, bg="#ffffff", relief="ridge", bd=2, padx=24, pady=16
        )
        self.frame_marcador_final.pack(fill="x", pady=(0, 22))

        self.lbl_p1_final = tk.Label(
            self.frame_marcador_final,
            text="",
            font=("Arial", 13, "bold"),
            fg="#1b4f72",
            bg="#ffffff",
        )
        self.lbl_p1_final.pack(pady=6)

        self.lbl_p2_final = tk.Label(
            self.frame_marcador_final,
            text="",
            font=("Arial", 13, "bold"),
            fg="#78281f",
            bg="#ffffff",
        )
        self.lbl_p2_final.pack(pady=6)

        tk.Button(
            self.pantalla_final,
            text="Jugar otra vez",
            font=("Arial", 13, "bold"),
            width=22,
            pady=10,
            bg="#27ae60",
            fg="white",
            activebackground="#1e8449",
            activeforeground="white",
            cursor="hand2",
            command=self.volver_a_elegir_modo,
        ).pack(pady=6)

        self.root.bind("<B1-Motion>", self._on_arrastrar_motion)
        self.root.bind("<ButtonRelease-1>", self._on_soltar_global)
        self.root.protocol("WM_DELETE_WINDOW", self.cerrar_app)
        self.menu_modo()

    # ---------------- TEXTURAS DE BARCOS ----------------

    def _resolver_ruta_barco(self, nombre_archivo, jugador_id, largo=None):
        carpeta_principal = CARPETA_BARCOS_MARINOS if jugador_id == 1 else CARPETA_BARCOS_PIRATAS
        carpetas = [carpeta_principal, BASE_DIR]
        exts = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
        base_sin_ext, _ = os.path.splitext(nombre_archivo)
        variantes = [nombre_archivo]
        for ext in (".png", ".jpg", ".jpeg", ".PNG", ".JPG", ".JPEG"):
            cand = base_sin_ext + ext
            if cand not in variantes:
                variantes.append(cand)

        for carpeta in carpetas:
            if not os.path.isdir(carpeta):
                continue
            for nombre in variantes:
                ruta = os.path.join(carpeta, nombre)
                if os.path.exists(ruta):
                    return ruta

        if os.path.isdir(carpeta_principal):
            try:
                archivos = sorted(os.listdir(carpeta_principal))
            except OSError:
                archivos = []
            objetivo = base_sin_ext.lower()
            for a in archivos:
                nom, ext = os.path.splitext(a)
                if nom.lower() == objetivo and ext.lower() in exts:
                    return os.path.join(carpeta_principal, a)
            if largo is not None:
                for a in archivos:
                    nom, ext = os.path.splitext(a)
                    if ext.lower() in exts and str(largo) in nom:
                        return os.path.join(carpeta_principal, a)
        return None

    def _recortar_barco_pil(self, img_pil):
        rgba = img_pil.convert("RGBA")
        r, g, b, a = rgba.split()
        maximo = ImageChops.lighter(ImageChops.lighter(r, g), b)
        minimo = ImageChops.darker(ImageChops.darker(r, g), b)
        negro = maximo.point(lambda v: 255 if v < 22 else 0)
        blanco = minimo.point(lambda v: 255 if v > 238 else 0)
        transparente = a.point(lambda v: 255 if v < 15 else 0)
        fondo = ImageChops.lighter(ImageChops.lighter(negro, blanco), transparente)
        caja = ImageChops.invert(fondo).getbbox()
        if caja is None or caja[2] - caja[0] < 2 or caja[3] - caja[1] < 2:
            return rgba

        recortada = rgba.crop(caja)
        if recortada.width > recortada.height:
            recortada = recortada.rotate(90, expand=True)
        return recortada

    @staticmethod
    def _tinte_pil(img, estado):
        if estado == "normal":
            return img
        alpha = img.getchannel("A")
        rgb = img.convert("RGB")
        if estado == "tocado":
            rgb = Image.blend(rgb, Image.new("RGB", rgb.size, (231, 76, 60)), 0.5)
        else:
            rgb = ImageEnhance.Brightness(ImageOps.grayscale(rgb).convert("RGB")).enhance(0.65)
        salida = rgb.convert("RGBA")
        salida.putalpha(alpha)
        return salida

    def _base_barco(self, jug, largo):
        clave = (jug, largo)
        if clave in self._cache_base_barco:
            return self._cache_base_barco[clave]
        base = None
        if PIL_OK:
            filename = BARCOS_ARCHIVOS.get(jug, {}).get(largo)
            ruta = self._resolver_ruta_barco(filename, jug, largo) if filename else None
            if not ruta:
                carpeta = CARPETA_BARCOS_MARINOS if jug == 1 else CARPETA_BARCOS_PIRATAS
                self._errores_texturas[clave] = f"no encontré '{filename}' en la carpeta:\n      {carpeta}"
            else:
                try:
                    with Image.open(ruta) as raw:
                        base = self._recortar_barco_pil(raw)
                except Exception as e:
                    base = None
                    self._errores_texturas[clave] = f"no pude leer '{os.path.basename(ruta)}': {e}"
        self._cache_base_barco[clave] = base
        return base

    def _lienzo_barco(self, jug, largo, orient):
        clave = (jug, largo, orient)
        if clave in self._cache_lienzo:
            return self._cache_lienzo[clave]
        lienzo = None
        base = self._base_barco(jug, largo)
        if base is not None:
            t = TAM_CASILLA_PX
            if orient == "V":
                lienzo = base.resize((t, t * largo), RESAMPLE)
            else:
                lienzo = base.rotate(-90, expand=True).resize((t * largo, t), RESAMPLE)
        self._cache_lienzo[clave] = lienzo
        return lienzo

    def _segmento_tk(self, jug, largo, orient, idx, estado="normal", tam=None):
        if not PIL_OK:
            return None
        tam = tam or TAM_CASILLA_PX
        clave = (jug, largo, orient, idx, estado, tam)
        if clave in self._cache_segmentos_tk:
            return self._cache_segmentos_tk[clave]
        img = None
        lienzo = self._lienzo_barco(jug, largo, orient)
        if lienzo is not None:
            t = TAM_CASILLA_PX
            if orient == "V":
                caja = (0, idx * t, t, (idx + 1) * t)
            else:
                caja = (idx * t, 0, (idx + 1) * t, t)
            seg = lienzo.crop(caja)
            if tam != t:
                seg = seg.resize((tam, tam), RESAMPLE)
            img = ImageTk.PhotoImage(self._tinte_pil(seg, estado))
        self._cache_segmentos_tk[clave] = img
        return img

    def _dock_img(self, jug, largo, estado="normal"):
        if not PIL_OK or jug not in (1, 2):
            return None
        clave = (jug, largo, estado)
        if clave in self._cache_dock_tk:
            return self._cache_dock_tk[clave]
        img = None
        lienzo = self._lienzo_barco(jug, largo, "H")
        if lienzo is not None:
            im = lienzo.resize((TAM_DOCK_PX * largo, TAM_DOCK_PX), RESAMPLE)
            if estado != "normal":
                im = self._tinte_pil(im, "hundido")
            img = ImageTk.PhotoImage(im)
        self._cache_dock_tk[clave] = img
        return img

    def _ghost_img(self, jug, largo, orient):
        if not PIL_OK or jug not in (1, 2):
            return None
        clave = (jug, largo, orient)
        if clave in self._cache_ghost_tk:
            return self._cache_ghost_tk[clave]
        lienzo = self._lienzo_barco(jug, largo, orient)
        img = ImageTk.PhotoImage(lienzo) if lienzo is not None else None
        self._cache_ghost_tk[clave] = img
        return img

    # ---------------- PINTADO DE CASILLAS ----------------

    def _aplicar_celda(self, f, c, params):
        if self._visible[f][c] == params:
            return
        self._visible[f][c] = params
        bg, texto, fg, img = params
        self.botones[f][c].config(bg=bg, text=texto, fg=fg, image=img if img is not None else "")

    def _set_celda(self, f, c, bg, texto="", fg="black", img=None):
        params = (bg, texto, fg, img)
        self._base[f][c] = params
        self._aplicar_celda(f, c, params)

    def _pintar_barco(self, f, c, mapa_seg, jug, color):
        datos = mapa_seg.get((f, c))
        img = self._segmento_tk(jug, datos[0], datos[1], datos[2]) if datos else None
        self._set_celda(f, c, color, "", "black", img)

    # ---------------- PANEL "MI FLOTA" ----------------

    def _mostrar_panel_mini(self, visible):
        if visible and not self._mini_empaquetado:
            self.panel_mini.pack(pady=(8, 0))
            self._mini_empaquetado = True
        elif not visible and self._mini_empaquetado:
            self.panel_mini.pack_forget()
            self._mini_empaquetado = False

    def _dibujar_mini(self, barcos, disparos, jug):
        ocupadas = self.celdas_ocupadas_lista(barcos)
        hundidas = self.celdas_hundidas_lista(barcos, disparos)
        mapa = self._mapa_segmentos(barcos)
        estilo = ESTILO_JUGADOR.get(jug, {"barco": C_BARCO, "vacio": C_VACIO})
        cv = self.canvas_mini
        for f in range(N):
            for c in range(N):
                celda = (f, c)
                img = None
                if celda in ocupadas:
                    if celda in hundidas:
                        bg, estado = C_HUNDIDO, "hundido"
                    elif celda in disparos:
                        bg, estado = C_TOCADO, "tocado"
                    else:
                        bg, estado = estilo["barco"], "normal"
                    datos = mapa.get(celda)
                    if datos:
                        img = self._segmento_tk(jug, datos[0], datos[1], datos[2], estado, TAM_MINI_PX)
                elif celda in disparos:
                    bg = C_AGUA
                else:
                    bg = estilo["vacio"]
                clave = (bg, img)
                if self._mini_visible[f][c] != clave:
                    self._mini_visible[f][c] = clave
                    cv.itemconfigure(self._mini_rect[f][c], fill=bg)
                    cv.itemconfigure(self._mini_img[f][c], image=img if img is not None else "")

    def _actualizar_mini_red(self):
        self._mostrar_panel_mini(True)
        self._dibujar_mini(self.mis_barcos, self.disparos_sobre_mi, self.jugador_local_actual())

    # ---------------- CHAT DE GESTOS ----------------

    def _resolver_ruta_gesto(self, nombre_archivo, jugador_id=None):
        carpetas = []
        if jugador_id == 1:
            carpetas.append(CARPETA_GESTOS_MARINO)
        elif jugador_id == 2:
            carpetas.append(CARPETA_GESTOS_PIRATA)
        else:
            carpetas.extend([CARPETA_GESTOS_MARINO, CARPETA_GESTOS_PIRATA])

        carpetas.extend([BASE_DIR, os.path.join(BASE_DIR, "gestos")])
        base_sin_ext, _ = os.path.splitext(nombre_archivo)
        variantes_nombre = [nombre_archivo]
        for ext in (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG"):
            candidato = base_sin_ext + ext
            if candidato not in variantes_nombre:
                variantes_nombre.append(candidato)

        for carpeta in carpetas:
            if not os.path.isdir(carpeta):
                continue
            for nombre in variantes_nombre:
                ruta = os.path.join(carpeta, nombre)
                if os.path.exists(ruta):
                    return ruta
        return None

    def _cargar_todos_los_gestos(self):
        cargados = {1: {}, 2: {}}
        for jug_id, mapa in GESTOS_ARCHIVOS.items():
            for gesto_key, filename in mapa.items():
                if gesto_key == "rol":
                    continue
                ruta = self._resolver_ruta_gesto(filename, jugador_id=jug_id)
                img = self._cargar_textura(ruta, TAM_GESTO_PX) if ruta else None
                if img is not None:
                    self._refs_imagenes.append(img)
                cargados[jug_id][gesto_key] = img
        return cargados

    def _limpiar_chat_gestos(self):
        for w in self.frame_mensajes_chat.winfo_children():
            w.destroy()
        self.canvas_chat.yview_moveto(0.0)

    def _jugador_emisor_gesto_actual(self):
        if self.modo == "servidor":
            return 1
        if self.modo == "cliente":
            return 2
        if self.modo == "tutorial":
            return 1
        if self.modo == "local":
            return getattr(self, "jug", 1)
        return 1

    def _construir_botones_gesto(self):
        for w in self.grid_botones_gesto.winfo_children():
            w.destroy()
        self.botones_gesto.clear()

        for idx, gesto_key in enumerate(GESTOS_ORDEN):
            btn = tk.Button(
                self.grid_botones_gesto,
                text="",
                bg="#eaf2f8",
                activebackground="#d6eaf8",
                relief="raised",
                bd=1,
                cursor="hand2",
                command=lambda gk=gesto_key: self.enviar_gesto_jugador(gk),
            )
            btn.grid(row=idx // 3, column=idx % 3, padx=2, pady=2)
            self.botones_gesto[gesto_key] = btn

        self._refrescar_panel_gestos()

    def _refrescar_panel_gestos(self):
        emisor = self._jugador_emisor_gesto_actual()
        habilitado = self.modo in ("local", "servidor", "cliente", "tutorial")
        for gesto_key, btn in self.botones_gesto.items():
            img = self.imagenes_gestos.get(emisor, {}).get(gesto_key)
            if img is not None:
                btn.config(
                    image=img,
                    text="",
                    width=TAM_GESTO_PX - 6,
                    height=TAM_GESTO_PX - 6,
                    state="normal" if habilitado else "disabled",
                )
            else:
                btn.config(
                    image="",
                    text="",
                    width=5,
                    height=2,
                    state="normal" if habilitado else "disabled",
                )

    def enviar_gesto_jugador(self, gesto_key, jugador_id=None, nombre_override=None, emitir_red=True):
        if self.modo is None:
            return
        jug_id = jugador_id if jugador_id in (1, 2) else self._jugador_emisor_gesto_actual()
        if nombre_override:
            nombre = nombre_override
        elif self.modo == "local":
            nombre = self.nombre_jugador(jug_id)
        elif self.modo in ("servidor", "cliente"):
            nombre = self.mi_nombre if jug_id == (1 if self.modo == "servidor" else 2) else self.nombre_rival
        else:
            nombre = "Jugador 1"

        self.registrar_gesto_en_chat(jug_id, nombre, gesto_key)

        if emitir_red and self.modo in ("servidor", "cliente") and self.conexion_activa:
            self.enviar_json({
                "tipo": "gesto_chat",
                "jugador_id": jug_id,
                "nombre": nombre,
                "gesto": gesto_key,
            })

    def registrar_gesto_en_chat(self, jugador_id, nombre, gesto_key):
        bg_burbuja = "#ebf5fb" if jugador_id == 1 else "#fdedec"
        burbuja = tk.Frame(
            self.frame_mensajes_chat,
            bg=bg_burbuja,
            relief="groove",
            bd=1,
            padx=4,
            pady=4,
        )
        burbuja.pack(fill="x", padx=4, pady=3)

        img = self.imagenes_gestos.get(jugador_id, {}).get(gesto_key)
        if img is not None:
            tk.Label(burbuja, image=img, bg=bg_burbuja).pack()

        hijos = self.frame_mensajes_chat.winfo_children()
        if len(hijos) > MAX_GESTOS_CHAT:
            for w in hijos[: len(hijos) - MAX_GESTOS_CHAT]:
                w.destroy()

        self.frame_mensajes_chat.update_idletasks()
        self.canvas_chat.yview_moveto(1.0)

    # ---------------- MODO TUTORIAL ----------------

    def iniciar_tutorial(self):
        self.cancelar_transicion_pendiente()
        self.modo = "tutorial"
        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None
        self.ataques_extra = 0
        self.barcos_colocados_idx = set()
        self.preview_celdas = []
        self.activo = True
        self.orient = "H"
        self.btn_orient.config(text="Orientación: Horizontal", state="disabled")
        self.btn_reiniciar.config(state="normal", text="Volver al menú")
        self._limpiar_chat_gestos()
        self._refrescar_panel_gestos()
        self._refrescar_dock_barcos()
        self._mostrar_panel_mini(False)
        if not self.guia_tutorial.winfo_ismapped():
            self.guia_tutorial.pack(pady=(6, 2), fill="x", before=self.btn_orient.master)

        self._resetear_demo_tutorial(
            aviso="Tutorial listo: haz clic en un poder a la izquierda y pruébalo en el tablero."
        )

    def _resetear_demo_tutorial(self, aviso=""):
        self.barcos_demo = [[(4, 3), (4, 4), (4, 5)]]
        self.disparos_demo = set()
        self.poderes_demo = {
            "otro_ataque": 2,
            "disparo_aleatorio": 2,
            "cruz_fuego": 2,
            "linea_fuego": 2,
            "minas": 2,
        }
        self.historial_linea_demo = []
        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None
        self.ataques_extra = 0
        self.aplicar_tema_jugador(1)
        self.subtitulo_red.config(text="Modo: Tutorial de Poderes")
        self._refrescar_panel_izquierdo(self.poderes_demo, True)
        self._dibujar_demo_tutorial()
        self.info.config(
            text=f"{aviso}\nBarco central de 3 casillas colocado en fila 5 (cols 4-6). Si hundes el barco, se reinicia la demo."
        )

    def _dibujar_demo_tutorial(self):
        ocupadas = self.celdas_ocupadas_lista(self.barcos_demo)
        hundidas = self.celdas_hundidas_lista(self.barcos_demo, self.disparos_demo)
        mapa_barcos = self._mapa_segmentos(self.barcos_demo)
        for f in range(N):
            for c in range(N):
                if (f, c) in self.disparos_demo:
                    self.pintar_celda_descubierta(f, c, ocupadas, hundidas, {}, mapa_barcos, 1)
                elif (f, c) in ocupadas:
                    self._pintar_barco(f, c, mapa_barcos, 1, "#5499c7")
                else:
                    self._set_celda(f, c, C_VACIO)

    def _activar_poder_tutorial(self, tipo_poder):
        inv = self.poderes_demo
        if inv.get(tipo_poder, 0) <= 0:
            self.info.config(text="Sin cargas de ese poder en la demo. Reiniciando cargas...")
            self._resetear_demo_tutorial("Cargas restauradas.")
            return

        if tipo_poder == "disparo_aleatorio":
            objetivos_posibles = self.casillas_barco_sin_disparar(self.barcos_demo, self.disparos_demo)
            if not objetivos_posibles:
                self._resetear_demo_tutorial("¡Barco central hundido con Tiro certero! Demo reiniciada.")
                return
            inv["disparo_aleatorio"] -= 1
            tf, tc = random.choice(objetivos_posibles)
            self._ejecutar_disparo_tutorial([(tf, tc)], f"Tiro certero -> ({tf+1},{tc+1})")
        elif tipo_poder == "minas":
            objetivos = self.celdas_minas_aleatorias(self.disparos_demo, cantidad=10)
            if not objetivos:
                self._resetear_demo_tutorial("Mapa completo detonado. Demo reiniciada.")
                return
            inv["minas"] -= 1
            self._ejecutar_disparo_tutorial(objetivos, f"Minas ({len(objetivos)} casillas)")
        elif tipo_poder == "otro_ataque":
            inv["otro_ataque"] -= 1
            self.ataques_extra += 1
            self._refrescar_panel_izquierdo(self.poderes_demo, True)
            self.info.config(text=f"Demo Doble tiro: tienes {self.ataques_extra} disparo(s) extra disponible(s).")
        elif tipo_poder == "cruz_fuego":
            inv["cruz_fuego"] -= 1
            self.poder_armado = "cruz_fuego"
            self._refrescar_panel_izquierdo(self.poderes_demo, True)
            self.info.config(text="Demo Mega explosión (3x3): haz clic en una casilla del tablero.")
        elif tipo_poder == "linea_fuego":
            inv["linea_fuego"] -= 1
            self.poder_armado = "linea_fuego"
            direccion = self.elegir_direccion_linea_fuego(self.historial_linea_demo)
            self.linea_fuego_dir_pendiente = direccion
            self._refrescar_panel_izquierdo(self.poderes_demo, True)
            dir_txt = "HORIZONTAL (fila)" if direccion == "H" else "VERTICAL (columna)"
            self.info.config(text=f"Demo Línea de fuego ({dir_txt}): haz clic en una casilla del tablero.")

    def _disparar_tutorial(self, f, c):
        poder_usado = self.poder_armado
        dir_linea = self.linea_fuego_dir_pendiente
        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None

        if poder_usado == "cruz_fuego":
            objetivos = self.celdas_cruz(f, c)
            etiqueta = f"Mega explosión 3x3 en ({f+1},{c+1})"
        elif poder_usado == "linea_fuego":
            objetivos = self.celdas_linea_fuego(f, c, dir_linea or "H")
            etiqueta = f"Línea de fuego en ({f+1},{c+1})"
        else:
            if (f, c) in self.disparos_demo:
                self.info.config(text="Ya disparaste ahí en la demo. Elige otra casilla.")
                return
            objetivos = [(f, c)]
            etiqueta = f"Disparo en ({f+1},{c+1})"

        self._ejecutar_disparo_tutorial(objetivos, etiqueta)

    def _ejecutar_disparo_tutorial(self, objetivos, etiqueta):
        resultados = []
        for tf, tc in objetivos:
            if (tf, tc) in self.disparos_demo:
                continue
            res, msg, _, _ = self.evaluar_disparo(tf, tc, self.barcos_demo, self.disparos_demo)
            resultados.append(f"({tf+1},{tc+1}): {msg}")

        self._dibujar_demo_tutorial()
        if self.barcos_restantes_lista(self.barcos_demo, self.disparos_demo) == 0:
            self.enviar_gesto_jugador("risa", jugador_id=1, nombre_override="Jugador 1", emitir_red=False)
            self._resetear_demo_tutorial(f"¡{etiqueta} hundió el barco central! Demo reiniciada.")
            return

        extra_msg = f" (Queda {self.ataques_extra - 1} disparo extra)" if self.ataques_extra > 0 else ""
        if self.ataques_extra > 0:
            self.ataques_extra -= 1

        self._refrescar_panel_izquierdo(self.poderes_demo, True)
        resumen = " / ".join(resultados) if resultados else "Sin casillas nuevas."
        self.info.config(text=f"[{etiqueta}] {resumen}{extra_msg}")

    # ---------------- NOMBRES Y PANTALLA FINAL ----------------

    def _pedir_nombre(self, titulo, mensaje, defecto):
        nombre = simpledialog.askstring(titulo, mensaje, initialvalue=defecto, parent=self.root)
        if nombre is None or not nombre.strip():
            return defecto
        return nombre.strip()[:20]

    def nombre_jugador(self, p):
        return self.nombres_jugadores.get(p, f"Jugador {p}")

    def mostrar_pantalla_final(self, ganador_nombre, nombre_j1, pts_j1, nombre_j2, pts_j2):
        self.cancelar_transicion_pendiente()
        self._ocultar_ghost_arrastre()
        self.activo = False
        self.pantalla_inicio.pack_forget()
        self.pantalla_juego.pack_forget()
        self.lbl_ganador_final.config(text=f"¡Ganador: {ganador_nombre}!")
        self.lbl_p1_final.config(text=f"{nombre_j1} (Marino): {pts_j1} puntos")
        self.lbl_p2_final.config(text=f"{nombre_j2} (Pirata): {pts_j2} puntos")
        self.pantalla_final.pack(fill="both", expand=True)

    # ---------------- ASTILLERO Y ARRASTRE DE BARCOS ----------------

    def _construir_dock_barcos(self):
        for w in self.contenedor_fichas_barcos.winfo_children():
            w.destroy()
        self.widgets_barco_dock.clear()

        for idx, largo in enumerate(LARGOS):
            card = tk.Frame(
                self.contenedor_fichas_barcos,
                bg="#ebf5fb",
                padx=6,
                pady=4,
                relief="groove",
                bd=2,
                cursor="hand2",
            )
            card.grid(row=0, column=idx, padx=4, pady=2)

            lbl = tk.Label(
                card,
                text=f"Barco {largo}",
                font=("Arial", 8, "bold"),
                bg="#ebf5fb",
                fg="#154360",
            )
            lbl.pack(pady=(0, 2))

            celdas_frame = tk.Frame(card, bg="#ebf5fb", width=TAM_DOCK_PX * largo, height=TAM_DOCK_PX)
            celdas_frame.pack()
            celdas_frame.pack_propagate(False)
            barra = tk.Label(celdas_frame, bg="#1f618d", relief="raised", bd=1)
            barra.pack(fill="both", expand=True)

            self.widgets_barco_dock[idx] = {
                "card": card,
                "lbl": lbl,
                "barra": barra,
                "largo": largo,
            }

            for widget in (card, lbl, celdas_frame, barra):
                widget.bind("<ButtonPress-1>", lambda e, i=idx: self._on_press_ficha_barco(e, i))

        self._refrescar_dock_barcos()

    def _esta_en_fase_colocacion(self):
        return (
            getattr(self, "activo", False)
            and self.modo in ("local", "servidor", "cliente")
            and self.btn_orient["state"] == "normal"
            and len(self.barcos_colocados_idx) < len(LARGOS)
        )

    def _siguiente_barco_disponible(self):
        for i in range(len(LARGOS)):
            if i not in self.barcos_colocados_idx:
                return i
        return None

    def _refrescar_dock_barcos(self):
        en_colocacion = self._esta_en_fase_colocacion()
        if en_colocacion:
            if not self.dock_barcos.winfo_ismapped():
                self.dock_barcos.pack(pady=(8, 2), fill="x", before=self.btn_orient.master)
            if self.barco_seleccionado_idx in self.barcos_colocados_idx or self.barco_seleccionado_idx is None:
                self.barco_seleccionado_idx = self._siguiente_barco_disponible()
        else:
            if self.dock_barcos.winfo_ismapped():
                self.dock_barcos.pack_forget()

        jug = self.jugador_local_actual()
        color_barco = ESTILO_JUGADOR.get(jug, {"barco": C_BARCO})["barco"]

        for idx, info in self.widgets_barco_dock.items():
            usado = idx in self.barcos_colocados_idx
            seleccionado = (idx == self.barco_seleccionado_idx) and not usado

            if usado:
                bg_card, fg_lbl, bg_seg = "#eaeded", "#7f8c8d", "#bdc3c7"
                estado_txt = f"Barco {info['largo']} ✓"
            elif seleccionado:
                bg_card, fg_lbl, bg_seg = "#fef9e7", "#7d6608", color_barco
                estado_txt = f"Barco {info['largo']} *"
            else:
                bg_card, fg_lbl, bg_seg = "#ebf5fb", "#154360", color_barco
                estado_txt = f"Barco {info['largo']}"

            info["card"].config(
                bg=bg_card,
                relief="solid" if seleccionado else "groove",
                bd=2 if seleccionado else 1,
            )
            info["lbl"].config(text=estado_txt, bg=bg_card, fg=fg_lbl)
            img = self._dock_img(jug, info["largo"], "usado" if usado else "normal")
            if img is not None:
                info["barra"].config(image=img, bg=bg_card, relief="flat", bd=0)
            else:
                info["barra"].config(image="", bg=bg_seg, relief="raised", bd=1)

    def _on_press_ficha_barco(self, event, idx):
        if not self._esta_en_fase_colocacion() or idx in self.barcos_colocados_idx:
            return
        self.barco_seleccionado_idx = idx
        self.arrastrando_idx = idx
        self._refrescar_dock_barcos()
        self._mostrar_ghost_arrastre(event.x_root, event.y_root, LARGOS[idx])
        self.info.config(
            text=f"Arrastrando Barco de {LARGOS[idx]} casillas ({'Horizontal' if self.orient == 'H' else 'Vertical'}). Suéltalo sobre el tablero."
        )

    def _mostrar_ghost_arrastre(self, x_root, y_root, largo):
        self._ocultar_ghost_arrastre()
        ghost = tk.Toplevel(self.root)
        ghost.overrideredirect(True)
        try:
            ghost.attributes("-alpha", 0.85)
        except Exception:
            pass
        frame = tk.Frame(ghost, bg="#154360", padx=2, pady=2)
        frame.pack()
        img = self._ghost_img(self.jugador_local_actual(), largo, self.orient)
        if img is not None:
            tk.Label(frame, image=img, bd=0, bg="#154360").pack()
        elif self.orient == "H":
            for _ in range(largo):
                tk.Label(frame, width=3, height=1, bg="#2e86c1", relief="raised", bd=1).pack(side="left", padx=1)
        else:
            for _ in range(largo):
                tk.Label(frame, width=3, height=1, bg="#2e86c1", relief="raised", bd=1).pack(side="top", pady=1)
        ghost.geometry(f"+{x_root + 12}+{y_root + 12}")
        self.drag_ghost = ghost

    def _ocultar_ghost_arrastre(self):
        if self.drag_ghost is not None:
            try:
                self.drag_ghost.destroy()
            except Exception:
                pass
            self.drag_ghost = None

    def _obtener_celda_bajo_cursor(self, x_root, y_root):
        origen = self.celdas_frames[0][0]
        ox, oy = origen.winfo_rootx(), origen.winfo_rooty()
        paso_x = self.celdas_frames[0][1].winfo_rootx() - ox
        paso_y = self.celdas_frames[1][0].winfo_rooty() - oy
        if paso_x <= 0 or paso_y <= 0:
            return None
        dx, dy = x_root - ox, y_root - oy
        if dx < 0 or dy < 0:
            return None
        c, f = dx // paso_x, dy // paso_y
        if f >= N or c >= N:
            return None
        if dx - c * paso_x >= TAM_CASILLA_PX or dy - f * paso_y >= TAM_CASILLA_PX:
            return None
        return int(f), int(c)

    def _on_arrastrar_motion(self, event):
        if self.arrastrando_idx is None:
            return
        if self.drag_ghost is not None:
            self.drag_ghost.geometry(f"+{event.x_root + 12}+{event.y_root + 12}")
        celda = self._obtener_celda_bajo_cursor(event.x_root, event.y_root)
        if celda is not None:
            self._actualizar_preview_colocacion(celda[0], celda[1], LARGOS[self.arrastrando_idx])
        else:
            self._limpiar_preview_colocacion()

    def _on_soltar_en_celda(self, event, f, c):
        if self.arrastrando_idx is not None and self._esta_en_fase_colocacion():
            idx = self.arrastrando_idx
            self.arrastrando_idx = None
            self._ocultar_ghost_arrastre()
            self._limpiar_preview_colocacion()
            self.barco_seleccionado_idx = idx
            self._intentar_colocar_en(f, c, idx)
            return "break"
        return None

    def _on_soltar_global(self, event):
        if self.arrastrando_idx is None:
            return
        idx = self.arrastrando_idx
        self.arrastrando_idx = None
        self._ocultar_ghost_arrastre()
        self._limpiar_preview_colocacion()
        if self._esta_en_fase_colocacion():
            celda = self._obtener_celda_bajo_cursor(event.x_root, event.y_root)
            if celda is not None:
                self.barco_seleccionado_idx = idx
                self._intentar_colocar_en(celda[0], celda[1], idx)

    def _on_enter_celda(self, f, c):
        if not self._esta_en_fase_colocacion():
            return
        idx = self.arrastrando_idx if self.arrastrando_idx is not None else self.barco_seleccionado_idx
        if idx is not None and idx not in self.barcos_colocados_idx:
            self._actualizar_preview_colocacion(f, c, LARGOS[idx])

    def _on_leave_celda(self, f, c):
        if self.arrastrando_idx is None:
            self._limpiar_preview_colocacion()

    def _limpiar_preview_colocacion(self):
        for ff, cc in self.preview_celdas:
            self._aplicar_celda(ff, cc, self._base[ff][cc])
        self.preview_celdas = []
        self._preview_clave = None

    def _actualizar_preview_colocacion(self, f, c, largo):
        clave = (f, c, self.orient, largo)
        if clave == self._preview_clave:
            return
        self._limpiar_preview_colocacion()
        barcos_actuales = self.barcos[self.jug] if self.modo == "local" else self.mis_barcos
        ocupadas = self.celdas_ocupadas_lista(barcos_actuales)
        celdas = []
        valida = True
        for k in range(largo):
            ff = f if self.orient == "H" else f + k
            cc = c + k if self.orient == "H" else c
            if 0 <= ff < N and 0 <= cc < N:
                celdas.append((ff, cc))
                if (ff, cc) in ocupadas:
                    valida = False
            else:
                valida = False

        color_prev = C_PREVIEW_OK if valida else C_PREVIEW_BAD
        for ff, cc in celdas:
            self._aplicar_celda(ff, cc, (color_prev, "", "black", None))
        self.preview_celdas = celdas
        self.preview_valida = valida
        self._preview_clave = clave

    # ---------------- RED COMPARTIDA, PANTALLAS Y HUD ----------------

    @staticmethod
    def obtener_ip_local():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except Exception:
            try:
                return socket.gethostbyname(socket.gethostname())
            except Exception:
                return "127.0.0.1"
        finally:
            s.close()

    @staticmethod
    def _activar_nodelay(sock):
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except Exception:
            pass

    def enviar_json(self, payload):
        if not self.sock:
            return
        data = (json.dumps(payload) + "\n").encode("utf-8")
        self.sock.sendall(data)

    def bucle_recepcion(self):
        buffer = b""
        try:
            while self.conexion_activa and self.sock:
                chunk = self.sock.recv(4096)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    linea, buffer = buffer.split(b"\n", 1)
                    if linea.strip():
                        msg = json.loads(linea.decode("utf-8"))
                        self.root.after(0, self.procesar_mensaje_red, msg)
        except Exception:
            pass
        finally:
            if self.conexion_activa:
                self.conexion_activa = False
                self.root.after(0, self.manejar_desconexion)

    def manejar_desconexion(self):
        self.activo = False
        self._ocultar_ghost_arrastre()
        self.arrastrando_idx = None
        self._refrescar_panel_izquierdo(None, False)
        self._refrescar_panel_gestos()
        self._refrescar_dock_barcos()
        self.btn_reiniciar.config(state="normal")
        self.subtitulo_red.config(text=f"Modo: {self.modo.capitalize()} (Desconectado)")
        self.info.config(text=f"Se perdió la conexión con {self.nombre_rival}.")
        self.lbl_ip.config(text=self.lbl_ip.cget("text") + "\n(Desconectado)")
        messagebox.showwarning("Conexión cerrada", "La conexión de red se interrumpió.")

    def cerrar_sockets(self):
        self.conexion_activa = False
        for s in (self.sock, self.server_sock):
            if s:
                try:
                    s.close()
                except Exception:
                    pass
        self.sock = None
        self.server_sock = None

    def cerrar_app(self):
        self.cancelar_transicion_pendiente()
        self._ocultar_ghost_arrastre()
        self.cerrar_sockets()
        self.root.destroy()

    def _mostrar_ip(self, linea1, linea2=""):
        texto = linea1 if not linea2 else f"{linea1}\n{linea2}"
        self.lbl_ip.config(text=texto)
        self.lbl_ip.place(relx=1.0, x=-6, y=4, anchor="ne")
        self.lbl_ip.lift()

    def _ocultar_ip(self):
        self.lbl_ip.place_forget()

    def _ofrecer_instalar_pillow(self):
        texto = (
            "Para ver las texturas hace falta Pillow, y este Python no lo tiene.\n\n"
            f"Python en uso:\n{sys.executable}\n\n"
            f"Error: {PIL_ERROR}\n\n"
            "¿Quieres que lo instale ahora en este Python?"
        )
        print(texto)
        if not messagebox.askyesno("Texturas de barcos", texto):
            return
        try:
            self.root.config(cursor="watch")
            self.root.update_idletasks()
            res = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade", "pillow"],
                capture_output=True,
                text=True,
                timeout=300,
            )
            salida = (res.stdout + "\n" + res.stderr).strip()[-700:]
            ok = res.returncode == 0
        except Exception as e:
            ok, salida = False, str(e)
        finally:
            self.root.config(cursor="")
        if ok:
            messagebox.showinfo(
                "Pillow instalado",
                "Pillow se instaló correctamente.\n\nCierra el juego y ábrelo de nuevo para ver las texturas.",
            )
        elif "externally-managed" in salida or "managed by uv" in salida:
            carpeta = os.path.dirname(os.path.abspath(__file__))
            messagebox.showerror(
                "Python gestionado por uv",
                "Este Python está gestionado por uv y no permite instalar paquetes con pip.\n\n"
                "Cierra el juego y ejecútalo con uv desde una terminal:\n\n"
                f"cd \"{carpeta}\"\n"
                f"uv run --python 3.13 --with pillow {os.path.basename(os.path.abspath(__file__))}",
            )
        else:
            messagebox.showerror(
                "No se pudo instalar Pillow",
                f"{salida}\n\nPrueba manualmente en una terminal:\n\"{sys.executable}\" -m pip install pillow",
            )

    def _avisar_texturas(self):
        if self._aviso_texturas_mostrado:
            return
        self._aviso_texturas_mostrado = True
        lineas = []
        if not PIL_OK:
            self._ofrecer_instalar_pillow()
            return
        for jug, nombre in ((1, "Marino"), (2, "Pirata")):
            for largo in (2, 3, 4, 5):
                self._base_barco(jug, largo)
                err = self._errores_texturas.get((jug, largo))
                if err:
                    lineas.append(f"• {nombre} {largo} casillas: {err}")
        if lineas:
            texto = "No se pudieron cargar algunas texturas de barcos:\n\n" + "\n".join(lineas)
            print(texto)
            messagebox.showwarning("Texturas de barcos", texto)

    def _mostrar_pantalla_juego(self):
        self._avisar_texturas()
        self.pantalla_inicio.pack_forget()
        self.pantalla_final.pack_forget()
        self.pantalla_juego.pack(fill="both", expand=True)

    def _elegir_modo_inicio(self, opcion):
        self._ocultar_ip()
        self._mostrar_pantalla_juego()
        if opcion == "local":
            self.iniciar_local()
        elif opcion == "servidor":
            self.iniciar_servidor()
        elif opcion == "cliente":
            self.iniciar_cliente()
        elif opcion == "tutorial":
            self.iniciar_tutorial()

    def volver_a_elegir_modo(self):
        self.menu_modo()

    def _cargar_textura(self, ruta, tam_px):
        if not ruta or not os.path.exists(ruta):
            return None
        try:
            from PIL import Image, ImageTk  # type: ignore

            img = Image.open(ruta).convert("RGBA").resize((tam_px, tam_px), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception:
            try:
                img = tk.PhotoImage(file=ruta)
                w, h = img.width(), img.height()
                if w > tam_px and h > tam_px:
                    sx = max(1, round(w / tam_px))
                    sy = max(1, round(h / tam_px))
                    img = img.subsample(sx, sy)
                return img
            except Exception:
                return None

    def cancelar_transicion_pendiente(self):
        if self.after_transicion is not None:
            try:
                self.root.after_cancel(self.after_transicion)
            except Exception:
                pass
            self.after_transicion = None

    def jugador_local_actual(self):
        if self.modo == "servidor":
            return 1
        if self.modo == "cliente":
            return 2
        if self.modo == "tutorial":
            return 1
        return getattr(self, "jug", None)

    def aplicar_tema_jugador(self, jugador):
        if jugador in ESTILO_JUGADOR:
            estilo = ESTILO_JUGADOR[jugador]
            self.info.config(fg=estilo["color_texto"])
            self.subtitulo_red.config(fg=estilo["color_texto"])
        else:
            self.info.config(fg="black")
            self.subtitulo_red.config(fg="black")

    def pintar_celda_descubierta(self, f, c, ocupadas, hundidas, poderes_descubiertos, mapa_seg=None, jug=None):
        celda = (f, c)
        if celda in poderes_descubiertos:
            poder = poderes_descubiertos[celda]
            self._set_celda(f, c, PODERES_COLORES.get(poder, C_AGUA), "★", PODERES_TEXTO_COLOR.get(poder, "white"))
        elif celda in ocupadas:
            hundida = celda in hundidas
            img = None
            datos = mapa_seg.get(celda) if mapa_seg else None
            if datos:
                img = self._segmento_tk(jug, datos[0], datos[1], datos[2], "hundido" if hundida else "tocado")
            self._set_celda(f, c, C_HUNDIDO if hundida else C_TOCADO, "X", "white", img)
        else:
            self._set_celda(f, c, C_AGUA, "•", "white")

    def _refrescar_panel_izquierdo(self, inventario, habilitado):
        for clave, btn in self.botones_poder_izq.items():
            cant = inventario.get(clave, 0) if inventario else 0
            icono = PODERES_ICONOS[clave]
            nombre = PODERES_NOMBRES[clave]
            btn.config(
                text=f"{icono}  {nombre}\nCantidad: {cant}",
                state="normal" if (habilitado and cant > 0) else "disabled",
            )

    def actualizar_hud_poderes_local(self):
        if self.modo != "local" or not hasattr(self, "jug"):
            self._refrescar_panel_izquierdo(None, False)
            return
        inv = self.poderes_jug[self.jug]
        puede_usar = (
            getattr(self, "activo", False)
            and self.btn_orient["state"] == "disabled"
            and sum(inv.values()) > 0
        )
        self._refrescar_panel_izquierdo(inv, puede_usar)

    def actualizar_hud_poderes_red(self):
        if self.modo not in ("servidor", "cliente") or not hasattr(self, "mis_poderes"):
            self._refrescar_panel_izquierdo(None, False)
            return
        puede_usar = (
            getattr(self, "activo", False)
            and self.btn_orient["state"] == "disabled"
            and sum(self.mis_poderes.values()) > 0
        )
        self._refrescar_panel_izquierdo(self.mis_poderes, puede_usar)

    def menu_modo(self):
        self.cancelar_transicion_pendiente()
        self.cerrar_sockets()
        self._ocultar_ghost_arrastre()
        self.arrastrando_idx = None
        self.preview_celdas = []
        self._preview_clave = None
        self.barcos_hundidos_enemigo = []
        self._mostrar_panel_mini(False)
        self.barcos_colocados_idx = set()
        self.barco_seleccionado_idx = 0
        self.activo = False
        self.modo = None
        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None
        if self.guia_tutorial.winfo_ismapped():
            self.guia_tutorial.pack_forget()
        self.btn_reiniciar.config(text="Jugar de nuevo")
        self.aplicar_tema_jugador(None)
        self.subtitulo_red.config(text="Modo: Sin seleccionar")
        self.btn_orient.config(state="disabled")
        self.btn_reiniciar.config(state="disabled")
        self._limpiar_chat_gestos()
        self._refrescar_panel_gestos()
        self._refrescar_panel_izquierdo(None, False)
        self._refrescar_dock_barcos()
        self.limpiar_tablero(C_OCULTO)
        self._ocultar_ip()
        self.pantalla_juego.pack_forget()
        self.pantalla_final.pack_forget()
        self.pantalla_inicio.pack(fill="both", expand=True)

    def limpiar_tablero(self, color=C_OCULTO):
        self.preview_celdas = []
        self._preview_clave = None
        for f in range(N):
            for c in range(N):
                self._set_celda(f, c, color)

    def cambiar_orient(self):
        if self.orient == "H":
            self.orient = "V"
            self.btn_orient.config(text="Orientación: Vertical")
        else:
            self.orient = "H"
            self.btn_orient.config(text="Orientación: Horizontal")
        if self.arrastrando_idx is not None:
            self._mostrar_ghost_arrastre(
                self.root.winfo_pointerx(),
                self.root.winfo_pointery(),
                LARGOS[self.arrastrando_idx],
            )
        if self.preview_celdas:
            f0, c0 = self.preview_celdas[0]
            idx = self.arrastrando_idx if self.arrastrando_idx is not None else self.barco_seleccionado_idx
            if idx is not None and idx not in self.barcos_colocados_idx:
                self._actualizar_preview_colocacion(f0, c0, LARGOS[idx])

    # ---------------- PODERES Y MODO LOCAL ----------------

    def activar_poder_directo(self, tipo_poder):
        if self.modo == "tutorial":
            self._activar_poder_tutorial(tipo_poder)
            return
        if not getattr(self, "activo", False) or self.btn_orient["state"] != "disabled":
            return
        if self.modo == "local":
            inv = self.poderes_jug[self.jug]
            if inv.get(tipo_poder, 0) <= 0:
                return
            self._aplicar_poder(tipo_poder, inv, es_local=True)
        elif self.modo in ("servidor", "cliente"):
            inv = self.mis_poderes
            if inv.get(tipo_poder, 0) <= 0:
                return
            self._aplicar_poder(tipo_poder, inv, es_local=False)

    def _aplicar_poder(self, tipo_poder, inv, es_local):
        if tipo_poder == "disparo_aleatorio":
            self._usar_disparo_aleatorio(inv, es_local)
        elif tipo_poder == "cruz_fuego":
            inv["cruz_fuego"] -= 1
            self.poder_armado = "cruz_fuego"
            if es_local:
                self.actualizar_hud_poderes_local()
            else:
                self.actualizar_hud_poderes_red()
            self.info.config(text="¡Mega explosión (3x3) lista! Haz clic en una casilla para detonar el bloque.")
        elif tipo_poder == "linea_fuego":
            inv["linea_fuego"] -= 1
            self.poder_armado = "linea_fuego"
            historial = (
                self.historial_linea_fuego[self.jug]
                if es_local
                else self.mi_historial_linea_fuego
            )
            direccion = self.elegir_direccion_linea_fuego(historial)
            self.linea_fuego_dir_pendiente = direccion
            if es_local:
                self.actualizar_hud_poderes_local()
            else:
                self.actualizar_hud_poderes_red()
            dir_txt = "HORIZONTAL (fila completa)" if direccion == "H" else "VERTICAL (columna completa)"
            self.info.config(
                text=f"¡Línea de fuego aleatoria: {dir_txt}! Haz clic en una casilla para quemar la línea."
            )
        elif tipo_poder == "minas":
            self._usar_minas(inv, es_local)
        elif tipo_poder == "otro_ataque":
            inv["otro_ataque"] -= 1
            self.ataques_extra = getattr(self, "ataques_extra", 0) + 1
            if es_local:
                self.actualizar_hud_poderes_local()
            else:
                self.actualizar_hud_poderes_red()
            self.info.config(text="¡Doble tiro activado! Tendrás un disparo adicional en este turno.")

    def _usar_minas(self, inv, es_local):
        if es_local:
            objetivos = self.celdas_minas_aleatorias(self.disparos[self.enemigo], cantidad=10)
            if not objetivos:
                self.info.config(text="No quedan casillas disponibles en el mapa para detonar Minas.")
                return
            inv["minas"] -= 1
            self._ejecutar_disparos_local(objetivos, etiqueta_poder=f"Minas ({len(objetivos)} casillas)")
        elif self.modo == "servidor":
            objetivos = self.celdas_minas_aleatorias(self.disparos_al_cliente, cantidad=10)
            if not objetivos:
                self.info.config(text="No quedan casillas disponibles en el mapa para detonar Minas.")
                return
            inv["minas"] -= 1
            quedan_extras = self.ataques_extra > 0
            if quedan_extras:
                self.ataques_extra -= 1
            self.activo = False
            self._refrescar_panel_izquierdo(self.mis_poderes, False)
            self.resolver_disparo_servidor(objetivos, origen="servidor", mantuvo_extra=quedan_extras)
        else:
            objetivos = self.celdas_minas_aleatorias(set(self.estado_enemigo.keys()), cantidad=10)
            if not objetivos:
                self.info.config(text="No quedan casillas disponibles en el mapa para detonar Minas.")
                return
            inv["minas"] -= 1
            quedan_extras = self.ataques_extra > 0
            if quedan_extras:
                self.ataques_extra -= 1
            self.activo = False
            self._refrescar_panel_izquierdo(self.mis_poderes, False)
            self.enviar_json({"tipo": "disparo", "objetivos": objetivos, "extra": quedan_extras})
            self.info.config(text=f"Activaste 'Minas' ({len(objetivos)} casillas aleatorias). Esperando resultado...")

    def _usar_disparo_aleatorio(self, inv, es_local):
        if es_local:
            objetivos_posibles = self.casillas_barco_sin_disparar(
                self.barcos[self.enemigo], self.disparos[self.enemigo]
            )
            if not objetivos_posibles:
                self.info.config(text="No quedan casillas de barcos rivales intactas para Tiro certero.")
                return
            inv["disparo_aleatorio"] -= 1
            tf, tc = random.choice(objetivos_posibles)
            self.disparar_local(tf, tc)
        elif self.modo == "servidor":
            objetivos_posibles = self.casillas_barco_sin_disparar(
                self.barcos_cliente, self.disparos_al_cliente
            )
            if not objetivos_posibles:
                self.info.config(text="No quedan casillas de barcos rivales intactas para Tiro certero.")
                return
            inv["disparo_aleatorio"] -= 1
            tf, tc = random.choice(objetivos_posibles)
            self.disparar_red(tf, tc)
        else:
            inv["disparo_aleatorio"] -= 1
            quedan_extras = self.ataques_extra > 0
            if quedan_extras:
                self.ataques_extra -= 1
            self.activo = False
            self._refrescar_panel_izquierdo(self.mis_poderes, False)
            self.enviar_json({"tipo": "poder_disparo_aleatorio", "extra": quedan_extras})
            self.info.config(text="Activaste 'Tiro certero'. Esperando resultado...")

    def iniciar_local(self):
        self.cancelar_transicion_pendiente()
        self.modo = "local"
        n1 = self._pedir_nombre("Nombre del Jugador 1 (Marino)", "Ingresa el nombre del Jugador 1:", "Capitan 1")
        n2 = self._pedir_nombre("Nombre del Jugador 2 (Pirata)", "Ingresa el nombre del Jugador 2:", "Capitan 2")
        self.nombres_jugadores = {1: n1, 2: n2}

        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None
        self.ataques_extra = 0
        self.subtitulo_red.config(text=f"Modo: Local ({n1} [Marino] vs {n2} [Pirata])")
        self.barcos = {1: [], 2: []}
        self.disparos = {1: set(), 2: set()}
        self.casillas_poder = {1: {}, 2: {}}
        self.poderes_descubiertos = {1: {}, 2: {}}
        self.poderes_jug = {1: inventario_vacio(), 2: inventario_vacio()}
        self.historial_linea_fuego = {1: [], 2: []}
        self.orient = "H"
        self.btn_orient.config(text="Orientación: Horizontal")
        self.btn_reiniciar.config(state="disabled")
        self._limpiar_chat_gestos()
        self._refrescar_panel_izquierdo(self.poderes_jug[1], False)
        self.empezar_colocacion_local(1)

    def empezar_colocacion_local(self, p):
        self.jug = p
        self.aplicar_tema_jugador(p)
        self.barcos_colocados_idx = set()
        self.barco_seleccionado_idx = 0
        self.arrastrando_idx = None
        self.preview_celdas = []
        self._preview_clave = None
        self._mostrar_panel_mini(False)
        self.activo = True
        self.btn_orient.config(state="normal")
        self._refrescar_panel_izquierdo(self.poderes_jug[p], False)
        self._refrescar_panel_gestos()
        self._refrescar_dock_barcos()
        self.dibujar_propio_local(p)
        otro_nombre = self.nombre_jugador(3 - p)
        mi_nombre = self.nombre_jugador(p)
        rol = GESTOS_ARCHIVOS[p]["rol"]
        self.info.config(
            text=f"{mi_nombre} ({rol}): selecciona o arrastra tu Barco de {LARGOS[0]} casillas.\n({otro_nombre} no debe mirar)"
        )

    def dibujar_propio_local(self, p):
        estilo = ESTILO_JUGADOR[p]
        ocupadas = self.celdas_ocupadas_lista(self.barcos[p])
        hundidas = self.celdas_hundidas_lista(self.barcos[p], self.disparos[p])
        descubiertos = self.poderes_descubiertos.get(p, {})
        mapa_barcos = self._mapa_segmentos(self.barcos[p])
        for f in range(N):
            for c in range(N):
                if (f, c) in self.disparos[p]:
                    self.pintar_celda_descubierta(f, c, ocupadas, hundidas, descubiertos, mapa_barcos, p)
                elif (f, c) in ocupadas:
                    self._pintar_barco(f, c, mapa_barcos, p, estilo["barco"])
                else:
                    self._set_celda(f, c, estilo["vacio"])

    def _intentar_colocar_en(self, f, c, idx_barco):
        if idx_barco is None or idx_barco in self.barcos_colocados_idx:
            return
        largo = LARGOS[idx_barco]
        if self.modo == "local":
            celdas, error = self.validar_y_construir_barco(f, c, largo, self.barcos[self.jug])
            if error:
                self.info.config(text=error)
                return
            self.barcos[self.jug].append(celdas)
            self.preview_celdas = []
            self._preview_clave = None
            self.barcos_colocados_idx.add(idx_barco)
            self.barco_seleccionado_idx = self._siguiente_barco_disponible()
            self.dibujar_propio_local(self.jug)
            self._refrescar_dock_barcos()

            mi_nombre = self.nombre_jugador(self.jug)
            if len(self.barcos_colocados_idx) < len(LARGOS):
                sig_largo = LARGOS[self.barco_seleccionado_idx]
                self.info.config(
                    text=f"{mi_nombre}: barco colocado. Selecciona o arrastra tu barco de {sig_largo} casillas."
                )
            else:
                self.casillas_poder[self.jug] = self.generar_casillas_poder(self.barcos[self.jug])
                self.activo = False
                self.btn_orient.config(state="disabled")
                self._refrescar_dock_barcos()
                if self.jug == 1:
                    otro_nombre = self.nombre_jugador(2)
                    self.info.config(text=f"¡Barcos de {mi_nombre} listos! Pasando a {otro_nombre}...")
                    self.after_transicion = self.root.after(700, lambda: self.empezar_colocacion_local(2))
                else:
                    n1 = self.nombre_jugador(1)
                    self.info.config(text=f"¡Barcos de {mi_nombre} listos! Iniciando turno de {n1}...")
                    self.after_transicion = self.root.after(700, lambda: self.empezar_turno_local(1))
        else:
            celdas, error = self.validar_y_construir_barco(f, c, largo, self.mis_barcos)
            if error:
                self.info.config(text=error)
                return
            self.mis_barcos.append(celdas)
            self.preview_celdas = []
            self._preview_clave = None
            self.barcos_colocados_idx.add(idx_barco)
            self.barco_seleccionado_idx = self._siguiente_barco_disponible()
            self.dibujar_propio_red()
            self._refrescar_dock_barcos()

            if len(self.barcos_colocados_idx) < len(LARGOS):
                sig_largo = LARGOS[self.barco_seleccionado_idx]
                self.info.config(
                    text=f"{self.mi_nombre}: barco colocado. Selecciona o arrastra tu barco de {sig_largo} casillas."
                )
            else:
                self.mis_casillas_poder = self.generar_casillas_poder(self.mis_barcos)
                self.activo = False
                self.btn_orient.config(state="disabled")
                self._refrescar_dock_barcos()
                if self.modo == "servidor":
                    self.mi_colocacion_lista = True
                    self.enviar_json({"tipo": "barcos_listos", "barcos": self.mis_barcos, "nombre": self.mi_nombre})
                    self.verificar_inicio_servidor()
                else:
                    self.enviar_json({"tipo": "barcos_listos", "barcos": self.mis_barcos, "nombre": self.mi_nombre})
                    self.info.config(text=f"Barcos de {self.mi_nombre} colocados. Esperando a {self.nombre_rival}...")

    def empezar_turno_local(self, p):
        self.jug = p
        self.enemigo = 3 - p
        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None
        self.ataques_extra = 0
        self.aplicar_tema_jugador(p)
        self.activo = True
        self._refrescar_panel_gestos()
        self._refrescar_dock_barcos()
        self.dibujar_enemigo_local(self.enemigo, atacante=p)
        self._mostrar_panel_mini(True)
        self._dibujar_mini(self.barcos[p], self.disparos[p], p)
        self.actualizar_hud_poderes_local()
        mi_nombre = self.nombre_jugador(p)
        enemigo_nombre = self.nombre_jugador(self.enemigo)
        self.info.config(
            text=f"Turno de {mi_nombre}: haz clic para disparar.\n"
                 f"Barcos restantes de {enemigo_nombre}: {self.barcos_restantes_lista(self.barcos[self.enemigo], self.disparos[self.enemigo])}"
        )

    def dibujar_enemigo_local(self, enemigo, atacante=None):
        vacio_base = ESTILO_JUGADOR[atacante]["vacio"] if atacante in ESTILO_JUGADOR else C_VACIO
        ocupadas = self.celdas_ocupadas_lista(self.barcos[enemigo])
        hundidas = self.celdas_hundidas_lista(self.barcos[enemigo], self.disparos[enemigo])
        descubiertos = self.poderes_descubiertos.get(enemigo, {})
        barcos_hundidos = [
            b for b in self.barcos[enemigo]
            if all(tuple(cel) in self.disparos[enemigo] for cel in b)
        ]
        mapa_hundidos = self._mapa_segmentos(barcos_hundidos)
        for f in range(N):
            for c in range(N):
                if (f, c) in self.disparos[enemigo]:
                    self.pintar_celda_descubierta(f, c, ocupadas, hundidas, descubiertos, mapa_hundidos, enemigo)
                else:
                    self._set_celda(f, c, vacio_base)

    def disparar_local(self, f, c):
        poder_usado = self.poder_armado
        dir_linea = self.linea_fuego_dir_pendiente
        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None

        if poder_usado is None and (f, c) in self.disparos[self.enemigo]:
            self.info.config(text="Ya disparaste ahí. Elige otra casilla.")
            self.actualizar_hud_poderes_local()
            return

        if poder_usado == "cruz_fuego":
            objetivos = self.celdas_cruz(f, c)
        elif poder_usado == "linea_fuego":
            objetivos = self.celdas_linea_fuego(f, c, dir_linea or "H")
        else:
            objetivos = [(f, c)]

        self._ejecutar_disparos_local(objetivos)

    def _ejecutar_disparos_local(self, objetivos, etiqueta_poder=None):
        mensajes = []
        poderes_ganados_atacante = []
        hubo_hundido = False

        for tf, tc in objetivos:
            if (tf, tc) in self.disparos[self.enemigo]:
                continue
            res, msg, _, pod = self.evaluar_disparo(
                tf,
                tc,
                self.barcos[self.enemigo],
                self.disparos[self.enemigo],
                self.casillas_poder[self.enemigo],
                self.poderes_descubiertos[self.enemigo],
            )
            if res == "hundido":
                hubo_hundido = True
            mensajes.append(f"({tf+1},{tc+1}): {msg}")
            if pod:
                self.poderes_jug[self.jug][pod] += 1
                poderes_ganados_atacante.append(PODERES_NOMBRES[pod])

        self.dibujar_enemigo_local(self.enemigo, atacante=self.jug)

        if self.barcos_restantes_lista(self.barcos[self.enemigo], self.disparos[self.enemigo]) == 0:
            self.enviar_gesto_jugador("risa", jugador_id=self.jug, emitir_red=False)
            self.enviar_gesto_jugador("triste", jugador_id=self.enemigo, emitir_red=False)
            pts_1 = self.calcular_puntos_hundidos(self.barcos[2], self.disparos[2])
            pts_2 = self.calcular_puntos_hundidos(self.barcos[1], self.disparos[1])
            self.mostrar_pantalla_final(
                self.nombre_jugador(self.jug),
                self.nombre_jugador(1),
                pts_1,
                self.nombre_jugador(2),
                pts_2,
            )
            return

        if hubo_hundido:
            self.enviar_gesto_jugador("feliz", jugador_id=self.jug, emitir_red=False)
            self.enviar_gesto_jugador("enojado", jugador_id=self.enemigo, emitir_red=False)

        mi_nombre = self.nombre_jugador(self.jug)
        extra_txt = (
            f" | ¡{mi_nombre} obtuvo: {', '.join(poderes_ganados_atacante)}!"
            if poderes_ganados_atacante else ""
        )
        resumen = " / ".join(mensajes) if len(mensajes) > 1 else (mensajes[0] if mensajes else "Sin casillas nuevas.")
        if etiqueta_poder:
            resumen = f"[{etiqueta_poder}] {resumen}"

        if self.ataques_extra > 0:
            self.ataques_extra -= 1
            self.activo = True
            self.actualizar_hud_poderes_local()
            self.info.config(text=f"{resumen}{extra_txt}\n¡Te queda {self.ataques_extra + 1} disparo(s) más en este turno!")
            return

        self.activo = False
        self._refrescar_panel_izquierdo(self.poderes_jug[self.jug], False)
        siguiente = self.enemigo
        sig_nombre = self.nombre_jugador(siguiente)
        self.info.config(text=f"{resumen}{extra_txt}\nCambiando al turno de {sig_nombre}...")
        self.after_transicion = self.root.after(1100, lambda: self.empezar_turno_local(siguiente))

    def preparar_colocacion_red(self, aviso):
        jug = self.jugador_local_actual()
        self.aplicar_tema_jugador(jug)
        self.barcos_colocados_idx = set()
        self.barco_seleccionado_idx = 0
        self.arrastrando_idx = None
        self.preview_celdas = []
        self._preview_clave = None
        self._mostrar_panel_mini(False)
        self.activo = True
        self.btn_orient.config(state="normal")
        self._refrescar_panel_izquierdo(self.mis_poderes, False)
        self._refrescar_panel_gestos()
        self._refrescar_dock_barcos()
        self.dibujar_propio_red()
        rol = GESTOS_ARCHIVOS[jug]["rol"]
        self.info.config(
            text=f"{aviso} {self.mi_nombre} ({rol}): selecciona o arrastra tu Barco de {LARGOS[0]} casillas."
        )

    def dibujar_propio_red(self):
        jug = self.jugador_local_actual()
        estilo = ESTILO_JUGADOR.get(jug, {"barco": C_BARCO, "vacio": C_VACIO})
        ocupadas = self.celdas_ocupadas_lista(self.mis_barcos)
        hundidas = self.celdas_hundidas_lista(self.mis_barcos, self.disparos_sobre_mi)
        descubiertos = getattr(self, "mis_poderes_descubiertos", {})
        mapa_barcos = self._mapa_segmentos(self.mis_barcos)
        for f in range(N):
            for c in range(N):
                if (f, c) in self.disparos_sobre_mi:
                    self.pintar_celda_descubierta(f, c, ocupadas, hundidas, descubiertos, mapa_barcos, jug)
                elif (f, c) in ocupadas:
                    self._pintar_barco(f, c, mapa_barcos, jug, estilo["barco"])
                else:
                    self._set_celda(f, c, estilo["vacio"])

    def _registrar_hundido(self, celdas):
        barco = sorted(tuple(cel) for cel in celdas)
        if barco and barco not in self.barcos_hundidos_enemigo:
            self.barcos_hundidos_enemigo.append(barco)

    def dibujar_ataque_red(self):
        jug = self.jugador_local_actual()
        vacio_base = ESTILO_JUGADOR[jug]["vacio"] if jug in ESTILO_JUGADOR else C_VACIO
        descubiertos = (
            getattr(self, "poderes_descubiertos_cliente", {})
            if self.modo == "servidor"
            else getattr(self, "poderes_descubiertos_servidor", {})
        )
        enemigo = 3 - jug if jug in (1, 2) else 2
        mapa_hundidos = self._mapa_segmentos(self.barcos_hundidos_enemigo)
        for f in range(N):
            for c in range(N):
                if (f, c) in descubiertos:
                    poder = descubiertos[(f, c)]
                    self._set_celda(f, c, PODERES_COLORES.get(poder, C_AGUA), "★", PODERES_TEXTO_COLOR.get(poder, "white"))
                    continue
                estado = self.estado_enemigo.get((f, c))
                if estado == "hundido":
                    datos = mapa_hundidos.get((f, c))
                    img = self._segmento_tk(enemigo, datos[0], datos[1], datos[2], "hundido") if datos else None
                    self._set_celda(f, c, C_HUNDIDO, "X", "white", img)
                elif estado == "tocado":
                    self._set_celda(f, c, C_TOCADO, "X", "white")
                elif estado == "agua":
                    self._set_celda(f, c, C_AGUA, "•", "white")
                else:
                    self._set_celda(f, c, vacio_base)

    def disparar_red(self, f, c):
        poder_usado = self.poder_armado
        dir_linea = self.linea_fuego_dir_pendiente
        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None

        if poder_usado is None and (f, c) in self.estado_enemigo:
            self.info.config(text="Ya disparaste ahí. Elige otra casilla.")
            self.actualizar_hud_poderes_red()
            return

        if poder_usado == "cruz_fuego":
            objetivos = self.celdas_cruz(f, c)
        elif poder_usado == "linea_fuego":
            objetivos = self.celdas_linea_fuego(f, c, dir_linea or "H")
        else:
            objetivos = [(f, c)]

        quedan_extras = self.ataques_extra > 0
        if quedan_extras:
            self.ataques_extra -= 1

        self.activo = False
        self._refrescar_panel_izquierdo(self.mis_poderes, False)

        if self.modo == "cliente":
            self.enviar_json({"tipo": "disparo", "objetivos": objetivos, "extra": quedan_extras})
            self.info.config(text=f"Disparo enviado. Esperando respuesta de {self.nombre_rival}...")
        elif self.modo == "servidor":
            self.resolver_disparo_servidor(objetivos, origen="servidor", mantuvo_extra=quedan_extras)

    def procesar_mensaje_red(self, msg):
        tipo = msg.get("tipo")

        if tipo == "gesto_chat":
            self.registrar_gesto_en_chat(
                msg.get("jugador_id", 1),
                msg.get("nombre", self.nombre_rival),
                msg.get("gesto", "feliz"),
            )
            return

        if tipo == "saludo_nombre":
            self.nombre_rival = msg.get("nombre", self.nombre_rival)
            if self.modo == "servidor":
                self.nombres_jugadores = {1: self.mi_nombre, 2: self.nombre_rival}
            else:
                self.nombres_jugadores = {1: self.nombre_rival, 2: self.mi_nombre}
            self._refrescar_panel_gestos()
            return

        if self.modo == "servidor":
            self.procesar_mensaje_servidor(msg)
        elif self.modo == "cliente":
            self.procesar_mensaje_cliente(msg)

    def clic(self, f, c):
        if not self.activo or self.modo is None:
            return

        if self.modo == "tutorial":
            self._disparar_tutorial(f, c)
            return

        if self._esta_en_fase_colocacion():
            idx = self.barco_seleccionado_idx
            if idx is None or idx in self.barcos_colocados_idx:
                idx = self._siguiente_barco_disponible()
            self._intentar_colocar_en(f, c, idx)
            return

        if self.modo == "local":
            self.disparar_local(f, c)
        else:
            self.disparar_red(f, c)


if __name__ == "__main__":
    root = tk.Tk()
    BatallaNaval(root)
    root.mainloop()
