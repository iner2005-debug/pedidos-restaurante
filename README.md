# 🍽️ Pedidos para restaurante

Aplicación en Streamlit para recibir pedidos desde la mesa o a domicilio. Tiene dos entradas:

| Quién | Enlace | Qué ve |
| --- | --- | --- |
| Cliente | `https://TU-APP.streamlit.app/?ver=cliente` | Menú, carrito y estado de su pedido |
| Restaurante | `https://TU-APP.streamlit.app/?ver=restaurante` | Pedidos, caja, estadísticas, menú y ajustes (con clave) |

La dirección sin nada al final muestra las dos opciones. Para el QR de una mesa usa `?ver=cliente&mesa=5`.

## Publicarla

### 1. Base de datos

Streamlit Cloud borra los archivos locales cuando la app se reinicia. Para conservar el menú, los pedidos y la caja se usa una base PostgreSQL externa, por ejemplo [Neon](https://neon.com), que tiene plan gratis.

Crea un proyecto y copia su dirección de conexión, que empieza por `postgresql://`. Las tablas se crean solas.

### 2. Streamlit Cloud

1. Entra a [share.streamlit.io](https://share.streamlit.io) con tu cuenta de GitHub y crea una app.
2. Escoge este repositorio, la rama `main` y el archivo `app.py`.
3. En **Secrets** pega esto con tus datos:

   ```toml
   clave_restaurante = "UNA_CLAVE_DE_8_O_MAS"
   base_datos = "postgresql://..."
   ```

Nunca escribas esas claves en GitHub.

### 3. Que no se duerma

La tarea `.github/workflows/mantener-despierta.yml` visita la app cada 6 horas. Para activarla, crea en GitHub la variable `APP_URL` con la dirección de tu app, en **Settings → Secrets and variables → Actions → Variables**.

## Versión de demostración

Mientras no haya `base_datos` en los Secrets, la app funciona como demostración: no deja eliminar platos ni poner clave a los clientes, limita cuántos platos y pedidos se crean, y tiene un botón para dejar todo como nuevo. Al conectar la base de datos se activan todas las funciones.

## Cómo funciona

- El cliente pone cantidades, escoge mesa o domicilio y deja su celular. Luego ve el estado y la demora de su pedido.
- En domicilios, el cliente toca «Enviar mi ubicación» y el celular le pide permiso. El restaurante la abre en Google Maps o Waze.
- El restaurante recibe el pedido con un sonido, escoge cuánto se demora y puede escribir por WhatsApp o llamar. A los celulares de 10 dígitos les agrega el 57 de Colombia.
- Cuando el restaurante marca la entrega, el cliente confirma «Sí, recibido» y califica: excelente, buena, regular o mala. Las **opiniones** le llegan al restaurante. El pedido sigue en la pantalla del cliente hasta entonces, aunque cierre la página.
- Una venta entra a la **caja** al tocar «Entregado y cobrado». Si el pedido se reabre, sale.
- Las **estadísticas** muestran ventas diarias, semanales, mensuales y anuales, y lo más vendido.
- La app registra la forma de pago, pero no cobra en línea.

## Probarla en un computador

```bash
pip install -r requirements.txt
mkdir -p .streamlit && echo 'clave_restaurante = "prueba123"' > .streamlit/secrets.toml
streamlit run app.py
```

Sin `base_datos`, guarda todo en el archivo `pedidos.db`.

Pruebas: `python -m unittest discover tests`
