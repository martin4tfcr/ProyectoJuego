import random

N = 10
LARGOS = [2, 2, 3, 3, 3, 4, 5]
PUERTO_DEFECTO = 5000

TAM_CASILLA_PX = 42   # tamaño FIJO de cada casilla del tablero (px)
TAM_DOCK_PX = 30      # alto de las texturas en el astillero (px)
TAM_MINI_PX = 16      # tamaño de cada casilla del panel "Mi flota" (px)
TAM_GESTO_PX = 52
MAX_GESTOS_CHAT = 40  # burbujas máximas en el historial de gestos

C_VACIO = "#d6eaf8"
C_BARCO = "#34495e"
C_TOCADO = "#e74c3c"
C_HUNDIDO = "#7f8c8d"
C_AGUA = "#5dade2"
C_OCULTO = "#bdc3c7"
C_PREVIEW_OK = "#58d68d"
C_PREVIEW_BAD = "#ec7063"

RAREZA_PODERES = {
    "otro_ataque": 3,
    "disparo_aleatorio": 3,
    "cruz_fuego": 2,
    "linea_fuego": 2,
    "minas": 2,
}

ORDEN_PODERES = [
    "otro_ataque",
    "disparo_aleatorio",
    "cruz_fuego",
    "linea_fuego",
    "minas",
]

PODERES_NOMBRES = {
    "otro_ataque": "Doble tiro",
    "disparo_aleatorio": "Tiro certero",
    "cruz_fuego": "Mega explosión",
    "linea_fuego": "Línea de fuego",
    "minas": "Minas",
}

PODERES_DESCRIPCION = {
    "otro_ataque": "Otorga 1 disparo adicional en el mismo turno.",
    "disparo_aleatorio": "Impacta automáticamente en una casilla de barco rival intacta.",
    "cruz_fuego": "Explota un bloque de 3x3 alrededor de la casilla elegida.",
    "linea_fuego": "Quema una fila o columna completa (alterna dirección en la partida).",
    "minas": "Detona hasta 10 casillas aleatorias sin disparar en el mapa.",
}

PODERES_COLORES = {
    "otro_ataque": "#f4d03f",
    "disparo_aleatorio": "#eb984e",
    "cruz_fuego": "#8e44ad",
    "linea_fuego": "#e67e22",
    "minas": "#2c3e50",
}

PODERES_TEXTO_COLOR = {
    "otro_ataque": "#1c2833",
    "disparo_aleatorio": "#1c2833",
    "cruz_fuego": "#ffffff",
    "linea_fuego": "#ffffff",
    "minas": "#ffffff",
}

PODERES_ICONOS = {
    "otro_ataque": "⚡⚡",
    "disparo_aleatorio": "🎯",
    "cruz_fuego": "✚",
    "linea_fuego": "🔥",
    "minas": "💣",
}

GESTOS_ORDEN = ["feliz", "risa", "sorprendido", "enojado", "triste"]

GESTOS_ARCHIVOS = {
    1: {
        "rol": "Marino",
        "enojado": "marino enojado.jpg",
        "feliz": "marino feliz.jpg",
        "risa": "marino risa.jpg",
        "sorprendido": "marino sorprendido.jpg",
        "triste": "marino triste.jpg",
    },
    2: {
        "rol": "Pirata",
        "enojado": "pirata enojado.jpg",
        "feliz": "pirata feliz.jpg",
        "risa": "pirata risa.jpg",
        "sorprendido": "pirata sorprendido.jpg",
        "triste": "Pirata triste.jpg",
    },
}

BARCOS_ARCHIVOS = {
    1: {
        2: "marinos 2 casillas.png",
        3: "marinos 3 casillas.jpg",
        4: "marinos 4 casillas.jpg",
        5: "marinos 5 casillas.jpg",
    },
    2: {
        2: "Pirata 2 casillas.png",
        3: "Pirata 3 casillas.jpg",
        4: "Pirata 4 casillas.jpg",
        5: "Pirata 5 casillas.jpg",
    },
}

ESTILO_JUGADOR = {
    1: {
        "nombre": "Jugador 1",
        "color_texto": "#1b4f72",
        "barco": "#1f618d",
        "vacio": "#d6eaf8",
    },
    2: {
        "nombre": "Jugador 2",
        "color_texto": "#78281f",
        "barco": "#922b21",
        "vacio": "#fadbd8",
    },
}


def inventario_vacio():
    return {clave: 0 for clave in ORDEN_PODERES}


