import random
import socket
import threading
from tkinter import messagebox, simpledialog

from game_logic import C_OCULTO, PODERES_NOMBRES, PUERTO_DEFECTO, inventario_vacio


class ServidorTCP:
    def iniciar_servidor(self):
        self.modo = "servidor"
        self.mi_nombre = self._pedir_nombre("Tu nombre (Marino)", "Ingresa tu nombre:", "Anfitrion")
        self.nombre_rival = "Invitado"
        self.nombres_jugadores = {1: self.mi_nombre, 2: self.nombre_rival}

        self.poder_armado = None
        self.linea_fuego_dir_pendiente = None
        self.ataques_extra = 0
        self.aplicar_tema_jugador(1)
        self.mis_barcos = []
        self.mis_poderes = inventario_vacio()
        self.mi_historial_linea_fuego = []
        self.mis_casillas_poder = {}
        self.mis_poderes_descubiertos = {}
        self.poderes_descubiertos_cliente = {}
        self.poderes_cliente = inventario_vacio()
        self.disparos_sobre_mi = set()
        self.disparos_al_cliente = set()
        self.estado_enemigo = {}
        self.barcos_hundidos_enemigo = []
        self._mostrar_panel_mini(False)
        self.cliente_listo = False
        self.mi_colocacion_lista = False
        self.orient = "H"
        self.btn_orient.config(text="Orientación: Horizontal")
        self.btn_reiniciar.config(state="disabled")
        self._limpiar_chat_gestos()
        self._refrescar_panel_gestos()
        self._refrescar_panel_izquierdo(self.mis_poderes, False)
        self._refrescar_dock_barcos()
        self.limpiar_tablero(C_OCULTO)

        puerto = simpledialog.askinteger(
            "Servidor TCP", "Puerto de escucha:", initialvalue=PUERTO_DEFECTO, parent=self.root
        )
        if not puerto:
            self.menu_modo()
            return

        try:
            self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_sock.bind(("0.0.0.0", puerto))
            self.server_sock.listen(1)
            self.conexion_activa = True
            self.subtitulo_red.config(text=f"Modo: Servidor - {self.mi_nombre} [Marino] (Puerto {puerto})")
            self._mostrar_ip(f"Tu IPv4: {self.obtener_ip_local()}:{puerto}", "Esperando rival...")
            self.info.config(text=f"{self.mi_nombre}: esperando que el otro jugador se conecte...")
            threading.Thread(target=self.esperar_cliente, daemon=True).start()
        except Exception as e:
            messagebox.showerror("Error de red", f"No se pudo iniciar el servidor:\n{e}")
            self.menu_modo()

    def esperar_cliente(self):
        try:
            conn, addr = self.server_sock.accept()
            self.sock = conn
            self._activar_nodelay(conn)
            try:
                mi_ip, mi_puerto = conn.getsockname()[:2]
            except Exception:
                mi_ip, mi_puerto = self.obtener_ip_local(), ""
            self.enviar_json({"tipo": "saludo_nombre", "nombre": self.mi_nombre})
            self.root.after(0, self._mostrar_ip, f"Tu IPv4: {mi_ip}:{mi_puerto}", f"Rival: {addr[0]}")
            self.root.after(0, self.preparar_colocacion_red, f"Conectado desde {addr[0]}.")
            self.bucle_recepcion()
        except Exception:
            if self.conexion_activa:
                self.root.after(0, self.manejar_desconexion)

    def verificar_inicio_servidor(self):
        if self.mi_colocacion_lista and self.cliente_listo:
            self._ocultar_ip()
            self.activo = True
            self.ataques_extra = 0
            self.dibujar_ataque_red()
            self._actualizar_mini_red()
            self.actualizar_hud_poderes_red()
            self.enviar_json({
                "tipo": "esperar_turno",
                "mensaje": f"{self.mi_nombre} tiene el primer turno.",
            })
            self.info.config(text=f"¡Ambos listos! Es tu turno, {self.mi_nombre}: haz clic para disparar.")
        else:
            self.info.config(text=f"Tus barcos están listos, {self.mi_nombre}. Esperando a {self.nombre_rival}...")

    def resolver_disparo_servidor(self, objetivos, origen, mantuvo_extra=False):
        if origen == "servidor":
            detalles = []
            poderes_ganados_servidor = []
            for tf, tc in objetivos:
                if (tf, tc) in self.disparos_al_cliente:
                    continue
                resultado, mensaje, celdas_hundidas, pod = self.evaluar_disparo(
                    tf,
                    tc,
                    self.barcos_cliente,
                    self.disparos_al_cliente,
                    self.casillas_poder_cliente,
                    self.poderes_descubiertos_cliente,
                )
                self.estado_enemigo[(tf, tc)] = resultado
                if resultado == "hundido":
                    for hf, hc in celdas_hundidas:
                        self.estado_enemigo[(hf, hc)] = "hundido"
                    self._registrar_hundido(celdas_hundidas)
                if pod:
                    self.mis_poderes[pod] += 1
                    poderes_ganados_servidor.append(pod)
                detalles.append({
                    "f": tf,
                    "c": tc,
                    "resultado": resultado,
                    "celdas_hundidas": celdas_hundidas,
                    "mensaje": mensaje,
                    "poder": pod,
                })

            self.dibujar_ataque_red()
            self.actualizar_hud_poderes_red()
            gano_servidor = self.barcos_restantes_lista(self.barcos_cliente, self.disparos_al_cliente) == 0
            pts_srv = self.calcular_puntos_hundidos(self.barcos_cliente, self.disparos_al_cliente)
            pts_cli = self.calcular_puntos_hundidos(self.mis_barcos, self.disparos_sobre_mi)

            self.enviar_json({
                "tipo": "resultado_mi_disparo",
                "detalles": detalles,
                "poderes_rivales_ganados": [PODERES_NOMBRES[p] for p in poderes_ganados_servidor],
                "gano_servidor": gano_servidor,
                "mantuvo_extra": mantuvo_extra,
                "pts_srv": pts_srv,
                "pts_cli": pts_cli,
            })

            if gano_servidor:
                self.registrar_gesto_en_chat(1, self.mi_nombre, "risa")
                self.mostrar_pantalla_final(
                    self.mi_nombre,
                    self.mi_nombre,
                    pts_srv,
                    self.nombre_rival,
                    pts_cli,
                )
            elif mantuvo_extra:
                self.activo = True
                self.actualizar_hud_poderes_red()
                pod_txt = (
                    f" | ¡Obtuviste: {', '.join(PODERES_NOMBRES[p] for p in poderes_ganados_servidor)}!"
                    if poderes_ganados_servidor else ""
                )
                self.info.config(text=f"¡Doble tiro usado!{pod_txt} Haz clic para tu siguiente disparo.")
            else:
                self.activo = False
                self.actualizar_hud_poderes_red()
                resumen = (
                    " / ".join(f"({d['f']+1},{d['c']+1}): {d['mensaje']}" for d in detalles)
                    or "Sin casillas nuevas."
                )
                pod_txt = (
                    f" | ¡Obtuviste: {', '.join(PODERES_NOMBRES[p] for p in poderes_ganados_servidor)}!"
                    if poderes_ganados_servidor else ""
                )
                self.info.config(text=f"{resumen}{pod_txt} Turno de {self.nombre_rival}...")
        else:
            detalles = []
            poderes_ganados_cliente = []
            for tf, tc in objetivos:
                if (tf, tc) in self.disparos_sobre_mi:
                    continue
                resultado, mensaje, celdas_hundidas, pod = self.evaluar_disparo(
                    tf,
                    tc,
                    self.mis_barcos,
                    self.disparos_sobre_mi,
                    self.mis_casillas_poder,
                    self.mis_poderes_descubiertos,
                )
                if pod:
                    self.poderes_cliente[pod] += 1
                    poderes_ganados_cliente.append(pod)
                detalles.append({
                    "f": tf,
                    "c": tc,
                    "resultado": resultado,
                    "celdas_hundidas": celdas_hundidas,
                    "mensaje": mensaje,
                    "poder": pod,
                })

            self._actualizar_mini_red()
            gano_cliente = self.barcos_restantes_lista(self.mis_barcos, self.disparos_sobre_mi) == 0
            pts_srv = self.calcular_puntos_hundidos(self.barcos_cliente, self.disparos_al_cliente)
            pts_cli = self.calcular_puntos_hundidos(self.mis_barcos, self.disparos_sobre_mi)

            self.enviar_json({
                "tipo": "resultado_disparo_cliente",
                "detalles": detalles,
                "poderes_ganados": poderes_ganados_cliente,
                "gano_cliente": gano_cliente,
                "mantuvo_extra": mantuvo_extra,
                "pts_srv": pts_srv,
                "pts_cli": pts_cli,
            })

            if gano_cliente:
                self.registrar_gesto_en_chat(1, self.mi_nombre, "triste")
                self.mostrar_pantalla_final(
                    self.nombre_rival,
                    self.mi_nombre,
                    pts_srv,
                    self.nombre_rival,
                    pts_cli,
                )
            elif mantuvo_extra:
                self.activo = False
                self.actualizar_hud_poderes_red()
                pod_txt = (
                    f" | {self.nombre_rival} obtuvo: {', '.join(PODERES_NOMBRES[p] for p in poderes_ganados_cliente)}."
                    if poderes_ganados_cliente else ""
                )
                self.info.config(text=f"{self.nombre_rival} usó un doble tiro...{pod_txt}")
            else:
                self.activo = True
                self.ataques_extra = 0
                self.dibujar_ataque_red()
                self.actualizar_hud_poderes_red()
                resumen = (
                    " / ".join(f"({d['f']+1},{d['c']+1}): {d['mensaje']}" for d in detalles)
                    or "Sin casillas nuevas."
                )
                pod_txt = (
                    f" | ¡{self.nombre_rival} obtuvo: {', '.join(PODERES_NOMBRES[p] for p in poderes_ganados_cliente)}!"
                    if poderes_ganados_cliente else ""
                )
                self.info.config(text=f"{self.nombre_rival} atacó -> {resumen}{pod_txt}\n¡Tu turno, {self.mi_nombre}!")

    def procesar_mensaje_servidor(self, msg):
        tipo = msg.get("tipo")
        if tipo == "barcos_listos":
            if msg.get("nombre"):
                self.nombre_rival = msg["nombre"]
                self.nombres_jugadores[2] = self.nombre_rival
            self.barcos_cliente = [[tuple(celda) for celda in barco] for barco in msg["barcos"]]
            self.casillas_poder_cliente = self.generar_casillas_poder(self.barcos_cliente)
            self.cliente_listo = True
            self.verificar_inicio_servidor()
        elif tipo == "poder_disparo_aleatorio":
            extra_cliente = msg.get("extra", False)
            objetivos_posibles = self.casillas_barco_sin_disparar(
                self.mis_barcos, self.disparos_sobre_mi
            )
            if not objetivos_posibles:
                self.enviar_json({
                    "tipo": "sin_objetivo_aleatorio",
                    "mantuvo_extra": extra_cliente,
                })
                return
            tf, tc = random.choice(objetivos_posibles)
            self.resolver_disparo_servidor([(tf, tc)], origen="cliente", mantuvo_extra=extra_cliente)
        elif tipo == "disparo":
            self.resolver_disparo_servidor(
                [(tuple(x)) for x in msg["objetivos"]],
                origen="cliente",
                mantuvo_extra=msg.get("extra", False),
            )
