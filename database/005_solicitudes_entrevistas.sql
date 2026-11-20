-- RF03 Bloque 1. Aplicación MANUAL por migrador, primero en BD de pruebas aprobada.
-- No ejecutar desde FastAPI. Requiere 001 y 004. No altera tablas RF01/RF02.
BEGIN;

CREATE TABLE public.solicitudes (
    id UUID PRIMARY KEY,
    empresa_id UUID NOT NULL REFERENCES public.empresas(id) ON DELETE RESTRICT,
    usuario_creador_id UUID NOT NULL REFERENCES public.usuarios(id) ON DELETE RESTRICT,
    titulo VARCHAR(150) NOT NULL CHECK (length(btrim(titulo)) > 0),
    estado TEXT NOT NULL CHECK (estado IN ('BORRADOR', 'RECIBIDA')),
    creado_en TIMESTAMPTZ NOT NULL,
    actualizado_en TIMESTAMPTZ NOT NULL CHECK (actualizado_en >= creado_en),
    revision INTEGER NOT NULL CHECK (revision >= 1)
);
CREATE INDEX idx_solicitudes_empresa_fecha ON public.solicitudes (empresa_id, creado_en DESC, id DESC);

CREATE TABLE public.entrevistas (
    id UUID PRIMARY KEY,
    solicitud_id UUID NOT NULL UNIQUE REFERENCES public.solicitudes(id) ON DELETE RESTRICT,
    creado_en TIMESTAMPTZ NOT NULL
);

CREATE TABLE public.contexto_versiones (
    id UUID PRIMARY KEY,
    solicitud_id UUID NOT NULL REFERENCES public.solicitudes(id) ON DELETE RESTRICT,
    version INTEGER NOT NULL CHECK (version >= 1),
    actividad_proceso VARCHAR(4000),
    problema VARCHAR(4000),
    objetivo VARCHAR(4000),
    impacto VARCHAR(4000),
    restricciones VARCHAR(4000),
    recursos VARCHAR(4000),
    presupuesto VARCHAR(4000),
    origen TEXT NOT NULL DEFAULT 'MANUAL' CHECK (origen = 'MANUAL'),
    creado_por UUID NOT NULL REFERENCES public.usuarios(id) ON DELETE RESTRICT,
    creado_en TIMESTAMPTZ NOT NULL,
    confirmado_por UUID REFERENCES public.usuarios(id) ON DELETE RESTRICT,
    confirmado_en TIMESTAMPTZ,
    UNIQUE (solicitud_id, version),
    CHECK ((confirmado_por IS NULL) = (confirmado_en IS NULL)),
    CHECK (confirmado_en IS NULL OR confirmado_en >= creado_en),
    CHECK (confirmado_en IS NULL OR (
        actividad_proceso IS NOT NULL AND length(btrim(actividad_proceso)) > 0 AND
        problema IS NOT NULL AND length(btrim(problema)) > 0 AND
        objetivo IS NOT NULL AND length(btrim(objetivo)) > 0
    ))
);

CREATE TABLE public.eventos_solicitud (
    id UUID PRIMARY KEY,
    solicitud_id UUID NOT NULL REFERENCES public.solicitudes(id) ON DELETE RESTRICT,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    tipo TEXT NOT NULL CHECK (tipo IN ('CREADA', 'CONTEXTO_GUARDADO', 'CONTEXTO_CONFIRMADO', 'RECIBIDA')),
    actor_id UUID NOT NULL REFERENCES public.usuarios(id) ON DELETE RESTRICT,
    fecha TIMESTAMPTZ NOT NULL,
    estado TEXT NOT NULL CHECK (estado IN ('BORRADOR', 'RECIBIDA')),
    contexto_version INTEGER,
    UNIQUE (solicitud_id, revision),
    FOREIGN KEY (solicitud_id, contexto_version)
        REFERENCES public.contexto_versiones(solicitud_id, version) ON DELETE RESTRICT,
    CHECK ((tipo = 'RECIBIDA') = (estado = 'RECIBIDA')),
    CHECK ((tipo = 'CREADA' AND contexto_version IS NULL)
        OR (tipo <> 'CREADA' AND contexto_version IS NOT NULL))
);

GRANT USAGE ON SCHEMA public TO continuity_app;
GRANT SELECT, INSERT ON public.solicitudes, public.entrevistas,
    public.contexto_versiones, public.eventos_solicitud TO continuity_app;
GRANT UPDATE (estado, actualizado_en, revision) ON public.solicitudes TO continuity_app;
GRANT UPDATE (confirmado_por, confirmado_en) ON public.contexto_versiones TO continuity_app;
-- Sin DELETE ni UPDATE del contenido de versiones o eventos. La confirmación es metadato.
COMMIT;
