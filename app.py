import base64
import hashlib
import hmac
import html
import importlib
import io
import math
import struct
import time
import wave
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import datos

# =====================================================================
# Configuración general
# =====================================================================
st.set_page_config(page_title="Pedidos del restaurante", page_icon="🍽️", layout="centered")

# Streamlit Cloud actualiza este archivo sin reiniciar, pero deja en memoria el «datos.py» viejo.
# Con esta huella se vuelve a cargar (y se abre de nuevo la base) cada vez que cambia.
HUELLA = hashlib.sha256((Path(__file__).parent / "datos.py").read_bytes()).hexdigest()


@st.cache_resource(show_spinner=False)
def cargar_datos(huella: str):
    return importlib.reload(datos)


d = cargar_datos(HUELLA)

INTENTOS_MAXIMOS = 10
MINUTOS_BLOQUEO = 5
DEMO_MAX_PLATOS = 40
DEMO_MAX_PEDIDOS = 60   # activos a la vez
TIEMPOS = [10, 15, 20, 30, 45, 60, 90]
ICONOS = {"Entradas": "🥟", "Platos fuertes": "🍛", "Bebidas": "🥤", "Postres": "🍮"}
ESTADOS = {"nuevo": "🆕 Nuevo", "preparando": "👨‍🍳 En preparación", "listo": "✅ Listo",
           "entregado": "💵 Entregado y cobrado", "cancelado": "❌ Cancelado"}
CARAS = {"Excelente": "🤩", "Buena": "🙂", "Regular": "😐", "Mala": "😞"}
MAX_PEDIDOS_ABIERTOS = 5     # que un mismo cliente sigue en su pantalla
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

# Botón que pide permiso al celular y devuelve {lat, lng, precision}
memoria = components.declare_component("memoria", path=str(Path(__file__).parent / "memoria"))
boton_ubicacion = components.declare_component("ubicacion", path=str(Path(__file__).parent / "ubicacion"))

# Las mismas tarjetas de la app de llamado de pacientes
ESTILOS = """
<style>
.tarjeta {
    border-radius: 16px; padding: 18px 14px; margin-bottom: 10px;
    background: #f1f5f9; border: 3px solid #e2e8f0; text-align: center;
}
.tarjeta.activa { background: #dcfce7; border-color: #16a34a; }
.tarjeta.ultimo { background: #fee2e2; border-color: #dc2626; }
.tarjeta .cons { font-size: 1.05rem; font-weight: 700; color: #334155; text-transform: uppercase; letter-spacing: .05em; }
.tarjeta .pac { font-size: 1.9rem; font-weight: 800; color: #0f172a; margin: 8px 0; line-height: 1.15; overflow-wrap: anywhere; }
.tarjeta .info { font-size: 1rem; color: #475569; overflow-wrap: anywhere; }
.tarjeta .items { color: #0f172a; font-size: 1.05rem; margin: 8px 0; }
.plato { display: flex; gap: 14px; align-items: center; margin-bottom: 6px; }
.plato .foto { width: 88px; height: 88px; flex: none; border-radius: 14px; object-fit: cover; background: #f1f5f9;
    display: flex; align-items: center; justify-content: center; font-size: 2.6rem; }
.plato b { font-size: 1.15rem; } .plato .desc { opacity: .75; font-size: .95rem; } .plato .precio { font-weight: 800; font-size: 1.15rem; }
.mapas a { display: block; color: #2563eb !important; text-decoration: underline !important; font-weight: 700;
    font-size: 1.05rem; padding: 10px 4px; overflow-wrap: anywhere; }
a.flotante { position: fixed; left: 16px; right: 16px; bottom: 16px; z-index: 1000; max-width: 560px; margin: auto;
    background: #dc2626; color: #fff !important; text-decoration: none !important; font-weight: 700; text-align: center;
    border-radius: 14px; padding: 14px; box-shadow: 0 6px 18px rgba(0,0,0,.3); }
.espacio { height: 70px; }
</style>
"""


def secreto(nombre: str) -> str:
    """Claves guardadas en los «Secrets» de Streamlit (nunca en el código ni en GitHub)."""
    try:
        return str(st.secrets.get(nombre, "")).strip()
    except Exception:  # no hay archivo de secretos
        return ""


@st.cache_resource(show_spinner="Abriendo el restaurante…")
def abrir_base(huella: str):
    return d.Datos(direccion=secreto("base_datos"))


def base():
    """Sin «base_datos» en los Secrets, la app queda como demostración (ver es_demo)."""
    return abrir_base(HUELLA)


def es_demo() -> bool:
    """Demostración: no deja eliminar platos ni poner clave a los clientes, y tiene topes."""
    return not base().permanente


@st.cache_resource
def intentos() -> dict:
    """Intentos fallidos, compartidos por todas las visitas: recargar la página no los borra."""
    return {"fallidos": 0, "bloqueado_hasta": 0.0}


