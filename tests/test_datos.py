"""Pruebas:  python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import datos as d  # noqa: E402


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.b = d.Datos(archivo=os.path.join(tempfile.mkdtemp(), "prueba.db"))
        self.p = self.b.productos()[0]

    def pedir(self, **c):
        v = dict(carrito={self.p["id"]: 2}, modo="mesa", mesa=3, direccion="", referencia="", mapa="", nombre="Ana",
                 celular="3005550100", pago="Efectivo", nota="", total_visto=self.p["precio"] * 2)
        return self.b.crear_pedido(**{**v, **c})

    def test_recorrido(self):
        oid = self.pedir()
        self.assertEqual(self.b.caja(d.hoy())["total"], 0)
        self.b.poner_minutos(oid, 20)
        p = self.b.pedidos()[0]
        self.assertEqual((p["minutos"], p["items"][0]["cantidad"]), (20, 2))
        self.assertIn("estará listo en unos 20 minutos", d.mensaje_whatsapp(p, "X"))
        self.b.cambiar_estado(oid, "entregado")
        total = self.p["precio"] * 2
        c = self.b.caja(d.hoy())
        self.assertEqual((c["total"], c["pagos"]["Efectivo"], c["abiertos"]), (total, total, 0))
        for periodo, (n, _) in d.PERIODOS.items():
            e = self.b.estadisticas(periodo)
            self.assertEqual((len(e["barras"]), e["barras"][-1][1], e["top"][0][1]), (n, total, 2))
        self.b.cambiar_estado(oid, "preparando")
        self.assertEqual(self.b.caja(d.hoy())["total"], 0)

    def test_recibido_y_opinion(self):
        oid = self.pedir()
        self.b.confirmar_recibido(oid)  # todavía no lo han entregado
        self.b.calificar(oid, "Mala")
        self.assertEqual((self.b.pedido(oid)["recibido"], self.b.pedido(oid)["calificacion"]), (None, None))
        self.b.cambiar_estado(oid, "entregado")
        self.b.confirmar_recibido(oid)
        with self.assertRaises(d.ErrorDatos):
            self.b.calificar(oid, None)
        self.b.calificar(oid, "Buena", "  Muy  rico ")
        self.b.calificar(oid, "Mala")  # la opinión no se puede cambiar
        o = self.b.opiniones()
        self.assertEqual((o["cuenta"]["Buena"], o["cuenta"]["Mala"], o["lista"][0]["comentario"]), (1, 0, "Muy rico"))

    def test_base_de_version_anterior(self):
        archivo = os.path.join(tempfile.mkdtemp(), "vieja.db")
        con = d.sqlite3.connect(archivo)
        for sentencia in d.TABLAS:
            con.execute(sentencia)
        con.commit()
        con.close()
        self.assertEqual(d.Datos(archivo=archivo).opiniones()["lista"], [])

    def test_domicilio(self):
        envio = self.b.ajustes()["domicilio"]
        oid = self.pedir(modo="domicilio", direccion="Calle 10", total_visto=self.p["precio"] * 2 + envio)
        self.assertEqual(self.b.pedido(oid)["domicilio"], envio)

    def test_mapas(self):
        gps = d.enlace_gps({"lat": 4.6097102, "lng": -74.081749, "precision": 12})
        self.assertEqual(d.enlaces_mapa({"mapa": gps, "direccion": "x"}),
                         ("https://www.google.com/maps?q=4.609710,-74.081749",
                          "https://waze.com/ul?ll=4.609710,-74.081749&navigate=yes"))
        self.assertIn("q=Calle%2010%20%23%204-20&", d.enlaces_mapa({"mapa": "", "direccion": "Calle 10 # 4-20"})[1])
        for malo in (None, {}, {"lat": "x", "lng": 1}, {"lat": 100, "lng": 1}, {"lat": float("nan"), "lng": 1}):
            self.assertEqual(d.enlace_gps(malo), "")

    def test_rechaza(self):
        for malo in ({"total_visto": 1}, {"celular": "12"}, {"mesa": 99}, {"mesa": None}, {"carrito": {}},
                     {"carrito": {self.p["id"]: -1}}, {"modo": "domicilio"}, {"nombre": " "}, {"pago": "x"},
                     {"modo": "domicilio", "direccion": "a", "mapa": "javascript:x"}):
            with self.assertRaises(d.ErrorDatos, msg=str(malo)):
                self.pedir(**malo)

    def test_restaurar(self):
        self.pedir()
        self.b.guardar_producto(self.p["id"], "Otro", "", 1, "Bebidas")
        self.b.guardar_ajustes(nombre="Otro", clave_cliente="x")
        self.b.restaurar_ejemplo()
        self.assertEqual((self.b.productos()[0]["nombre"], self.b.ajustes()["nombre"], self.b.pedidos()),
                         (self.p["nombre"], "Mi restaurante", []))
        self.b.permanente = True
        with self.assertRaises(d.ErrorDatos):
            self.b.restaurar_ejemplo()

    def test_agotado(self):
        self.b.cambiar_disponible(self.p["id"], False)
        with self.assertRaises(d.ErrorDatos):
            self.pedir()

    def test_medianoche_colombia(self):
        self.assertEqual(d.milis(d.date(2026, 12, 15)), 1797310800000)

    def test_producto_y_ajustes(self):
        pid = self.b.guardar_producto(None, "Café", "", 4000, "Bebidas", b"foto")
        self.assertEqual(self.b.foto(pid), b"foto")
        self.b.guardar_producto(pid, "Tinto", "", 3000, "Bebidas")
        self.assertEqual(self.b.foto(pid), b"foto")
        self.b.borrar_producto(pid)
        self.assertNotIn(pid, [x["id"] for x in self.b.productos()])
        self.b.guardar_ajustes(nombre="El Fogón", mesas=20, recibe_domicilios=False)
        a = self.b.ajustes()
        self.assertEqual((a["nombre"], a["mesas"], a["recibe_domicilios"]), ("El Fogón", 20, False))


if __name__ == "__main__":
    unittest.main()
