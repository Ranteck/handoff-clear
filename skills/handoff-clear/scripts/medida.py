"""Mide tokens, ventana y turnos sobre el umbral en un transcript de Claude Code."""
from dataclasses import dataclass
import json
import os
import re

# shortcut: lee la ventana real desde context-window/<session_id> (escrita por statusline.sh);
# si falta, usa env/settings (MAX_CONTEXT_TOKENS, DISABLE_1M_CONTEXT, AUTO_COMPACT_WINDOW)
# y la tabla de modelos en el JSONL. Modelos nuevos fuera de esa tabla requieren actualizar
# los patrones de abajo si no corre statusline.
_VENTANA_200K = 200_000
_VENTANA_1M = 1_000_000
_RE_1M = re.compile(r"^claude-[a-z]+-5(?:$|-)")
_RE_200K = re.compile(r"^claude-(?:[a-z]+-(?:3|4)|3(?:-[57])?-[a-z]+)(?:$|-)")
_CLAVES_TOKENS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
_SIN_PRIMER_TURNO = object()


@dataclass(frozen=True)
class Medida:
    tokens: int
    ventana: int
    turnos: int
    nacio_sobre: bool
    lanzada_por_sdk: bool
    titulo: str

    @property
    def porcentaje(self) -> int:
        return round(self.tokens * 100 / self.ventana)


class SinMedida(Exception):
    """Error al medir el contexto; `codigo` vale `sin_transcript` o `sin_ventana`."""

    def __init__(self, codigo: str) -> None:
        self.codigo = codigo
        super().__init__(codigo)


def _parse_tokens(raw: str | None) -> int | None:
    if not raw:
        return None
    s = str(raw).strip().lower()
    mult = 1
    if s.endswith("k"):
        mult, s = 1_000, s[:-1]
    elif s.endswith("m"):
        mult, s = 1_000_000, s[:-1]
    if not s.isdigit():
        return None
    val = int(s) * mult
    return val if val > 0 else None


def _cargar_settings_env(config: str) -> dict[str, str]:
    ruta = os.path.join(config, "settings.json")
    try:
        with open(ruta, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, UnicodeDecodeError, ValueError):
        return {}  # respaldo intencional: sin settings.json legible o válido seguimos sin env
    if not isinstance(data, dict):
        return {}
    env = data.get("env")
    return env if isinstance(env, dict) else {}


def _leer_env(config_env: dict[str, str], clave: str) -> str | None:
    val = os.environ.get(clave)
    if val is not None and val != "":
        return val
    val = config_env.get(clave)
    return str(val) if val is not None and val != "" else None


def _ventana_por_modelo(modelo: str | None) -> int | None:
    if not isinstance(modelo, str) or not modelo.strip():
        return None
    m = modelo.strip().lower()
    if "[1m]" in m or _RE_1M.match(m):
        return _VENTANA_1M
    if _RE_200K.match(m):
        return _VENTANA_200K
    return None


def _determinar_ventana(config: str, sesion: str, modelo: str | None) -> int | None:
    ruta_ventana = os.path.join(config, "context-window", sesion)
    try:
        with open(ruta_ventana, encoding="utf-8") as f:
            contenido = f.read().strip()
        if contenido.isdigit() and int(contenido) > 0:
            return int(contenido)
    except (OSError, UnicodeDecodeError, ValueError):
        pass  # respaldo intencional: archivo ausente o ilegible cae a env/settings/modelo

    config_env = _cargar_settings_env(config)

    max_tokens = _parse_tokens(_leer_env(config_env, "CLAUDE_CODE_MAX_CONTEXT_TOKENS"))
    if max_tokens is not None:
        base = max_tokens
    elif _leer_env(config_env, "CLAUDE_CODE_DISABLE_1M_CONTEXT") == "1":
        base = _VENTANA_200K
    else:
        base = _ventana_por_modelo(modelo)

    compact = _parse_tokens(_leer_env(config_env, "CLAUDE_CODE_AUTO_COMPACT_WINDOW"))
    if compact is not None:
        return min(base, compact) if base is not None else compact

    return base


def _contiene_tool_use_id(evento: dict, tool_use_id: str) -> bool:
    if evento.get("tool_use_id") == tool_use_id:
        return True
    mensaje = evento.get("message")
    if not isinstance(mensaje, dict):
        return False
    contenido = mensaje.get("content")
    if not isinstance(contenido, list):
        return False
    for bloque in contenido:
        if not isinstance(bloque, dict):
            continue
        tipo = bloque.get("type")
        if tipo == "tool_use" and bloque.get("id") == tool_use_id:
            return True
        if tipo == "tool_result" and bloque.get("tool_use_id") == tool_use_id:
            return True
    return False