@st.cache_data(ttl=15, show_spinner=False)
def menu() -> list[dict]:
    return base().productos()


@st.cache_data(ttl=15, show_spinner=False)
def ajustes() -> dict:
    return base().ajustes()


@st.cache_data(max_entries=300, show_spinner=False)
def foto_web(pid: str, version: int) -> str:
    """La versión cambia con cada foto nueva; así cada foto se baja una sola vez."""
    foto = base().foto(pid)
    return "data:image/jpeg;base64," + base64.b64encode(foto).decode() if foto else ""


def refrescar_menu():
    menu.clear()
    ajustes.clear()


def poner_mensaje(tipo: str, texto: str):
    st.session_state.mensaje = (tipo, texto)


def mostrar_mensaje():
    if st.session_state.get("mensaje"):
        tipo, texto = st.session_state.pop("mensaje")
        getattr(st, tipo)(texto)


def ph(n) -> str:
    """Precio para HTML (el signo $ suelto se confunde con fórmulas)."""
    return d.pesos(n).replace("$", "&#36;")


def ir_a(pantalla: str):
    st.query_params["ver"] = pantalla


# =====================================================================
# Inicio: dos opciones
# =====================================================================
def pantalla_inicio():
    st.title(f"🍽️ {ajustes()['nombre']}")
    st.subheader("¿Cómo quieres entrar?")
    st.button("🛒 Entrar como cliente", type="primary", on_click=ir_a, args=("cliente",), width="stretch")
    st.button("👨‍🍳 Entrar como restaurante", on_click=ir_a, args=("restaurante",), width="stretch")


# =====================================================================
# Claves
# =====================================================================
def verificar_clave(quien: str, correcta: str):
    control = intentos() if quien == "restaurante" else {"fallidos": 0, "bloqueado_hasta": 0.0}
    escrita = st.session_state.get("clave_escrita", "").strip()  # el celular suele pegar espacios
    st.session_state.clave_escrita = ""
    if not escrita or time.time() < control["bloqueado_hasta"]:
        return
    if correcta and hmac.compare_digest(escrita.encode(), correcta.encode()):
        st.session_state[f"entro_{quien}"] = correcta
        control["fallidos"] = 0
        return
    time.sleep(1.5)  # hace muy lento adivinar la clave probando muchas
    control["fallidos"] += 1
    if control["fallidos"] >= INTENTOS_MAXIMOS:
        control.update(fallidos=0, bloqueado_hasta=time.time() + MINUTOS_BLOQUEO * 60)
    poner_mensaje("error", "Clave incorrecta. Revisa mayúsculas y minúsculas."
                  + (" Debe ser igual a la de Settings → Secrets en Streamlit." if quien == "restaurante" else ""))


def cerrar_sesion():
    st.session_state.entro_restaurante = None


def pedir_clave(quien: str, correcta: str, titulo: str):
    st.title(f"🍽️ {ajustes()['nombre']}")
    st.subheader(titulo)
    mostrar_mensaje()
    if quien == "restaurante" and time.time() < intentos()["bloqueado_hasta"]:
        st.error(f"Demasiados intentos fallidos. Espera {MINUTOS_BLOQUEO} minutos e intenta de nuevo.")
        return
    with st.form("form_acceso"):
        st.text_input("Clave", type="password", key="clave_escrita")
        st.form_submit_button("Entrar", type="primary", on_click=verificar_clave, args=(quien, correcta))


# =====================================================================
# Cliente
# =====================================================================
def carrito() -> dict:
    """Cantidades escogidas que siguen disponibles en el menú."""
    cantidades = st.session_state.setdefault("carrito", {})
    return {p["id"]: cantidades[p["id"]] for p in menu() if p["disponible"] and cantidades.get(p["id"])}


def cambiar_cantidad(pid: str):
    st.session_state.setdefault("carrito", {})[pid] = int(st.session_state[f"cant_{pid}"] or 0)


def enviar_pedido(total: int):
    s = st.session_state
    if es_demo() and len(base().pedidos(activos=True)) >= DEMO_MAX_PEDIDOS:
        poner_mensaje("warning", "La demostración tiene muchos pedidos abiertos. Termina algunos desde el restaurante.")
        return
    modo = "domicilio" if s.get("pide_modo") == "🛵 A domicilio" else "mesa"
    try:
        oid = base().crear_pedido(
            carrito(), modo, s.get("pide_mesa"), s.get("pide_direccion"), s.get("pide_referencia"),
            d.enlace_gps(s.get("pide_gps")) or s.get("pide_mapa"),
            s.get("pide_nombre"), s.get("pide_celular"), s.get("pide_pago"), s.get("pide_nota"), total)
    except d.ErrorDatos as e:
        refrescar_menu()
        poner_mensaje("error", str(e))
        return
    s.carrito = {}
    for clave in [k for k in s.keys() if k.startswith("cant_")]:
        s[clave] = 0
    s.pide_nota = ""
    s.recien_enviado = True
    guardar_abiertos(pedidos_abiertos() + [oid])


