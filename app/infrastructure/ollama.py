"""Adaptador HTTP Ollama sin SDK ni servicios adicionales. Sin conexiones al componer."""
import json
import os
import socket
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from app.core.interview_models import FalloLLM, GeneracionLLM, LimitesEntrevista


@dataclass(frozen=True, slots=True)
class OllamaConfig:
    base_url: str = 'http://127.0.0.1:11435'
    modelo: str = 'gemma3:1b'
    timeout: int = 300
    num_ctx: int = 4096
    num_predict: int = 384

    def __post_init__(self):
        url = urlsplit(self.base_url)
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password
                or url.query or url.fragment or url.path not in ('', '/')
                or not self.modelo or len(self.modelo) > 100 or any(ord(c) < 32 for c in self.modelo)
                or min(self.timeout, self.num_ctx, self.num_predict) < 1):
            raise ValueError('Configuración Ollama inválida')

    @classmethod
    def desde_entorno(cls):
        return cls(os.getenv('OLLAMA_BASE_URL', 'http://127.0.0.1:11435'),
                   os.getenv('OLLAMA_MODEL', 'gemma3:1b'),
                   int(os.getenv('OLLAMA_TIMEOUT_SECONDS', '300')),
                   int(os.getenv('OLLAMA_NUM_CTX', '4096')),
                   int(os.getenv('OLLAMA_NUM_PREDICT', '384')))


def limites_desde_entorno(config):
    return LimitesEntrevista(
        entrada_chars=int(os.getenv('OLLAMA_MAX_INPUT_CHARS', '2000')),
        historial_mensajes=int(os.getenv('OLLAMA_MAX_HISTORY_MESSAGES', '12')),
        historial_chars=int(os.getenv('OLLAMA_MAX_HISTORY_CHARS', '6000')),
        turnos=int(os.getenv('OLLAMA_MAX_TURNS', '30')),
        intentos=int(os.getenv('OLLAMA_MAX_ATTEMPTS', '2')),
        simultaneas=int(os.getenv('OLLAMA_MAX_CONCURRENT', '1')), timeout=config.timeout,
        num_ctx=config.num_ctx, num_predict=config.num_predict,
    )


class OllamaProvider:
    def __init__(self, config=None, abrir=None):
        self.config = config or OllamaConfig()
        # Sin proxies ambientales ni redirecciones configuradas por el navegador.
        self._abrir = abrir or build_opener(ProxyHandler({})).open

    def generar(self, mensajes, esquema):
        payload = {'model': self.config.modelo, 'stream': False, 'format': esquema,
                   'messages': [{'role': m.role, 'content': m.content} for m in mensajes],
                   'options': {'temperature': 0.2, 'num_ctx': self.config.num_ctx,
                               'num_predict': self.config.num_predict}}
        request = Request(self.config.base_url.rstrip('/') + '/api/chat',
                          data=json.dumps(payload).encode('utf-8'),
                          headers={'Content-Type': 'application/json'}, method='POST')
        try:
            with self._abrir(request, timeout=self.config.timeout) as respuesta:
                raw = respuesta.read(65537)
                if len(raw) > 65536:
                    raise FalloLLM('RESPUESTA_INVALIDA')
            objeto = json.loads(raw)
            texto = objeto['message']['content']
            if objeto.get('done') is not True or not isinstance(texto, str) or not texto.strip() or len(texto) > 16000:
                raise FalloLLM('RESPUESTA_INVALIDA')
            return GeneracionLLM(texto, self.config.modelo)
        except (TimeoutError, socket.timeout):
            raise FalloLLM('TIMEOUT') from None
        except HTTPError:
            raise FalloLLM('NO_DISPONIBLE') from None
        except URLError as exc:
            raise FalloLLM('TIMEOUT' if isinstance(exc.reason, TimeoutError) else 'NO_DISPONIBLE') from None
        except (ValueError, KeyError, TypeError, UnicodeError, RecursionError):
            raise FalloLLM('RESPUESTA_INVALIDA') from None
        except OSError:
            raise FalloLLM('NO_DISPONIBLE') from None
