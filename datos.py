"""Datos del restaurante: menú, pedidos, caja y estadísticas (sin nada de pantalla).

Usa PostgreSQL si hay una dirección de base de datos; si no, un archivo SQLite local.
"""
import re
import secrets
import sqlite3
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Bogota")
CATEGORIAS = ("Entradas", "Platos fuertes", "Bebidas", "Postres")
PAGOS = ("Efectivo", "Tarjeta", "Transferencia")
ACTIVOS = ("nuevo", "preparando", "listo")
CERRADOS = ("entregado", "cancelado")
MAX_CANTIDAD = 50
OPINIONES = ("Excelente", "Buena", "Regular", "Mala")
COLUMNAS_NUEVAS = (("recibido", "BIGINT"), ("calificado", "BIGINT"), ("calificacion", "TEXT"), ("comentario", "TEXT"))

TABLAS = (
    "CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS productos (
        id TEXT PRIMARY KEY, orden BIGINT NOT NULL, nombre TEXT NOT NULL, descripcion TEXT NOT NULL,
        precio BIGINT NOT NULL, categoria TEXT NOT NULL, disponible INTEGER NOT NULL DEFAULT 1,
        foto BYTEA, foto_v BIGINT NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS pedidos (
        id TEXT PRIMARY KEY, codigo TEXT NOT NULL, creado BIGINT NOT NULL, estado TEXT NOT NULL,
        modo TEXT NOT NULL, mesa INTEGER, direccion TEXT NOT NULL, referencia TEXT NOT NULL, mapa TEXT NOT NULL,
        nombre TEXT NOT NULL, celular TEXT NOT NULL, pago TEXT NOT NULL, nota TEXT NOT NULL,
        domicilio BIGINT NOT NULL, total BIGINT NOT NULL, minutos INTEGER, listo_a BIGINT, cobrado BIGINT)""",
    """CREATE TABLE IF NOT EXISTS pedido_items (
        pedido_id TEXT NOT NULL REFERENCES pedidos(id), nombre TEXT NOT NULL,
        precio BIGINT NOT NULL, cantidad INTEGER NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS pedidos_creado ON pedidos(creado)",
    "CREATE INDEX IF NOT EXISTS pedidos_cobrado ON pedidos(cobrado)",
    "CREATE INDEX IF NOT EXISTS items_pedido ON pedido_items(pedido_id)",
)
INICIALES = {"nombre": "Mi restaurante", "frase": "Elige, agrega al carrito y pide.",
             "mesas": "12", "domicilio": "5000", "recibe_domicilios": "1", "clave_cliente": ""}
EJEMPLOS = (
    ("Patacones con hogao", "Cuatro patacones crocantes con hogao casero.", 14000, "Entradas"),
    ("Empanadas de carne", "Tres unidades con ají de la casa.", 12000, "Entradas"),
    ("Bandeja paisa", "Frijoles, arroz, carne, chicharrón, huevo, tajadas y aguacate.", 34000, "Platos fuertes"),
    ("Mojarra frita", "Con arroz de coco, patacón y ensalada.", 38000, "Platos fuertes"),
    ("Limonada de coco", "Vaso grande, bien fría.", 12000, "Bebidas"),
    ("Jugo de lulo", "En agua o en leche.", 9000, "Bebidas"),
    ("Flan de caramelo", "Porción individual.", 10000, "Postres"),
)


class ErrorDatos(ValueError):
    """Un dato no es válido; el texto se le puede mostrar a la persona."""


def ahora_ms() -> int:
    return int(time.time() * 1000)


def hoy() -> date:
    return datetime.now(ZONA).date()


def fecha_local(ms) -> datetime:
    return datetime.fromtimestamp(int(ms) / 1000, ZONA)


def hora(ms) -> str:
    f = fecha_local(ms)
    return f"{f.hour % 12 or 12}:{f.minute:02d} {'a. m.' if f.hour < 12 else 'p. m.'}"


def pesos(n) -> str:
    return "$" + f"{round(n):,}".replace(",", ".")


def milis(dia: date) -> int:
    """Momento en que empieza ese día en Colombia."""
    return int(datetime(dia.year, dia.month, dia.day, tzinfo=ZONA).timestamp() * 1000)


def limpiar(valor, largo: int, falta: str = "") -> str:
    texto = " ".join(str(valor or "").split())[:largo]
    if falta and not texto:
        raise ErrorDatos(f"Falta {falta}.")
    return texto


def celular_internacional(celular: str) -> str:
    """Solo dígitos; a los celulares de 10 dígitos les pone el 57 de Colombia."""
    numeros = re.sub(r"\D", "", celular)
    return "57" + numeros if len(numeros) == 10 else numeros


class Datos:
    def __init__(self, direccion: str = "", archivo: str = "pedidos.db"):
        self.direccion, self.archivo = direccion, archivo
        self.permanente = bool(direccion)
        self._candado = threading.RLock()
        self._con = None
        with self._candado:
            for sentencia in TABLAS:
                self._hacer([(sentencia, ())])
            for columna, tipo in COLUMNAS_NUEVAS:  # bases creadas con versiones anteriores
                try:
                    self._leer(f"SELECT {columna} FROM pedidos LIMIT 1")
                except Exception:
                    self._hacer([(f"ALTER TABLE pedidos ADD COLUMN {columna} {tipo}", ())])
            if not self._leer("SELECT 1 AS x FROM ajustes WHERE clave='nombre'"):
                self._hacer(self._ejemplo())

    @staticmethod
    def _ejemplo() -> list:
        return ([("INSERT INTO ajustes VALUES (?, ?) ON CONFLICT DO NOTHING", (k, v)) for k, v in INICIALES.items()] +
                [("INSERT INTO productos (id, orden, nombre, descripcion, precio, categoria)"
                  " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING", (f"ejemplo{i}", i, *e))
                 for i, e in enumerate(EJEMPLOS)])

    def restaurar_ejemplo(self):
        """Deja la demostración como nueva. Nunca funciona con la base de datos real."""
        if self.permanente:
            raise ErrorDatos("Solo se puede restaurar la versión de demostración.")
        self._hacer([(f"DELETE FROM {t}", ()) for t in ("pedido_items", "pedidos", "productos", "ajustes")] +
                    self._ejemplo())

    # ---------- conexión ----------
    def _conexion(self):
        if self.permanente:
            import psycopg
            from psycopg.rows import dict_row
            if self._con is not None:
                try:  # la base gratuita se duerme y corta la conexión
                    self._con.execute("SELECT 1")
                except psycopg.Error:
                    self._con.close()
                    self._con = None
            if self._con is None:
                self._con = psycopg.connect(self.direccion, autocommit=True, row_factory=dict_row,
                                            prepare_threshold=None, connect_timeout=15)
        elif self._con is None:
            self._con = sqlite3.connect(self.archivo, check_same_thread=False, isolation_level=None, timeout=15)
            self._con.row_factory = sqlite3.Row
        return self._con

    def _sql(self, sentencia: str) -> str:
        return sentencia.replace("?", "%s") if self.permanente else sentencia

    def _leer(self, sentencia: str, valores=()) -> list[dict]:
        with self._candado:
            return [dict(f) for f in self._conexion().execute(self._sql(sentencia), valores).fetchall()]

    def _hacer(self, sentencias) -> int:
        """Ejecuta todo o nada. Devuelve cuántas filas cambió la última sentencia."""
        with self._candado:
            con = self._conexion()
            con.execute("BEGIN")
            try:
                for sentencia, valores in sentencias:
                    cambio = con.execute(self._sql(sentencia), valores).rowcount
                con.execute("COMMIT")
                return cambio
            except BaseException:
                con.execute("ROLLBACK")
                raise

    # ---------- ajustes y menú ----------
    def ajustes(self) -> dict:
        d = {**INICIALES, **{f["clave"]: f["valor"] for f in self._leer("SELECT clave, valor FROM ajustes")}}
        return {**d, "mesas": int(d["mesas"]), "domicilio": int(d["domicilio"]),
                "recibe_domicilios": d["recibe_domicilios"] == "1"}

    def guardar_ajustes(self, **nuevos):
        if "nombre" in nuevos:
            nuevos["nombre"] = limpiar(nuevos["nombre"], 60, "el nombre del restaurante")
        self._hacer([("INSERT INTO ajustes VALUES (?, ?) ON CONFLICT (clave) DO UPDATE SET valor=excluded.valor",
                      (k, str(int(v)) if isinstance(v, (bool, int)) else limpiar(v, 90)))
                     for k, v in nuevos.items() if k in INICIALES])

    def productos(self) -> list[dict]:
        return self._leer("SELECT id, nombre, descripcion, precio, categoria, disponible, foto_v"
                          " FROM productos ORDER BY orden, id")

    def foto(self, pid: str) -> bytes | None:
        f = self._leer("SELECT foto FROM productos WHERE id=?", (pid,))
        return bytes(f[0]["foto"]) if f and f[0]["foto"] else None

    def guardar_producto(self, pid, nombre, descripcion, precio, categoria, foto: bytes | None = None) -> str:
        if categoria not in CATEGORIAS:
            raise ErrorDatos("Elige una categoría.")
        if not 0 <= int(precio) <= 10**9:
            raise ErrorDatos("Revisa el precio.")
        campos = (limpiar(nombre, 70, "el nombre"), limpiar(descripcion, 240), int(precio), categoria)
        if pid:
            pasos = [("UPDATE productos SET nombre=?, descripcion=?, precio=?, categoria=? WHERE id=?", (*campos, pid))]
        else:
            pid = secrets.token_hex(6)
            pasos = [("INSERT INTO productos (id, orden, nombre, descripcion, precio, categoria)"
                      " VALUES (?, ?, ?, ?, ?, ?)", (pid, ahora_ms(), *campos))]
        if foto:
            pasos.append(("UPDATE productos SET foto=?, foto_v=? WHERE id=?", (foto, ahora_ms(), pid)))
        self._hacer(pasos)
        return pid

    def cambiar_disponible(self, pid: str, disponible: bool):
        self._hacer([("UPDATE productos SET disponible=? WHERE id=?", (int(disponible), pid))])

    def borrar_producto(self, pid: str):
        self._hacer([("DELETE FROM productos WHERE id=?", (pid,))])

    # ---------- pedidos ----------
    def crear_pedido(self, carrito: dict, modo, mesa, direccion, referencia, mapa, nombre, celular, pago, nota,
                     total_visto) -> str:
        conf = self.ajustes()
        nombre = limpiar(nombre, 60, "tu nombre")
        celular = limpiar(celular, 20, "tu celular")
        if not 7 <= len(re.sub(r"\D", "", celular)) <= 15:
            raise ErrorDatos("Revisa el celular: parece incompleto.")
        if pago not in PAGOS:
            raise ErrorDatos("Elige la forma de pago.")
        envio = 0
        if modo == "mesa":
            if not mesa or not 1 <= int(mesa) <= conf["mesas"]:
                raise ErrorDatos("Elige tu mesa.")
            mesa, direccion, referencia, mapa = int(mesa), "", "", ""
        elif modo == "domicilio" and conf["recibe_domicilios"]:
            mesa, envio = None, conf["domicilio"]
            direccion = limpiar(direccion, 160, "la dirección")
            referencia, mapa = limpiar(referencia, 160), limpiar(mapa, 400)
            if mapa and not re.match(r"https://[^\s<>\"']+$", mapa):
                raise ErrorDatos("El enlace de ubicación debe empezar por https://")
        else:
            raise ErrorDatos("Elige mesa o domicilio.")
        menu = {p["id"]: p for p in self.productos() if p["disponible"]}
        items = []
        for pid, n in carrito.items():
            if pid not in menu:
                raise ErrorDatos("Un producto de tu pedido se agotó. Revisa el menú.")
            if not 1 <= int(n) <= MAX_CANTIDAD:
                raise ErrorDatos("Revisa las cantidades.")
            items.append((menu[pid]["nombre"], int(menu[pid]["precio"]), int(n)))
        if not items:
            raise ErrorDatos("Tu pedido está vacío.")
        total = sum(p * n for _, p, n in items) + envio
        if total != total_visto:
            raise ErrorDatos("Un precio cambió. Revisa el nuevo total y envía otra vez.")
        recientes = self._leer("SELECT COUNT(*) AS n FROM pedidos WHERE celular=? AND creado>?",
                               (celular, ahora_ms() - 600_000))
        if recientes[0]["n"] >= 5:
            raise ErrorDatos("Ya enviaste varios pedidos. Espera unos minutos o habla con el restaurante.")
        oid = secrets.token_urlsafe(16)
        self._hacer([("INSERT INTO pedidos (id, codigo, creado, estado, modo, mesa, direccion, referencia, mapa,"
                      " nombre, celular, pago, nota, domicilio, total) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (oid, str(secrets.randbelow(9000) + 1000), ahora_ms(), "nuevo", modo, mesa, direccion,
                       referencia, mapa, nombre, celular, pago, limpiar(nota, 300), envio, total))] +
                    [("INSERT INTO pedido_items VALUES (?,?,?,?)", (oid, *i)) for i in items])
        return oid

    def pedido(self, oid: str) -> dict | None:
        f = self._leer("SELECT * FROM pedidos WHERE id=?", (str(oid)[:40],))
        return f[0] if f else None

    def pedidos(self, activos: bool = True) -> list[dict]:
        lista = self._leer(
            "SELECT * FROM pedidos WHERE estado NOT IN ('entregado','cancelado') ORDER BY creado" if activos else
            "SELECT * FROM pedidos WHERE estado IN ('entregado','cancelado') ORDER BY creado DESC LIMIT 50")
        items = defaultdict(list)
        if lista:
            marcas = ",".join("?" * len(lista))
            for i in self._leer(f"SELECT * FROM pedido_items WHERE pedido_id IN ({marcas})", [p["id"] for p in lista]):
                items[i["pedido_id"]].append(i)
        return [{**p, "items": items[p["id"]]} for p in lista]

    def cambiar_estado(self, oid: str, estado: str):
        if estado not in ACTIVOS + CERRADOS:
            raise ErrorDatos("Estado no válido.")
        # La venta entra a la caja al entregar; si se reabre o cancela, sale.
        if estado == "entregado":
            self._hacer([("UPDATE pedidos SET estado=?, cobrado=COALESCE(cobrado, ?) WHERE id=?",
                          (estado, ahora_ms(), oid))])
        else:
            self._hacer([("UPDATE pedidos SET estado=?, cobrado=NULL, recibido=NULL WHERE id=?", (estado, oid))])

    def confirmar_recibido(self, oid: str):
        """El cliente confirma; solo vale cuando el restaurante ya marcó la entrega."""
        self._hacer([("UPDATE pedidos SET recibido=? WHERE id=? AND estado='entregado' AND recibido IS NULL",
                      (ahora_ms(), oid))])

    def calificar(self, oid: str, calificacion: str, comentario: str = ""):
        if calificacion not in OPINIONES:
            raise ErrorDatos("Elige cómo te fue.")
        self._hacer([("UPDATE pedidos SET calificacion=?, comentario=?, calificado=?"
                      " WHERE id=? AND recibido IS NOT NULL AND calificacion IS NULL",
                      (calificacion, limpiar(comentario, 300), ahora_ms(), oid))])

    def opiniones(self) -> dict:
        cuenta = {f["calificacion"]: int(f["n"]) for f in self._leer(
            "SELECT calificacion, COUNT(*) AS n FROM pedidos WHERE calificacion IS NOT NULL GROUP BY calificacion")}
        return {"cuenta": {o: cuenta.get(o, 0) for o in OPINIONES},
                "lista": self._leer("SELECT * FROM pedidos WHERE calificacion IS NOT NULL"
                                    " ORDER BY calificado DESC LIMIT 50")}

    def poner_minutos(self, oid: str, minutos: int):
        self._hacer([("UPDATE pedidos SET minutos=?, listo_a=? WHERE id=?",
                      (int(minutos), ahora_ms() + int(minutos) * 60_000, oid))])

    # ---------- caja y estadísticas ----------
    def caja(self, dia: date) -> dict:
        rango = (milis(dia), milis(dia + timedelta(days=1)))
        ventas = self._leer("SELECT * FROM pedidos WHERE cobrado>=? AND cobrado<? ORDER BY cobrado DESC", rango)
        pagos = {p: sum(int(v["total"]) for v in ventas if v["pago"] == p) for p in PAGOS}
        abiertos = self._leer("SELECT total FROM pedidos WHERE estado NOT IN ('entregado','cancelado')")
        cancelados = self._leer("SELECT COUNT(*) AS n FROM pedidos WHERE estado='cancelado' AND creado>=? AND creado<?",
                                rango)
        return {"total": sum(pagos.values()), "ventas": ventas, "pagos": pagos,
                "domicilios": sum(int(v["domicilio"]) for v in ventas), "abiertos": len(abiertos),
                "por_cobrar": sum(int(a["total"]) for a in abiertos), "cancelados": int(cancelados[0]["n"])}

    def estadisticas(self, periodo: str) -> dict:
        cuantos, inicio = PERIODOS[periodo]
        dias = [inicio(hoy())]
        while len(dias) < cuantos:
            dias.insert(0, inicio(dias[0] - timedelta(days=1)))
        grupos = {d: [0, 0] for d in dias}
        desde = milis(dias[0])
        for f in self._leer("SELECT cobrado, total FROM pedidos WHERE cobrado>=?", (desde,)):
            grupo = grupos.get(inicio(fecha_local(f["cobrado"]).date()))
            if grupo:
                grupo[0] += int(f["total"])
                grupo[1] += 1
        top = self._leer("SELECT i.nombre AS nombre, SUM(i.cantidad) AS unidades, SUM(i.cantidad * i.precio) AS total"
                         " FROM pedido_items i JOIN pedidos p ON p.id=i.pedido_id WHERE p.cobrado>=?"
                         " GROUP BY i.nombre ORDER BY unidades DESC, total DESC LIMIT 8", (desde,))
        return {"barras": [(d, t, n) for d, (t, n) in grupos.items()],
                "top": [(f["nombre"], int(f["unidades"]), int(f["total"])) for f in top]}


