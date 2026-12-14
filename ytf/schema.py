"""Esquema JSON de guiones. Todo guion (escrito por Claude, por un LLM o a mano)
debe validar contra este esquema antes de producir un video."""
from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

Role = Literal["hook", "intro", "instructions", "story", "clue", "challenge", "countdown",
               "reveal", "explanation", "score", "transition", "outro"]
Layout = Literal["title", "statement", "evidence", "table", "countdown", "reveal",
                 "code", "suspects", "outro", "media_reveal",
                 "media_marco", "media_doble", "comparacion"]   # estilo de lista rapida (Diego, 2026-12-11)
Sfx = Literal["whoosh", "pop", "tick", "ding", "sting", "type"]
Music = Literal["tension", "light", "none", "keep"]


class Suspect(BaseModel):
    name: str
    color: Optional[str] = None
    note: Optional[str] = None


class Scene(BaseModel):
    id: str
    role: Role
    layout: Layout
    purpose: str = Field(..., description="Funcion narrativa de la escena")
    narration: str = ""
    heading: Optional[str] = None
    body: Optional[str] = None
    items: list[str] = []
    table: list[list[str]] = []
    suspects: list[Suspect] = []
    highlight: Optional[int] = None          # indice de item/sospechoso a resaltar
    prop: Optional[str] = None               # icono programatico: jar, window, safe, calendar, bench, note, flag, magnifier, trophy
    countdown: int = 0                       # segundos de cuenta regresiva tras la narracion
    min_duration: float = 0.0
    pause_after: float = 0.5
    sfx: list[Sfx] = []
    music: Music = "keep"
    transition: Literal["fade", "slide", "zoom", "cut", "blur"] = "fade"
    animation: Literal["slide_up", "pop", "typewriter", "stagger"] = "slide_up"
    chapter: Optional[str] = None            # crea un capitulo de YouTube en esta escena
    score_chip: Optional[str] = None         # p. ej. "Caso 2/5"
    media: Optional[str] = None              # consulta (en ingles) de foto/clip real con licencia libre
    media2: Optional[str] = None             # segundo clip (media_doble / comparacion)
    reaction: Optional[Literal["sorpresa", "risa", "ojos", "pensando"]] = None   # emoji de reaccion dibujado
    stamp: Optional[Literal["falso", "cierto"]] = None                         # tacha roja o palomita verde

    @field_validator("countdown")
    @classmethod
    def _cd(cls, v):
        if v < 0 or v > 30:
            raise ValueError("countdown debe estar entre 0 y 30 s")
        return v


class Verification(BaseModel):
    """Comprobacion automatica de una respuesta. kind determina el verificador."""
    question: str
    answer: str
    kind: Literal["one_truth_logic", "ordering", "calendar_date", "alpha_cipher",
                  "evidence_elimination", "arithmetic", "reverse_text", "shift_cipher",
                  "digits_lock", "assignment", "manual"]
    spec: dict = {}


class SEO(BaseModel):
    titles: list[str]
    description: str
    tags: list[str]
    hashtags: list[str] = []
    category_id: str = "24"   # 24 = Entertainment
    default_language: str = "es-419"

    @field_validator("titles")
    @classmethod
    def _five(cls, v):
        if len(v) != 5:
            raise ValueError("se requieren exactamente 5 propuestas de titulo")
        return v


class ThumbSpec(BaseModel):
    headline: str              # 1-4 palabras
    subline: Optional[str] = None
    prop: Optional[str] = None
    badge: Optional[str] = None
    media: Optional[str] = None   # escena (id) cuyo clip sirve de foto de fondo


Pillar = Literal["acertijos_logica", "datos_curiosos", "retos_visuales", "cultura_general",
                 "misterios_historias", "experimentos_mentales", "experimental"]
FormatName = Literal["acertijos_progresivos", "adivinanzas", "misterio_interactivo", "reto_visual",
                     "datos_curiosos", "cultura_general", "experimento_mental", "historia_sorprendente",
                     "decisiones_interactivas", "comparaciones", "memoria", "mitos_realidad", "experimental"]


class Ficha(BaseModel):
    """Ficha editorial obligatoria antes de producir (guia de Diego, seccion 33)."""
    pillar: Pillar
    format_name: FormatName
    topic: str
    audience: str = "adolescentes y adultos hispanohablantes"
    entertainment_goal: str                  # curiosidad, sorpresa, intriga, competencia...
    hook_candidates: list[str]               # 5 ganchos candidatos
    hook: str                                # el elegido (debe estar entre los candidatos)
    promise: str                             # lo que el espectador recibira
    sources: list[str] = []                  # fuentes verificables de datos (URL o referencia)
    estimated_cost_usd: float = 0.0

    @model_validator(mode="after")
    def _hooks(self):
        if len(self.hook_candidates) != 5:
            raise ValueError("la ficha necesita exactamente 5 ganchos candidatos")
        if self.hook not in self.hook_candidates:
            raise ValueError("el gancho elegido debe ser uno de los 5 candidatos")
        return self


class Concept(BaseModel):
    summary: str
    mechanics: list[str]
    narrative_structure: str
    characters: list[str] = []


class VideoScript(BaseModel):
    id: str
    format: Literal["long", "short"]
    family: Literal["expediente", "arcade", "pizarra", "fiesta"]
    language: str = "es-MX"
    voice: str = "chatterbox:es"
    voice_speed: float = 1.0
    concept: Concept
    scenes: list[Scene]
    verifications: list[Verification]
    seo: SEO
    thumbnail: Optional[ThumbSpec] = None
    sources: list[str] = []
    synthetic_realistic: bool = False   # True => divulgar contenido alterado/sintetico realista
    authored_by: str = "unknown"
    clock: bool = False                 # reloj de tiempo restante en la esquina
    ficha: Optional[Ficha] = None       # obligatoria para guiones nuevos (la QC la puntua)

    @model_validator(mode="after")
    def _checks(self):
        ids = [s.id for s in self.scenes]
        if len(ids) != len(set(ids)):
            raise ValueError("ids de escena duplicados")
        if self.scenes[0].role != "hook":
            raise ValueError("la primera escena debe ser el gancho (role=hook)")
        if self.format == "long" and self.thumbnail is None:
            raise ValueError("los videos largos requieren especificacion de miniatura")
        if not self.verifications:
            raise ValueError("todo guion necesita al menos una verificacion de respuesta")
        return self

    def full_text(self) -> str:
        parts = [self.concept.summary]
        for s in self.scenes:
            parts += [s.narration, s.heading or "", s.body or "", " ".join(s.items)]
        return " ".join(p for p in parts if p)
