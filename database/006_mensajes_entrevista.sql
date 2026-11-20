-- RF03 Bloque 2. SOLO migrador autorizado, después de 005. No ejecutar desde FastAPI.
BEGIN;

CREATE TABLE public.operaciones_entrevista (
    id UUID NOT NULL,
    entrevista_id UUID NOT NULL REFERENCES public.entrevistas(id) ON DELETE RESTRICT,
    revision_entrada INTEGER NOT NULL CHECK (revision_entrada >= 1),
    revision_reservada INTEGER NOT NULL CHECK (revision_reservada = revision_entrada + 1),
    estado TEXT NOT NULL CHECK (estado IN ('EN_CURSO', 'COMPLETADA', 'SOLO_TEXTO', 'ERROR', 'DESACTUALIZADA')),
    intentos INTEGER NOT NULL CHECK (intentos >= 1),
    token UUID NOT NULL,
    vence_en TIMESTAMPTZ NOT NULL,
    codigo_error TEXT CHECK (codigo_error IN ('TIMEOUT', 'NO_DISPONIBLE', 'RESPUESTA_INVALIDA')),
    resultado JSONB,
    modelo VARCHAR(100),
    prompt_version VARCHAR(100) NOT NULL,
    PRIMARY KEY (entrevista_id, id),
    CHECK (resultado IS NULL OR jsonb_typeof(resultado) = 'object'),
    CHECK ((estado = 'COMPLETADA') = (resultado IS NOT NULL))
);
CREATE UNIQUE INDEX idx_operacion_activa ON public.operaciones_entrevista (entrevista_id)
    WHERE estado = 'EN_CURSO';

CREATE TABLE public.mensajes (
    id UUID PRIMARY KEY,
    entrevista_id UUID NOT NULL REFERENCES public.entrevistas(id) ON DELETE RESTRICT,
    operacion_id UUID NOT NULL,
    emisor TEXT NOT NULL CHECK (emisor IN ('CLIENTE', 'IA')),
    contenido TEXT NOT NULL CHECK (length(btrim(contenido)) BETWEEN 1 AND 10000),
    fecha TIMESTAMPTZ NOT NULL,
    secuencia INTEGER NOT NULL CHECK (secuencia >= 1),
    FOREIGN KEY (entrevista_id, operacion_id)
        REFERENCES public.operaciones_entrevista(entrevista_id, id) ON DELETE RESTRICT,
    UNIQUE (entrevista_id, secuencia),
    UNIQUE (entrevista_id, operacion_id, emisor)
);

-- Nombres generados por el esquema 005 del repositorio. No se modifica 005 aplicada.
ALTER TABLE public.eventos_solicitud DROP CONSTRAINT eventos_solicitud_tipo_check;
ALTER TABLE public.eventos_solicitud ADD CONSTRAINT eventos_solicitud_tipo_check
    CHECK (tipo IN ('CREADA', 'CONTEXTO_GUARDADO', 'CONTEXTO_CONFIRMADO', 'RECIBIDA', 'MENSAJE_CLIENTE'));
ALTER TABLE public.eventos_solicitud DROP CONSTRAINT eventos_solicitud_check1;
ALTER TABLE public.eventos_solicitud ADD CONSTRAINT eventos_solicitud_contexto_check
    CHECK ((tipo = 'CREADA' AND contexto_version IS NULL) OR tipo = 'MENSAJE_CLIENTE'
        OR (tipo IN ('CONTEXTO_GUARDADO', 'CONTEXTO_CONFIRMADO', 'RECIBIDA') AND contexto_version IS NOT NULL));

GRANT SELECT, INSERT ON public.operaciones_entrevista, public.mensajes TO continuity_app;
GRANT UPDATE (estado, intentos, token, vence_en, codigo_error, resultado, modelo)
    ON public.operaciones_entrevista TO continuity_app;
-- Sin UPDATE/DELETE de mensajes. No cambia permisos ni tablas RF01/RF02.
COMMIT;
