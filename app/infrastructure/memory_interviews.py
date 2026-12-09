"""Entrevistas memory: comparte el bloqueo del agregado para CAS y publicación atómica."""
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from app.core.interview_models import Mensaje, finalizar, reservar
from app.core.request_models import SolicitudNoEncontrada


class MemoryInterviewRepository:
    def __init__(self, solicitudes):
        self._solicitudes = solicitudes
        self._operaciones = {}
        self._mensajes = {}

    def _actual(self, s):
        actual = self._solicitudes.buscar(s.id, s.empresa_id)
        if actual is None:
            raise SolicitudNoEncontrada('Solicitud no encontrada')
        return actual

    def iniciar(self, solicitud, operacion_id, contenido, revision, limites):
        with self._solicitudes._lock:
            s = self._actual(solicitud)
            key = (s.entrevista.id, operacion_id)
            anterior = self._operaciones.get(key)
            ahora = datetime.now(timezone.utc)
            operaciones = dict(self._operaciones)
            for k, o in tuple(operaciones.items()):
                if (k[0] == s.entrevista.id and o.id != operacion_id
                        and o.estado == 'EN_CURSO' and o.vence_en <= ahora):
                    operaciones[k] = replace(o, estado='ERROR', codigo_error='NO_DISPONIBLE')
            propias = [o for (eid, _), o in operaciones.items() if eid == s.entrevista.id]
            activas = any(o.estado == 'EN_CURSO' and o.id != operacion_id for o in propias)
            op, ejecutar = reservar(s, anterior, operacion_id, contenido, revision, limites,
                                   activas, len(propias))
            operaciones[key] = deepcopy(op)
            if ejecutar:
                if anterior is None:
                    nueva = s._con_evento('MENSAJE_CLIENTE', s.usuario_creador_id)
                    mensajes = self._mensajes.get(s.entrevista.id, ())
                    mensaje = Mensaje(uuid4(), s.entrevista.id, op.id, 'CLIENTE', contenido,
                                      datetime.now(timezone.utc), len(mensajes) + 1)
                    self._solicitudes.guardar(nueva, revision)
                    self._mensajes[s.entrevista.id] = mensajes + (mensaje,)
            self._operaciones = operaciones
            return deepcopy(op), ejecutar

    def finalizar(self, solicitud, operacion, estado, resultado, texto, codigo, modelo):
        with self._solicitudes._lock:
            s = self._actual(solicitud)
            key = (s.entrevista.id, operacion.id)
            op = finalizar(s, self._operaciones[key], operacion.token, estado, resultado, codigo, modelo)
            if texto:
                mensajes = self._mensajes.get(s.entrevista.id, ())
                mensaje = Mensaje(uuid4(), s.entrevista.id, op.id, 'IA', texto,
                                  datetime.now(timezone.utc), len(mensajes) + 1)
                self._mensajes[s.entrevista.id] = mensajes + (mensaje,)
            self._operaciones[key] = deepcopy(op)
            return deepcopy(op)

    def leer_historial(self, solicitud):
        with self._solicitudes._lock:
            s = self._actual(solicitud)
            mensajes = self._mensajes.get(s.entrevista.id, ())
            operaciones = tuple(deepcopy(o) for (eid, _), o in self._operaciones.items()
                                if eid == s.entrevista.id)
            return s.revision, mensajes, operaciones

    def historial(self, solicitud):
        with self._solicitudes._lock:
            self._actual(solicitud)
            return self._mensajes.get(solicitud.entrevista.id, ())

    def operaciones(self, solicitud):
        with self._solicitudes._lock:
            self._actual(solicitud)
            return tuple(deepcopy(o) for (eid, _), o in self._operaciones.items()
                         if eid == solicitud.entrevista.id)