def pedidos_abiertos() -> list[str]:
    return [i for i in st.query_params.get("pedido", "").split(",") if i][:MAX_PEDIDOS_ABIERTOS]


def guardar_abiertos(ids: list[str]):
    if ids:
        st.query_params["pedido"] = ",".join(ids[-MAX_PEDIDOS_ABIERTOS:])
    elif "pedido" in st.query_params:
        del st.query_params["pedido"]


def cerrar_pedido(oid: str):
    """Quita de la pantalla un pedido que ya terminó."""
    st.session_state.setdefault("cerrados", set()).add(oid)
    guardar_abiertos([i for i in pedidos_abiertos() if i != oid])


def recordar_pedidos():
    """Recupera los pedidos abiertos aunque el cliente haya cerrado la página."""
    if pedidos_abiertos():
        memoria(pedidos=",".join(pedidos_abiertos()), leer=False, key="memoria_guarda", default=None)
        return
    cerrados = st.session_state.get("cerrados", set())
    if cerrados:
        memoria(pedidos="", leer=False, key="memoria_guarda", default=None)
        return
    guardados = memoria(pedidos="", leer=True, key="memoria_lee", default=None)
    if isinstance(guardados, str) and not st.session_state.get("ya_recuperado"):
        st.session_state.ya_recuperado = True
        ids = [i for i in guardados.split(",")[:MAX_PEDIDOS_ABIERTOS] if i and (base().pedido(i) or {}).get("id")]
        if ids:
            guardar_abiertos(ids)
            st.rerun()


def confirmar_recibido(oid: str):
    base().confirmar_recibido(oid)


@st.fragment(run_every="8s")
def seguimiento(oid: str):
    p = base().pedido(oid)
    if not p:
        cerrar_pedido(oid)
        return
    dom = p["modo"] == "domicilio"
    texto, clase = {
        "nuevo": ("Recibido", "activa"), "preparando": ("En preparación", "activa"),
        "listo": ("¡Listo, va en camino!" if dom else "¡Listo!", "activa"),
        "entregado": ("¡Gracias!" if p["calificacion"] else "Pedido recibido" if p["recibido"] else "¿Ya lo recibiste?",
                      "activa"), "cancelado": ("Cancelado", "ultimo"),
    }[p["estado"]]
    if p["estado"] in ("nuevo", "preparando"):
        espera = (f"{'Llega' if dom else 'Listo'} en unos {p['minutos']} minutos, hacia las {d.hora(p['listo_a'])}"
                  if p["minutos"] else "Aquí verás cuánto se demora.")
    else:
        espera = {"entregado": "Tu opinión ya le llegó al restaurante." if p["calificacion"] else
                  "Cuéntanos cómo te fue." if p["recibido"] else "El restaurante marcó tu pedido como entregado.",
                  }.get(p["estado"], f"Te contactamos al {html.escape(p['celular'])}")
    donde = "Domicilio: " + html.escape(p["direccion"]) if dom else f"Mesa {p['mesa']}"
    st.markdown(f'<div class="tarjeta {clase}"><div class="cons">Tu pedido {p["codigo"]}</div>'
                f'<div class="pac">{texto}</div><div class="info"><b>{espera}</b></div>'
                f'<div class="info">{donde}, total {ph(p["total"])}</div></div>', unsafe_allow_html=True)
    if p["estado"] == "entregado" and not p["recibido"]:
        st.button("✅ Sí, recibido", key=f"rec_{oid}", type="primary", on_click=confirmar_recibido, args=(oid,),
                  width="stretch")
        st.caption("Tócalo solo cuando tengas tu pedido.")
    elif p["estado"] == "entregado" and not p["calificacion"]:
        with st.form(f"opinion_{oid}"):
            opinion = st.radio("¿Cómo fue tu experiencia?", list(d.OPINIONES), index=None, key=f"cal_{oid}",
                               format_func=lambda o: f"{CARAS[o]} {o}")
            comentario = st.text_area("Cuéntanos más (opcional)", key=f"com_{oid}", max_chars=300)
            enviar = st.form_submit_button("📨 Enviar opinión", type="primary")
        if enviar:
            try:
                base().calificar(oid, opinion, comentario)
            except d.ErrorDatos as e:
                st.error(str(e))
            else:
                st.rerun()
    elif p["estado"] in d.CERRADOS:
        if st.button("Cerrar este pedido", key=f"cer_{oid}", width="stretch"):
            cerrar_pedido(oid)
            st.rerun()