PERIODOS = {  # cuántos se muestran y cuál es el primer día de cada uno
    "Diarias": (14, lambda d: d),
    "Semanales": (12, lambda d: d - timedelta(days=d.weekday())),
    "Mensuales": (12, lambda d: d.replace(day=1)),
    "Anuales": (5, lambda d: d.replace(month=1, day=1)),
}


def enlace_gps(punto) -> str:
    """Enlace de Google Maps para el punto que mandó el celular; vacío si no sirve."""
    try:
        lat, lng = float(punto["lat"]), float(punto["lng"])
    except (TypeError, KeyError, ValueError):
        return ""
    return f"https://www.google.com/maps?q={lat:.6f},{lng:.6f}" if abs(lat) <= 90 and abs(lng) <= 180 else ""


def enlaces_mapa(p: dict) -> tuple[str, str]:
    """(Google Maps, Waze) para un domicilio: el punto exacto si lo hay; si no, la dirección escrita."""
    punto = re.fullmatch(r"https://www\.google\.com/maps\?q=(-?[\d.]+,-?[\d.]+)", p["mapa"])
    if punto:
        return p["mapa"], f"https://waze.com/ul?ll={punto[1]}&navigate=yes"
    direccion = quote(p["direccion"], safe="")
    return (p["mapa"] or f"https://www.google.com/maps/search/?api=1&query={direccion}",
            f"https://waze.com/ul?q={direccion}&navigate=yes")


def mensaje_whatsapp(p: dict, restaurante: str) -> str:
    dom, texto = p["modo"] == "domicilio", f"Tu pedido {p['codigo']}"
    if p["estado"] == "listo":
        texto += " ya está listo" + (" y va en camino." if dom else ".")
    elif p["estado"] == "entregado":
        texto = f"Gracias por tu pedido {p['codigo']}."
    elif p["estado"] == "cancelado":
        texto = f"Te escribimos por tu pedido {p['codigo']}."
    elif p["minutos"]:
        texto += f" {'llega' if dom else 'estará listo'} en unos {p['minutos']} minutos, hacia las {hora(p['listo_a'])}"
    else:
        texto = f"Recibimos tu pedido {p['codigo']}."
    return f"Hola {p['nombre']}, te escribimos de {restaurante}. {texto}"


def enlace_whatsapp(celular: str, texto: str) -> str:
    return f"https://wa.me/{celular_internacional(celular) if celular else ''}?text={quote(texto)}"
