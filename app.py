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
PAGO_ICONOS = {"Efectivo": "💵", "Tarjeta": "💳", "Transferencia": "📲"}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

# Botón que pide permiso al celular y devuelve {lat, lng, precision}
memoria = components.declare_component("memoria", path=str(Path(__file__).parent / "memoria"))
subir_pantalla = components.declare_component("arriba", path=str(Path(__file__).parent / "arriba"))
boton_ubicacion = components.declare_component("ubicacion", path=str(Path(__file__).parent / "ubicacion"))

ESTILOS = """
<style>
@keyframes flota { 50% { transform: translateY(-7px) rotate(4deg); } }
@keyframes late { 50% { box-shadow: 0 0 0 9px rgba(217,56,30,0); } }
@keyframes entra { from { opacity: 0; transform: translateY(10px); } }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
.portada { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 22px 20px;
    border-radius: 22px; background: linear-gradient(120deg, #ffc629, #ff8a3d); color: #2b1a12; margin-bottom: 8px; }
.portada .nombre { font-size: 2rem; font-weight: 800; line-height: 1.08; overflow-wrap: anywhere; }
.portada .frase { font-size: 1.05rem; margin-top: 4px; }
.portada .dibujo { font-size: 3.6rem; line-height: 1; animation: flota 3.5s ease-in-out infinite; }
.plato { display: flex; gap: 14px; align-items: center; }
.plato .foto { width: 92px; height: 92px; flex: none; border-radius: 18px; object-fit: cover; display: flex;
    align-items: center; justify-content: center; font-size: 2.9rem; background: #ffe3a3; }
.plato .foto.c1 { background: #ffd0b0; } .plato .foto.c2 { background: #bfe8f5; } .plato .foto.c3 { background: #ffd1dc; }
.plato b { font-size: 1.15rem; line-height: 1.2; } .plato .desc { color: #6b5344; font-size: .97rem; }
.plato .precio { font-weight: 800; font-size: 1.2rem; color: #b92d15; }
.cuantos { font-size: 1.35rem; font-weight: 800; min-width: 2ch; text-align: center; }
div[class*="st-key-plato_"] { border-radius: 18px; transition: transform .15s, box-shadow .15s; }
div[class*="st-key-plato_"]:hover { transform: translateY(-2px); box-shadow: 0 8px 20px rgba(43,26,18,.13); }
div[class*="st-key-plato_si"] { border: 2px solid #d9381e !important; background: #fff8ea; }
.stButton button, .stLinkButton a, .stFormSubmitButton button { border-radius: 14px; min-height: 48px; font-weight: 700; transition: transform .1s; }
.stButton button:active, .stLinkButton a:active { transform: scale(.96); }
.caja { border-radius: 18px; overflow: hidden; border: 2px solid var(--c); background: var(--f); color: #2b1a12;
    margin-bottom: 10px; animation: entra .3s ease-out; }
.caja .arriba { background: var(--c); color: var(--t); padding: 10px 16px; display: flex; justify-content: space-between;
    gap: 10px; font-weight: 700; flex-wrap: wrap; }
.caja .cuerpo { padding: 14px 16px; } .caja .grande { font-size: 1.8rem; font-weight: 800; line-height: 1.15; overflow-wrap: anywhere; }
.caja .linea { margin-top: 6px; overflow-wrap: anywhere; } .caja .items { font-size: 1.1rem; margin: 8px 0; }
.caja .pie { display: flex; justify-content: space-between; gap: 10px; border-top: 1px dashed var(--c); margin-top: 10px; padding-top: 8px; }
.nuevo { --c: #f5b400; --f: #fff8e0; --t: #2b1a12; } .preparando { --c: #ff8a3d; --f: #fff3ea; --t: #2b1a12; }
.listo { --c: #15803d; --f: #ecfaf1; --t: #fff; } .entregado { --c: #1d4ed8; --f: #eef4ff; --t: #fff; }
.cancelado { --c: #6b7280; --f: #f4f5f6; --t: #fff; } .mala { --c: #c62828; --f: #fff0ef; --t: #fff; }
.pasos { display: flex; margin: 16px 0 4px; } .pasos div { flex: 1; text-align: center; font-size: .86rem; position: relative; color: #7a6355; }
.pasos i { font-style: normal; display: flex; width: 42px; height: 42px; margin: 0 auto 4px; border-radius: 50%; background: #ece4dc;
    align-items: center; justify-content: center; font-size: 1.25rem; position: relative; z-index: 1; filter: grayscale(1); }
.pasos div + div::before { content: ""; position: absolute; top: 19px; right: 50%; width: 100%; height: 5px; background: #ece4dc; }
.pasos .ya { color: #2b1a12; font-weight: 600; } .pasos .ya i { background: #ffc629; filter: none; } .pasos .ya + .ya::before, .pasos .ya + .va::before { background: #ffc629; }
.pasos .va { color: #2b1a12; font-weight: 800; } .pasos .va i { background: #d9381e; filter: none; box-shadow: 0 0 0 0 rgba(217,56,30,.5); animation: late 1.6s infinite; }
.barra { margin: 10px 0; } .barra .nom { display: flex; justify-content: space-between; font-weight: 600; }
.barra .fondo { height: 14px; border-radius: 8px; background: #f3e9dc; overflow: hidden; margin-top: 4px; } .barra .fondo div { height: 100%; border-radius: 8px; }
.vivo { display: inline-flex; align-items: center; gap: 8px; font-weight: 600; } .vivo::before { content: ""; width: 12px; height: 12px;
    border-radius: 50%; background: #15803d; }
.mapas a { display: block; color: #1d4ed8 !important; text-decoration: underline !important; font-weight: 700;
    font-size: 1.05rem; padding: 10px 4px; overflow-wrap: anywhere; }
.st-key-flotante { position: fixed !important; left: 16px; right: 16px; bottom: 56px; z-index: 1000; width: auto !important;
    max-width: 560px; margin: auto; animation: entra .3s; }
.st-key-flotante button { min-height: 58px; font-size: 1.1rem; box-shadow: 0 8px 22px rgba(43,26,18,.35); }
.espacio { height: 110px; }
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


def portada(frase: str = "", dibujo: str = "🍛"):
    st.markdown(f'<div class="portada"><div><div class="nombre">{html.escape(ajustes()["nombre"])}</div>'
                f'<div class="frase">{html.escape(frase)}</div></div><div class="dibujo">{dibujo}</div></div>',
                unsafe_allow_html=True)


def barras(filas: list[tuple[str, int, str, str]]):
    """Barras de colores: (nombre, valor, texto del valor, color)."""
    mayor = max([f[1] for f in filas] + [1])
    st.markdown("".join(
        f'<div class="barra"><div class="nom"><span>{html.escape(nombre)}</span><span>{texto.replace("$", "&#36;")}</span></div>'
        f'<div class="fondo"><div style="width:{100 * valor / mayor:.1f}%;background:{color}"></div></div></div>'
        for nombre, valor, texto, color in filas), unsafe_allow_html=True)


def ir_a(pantalla: str):
    st.query_params["ver"] = pantalla


# =====================================================================
# Inicio: dos opciones
# =====================================================================
def pantalla_inicio():
    portada("¿Cómo quieres entrar?", "👋")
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
    portada(titulo, "🔑")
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


def sumar(pid: str, cambio: int):
    cantidades = st.session_state.setdefault("carrito", {})
    cantidades[pid] = max(0, min(d.MAX_CANTIDAD, cantidades.get(pid, 0) + cambio))


def controles_cantidad(p: dict, n: int, lugar: str):
    """Agregar, o menos / cantidad / más cuando ya está en el pedido."""
    if not n:
        st.button("➕ Agregar", key=f"mas_{lugar}_{p['id']}", on_click=sumar, args=(p["id"], 1), width="stretch")
        return
    with st.container(horizontal=True, horizontal_alignment="center", vertical_alignment="center"):
        st.button("−", key=f"menos_{lugar}_{p['id']}", help="Quitar uno", on_click=sumar, args=(p["id"], -1))
        st.markdown(f'<div class="cuantos">{n}</div>', unsafe_allow_html=True, width="content")
        st.button("＋", key=f"mas_{lugar}_{p['id']}", help="Agregar otro", type="primary", on_click=sumar, args=(p["id"], 1))


def tarjeta_plato(p: dict, n: int):
    categoria = p["categoria"]
    foto = foto_web(p["id"], p["foto_v"]) if p["foto_v"] else ""
    imagen = (f'<img class="foto" alt="" src="{foto}">' if foto else
              f'<div class="foto c{d.CATEGORIAS.index(categoria)}">{ICONOS[categoria]}</div>')
    with st.container(border=True, key=f"plato_{'si' if n else 'no'}_{p['id']}"):
        st.markdown(f'<div class="plato">{imagen}<div><b>{html.escape(p["nombre"])}</b>'
                    f'<div class="desc">{html.escape(p["descripcion"])}</div>'
                    f'<div class="precio">{ph(p["precio"])}</div></div></div>', unsafe_allow_html=True)
        controles_cantidad(p, n, "menu")


def enviar_pedido(total: int):
    s = st.session_state
    if es_demo() and len(base().pedidos(activos=True)) >= DEMO_MAX_PEDIDOS:
        poner_mensaje("warning", "La demostración tiene muchos pedidos abiertos. Termina algunos desde el restaurante.")
        return
    modo = "domicilio" if s.get("pide_modo") == "🛵 A domicilio" else "mesa"
    try:
        oid = base().crear_pedido(
            carrito(), modo, s.get("pide_mesa"), s.get("pide_direccion"), s.get("pide_referencia"),
            d.enlace_gps(s.get("pide_gps") or s.get("ubicacion")) or s.get("pide_mapa"),
            s.get("pide_nombre"), s.get("pide_celular"), s.get("pide_pago"), s.get("pide_nota"), total)
    except d.ErrorDatos as e:
        refrescar_menu()
        poner_mensaje("error", str(e))
        return
    s.carrito = {}
    s.pide_nota = ""
    s.recien_enviado = True
    guardar_abiertos(pedidos_abiertos() + [oid])
    ir_a_paso("seguir")


def ir_a_paso(paso: str):
    """El cliente pasa por tres pantallas: «menu», «pedido» y «seguir»."""
    st.session_state.paso = paso
    st.session_state.cambios_paso = st.session_state.get("cambios_paso", 0) + 1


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
            ir_a_paso("seguir")
            st.rerun()


def confirmar_recibido(oid: str):
    base().confirmar_recibido(oid)


@st.fragment(run_every="8s")
def seguimiento(oid: str):
    p = base().pedido(oid)
    if not p:
        cerrar_pedido(oid)
        st.rerun()
    dom, estado = p["modo"] == "domicilio", p["estado"]
    texto = {"nuevo": "¡Recibimos tu pedido!", "preparando": "Lo estamos preparando",
             "listo": "¡Va en camino!" if dom else "¡Está listo!", "cancelado": "Pedido cancelado",
             "entregado": "¡Gracias!" if p["calificacion"] else "¿Cómo te fue?" if p["recibido"] else "¿Ya lo recibiste?"}[estado]
    if estado in ("nuevo", "preparando"):
        espera = (f"⏱️ {'Llega' if dom else 'Listo'} en unos {p['minutos']} minutos, hacia las {d.hora(p['listo_a'])}"
                  if p["minutos"] else "⏱️ Aquí verás cuánto se demora.")
    elif estado == "entregado":
        espera = ("Tu opinión ya le llegó al restaurante." if p["calificacion"] else
                  "Cuéntanos cómo fue tu experiencia." if p["recibido"] else "El restaurante marcó tu pedido como entregado.")
    else:
        espera = f"Te contactamos al {html.escape(p['celular'])}"
    pasos = ""
    if estado != "cancelado":
        etapas = [("📝", "Recibido"), ("👨‍🍳", "En cocina"), ("🛵", "En camino") if dom else ("🔔", "Listo"), ("😋", "Entregado")]
        va = ("nuevo", "preparando", "listo", "entregado").index(estado) + bool(p["recibido"] and estado == "entregado")
        pasos = '<div class="pasos">' + "".join(
            f'<div class="{"ya" if i < va else "va" if i == va else ""}"><i>{icono}</i>{nombre}</div>'
            for i, (icono, nombre) in enumerate(etapas)) + "</div>"
    donde = "📍 " + html.escape(p["direccion"]) if dom else f"🪑 Mesa {p['mesa']}"
    st.markdown(f'<div class="caja {estado}"><div class="arriba"><span>Pedido {p["codigo"]}</span><span>{ph(p["total"])}</span></div>'
                f'<div class="cuerpo"><div class="grande">{texto}</div><div class="linea"><b>{espera}</b></div>{pasos}'
                f'<div class="pie"><span>{donde}</span></div></div></div>', unsafe_allow_html=True)
    if p["estado"] == "entregado" and not p["recibido"]:
        st.button("✅ Sí, recibido", key=f"rec_{oid}", type="primary", on_click=confirmar_recibido, args=(oid,),
                  width="stretch")
        st.caption("Tócalo solo cuando tengas tu pedido.")
    elif p["estado"] == "entregado" and not p["calificacion"]:
        with st.form(f"opinion_{oid}"):
            opinion = st.pills("¿Cómo fue tu experiencia?", list(d.OPINIONES), key=f"cal_{oid}",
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

    s = st.session_state
    for clave in [k for k in s.keys() if k.startswith("pide_") and k != "pide_gps"]:
        s[clave] = s[clave]  # conserva lo escrito aunque el cliente cambie de pantalla
    recordar_pedidos()
    paso = s.setdefault("paso", "seguir" if pedidos_abiertos() else "menu")
    if s.get("cambios_paso"):
        subir_pantalla(key=f"arriba_{s.cambios_paso}", default=None)

    disponibles = [p for p in menu() if p["disponible"]]
    elegido = carrito()
    if (paso == "seguir" and not pedidos_abiertos()) or (paso == "pedido" and not elegido):
        paso = s.paso = "menu"
    if paso == "seguir":
        pantalla_seguimiento()
    elif paso == "pedido":
        pantalla_pedido(conf, {p["id"]: p for p in disponibles}, elegido)
    else:
        pantalla_menu(conf, disponibles, elegido)


def pantalla_seguimiento():
    portada("Así va tu pedido", "🛵")
    if st.session_state.pop("recien_enviado", False):
        st.balloons()
        st.success("¡Pedido enviado! Aquí verás cómo avanza. Si cierras la página, vuelve a entrar y seguirá aquí.")
    for oid in reversed(pedidos_abiertos()):
        seguimiento(oid)
    st.divider()
    st.button("➕ Pedir algo más", key="pedir_mas", on_click=ir_a_paso, args=("menu",), width="stretch")


def pantalla_menu(conf: dict, disponibles: list[dict], elegido: dict):
    portada(conf["frase"])
    if es_demo():
        st.caption("Versión de demostración. Usa un nombre, celular y dirección inventados.")
    mostrar_mensaje()
    if pedidos_abiertos():
        st.button("🛵 Ver cómo va mi pedido", key="ver_seguimiento", on_click=ir_a_paso, args=("seguir",), width="stretch")
    if not disponibles:
        st.info("El menú todavía está vacío. Vuelve a mirar en un rato.")
        return
    hay = [c for c in d.CATEGORIAS if any(p["categoria"] == c for p in disponibles)]
    st.subheader("¿Qué se te antoja?")
    ver = st.pills("Categoría", ["Todo"] + hay, default="Todo", key="categoria", label_visibility="collapsed",
                   format_func=lambda c: f"{ICONOS.get(c, '🍽️')} {c}")
    for categoria in [ver] if ver in hay else hay:
        st.markdown(f"#### {ICONOS[categoria]} {categoria}")
        for p in disponibles:
            if p["categoria"] == categoria:
                tarjeta_plato(p, elegido.get(p["id"], 0))
    if not elegido:
        st.info("👆 Toca «Agregar» en lo que quieras pedir.")
        return
    subtotal = sum(int(p["precio"]) * elegido.get(p["id"], 0) for p in disponibles)
    st.markdown('<div class="espacio"></div>', unsafe_allow_html=True)
    with st.container(key="flotante"):
        st.button(f"🛒 Continuar con mi pedido ({sum(elegido.values())}), {d.pesos(subtotal)}", key="continuar", type="primary",
                  on_click=ir_a_paso, args=("pedido",), width="stretch")


def pantalla_pedido(conf: dict, precios: dict, elegido: dict):
    subtotal = sum(int(precios[i]["precio"]) * n for i, n in elegido.items())
    st.button("⬅️ Volver al menú", key="volver_menu", on_click=ir_a_paso, args=("menu",))
    st.subheader("🛒 Tu pedido")
    for i, n in elegido.items():
        with st.container(border=True):
            st.markdown(f'<div class="barra"><div class="nom"><span>{html.escape(precios[i]["nombre"])}</span>'
                        f'<span>{ph(int(precios[i]["precio"]) * n)}</span></div></div>', unsafe_allow_html=True)
            controles_cantidad(precios[i], n, "pedido")

    domicilio = False
    st.markdown("#### 1. ¿Dónde lo quieres?")
    if conf["recibe_domicilios"]:
        domicilio = st.radio("¿Dónde lo quieres?", ["🪑 En la mesa", "🛵 A domicilio"], key="pide_modo",
                             horizontal=True, label_visibility="collapsed") == "🛵 A domicilio"
    if domicilio:
        st.text_input("Dirección y barrio", key="pide_direccion", max_chars=160)
        punto = boton_ubicacion(guardada=st.session_state.get("ubicacion"), key="pide_gps", default=None)
        if punto:
            st.session_state.ubicacion = punto
        st.text_input("Cómo llegar (opcional)", key="pide_referencia", max_chars=160,
                      placeholder="Torre, apartamento, portería")
        with st.expander("¿No funciona el botón de ubicación? Pega un enlace"):
            st.text_input("Enlace de Google Maps (opcional)", key="pide_mapa", max_chars=400,
                          placeholder="https://maps.app.goo.gl/…")
    else:
        mesas = list(range(1, conf["mesas"] + 1))
        if st.session_state.get("pide_mesa") not in mesas:
            del_qr = st.query_params.get("mesa", "")
            st.session_state.pide_mesa = int(del_qr) if del_qr.isdecimal() and int(del_qr) in mesas else None
        st.selectbox("Mesa", mesas, key="pide_mesa", placeholder="Elige tu mesa", index=None)
    st.markdown("#### 2. ¿Quién recibe?")
    st.text_input("Tu nombre", key="pide_nombre", max_chars=60)
    st.text_input("Celular", key="pide_celular", max_chars=20)
    st.markdown("#### 3. ¿Cómo pagas?")
    st.radio("Forma de pago", d.PAGOS, key="pide_pago", horizontal=True, label_visibility="collapsed",
             format_func=lambda x: f"{PAGO_ICONOS[x]} {x}")
    st.text_area("Nota para la cocina (opcional)", key="pide_nota", max_chars=300,
                 placeholder="Sin cebolla, término medio…")
    total = subtotal + (conf["domicilio"] if domicilio else 0)
    if domicilio:
        st.caption(f"Incluye domicilio: {d.pesos(conf['domicilio'])}")
    mostrar_mensaje()  # si falta un dato, el aviso sale junto al botón
    st.button(f"📨 Enviar pedido por {d.pesos(total)}", key="enviar_pedido", type="primary", on_click=enviar_pedido,
              args=(total,), width="stretch")
    st.markdown('<div class="espacio"></div>', unsafe_allow_html=True)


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
    items = "<br>".join(f"<b>{i['cantidad']} ×</b> {html.escape(i['nombre'])}" for i in p["items"])
    nota = f'<div class="linea">📝 <b>{html.escape(p["nota"])}</b></div>' if p["nota"] else ""
    lugar = ""
    if dom:
        lugar = html.escape(p["direccion"] + (". " + p["referencia"] if p["referencia"] else ""))
        lugar = f'<div class="linea">📍 {lugar}</div>'
    espera = ""
    if estado == "entregado":
        espera = (f"✅ El cliente confirmó que lo recibió a las {d.hora(p['recibido'])}" if p["recibido"]
                  else "⏳ Falta que el cliente confirme que lo recibió")
        espera = f'<div class="linea">{espera}</div>'
        if p["calificacion"]:
            espera += (f'<div class="linea"><b>{CARAS[p["calificacion"]]} {p["calificacion"]}</b>'
                       f'{": " + html.escape(p["comentario"]) if p["comentario"] else ""}</div>')
    if p["minutos"] and estado in ("nuevo", "preparando"):
        espera = f'<div class="linea">⏱️ {p["minutos"]} min, hacia las {d.hora(p["listo_a"])}</div>'
    with st.container(border=True):
        minutos = max(0, (d.ahora_ms() - int(p["creado"])) // 60_000)
        hace = f"hace {minutos} min" if estado in d.ACTIVOS and minutos < 180 else d.hora(p["creado"])
        st.markdown(
            f'<div class="caja {estado}"><div class="arriba"><span>{ESTADOS[estado]}</span><span>{hace}</span></div>'
            f'<div class="cuerpo"><div class="grande">{"🛵 Domicilio" if dom else "🪑 Mesa " + str(p["mesa"])}</div>'
            f'<div class="items">{items}</div>{nota}{lugar}{espera}'
            f'<div class="linea">👤 {html.escape(p["nombre"])}, {html.escape(p["celular"])}</div>'
            f'<div class="pie"><span>Pedido {p["codigo"]}</span><span><b>{ph(p["total"])}</b>, {p["pago"]}</span></div></div></div>',
            unsafe_allow_html=True)
        numero = d.celular_internacional(p["celular"])
        with st.container(horizontal=True):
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
            st.pills("⏱️ ¿Cuántos minutos se demora?", TIEMPOS, key=f"min_{p['id']}",
                     default=p["minutos"] if p["minutos"] in TIEMPOS else None, on_change=poner_minutos, args=(p["id"],))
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
    st.markdown(f'<div class="caja {"listo" if buenas * 2 >= total else "mala"}"><div class="arriba"><span>⭐ Clientes contentos</span></div>'
                f'<div class="cuerpo"><div class="grande">{round(100 * buenas / total)} %</div>'
                f'<div class="linea">{buenas} de {total} {"opinión" if total == 1 else "opiniones"} entre buena y excelente</div></div></div>',
                unsafe_allow_html=True)
    barras([(f"{CARAS[opinion]} {opinion}", n, str(n), color)
            for (opinion, n), color in zip(o["cuenta"].items(), ("#15803d", "#65a30d", "#f5b400", "#c62828"))])
    restaurante = ajustes()["nombre"]
    for p in o["lista"]:
        clase = {"Mala": "mala", "Regular": "nuevo"}.get(p["calificacion"], "listo")
        cuando = d.fecha_local(p["calificado"])
        comentario = f'<div class="items">“{html.escape(p["comentario"])}”</div>' if p["comentario"] else ""
        with st.container(border=True):
            st.markdown(f'<div class="caja {clase}"><div class="arriba"><span>{CARAS[p["calificacion"]]} {p["calificacion"]}</span>'
                        f'<span>{cuando.day} {MESES[cuando.month - 1]}, {d.hora(p["calificado"])}</span></div><div class="cuerpo">'
                        f'{comentario}<div class="linea">👤 {html.escape(p["nombre"])}, pedido {p["codigo"]}</div></div></div>',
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
    st.markdown(f'<div class="vivo">En vivo, actualizado a las {d.hora(d.ahora_ms())}</div>', unsafe_allow_html=True)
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
    st.markdown(f'<div class="caja listo"><div class="arriba"><span>💰 {"Venta de hoy" if es_hoy else "Venta del día"}</span></div>'
                f'<div class="cuerpo"><div class="grande">{ph(c["total"])}</div><div class="linea">{n} {"venta" if n == 1 else "ventas"}'
                f'{", promedio " + ph(c["total"] / n) if n else ""}</div></div></div>', unsafe_allow_html=True)
    barras([(f"{PAGO_ICONOS[pago]} {pago}", total, d.pesos(total), color)
            for (pago, total), color in zip(c["pagos"].items(), ("#15803d", "#1d4ed8", "#d9381e"))])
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
    ultimo = e["barras"][-1][0]
    tabla = pd.DataFrame([{"Fecha": nombre_periodo(dia, periodo), "Venta": t, "Pedidos": n, "Total": d.pesos(t),
                           "Cual": "actual" if dia == ultimo else "anterior"} for dia, t, n in e["barras"]])
    st.altair_chart(
        alt.Chart(tabla).mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5).encode(
            x=alt.X("Fecha:N", sort=None, title=None),
            y=alt.Y("Venta:Q", title=None, axis=alt.Axis(format="~s")),
            color=alt.Color("Cual:N", legend=None, scale=alt.Scale(domain=["actual", "anterior"], range=["#d9381e", "#ffb34d"])),
            tooltip=["Fecha:N", "Total:N", "Pedidos:Q"]).properties(height=280))
    st.subheader("🏆 Lo más vendido")
    barras([(n, u, f"{u} {'unidad' if u == 1 else 'unidades'}, {d.pesos(t)}", "#d9381e" if i == 0 else "#ffb34d")
            for i, (n, u, t) in enumerate(e["top"])])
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
        pedir_clave("restaurante", clave, "Ingreso del restaurante")
        return
    vistas = {"🧾 Pedidos": vista_pedidos, "💰 Caja": vista_caja, "📊 Estadísticas": vista_estadisticas,
              "⭐ Opiniones": vista_opiniones,
              "🍛 Platos y bebidas": vista_menu, "⚙️ Ajustes": vista_ajustes}
    portada("Panel del restaurante", "👨‍🍳")
    if es_demo():
        st.info("Versión de demostración: puedes probar todo con tranquilidad. Los datos son de ejemplo y se borran cada cierto tiempo.")
    mostrar_mensaje()
    vista = st.pills("Sección", list(vistas), default="🧾 Pedidos", key="vista", label_visibility="collapsed") or "🧾 Pedidos"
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