class GameLogic:
    def celdas_ocupadas_lista(self, barcos):
        ocupadas = set()
        for barco in barcos:
            for celda in barco:
                ocupadas.add(tuple(celda))
        return ocupadas

    def celdas_hundidas_lista(self, barcos, disparos):
        hundidas = set()
        for barco in barcos:
            celdas_barco = [tuple(celda) for celda in barco]
            if all(celda in disparos for celda in celdas_barco):
                for celda in celdas_barco:
                    hundidas.add(celda)
        return hundidas

    def casillas_barco_sin_disparar(self, barcos, disparos):
        ocupadas = self.celdas_ocupadas_lista(barcos)
        return [celda for celda in ocupadas if celda not in disparos]

    def validar_y_construir_barco(self, f, c, largo, barcos_actuales):
        celdas = []
        for k in range(largo):
            ff = f if self.orient == "H" else f + k
            cc = c + k if self.orient == "H" else c
            if ff < 0 or ff >= N or cc < 0 or cc >= N:
                return None, "El barco se sale del tablero. Prueba otra casilla u orientación."
            celdas.append((ff, cc))

        ocupadas = self.celdas_ocupadas_lista(barcos_actuales)
        for celda in celdas:
            if celda in ocupadas:
                return None, "Se cruza con tu otro barco. Prueba otra posición."

        return celdas, None

    def barcos_restantes_lista(self, barcos, disparos):
        restantes = 0
        for barco in barcos:
            if not all(tuple(celda) in disparos for celda in barco):
                restantes += 1
        return restantes

    def evaluar_disparo(
        self,
        f,
        c,
        barcos_objetivo,
        disparos_objetivo,
        mapa_poderes_objetivo=None,
        poderes_descubiertos=None,
    ):
        if (f, c) in disparos_objetivo:
            return "repetido", "¡Ya dispararon ahí!", [], None

        disparos_objetivo.add((f, c))
        poder_obtenido = None
        if mapa_poderes_objetivo and (f, c) in mapa_poderes_objetivo:
            poder_obtenido = mapa_poderes_objetivo.pop((f, c))
            if poderes_descubiertos is not None:
                poderes_descubiertos[(f, c)] = poder_obtenido

        for barco in barcos_objetivo:
            celdas_barco = [tuple(celda) for celda in barco]
            if (f, c) in celdas_barco:
                hundido = all(celda in disparos_objetivo for celda in celdas_barco)
                if hundido:
                    return (
                        "hundido",
                        f"¡TOCADO Y HUNDIDO! (barco de {len(celdas_barco)} casillas)",
                        celdas_barco,
                        poder_obtenido,
                    )
                return "tocado", "¡TOCADO!", [], poder_obtenido

        return "agua", "¡Agua!", [], poder_obtenido

    def celdas_cruz(self, f, c):
        celdas = []
        for df in (-1, 0, 1):
            for dc in (-1, 0, 1):
                ff, cc = f + df, c + dc
                if 0 <= ff < N and 0 <= cc < N:
                    celdas.append((ff, cc))
        return celdas

    def elegir_direccion_linea_fuego(self, historial):
        if "H" in historial and "V" not in historial:
            direccion = "V"
        elif "V" in historial and "H" not in historial:
            direccion = "H"
        else:
            direccion = random.choice(["H", "V"])
        historial.append(direccion)
        return direccion

    def celdas_linea_fuego(self, f, c, direccion):
        if direccion == "H":
            return [(f, col) for col in range(N)]
        return [(row, c) for row in range(N)]

    def celdas_minas_aleatorias(self, disparos_ya_hechos, cantidad=10):
        disponibles = [
            (r, col)
            for r in range(N)
            for col in range(N)
            if (r, col) not in disparos_ya_hechos
        ]
        if not disponibles:
            return []
        return random.sample(disponibles, min(cantidad, len(disponibles)))

    def calcular_puntos_hundidos(self, barcos_enemigos, disparos_hechos):
        puntos = 0
        for barco in barcos_enemigos:
            celdas = [tuple(c) for c in barco]
            if all(c in disparos_hechos for c in celdas):
                puntos += len(celdas)
        return puntos

    def generar_casillas_poder(self, barcos):
        ocupadas_barcos = self.celdas_ocupadas_lista(barcos)
        aguas_disponibles = [
            (f, c)
            for f in range(N)
            for c in range(N)
            if (f, c) not in ocupadas_barcos
        ]
        tipos = []
        for poder, cant in RAREZA_PODERES.items():
            tipos.extend([poder] * cant)

        cantidad = min(len(tipos), len(aguas_disponibles))
        elegidas = random.sample(aguas_disponibles, cantidad)
        random.shuffle(tipos)
        return {elegidas[i]: tipos[i] for i in range(cantidad)}

    def _mapa_segmentos(self, barcos):
        mapa = {}
        for barco in barcos:
            celdas = sorted(tuple(cel) for cel in barco)
            largo = len(celdas)
            if largo < 2:
                continue
            orient = "H" if celdas[0][0] == celdas[1][0] else "V"
            for idx, celda in enumerate(celdas):
                mapa[celda] = (largo, orient, idx)
        return mapa