def pantalla_cliente():
    conf = ajustes()
    if conf["clave_cliente"] and st.session_state.get("entro_cliente") != conf["clave_cliente"]:
        pedir_clave("cliente", conf["clave_cliente"], "Ingresa para ver el menú")
        return

    st.title(f"🍽️ {conf['nombre']}")
    if conf["frase"]:
        st.write(conf["frase"])
    if es_demo():
        st.caption("Versión de demostración. Usa un nombre, celular y dirección inventados.")
    if st.session_state.pop("recien_enviado", False):
        st.success("Pedido enviado. Aquí verás cuánto se demora; si cierras la página, vuelve a entrar y seguirá aquí.")
    mostrar_mensaje()
    recordar_pedidos()
    for oid in pedidos_abiertos():
        seguimiento(oid)

    disponibles = [p for p in menu() if p["disponible"]]
    if not disponibles:
        st.info("El menú todavía está vacío. Vuelve a mirar en un rato.")
        return
    for categoria in d.CATEGORIAS:
        platos = [p for p in disponibles if p["categoria"] == categoria]
        if platos:
            st.subheader(f"{ICONOS[categoria]} {categoria}")
        for p in platos:
            with st.container(border=True):
                foto = foto_web(p["id"], p["foto_v"]) if p["foto_v"] else ""
                imagen = f'<img class="foto" alt="" src="{foto}">' if foto else f'<div class="foto">{ICONOS[categoria]}</div>'
                st.markdown(f'<div class="plato">{imagen}<div><b>{html.escape(p["nombre"])}</b>'
                            f'<div class="desc">{html.escape(p["descripcion"])}</div>'
                            f'<div class="precio">{ph(p["precio"])}</div></div></div>', unsafe_allow_html=True)
                clave = f"cant_{p['id']}"
                if clave not in st.session_state:
                    st.session_state[clave] = st.session_state.get("carrito", {}).get(p["id"], 0)
                st.number_input("Cantidad", min_value=0, max_value=d.MAX_CANTIDAD, step=1, key=clave,
                                on_change=cambiar_cantidad, args=(p["id"],))

    elegido = carrito()
    if not elegido:
        st.info("Pon la cantidad de lo que quieras pedir.")
        return
    precios = {p["id"]: p for p in disponibles}
    subtotal = sum(int(precios[i]["precio"]) * n for i, n in elegido.items())
    unidades = sum(elegido.values())

    st.divider()
    st.subheader("🛒 Tu pedido", anchor="tu-pedido")
    for i, n in elegido.items():
        st.markdown(f"<div><b>{n} ×</b> {html.escape(precios[i]['nombre'])}: {ph(int(precios[i]['precio']) * n)}</div>",
                    unsafe_allow_html=True)

    domicilio = False
    if conf["recibe_domicilios"]:
        domicilio = st.radio("¿Dónde lo quieres?", ["🪑 En la mesa", "🛵 A domicilio"], key="pide_modo",
                             horizontal=True) == "🛵 A domicilio"
    if domicilio:
        st.text_input("Dirección y barrio", key="pide_direccion", max_chars=160)
        st.text_input("Cómo llegar (opcional)", key="pide_referencia", max_chars=160,
                      placeholder="Torre, apartamento, portería")
        st.write("Ubicación exacta (recomendado)")
        boton_ubicacion(guardada=st.session_state.get("pide_gps"), key="pide_gps", default=None)
        with st.expander("¿No funciona el botón? Pega un enlace"):
            st.text_input("Enlace de Google Maps (opcional)", key="pide_mapa", max_chars=400,
                          placeholder="https://maps.app.goo.gl/…")
    else:
        mesas = list(range(1, conf["mesas"] + 1))
        del_qr = st.query_params.get("mesa", "")
        st.selectbox("Mesa", mesas, key="pide_mesa", placeholder="Elige tu mesa",
                     index=int(del_qr) - 1 if del_qr.isdecimal() and int(del_qr) in mesas else None)
    st.text_input("Tu nombre", key="pide_nombre", max_chars=60)
    st.text_input("Celular", key="pide_celular", max_chars=20)
    st.selectbox("Forma de pago", d.PAGOS, key="pide_pago")
    st.text_area("Nota para la cocina (opcional)", key="pide_nota", max_chars=300,
                 placeholder="Sin cebolla, término medio…")
    total = subtotal + (conf["domicilio"] if domicilio else 0)
    if domicilio:
        st.caption(f"Incluye domicilio: {d.pesos(conf['domicilio'])}")
    st.metric("Total", d.pesos(total))
    st.button("📨 Enviar pedido", type="primary", on_click=enviar_pedido, args=(total,), width="stretch")
    st.markdown(f'<div class="espacio"></div><a class="flotante" href="#tu-pedido" target="_self">🛒 Ver pedido ({unidades}): '
                f'{ph(subtotal)}</a>', unsafe_allow_html=True)


