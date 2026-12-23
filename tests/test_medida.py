import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "handoff-clear" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from medida import Medida, SinMedida, medir  # noqa: E402


def _assistant(
    msg_id: str,
    tokens: int,
    *,
    modelo: str = "claude-opus-5-5",
    sidechain: bool = False,
    content: list | None = None,
    entrypoint: str | None = None,
    con_usage: bool = True,
) -> dict:
    mensaje: dict = {"id": msg_id, "model": modelo}
    if con_usage:
        mensaje["usage"] = {
            "input_tokens": tokens,
            "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0,
        }
    if content is not None:
        mensaje["content"] = content
    evento: dict = {"type": "assistant", "message": mensaje}
    if sidechain:
        evento["isSidechain"] = True
    if entrypoint is not None:
        evento["entrypoint"] = entrypoint
    return evento


def _compact() -> dict:
    return {"type": "system", "subtype": "compact_boundary"}


class TestMedida(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.config = self._tmp.name
        self.sesion = "sesion-test"
        os.makedirs(os.path.join(self.config, "context-window"), exist_ok=True)
        self._fijar_ventana(1_000_000)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _fijar_ventana(self, ventana: int) -> None:
        ruta = os.path.join(self.config, "context-window", self.sesion)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(f"{ventana}\n")

    def _escribir_transcript(self, eventos: list[dict | str]) -> str:
        ruta = os.path.join(self.config, f"{self.sesion}.jsonl")
        with open(ruta, "w", encoding="utf-8") as f:
            for ev in eventos:
                if isinstance(ev, str):
                    f.write(ev + "\n")
                else:
                    f.write(json.dumps(ev) + "\n")
        return ruta

    def _medir(self, eventos: list[dict | str], **kwargs) -> Medida | None:
        ruta = self._escribir_transcript(eventos)
        return medir(self.config, ruta, self.sesion, **kwargs)

    def test_borde_exacto_sin_redondear(self) -> None:
        bajo = self._medir([_assistant("m1", 299_999)])
        self.assertIsNotNone(bajo)
        assert bajo is not None
        self.assertEqual(bajo.tokens, 299_999)
        self.assertEqual(bajo.ventana, 1_000_000)
        self.assertEqual(bajo.porcentaje, 30)
        self.assertEqual(bajo.turnos, 0)
        self.assertFalse(bajo.nacio_sobre)

        en_umbral = self._medir([_assistant("m1", 300_000)])
        self.assertIsNotNone(en_umbral)
        assert en_umbral is not None
        self.assertEqual(en_umbral.tokens, 300_000)
        self.assertEqual(en_umbral.porcentaje, 30)
        self.assertEqual(en_umbral.turnos, 1)
        self.assertTrue(en_umbral.nacio_sobre)

    def test_dos_lineas_mismo_id_cuentan_uno(self) -> None:
        res = self._medir([
            _assistant("m1", 200_000),
            _assistant("m2", 310_000, content=[{"type": "text", "text": "a"}]),
            _assistant("m2", 310_000, content=[{"type": "tool_use", "id": "tu_1", "name": "Bash"}]),
        ])
        assert res is not None
        self.assertEqual(res.turnos, 1)
        self.assertFalse(res.nacio_sobre)

    def test_sidechain_no_cuenta(self) -> None:
        res = self._medir([
            _assistant("m1", 100_000, entrypoint="cli"),
            _assistant("sc1", 900_000, sidechain=True, entrypoint="sdk-cli"),
            {"type": "custom-title", "customTitle": "sup-real"},
            {"type": "custom-title", "customTitle": "subagente", "isSidechain": True},
            {"type": "system", "subtype": "compact_boundary", "isSidechain": True},
            _assistant("m2", 320_000),
        ])
        assert res is not None
        self.assertEqual(res.tokens, 320_000)
        self.assertEqual(res.turnos, 1)
        self.assertFalse(res.lanzada_por_sdk)
        self.assertEqual(res.titulo, "sup-real")

    def test_seis_ids_sobre_umbral_dan_seis(self) -> None:
        eventos = [_assistant("m0", 100_000)]
        eventos.extend(_assistant(f"m{i}", 300_000 + i * 1_000) for i in range(1, 7))
        res = self._medir(eventos)
        assert res is not None
        self.assertEqual(res.turnos, 6)

    def test_compact_boundary_seguido_de_turno_al_10_por_ciento_da_cero(self) -> None:
        res = self._medir([
            _assistant("m1", 310_000),
            _assistant("m2", 320_000),
            _compact(),
            _assistant("m3", 100_000),
        ])
        assert res is not None
        self.assertEqual(res.tokens, 100_000)
        self.assertEqual(res.porcentaje, 10)
        self.assertEqual(res.turnos, 0)
        self.assertFalse(res.nacio_sobre)

    def test_compact_boundary_reinicia_conteo_turnos(self) -> None:
        res = self._medir([
            _assistant("m1", 310_000),
            _assistant("m2", 320_000),
            _compact(),
            _assistant("m3", 100_000),
            _assistant("m4", 300_000),
            _assistant("m5", 310_000),
        ])
        assert res is not None
        self.assertEqual(res.turnos, 2)

    def test_ultimo_por_debajo_del_umbral_da_cero(self) -> None:
        res = self._medir([
            _assistant("m1", 310_000),
            _assistant("m2", 250_000),
        ])
        assert res is not None
        self.assertEqual(res.turnos, 0)

    def test_cuenta_desde_el_primero_sobre_umbral_si_ultimo_esta_sobre(self) -> None:
        res = self._medir([
            _assistant("m1", 100_000),
            _assistant("m2", 310_000),
            _assistant("m3", 250_000),
            _assistant("m4", 310_000),
        ])
        assert res is not None
        self.assertEqual(res.turnos, 3)

    def test_tool_use_id_ausente_suma_uno_sobre_umbral_y_cero_al_10(self) -> None:
        sobre = self._medir(
            [
                _assistant("m1", 310_000, content=[{"type": "tool_use", "id": "tu_1"}]),
            ],
            tool_use_id="tu_2",
        )
        assert sobre is not None
        self.assertEqual(sobre.turnos, 2)

        bajo = self._medir(
            [
                _assistant("m1", 100_000, content=[{"type": "tool_use", "id": "tu_1"}]),
            ],
            tool_use_id="tu_2",
        )
        assert bajo is not None
        self.assertEqual(bajo.turnos, 0)

    def test_tool_use_id_presente_no_suma_y_no_confunde_prefijos(self) -> None:
        eventos = [
            _assistant(
                "m1",
                310_000,
                content=[{"type": "tool_use", "id": "tu_10"}],
            ),
            {
                "type": "user",
                "message": {
                    "content": [{"type": "tool_result", "tool_use_id": "tu_10", "content": "ok"}]
                },
            },
        ]
        presente = self._medir(eventos, tool_use_id="tu_10")
        assert presente is not None
        self.assertEqual(presente.turnos, 1)

        prefijo = self._medir(eventos, tool_use_id="tu_1")
        assert prefijo is not None
        self.assertEqual(prefijo.turnos, 2)

    def test_tool_use_id_detectado_en_linea_assistant_sin_usage_o_tool_result(self) -> None:
        eventos = [
            _assistant("m1", 310_000),
            _assistant(
                "m2",
                0,
                con_usage=False,
                content=[{"type": "tool_use", "id": "tu_sin_usage"}],
            ),
        ]
        res = self._medir(eventos, tool_use_id="tu_sin_usage")
        assert res is not None
        self.assertEqual(res.turnos, 1)

        eventos_tr = [
            _assistant("m1", 310_000),
            {
                "type": "user",
                "message": {
                    "content": [{"type": "tool_result", "tool_use_id": "tu_res", "content": "ok"}]
                },
            },
        ]
        res_tr = self._medir(eventos_tr, tool_use_id="tu_res")
        assert res_tr is not None
        self.assertEqual(res_tr.turnos, 1)

    def test_dos_herramientas_mismo_turno_dan_mismo_numero(self) -> None:
        ruta = self._escribir_transcript([
            _assistant("m1", 300_000, content=[{"type": "tool_use", "id": "tu_old"}]),
        ])
        a = medir(self.config, ruta, self.sesion, tool_use_id="tu_par_a")
        b = medir(self.config, ruta, self.sesion, tool_use_id="tu_par_b")
        assert a is not None and b is not None
        self.assertEqual(a.turnos, 2)
        self.assertEqual(b.turnos, 2)

        ruta_presentes = self._escribir_transcript([
            _assistant("m1", 300_000, content=[{"type": "tool_use", "id": "tu_par_a"}]),
            _assistant("m1", 300_000, content=[{"type": "tool_use", "id": "tu_par_b"}]),
        ])
        a2 = medir(self.config, ruta_presentes, self.sesion, tool_use_id="tu_par_a")
        b2 = medir(self.config, ruta_presentes, self.sesion, tool_use_id="tu_par_b")
        assert a2 is not None and b2 is not None
        self.assertEqual(a2.turnos, 1)
        self.assertEqual(b2.turnos, 1)

    def test_transcript_vacio_o_sin_turnos_da_none(self) -> None:
        self.assertIsNone(self._medir([]))
        self.assertIsNone(self._medir([
            "linea invalida",
            {"type": "user", "message": {"role": "user", "content": "hola"}},
            _assistant("sc", 500_000, sidechain=True),
            _assistant("syn", 0, modelo="<synthetic>"),
        ]))

    def test_primer_turno_al_35_da_nacio_sobre(self) -> None:
        res = self._medir([
            _assistant("m1", 350_000),
            _assistant("m2", 360_000),
        ])
        assert res is not None
        self.assertTrue(res.nacio_sobre)
        self.assertEqual(res.turnos, 2)

    def test_bajar_del_umbral_apaga_nacio_sobre(self) -> None:
        res = self._medir([
            _assistant("m1", 350_000),
            _compact(),
            _assistant("m2", 100_000),
            _assistant("m3", 320_000),
        ])
        assert res is not None
        self.assertFalse(res.nacio_sobre)
        self.assertEqual(res.turnos, 1)

    def test_ventana_desconocida_da_sin_medida(self) -> None:
        os.remove(os.path.join(self.config, "context-window", self.sesion))
        ruta = self._escribir_transcript([_assistant("m1", 100_000, modelo="modelo-desconocido")])
        with self.assertRaises(SinMedida) as ctx:
            medir(self.config, ruta, self.sesion)
        self.assertEqual(ctx.exception.codigo, "sin_ventana")

    def test_transcript_inexistente_da_sin_transcript(self) -> None:
        faltante = os.path.join(self.config, "no-existe.jsonl")
        with self.assertRaises(SinMedida) as ctx:
            medir(self.config, faltante, self.sesion)
        self.assertEqual(ctx.exception.codigo, "sin_transcript")

    def test_ignora_synthetic(self) -> None:
        res = self._medir([
            _assistant("m1", 310_000),
            _assistant("syn", 0, modelo="<synthetic>"),
        ])
        assert res is not None
        self.assertEqual(res.tokens, 310_000)
        self.assertEqual(res.turnos, 1)

    def test_lanzada_por_sdk_y_titulo(self) -> None:
        res_sdk = self._medir([
            {"type": "user", "entrypoint": "sdk-cli", "message": {"content": "hola"}},
            {"type": "custom-title", "customTitle": "primero"},
            {"type": "agent-name", "agentName": "orq-demo"},
            _assistant("m1", 100_000),
        ])
        assert res_sdk is not None
        self.assertTrue(res_sdk.lanzada_por_sdk)
        self.assertEqual(res_sdk.titulo, "orq-demo")

        res_cli = self._medir([
            {"type": "user", "entrypoint": "cli", "message": {"content": "hola"}},
            {"type": "agent-name", "agentName": "viejo"},
            {"type": "custom-title", "customTitle": "sup-repo"},
            _assistant("m1", 100_000),
        ])
        assert res_cli is not None
        self.assertFalse(res_cli.lanzada_por_sdk)
        self.assertEqual(res_cli.titulo, "sup-repo")

    def test_umbral_configurable(self) -> None:
        res = self._medir([_assistant("m1", 50_000)], umbral=5)
        assert res is not None
        self.assertEqual(res.turnos, 1)
        self.assertTrue(res.nacio_sobre)

    def test_compact_boundary_sin_turnos_posteriores(self) -> None:
        res = self._medir([
            _assistant("m1", 350_000),
            _compact(),
        ])
        assert res is not None
        self.assertEqual(res.turnos, 0)
        self.assertTrue(res.nacio_sobre)

    def test_medida_es_frozen_y_redondea_porcentaje(self) -> None:
        res = self._medir([_assistant("m1", 299_999)])
        assert res is not None
        self.assertEqual(res.porcentaje, 30)
        with self.assertRaises(AttributeError):
            res.turnos = 9  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