def _tokens_de_uso(uso: dict) -> int:
    return sum(uso.get(k) or 0 for k in _CLAVES_TOKENS)


def medir(
    config: str,
    transcript: str,
    sesion: str,
    tool_use_id: str | None = None,
    umbral: int = 30,
) -> Medida | None:
    """Devuelve la medida actual del transcript, o `None` si todavía no tiene turnos."""
    ultimo_tokens: int | None = None
    ultimo_modelo: str | None = None
    primer_id: object = _SIN_PRIMER_TURNO
    primer_tokens = 0
    minimo_posterior: int | None = None
    turnos_desde_compact: dict[object, int] = {}
    lanzada_por_sdk = False
    titulo = ""
    vio_tool_use = False
    buscar_id = bool(tool_use_id)

    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                # Evita json.loads en líneas grandes que no aportan campos de la medida.
                posible_uso = '"assistant"' in linea and '"usage"' in linea
                posible_compact = '"compact_boundary"' in linea
                posible_titulo = '"customTitle"' in linea or '"agentName"' in linea
                posible_ep = '"entrypoint"' in linea
                posible_id = buscar_id and not vio_tool_use and tool_use_id in linea  # type: ignore[operator]
                if not (posible_uso or posible_compact or posible_titulo or posible_ep or posible_id):
                    continue
                try:
                    evento = json.loads(linea)
                except json.JSONDecodeError:
                    continue  # líneas parciales o ajenas al formato no cuentan
                if not isinstance(evento, dict) or evento.get("isSidechain"):
                    continue

                if posible_titulo:
                    nuevo_titulo = evento.get("customTitle") or evento.get("agentName")
                    if isinstance(nuevo_titulo, str) and nuevo_titulo:
                        titulo = nuevo_titulo

                if posible_ep:
                    ep = evento.get("entrypoint")
                    if isinstance(ep, str) and ep:
                        lanzada_por_sdk = ep.startswith("sdk")

                if posible_id and _contiene_tool_use_id(evento, tool_use_id):  # type: ignore[arg-type]
                    vio_tool_use = True

                if posible_compact and (
                    evento.get("subtype") == "compact_boundary"
                    or evento.get("type") == "compact_boundary"
                ):
                    turnos_desde_compact.clear()
                    continue

                if not posible_uso or evento.get("type") != "assistant":
                    continue
                mensaje = evento.get("message")
                if not isinstance(mensaje, dict) or mensaje.get("model") == "<synthetic>":
                    continue
                uso = mensaje.get("usage")
                if not isinstance(uso, dict) or not uso:
                    continue

                tokens = _tokens_de_uso(uso)
                msg_id = mensaje.get("id")
                clave: object = msg_id if isinstance(msg_id, str) and msg_id else object()
                if primer_id is _SIN_PRIMER_TURNO:
                    primer_id = clave
                    primer_tokens = tokens
                elif isinstance(msg_id, str) and msg_id and primer_id == msg_id:
                    primer_tokens = tokens
                else:
                    minimo_posterior = tokens if minimo_posterior is None else min(minimo_posterior, tokens)
                turnos_desde_compact[clave] = tokens
                ultimo_tokens = tokens
                ultimo_modelo = mensaje.get("model")
    except OSError as exc:
        raise SinMedida("sin_transcript") from exc

    if ultimo_tokens is None:
        return None

    ventana = _determinar_ventana(config, sesion, ultimo_modelo)
    if ventana is None:
        raise SinMedida("sin_ventana")

    umbral_tokens = umbral * ventana
    if not turnos_desde_compact or ultimo_tokens * 100 < umbral_tokens:
        turnos = 0
    else:
        turnos = 0
        encontro = False
        for t in turnos_desde_compact.values():
            if not encontro and t * 100 >= umbral_tokens:
                encontro = True
            if encontro:
                turnos += 1

    # Solo suma el turno pendiente si el transcript ya muestra el cruce del umbral.
    if turnos >= 1 and buscar_id and not vio_tool_use:
        turnos += 1

    # Si después bajó, lo que vuelva a cruzar es contexto propio y recibe la orden.
    nacio_sobre = primer_tokens * 100 >= umbral_tokens and (
        minimo_posterior is None or minimo_posterior * 100 >= umbral_tokens
    )
    return Medida(
        tokens=ultimo_tokens,
        ventana=ventana,
        turnos=turnos,
        nacio_sobre=nacio_sobre,
        lanzada_por_sdk=lanzada_por_sdk,
        titulo=titulo,
    )