# =====================================================================
# Restaurante
# =====================================================================
@st.cache_data
def sonido_aviso() -> bytes:
    """Dos tonos cortos en WAV."""
    salida, ritmo = io.BytesIO(), 22050
    with wave.open(salida, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(ritmo)
        for tono in (660, 880, 660, 880):
            n = int(ritmo * .18)
            w.writeframes(b"".join(struct.pack("<h", int(14000 * (1 - i / n) * math.sin(2 * math.pi * tono * i / ritmo)))
                                   for i in range(n)))
    return salida.getvalue()


def cambiar_estado(oid: str, estado: str):
    base().cambiar_estado(oid, estado)


def poner_minutos(oid: str):
    minutos = st.session_state.get(f"min_{oid}")
    if minutos:
        base().poner_minutos(oid, minutos)


def tarjeta_pedido(p: dict, restaurante: str):
    dom, estado = p["modo"] == "domicilio", p["estado"]
    clase = {"nuevo": "ultimo", "preparando": "activa", "listo": "activa"}.get(estado, "")
    items = "<br>".join(f"<b>{i['cantidad']} ×</b> {html.escape(i['nombre'])}" for i in p["items"])
    nota = f'<div class="info"><b>Nota:</b> {html.escape(p["nota"])}</div>' if p["nota"] else ""
    lugar = ""
    if dom:
        lugar = html.escape(p["direccion"] + (". " + p["referencia"] if p["referencia"] else ""))
        lugar = f'<div class="info">📍 {lugar}</div>'
    espera = ""
    if estado == "entregado":
        espera = (f"✅ El cliente confirmó que lo recibió a las {d.hora(p['recibido'])}" if p["recibido"]
                  else "⏳ Falta que el cliente confirme que lo recibió")
        espera = f'<div class="info">{espera}</div>'
        if p["calificacion"]:
            espera += (f'<div class="info"><b>{CARAS[p["calificacion"]]} {p["calificacion"]}</b>'
                       f'{": " + html.escape(p["comentario"]) if p["comentario"] else ""}</div>')
    if p["minutos"] and estado in ("nuevo", "preparando"):
        espera = f'<div class="info">⏱️ {p["minutos"]} min, hacia las {d.hora(p["listo_a"])}</div>'
    with st.container(border=True):
        st.markdown(
            f'<div class="tarjeta {clase}"><div class="cons">{ESTADOS[estado]}</div>'
            f'<div class="pac">{"Domicilio" if dom else "Mesa " + str(p["mesa"])}</div>'
            f'<div class="items">{items}</div>{nota}{lugar}'
            f'<div class="info">👤 {html.escape(p["nombre"])}, {html.escape(p["celular"])}</div>'
            f'<div class="info">Pedido {p["codigo"]}, {d.hora(p["creado"])}</div>{espera}'
            f'<div class="info"><b>{ph(p["total"])}</b>, {p["pago"]}</div></div>', unsafe_allow_html=True)
        numero = d.celular_internacional(p["celular"])
        st.link_button("💬 WhatsApp", d.enlace_whatsapp(p["celular"], d.mensaje_whatsapp(p, restaurante)), width="stretch")
        st.link_button("📞 Llamar", f"tel:{'+' if len(numero) > 10 else ''}{numero}", width="stretch")
        if dom:
            google, waze = d.enlaces_mapa(p)
            exacta = "📍 Ubicación exacta del cliente" if p["mapa"] else "📍 Ubicación según la dirección escrita"
            st.markdown(f'<div class="mapas"><b>{exacta}</b>'
                        f'<a href="{html.escape(google)}" target="_blank" rel="noopener">🗺️ Abrir en Google Maps</a>'
                        f'<a href="{html.escape(waze)}" target="_blank" rel="noopener">🚗 Abrir en Waze</a></div>',
                        unsafe_allow_html=True)
        if estado in ("nuevo", "preparando"):
            st.selectbox("¿Cuánto se demora? (minutos)", TIEMPOS, key=f"min_{p['id']}", placeholder="Elige el tiempo",
                         index=TIEMPOS.index(p["minutos"]) if p["minutos"] in TIEMPOS else None,
                         on_change=poner_minutos, args=(p["id"],))
        siguiente = {"nuevo": ("preparando", "👨‍🍳 Empezar a preparar"), "preparando": ("listo", "✅ Marcar listo"),
                     "listo": ("entregado", "💵 Entregado y cobrado")}.get(estado, ("preparando", "↩️ Reabrir"))
        st.button(siguiente[1], key=f"sig_{p['id']}_{estado}", type="primary" if estado in d.ACTIVOS else "secondary",
                  on_click=cambiar_estado, args=(p["id"], siguiente[0]), width="stretch")
        if estado in d.ACTIVOS:
            with st.popover("❌ Cancelar pedido", width="stretch"):
                st.button("Sí, cancelar este pedido", key=f"can_{p['id']}", on_click=cambiar_estado,
                          args=(p["id"], "cancelado"))


def avisar_opiniones():
    """Aviso corto cuando llega una opinión nueva."""
    lista = base().opiniones()["lista"]
    vistas = st.session_state.get("opiniones_vistas")
    st.session_state.opiniones_vistas = {p["id"] for p in lista}
    for p in lista if vistas is not None else []:
        if p["id"] not in vistas:
            st.toast(f"Nueva opinión del pedido {p['codigo']}: {p['calificacion']}", icon=CARAS[p["calificacion"]])


@st.fragment(run_every="15s")
def vista_opiniones():
    o = base().opiniones()
    total = sum(o["cuenta"].values())
    if not total:
        st.info("Aún no hay opiniones. Llegan cuando el cliente confirma que recibió su pedido y califica.")
        return
    buenas = o["cuenta"]["Excelente"] + o["cuenta"]["Buena"]
    st.markdown(f'<div class="tarjeta {"activa" if buenas * 2 >= total else "ultimo"}"><div class="cons">Clientes contentos</div>'
                f'<div class="pac">{round(100 * buenas / total)} %</div>'
                f'<div class="info">{buenas} de {total} {"opinión" if total == 1 else "opiniones"} entre buena y excelente</div></div>',
                unsafe_allow_html=True)
    for columna, (opinion, n) in zip(st.columns(4), o["cuenta"].items()):
        columna.metric(f"{CARAS[opinion]} {opinion}", n)
    restaurante = ajustes()["nombre"]
    for p in o["lista"]:
        clase = {"Mala": "ultimo", "Regular": ""}.get(p["calificacion"], "activa")
        cuando = d.fecha_local(p["calificado"])
        comentario = f'<div class="items">“{html.escape(p["comentario"])}”</div>' if p["comentario"] else ""
        with st.container(border=True):
            st.markdown(f'<div class="tarjeta {clase}"><div class="pac">{CARAS[p["calificacion"]]} {p["calificacion"]}</div>'
                        f'{comentario}<div class="info">👤 {html.escape(p["nombre"])}, pedido {p["codigo"]}</div>'
                        f'<div class="info">{cuando.day} {MESES[cuando.month - 1]}, {d.hora(p["calificado"])}</div></div>',
                        unsafe_allow_html=True)
            if p["calificacion"] in ("Mala", "Regular"):
                st.link_button("💬 Escribirle al cliente", d.enlace_whatsapp(
                    p["celular"], f"Hola {p['nombre']}, te escribimos de {restaurante} por tu pedido {p['codigo']}. "
                                  "Sentimos que no te haya ido bien. ¿Nos cuentas qué pasó?"), width="stretch")


@st.fragment(run_every="8s")
def vista_pedidos():
    restaurante = ajustes()["nombre"]
    ver = st.radio("Pedidos", ["Activos", "Terminados"], horizontal=True, label_visibility="collapsed", key="ver_pedidos")
    activos = base().pedidos(activos=True)
    ids = {p["id"] for p in activos if p["estado"] == "nuevo"}
    conocidos = st.session_state.get("conocidos")
    st.session_state.conocidos = ids | (conocidos or set())
    if conocidos is not None and ids - conocidos:
        st.warning("🔔 ¡Llegó un pedido nuevo!")
        st.audio(sonido_aviso(), format="audio/wav", autoplay=True)
    avisar_opiniones()
    m1, m2, m3 = st.columns(3)
    m1.metric("🆕 Nuevos", len(ids))
    m2.metric("👨‍🍳 En preparación", sum(p["estado"] == "preparando" for p in activos))
    m3.metric("✅ Listos", sum(p["estado"] == "listo" for p in activos))
    lista = activos if ver == "Activos" else base().pedidos(activos=False)
    if not lista:
        st.info("No hay pedidos pendientes. Cuando un cliente pida, aparece aquí solo."
                if ver == "Activos" else "Aún no hay pedidos terminados.")
    for p in lista:
        tarjeta_pedido(p, restaurante)


def vista_caja():
    dia = st.date_input("Día", value=d.hoy(), max_value=d.hoy(), format="DD/MM/YYYY", key="dia_caja") or d.hoy()
    c = base().caja(dia)
    n, es_hoy = len(c["ventas"]), dia == d.hoy()
    st.markdown(f'<div class="tarjeta activa"><div class="cons">{"Venta de hoy" if es_hoy else "Venta del día"}</div>'
                f'<div class="pac">{ph(c["total"])}</div><div class="info">{n} {"venta" if n == 1 else "ventas"}'
                f'{", promedio " + ph(c["total"] / n) if n else ""}</div></div>', unsafe_allow_html=True)
    for columna, (pago, total), icono in zip(st.columns(3), c["pagos"].items(), ("💵", "💳", "📲")):
        columna.metric(f"{icono} {pago}", d.pesos(total))
    if c["domicilios"]:
        st.caption(f"Incluye domicilios por {d.pesos(c['domicilios'])}.")
    if es_hoy and c["abiertos"]:
        st.caption(f"Sin cobrar todavía: {c['abiertos']} pedido(s) por {d.pesos(c['por_cobrar'])}.")
    if c["cancelados"]:
        st.caption(f"Pedidos cancelados: {c['cancelados']}.")
    if c["ventas"]:
        tabla = pd.DataFrame([{
            "Hora": d.hora(v["cobrado"]), "Pedido": v["codigo"],
            "Dónde": f"Mesa {v['mesa']}" if v["modo"] == "mesa" else "Domicilio",
            "Cliente": v["nombre"], "Pago": v["pago"], "Total": d.pesos(v["total"])} for v in c["ventas"]])
        st.dataframe(tabla, hide_index=True, width="stretch")
    else:
        st.info("No hay ventas. Un pedido entra a la caja cuando lo marcas como «Entregado y cobrado».")


def nombre_periodo(dia, periodo: str) -> str:
    if periodo == "Anuales":
        return str(dia.year)
    if periodo == "Mensuales":
        return f"{MESES[dia.month - 1]} {dia.year}"
    corto = f"{dia.day} {MESES[dia.month - 1]}"
    if periodo == "Semanales":
        fin = dia + timedelta(days=6)
        return f"{corto} al {fin.day} {MESES[fin.month - 1]}"
    return corto


def vista_estadisticas():
    import altair as alt
    periodo = st.radio("Ventas", list(d.PERIODOS), horizontal=True, key="periodo")
    e = base().estadisticas(periodo)
    actual, anterior = {"Diarias": ("Hoy", "Ayer"), "Semanales": ("Esta semana", "Semana pasada"),
                        "Mensuales": ("Este mes", "Mes pasado"), "Anuales": ("Este año", "Año pasado")}[periodo]
    m1, m2 = st.columns(2)
    m1.metric(actual, d.pesos(e["barras"][-1][1]))
    m2.metric(anterior, d.pesos(e["barras"][-2][1]))
    if not any(t for _, t, _ in e["barras"]):
        st.info("Aún no hay ventas para mostrar. Aparecen cuando marques pedidos como «Entregado y cobrado».")
        return
    tabla = pd.DataFrame([{"Fecha": nombre_periodo(dia, periodo), "Venta": t, "Pedidos": n, "Total": d.pesos(t)}
                          for dia, t, n in e["barras"]])
    st.altair_chart(
        alt.Chart(tabla).mark_bar(color="#dc2626", cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
            x=alt.X("Fecha:N", sort=None, title=None),
            y=alt.Y("Venta:Q", title=None, axis=alt.Axis(format="~s")),
            tooltip=["Fecha:N", "Total:N", "Pedidos:Q"]).properties(height=280))
    st.subheader("🏆 Lo más vendido")
    st.dataframe(pd.DataFrame([{"Producto": n, "Unidades": u, "Venta": d.pesos(t)} for n, u, t in e["top"]]),
                 hide_index=True, width="stretch")
    with st.expander("Ver todas las cifras"):
        st.dataframe(tabla[["Fecha", "Pedidos", "Total"]].iloc[::-1], hide_index=True, width="stretch")


def achicar_foto(datos: bytes) -> bytes:
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 40_000_000
    imagen = ImageOps.exif_transpose(Image.open(io.BytesIO(datos))).convert("RGB")
    salida = io.BytesIO()
    ImageOps.fit(imagen, (400, 400)).save(salida, "JPEG", quality=78)
    return salida.getvalue()


def formulario_producto(p: dict | None):
    pid = p["id"] if p else "nuevo"
    with st.form(f"form_{pid}", clear_on_submit=p is None):
        nombre = st.text_input("Nombre", value=p["nombre"] if p else "", max_chars=70)
        descripcion = st.text_area("Descripción", value=p["descripcion"] if p else "", max_chars=240)
        precio = st.number_input("Precio", min_value=0, step=500, value=int(p["precio"]) if p else 0)
        categoria = st.selectbox("Categoría", d.CATEGORIAS, index=d.CATEGORIAS.index(p["categoria"]) if p else 1)
        archivo = st.file_uploader("Foto (opcional)", type=["jpg", "jpeg", "png", "webp"])
        if not st.form_submit_button("💾 Guardar", type="primary"):
            return
    try:
        foto = achicar_foto(archivo.getvalue()) if archivo else None
    except Exception:
        st.error("No se pudo leer la foto. Prueba con JPG o PNG.")
        return
    try:
        base().guardar_producto(p and p["id"], nombre, descripcion, precio, categoria, foto)
    except d.ErrorDatos as e:
        st.error(str(e))
        return
    refrescar_menu()
    poner_mensaje("success", "Guardado.")
    st.rerun()


def cambiar_disponible(pid: str, disponible: bool):
    base().cambiar_disponible(pid, disponible)
    refrescar_menu()


def borrar_producto(pid: str):
    base().borrar_producto(pid)
    refrescar_menu()


def vista_menu():
    if es_demo() and len(menu()) >= DEMO_MAX_PLATOS:
        st.info(f"La demostración permite hasta {DEMO_MAX_PLATOS} platos y bebidas.")
    else:
        with st.expander("➕ Agregar plato o bebida"):
            formulario_producto(None)
    for categoria in d.CATEGORIAS:
        platos = [p for p in menu() if p["categoria"] == categoria]
        if platos:
            st.subheader(f"{ICONOS[categoria]} {categoria}")
        for p in platos:
            agotado = "" if p["disponible"] else " (agotado)"
            with st.expander(f"{p['nombre']}, {d.pesos(p['precio'])}{agotado}"):
                st.button("🚫 Marcar agotado" if p["disponible"] else "✅ Volver a mostrar", key=f"disp_{p['id']}",
                          on_click=cambiar_disponible, args=(p["id"], not p["disponible"]), width="stretch")
                formulario_producto(p)
                if not es_demo():
                    with st.popover("🗑️ Eliminar"):
                        st.button("Sí, eliminar", key=f"del_{p['id']}", on_click=borrar_producto, args=(p["id"],))


def direccion_app() -> str:
    """Dirección pública de la app, tomada del navegador (por ejemplo https://mi-app.streamlit.app)."""
    partes = urlsplit(st.context.url or "")
    return f"{partes.scheme}://{partes.netloc}" if partes.netloc else ""


def vista_ajustes():
    conf = ajustes()
    direccion = direccion_app()
    st.subheader("🔗 Enlace para los clientes")
    if direccion:
        enlace = f"{direccion}/?ver=cliente"
        st.code(enlace, language=None)
        texto = f"Haz tu pedido en {conf['nombre']}: {enlace}"
        if conf["clave_cliente"]:
            texto += f"\nClave: {conf['clave_cliente']}"
        st.link_button("💬 Enviar por WhatsApp", d.enlace_whatsapp("", texto), width="stretch")
        st.caption("Para el QR de cada mesa agrega el número al final:")
        st.code(f"{enlace}&mesa=5", language=None)
    else:
        st.info("Es la dirección de esta página terminada en «?ver=cliente».")
    st.subheader("⚙️ Mi restaurante")
    with st.form("form_ajustes"):
        nombre = st.text_input("Nombre", value=conf["nombre"], max_chars=60)
        frase = st.text_input("Frase corta", value=conf["frase"], max_chars=90)
        mesas = st.number_input("Número de mesas", min_value=1, max_value=300, value=conf["mesas"])
        recibe = st.checkbox("Recibimos domicilios", value=conf["recibe_domicilios"])
        envio = st.number_input("Costo del domicilio", min_value=0, step=500, value=conf["domicilio"])
        clave = ""
        if not es_demo():
            clave = st.text_input("Clave para clientes (opcional)", value=conf["clave_cliente"], max_chars=40,
                                  help="Vacía: el cliente entra directo con el enlace o el QR.")
        if st.form_submit_button("💾 Guardar", type="primary"):
            try:
                base().guardar_ajustes(nombre=nombre, frase=frase, mesas=int(mesas), recibe_domicilios=recibe,
                                       domicilio=int(envio), clave_cliente=clave)
            except d.ErrorDatos as e:
                st.error(str(e))
                return
            refrescar_menu()
            poner_mensaje("success", "Guardado.")
            st.rerun()


def restaurar_demo():
    base().restaurar_ejemplo()
    refrescar_menu()
    for clave in ("conocidos", "dia_caja", "opiniones_vistas"):
        st.session_state.pop(clave, None)
    poner_mensaje("success", "La demostración quedó como nueva.")


def pantalla_restaurante():
    clave = secreto("clave_restaurante")
    if len(clave) < 8:
        st.title("🍽️ Falta la clave del restaurante")
        st.error("En Streamlit Cloud entra a Settings → Secrets y escribe «clave_restaurante» con 8 caracteres o más.")
        return
    if st.session_state.get("entro_restaurante") != clave:
        pedir_clave("restaurante", clave, "🔒 Ingreso del restaurante")
        return
    vistas = {"🧾 Pedidos": vista_pedidos, "💰 Caja": vista_caja, "📊 Estadísticas": vista_estadisticas,
              "⭐ Opiniones": vista_opiniones,
              "🍛 Platos y bebidas": vista_menu, "⚙️ Ajustes": vista_ajustes}
    st.title(f"🍽️ {ajustes()['nombre']}")
    if es_demo():
        st.info("Versión de demostración: puedes probar todo con tranquilidad. Los datos son de ejemplo y se borran cada cierto tiempo.")
    mostrar_mensaje()
    vista = st.selectbox("Sección", list(vistas), key="vista")
    st.divider()
    vistas[vista]()
    st.divider()
    if es_demo():
        with st.popover("🔄 Dejar la demostración como nueva", width="stretch"):
            st.write("Borra los pedidos de prueba y vuelve a los platos y ajustes de ejemplo.")
            st.button("Sí, restaurar", on_click=restaurar_demo)
    st.button("🔒 Cerrar sesión", on_click=cerrar_sesion, width="stretch")


# =====================================================================
st.markdown(ESTILOS, unsafe_allow_html=True)
{"cliente": pantalla_cliente, "restaurante": pantalla_restaurante}.get(
    st.query_params.get("ver"), pantalla_inicio)()
