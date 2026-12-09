import socket
import threading
from tkinter import messagebox, simpledialog

from game_logic import C_OCULTO, PODERES_NOMBRES, PUERTO_DEFECTO, inventario_vacio


class ClienteTCP:
    def iniciar_cliente(self):
        self.modo = "cliente"
        self.mi_nombre = self._pedir_nombre("Tu nombre (Pirata)", "Ingresa tu nombre:", "Invitado")
        self.nombre_rival = "Anfitrion"
        self.nombres_jugadores = {1: self.nombre_rival, 2: self.mi_nombre}

        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None
        self.ataques_extra = 0
        self.aplicar_tema_jugador(2)
        self.mis_barcos = []
        self.mis_poderes = inventario_vacio()
        self.mi_historial_linea_fuego = []
        self.mis_casillas_poder = {}
        self.mis_poderes_descubiertos = {}
        self.poderes_descubiertos_servidor = {}
        self.disparos_sobre_mi = set()
        self.estado_enemigo = {}
        self.barcos_hundidos_enemigo = []
        self._mostrar_panel_mini(False)
        self.orient = "H"
        self.btn_orient.config(text="Orientación: Horizontal")
        self.btn_reiniciar.config(state="disabled")
        self._limpiar_chat_gestos()
        self._refrescar_panel_gestos()
        self._refrescar_panel_izquierdo(self.mis_poderes, False)
        self._refrescar_dock_barcos()
        self.limpiar_tablero(C_OCULTO)

        ip = simpledialog.askstring(
            "Cliente TCP",
            "IP del Servidor (ej. 127.0.0.1 o IP LAN):",
            initialvalue="127.0.0.1",
            parent=self.root,
        )
        if not ip:
            self.menu_modo()
            return
        puerto = simpledialog.askinteger(
            "Cliente TCP", "Puerto del Servidor:", initialvalue=PUERTO_DEFECTO, parent=self.root
        )
        if not puerto:
            self.menu_modo()
            return

        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(5)
            self.sock.connect((ip.strip(), puerto))
            self.sock.settimeout(None)
            self._activar_nodelay(self.sock)
            self.conexion_activa = True
            self.subtitulo_red.config(text=f"Modo: Cliente - {self.mi_nombre} [Pirata] ({ip.strip()}:{puerto})")
            self._mostrar_ip(f"Tu IPv4: {self.sock.getsockname()[0]}", f"Servidor: {ip.strip()}:{puerto}")
            self.enviar_json({"tipo": "saludo_nombre", "nombre": self.mi_nombre})
            threading.Thread(target=self.bucle_recepcion, daemon=True).start()
            self.preparar_colocacion_red("Conectado al servidor.")
        except Exception as e:
            messagebox.showerror("Error de conexión", f"No se pudo conectar al servidor:\n{e}")
            self.menu_modo()

    def procesar_mensaje_cliente(self, msg):
        tipo = msg.get("tipo")
        if tipo == "sin_objetivo_aleatorio":
            self.mis_poderes["disparo_aleatorio"] += 1
            if msg.get("mantuvo_extra"):
                self.ataques_extra += 1
            self.activo = True
            self.actualizar_hud_poderes_red()
            self.info.config(text="No había casillas de barco rivales intactas. Poder devuelto; sigue tu turno.")
        elif tipo == "esperar_turno":
            self._ocultar_ip()
            self.activo = False
            self.ataques_extra = 0
            self.dibujar_ataque_red()
            self._actualizar_mini_red()
            self.actualizar_hud_poderes_red()
            self.info.config(text=msg.get("mensaje", f"Turno de {self.nombre_rival}..."))
        elif tipo == "resultado_disparo_cliente":
            detalles = msg.get("detalles", [])
            for d in detalles:
                f, c = d["f"], d["c"]
                self.estado_enemigo[(f, c)] = d["resultado"]
                if d.get("poder"):
                    self.poderes_descubiertos_servidor[(f, c)] = d["poder"]
                if d["resultado"] == "hundido":
                    for hf, hc in d.get("celdas_hundidas", []):
                        self.estado_enemigo[(hf, hc)] = "hundido"
                    self._registrar_hundido(d.get("celdas_hundidas", []))
            ganados = msg.get("poderes_ganados", [])
            for p in ganados:
                self.mis_poderes[p] += 1
            self.dibujar_ataque_red()
            self.actualizar_hud_poderes_red()
            pod_txt = f" | ¡Obtuviste: {', '.join(PODERES_NOMBRES[p] for p in ganados)}!" if ganados else ""
            if msg.get("gano_cliente"):
                self.registrar_gesto_en_chat(2, self.mi_nombre, "risa")
                self.mostrar_pantalla_final(
                    self.mi_nombre,
                    self.nombre_rival,
                    msg.get("pts_srv", 0),
                    self.mi_nombre,
                    msg.get("pts_cli", 0),
                )
            elif msg.get("mantuvo_extra"):
                self.activo = True
                self.actualizar_hud_poderes_red()
                self.info.config(text=f"¡Doble tiro usado!{pod_txt} Haz clic para tu siguiente disparo.")
            else:
                self.activo = False
                self.actualizar_hud_poderes_red()
                resumen = (
                    " / ".join(f"({d['f']+1},{d['c']+1}): {d['mensaje']}" for d in detalles)
                    or "Sin casillas nuevas."
                )
                self.info.config(text=f"{resumen}{pod_txt}\nTurno de {self.nombre_rival}...")
        elif tipo == "resultado_mi_disparo":
            detalles = msg.get("detalles", [])
            for d in detalles:
                f, c = d["f"], d["c"]
                self.disparos_sobre_mi.add((f, c))
                if d.get("poder"):
                    self.mis_poderes_descubiertos[(f, c)] = d["poder"]
            poderes_rivales = msg.get("poderes_rivales_ganados", [])
            self._actualizar_mini_red()
            if msg.get("gano_servidor"):
                self.registrar_gesto_en_chat(2, self.mi_nombre, "triste")
                self.mostrar_pantalla_final(
                    self.nombre_rival,
                    self.nombre_rival,
                    msg.get("pts_srv", 0),
                    self.mi_nombre,
                    msg.get("pts_cli", 0),
                )
            elif msg.get("mantuvo_extra"):
                self.activo = False
                self.actualizar_hud_poderes_red()
                self.info.config(text=f"{self.nombre_rival} usó un doble tiro...")
            else:
                self.activo = True
                self.ataques_extra = 0
                self.dibujar_ataque_red()
                self.actualizar_hud_poderes_red()
                resumen = (
                    " / ".join(f"({d['f']+1},{d['c']+1}): {d['mensaje']}" for d in detalles)
                    or "Sin casillas nuevas."
                )
                pods_txt = (
                    f" | ¡{self.nombre_rival} obtuvo: {', '.join(poderes_rivales)}!"
                    if poderes_rivales else ""
                )
                self.info.config(
                    text=f"{self.nombre_rival} atacó -> {resumen}{pods_txt}\n¡Tu turno de disparar, {self.mi_nombre}!"
                )
