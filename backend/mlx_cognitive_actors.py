# SINGULARITY ENGINE R&D — Apple Silicon MLX + LanceDB Cognitive Actor Engine
import gc
import json
import time
from pathlib import Path
from typing import Dict, List, Any

DB_PATH = Path.home() / "Desktop" / "SINGULARITY_ENGINE_RD" / ".local_cache" / "actor_memory.lance"
MODEL_ID = "mlx-community/DeepSeek-R1-Distill-Qwen-1.5B-4bit"

try:
    import lancedb
    import pyarrow as pa
    HAS_LANCEDB = True
except ImportError:
    HAS_LANCEDB = False

try:
    import mlx.core as mx
    from mlx_lm import load, generate
    HAS_MLX_LM = True
except ImportError:
    HAS_MLX_LM = False


class MLXCognitiveActorEngine:
    def __init__(self, model_id: str = MODEL_ID):
        self.model_id = model_id
        self.model = None
        self.tokenizer = None
        self.table = None
        self._mem_fallback: Dict[str, List[Dict[str, Any]]] = {}
        if HAS_LANCEDB:
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            self.db = lancedb.connect(str(DB_PATH))
            self._init_memory_table()

    def _init_memory_table(self):
        schema = pa.schema([
            pa.field("agent_id", pa.string()),
            pa.field("timestamp", pa.float64()),
            pa.field("event", pa.string()),
            pa.field("emotion", pa.string()),
            pa.field("importance", pa.float32()),
        ])
        if "episodic_memories" not in self.db.table_names():
            self.table = self.db.create_table("episodic_memories", schema=schema)
        else:
            self.table = self.db.open_table("episodic_memories")

    def _ensure_model_loaded(self):
        if HAS_MLX_LM and self.model is None:
            self.model, self.tokenizer = load(self.model_id)

    def retrieve_memories(self, agent_id: str, limit: int = 5) -> List[Dict[str, Any]]:
        if self.table is not None:
            rows = (
                self.table.search()
                .where(f"agent_id = '{agent_id}'")
                .limit(limit)
                .to_list()
            )
            return sorted(rows, key=lambda r: r["timestamp"], reverse=True)
        return self._mem_fallback.get(agent_id, [])[-limit:]

    def store_memory(self, agent_id: str, event: str, emotion: str, importance: float = 0.7):
        record = {
            "agent_id": agent_id,
            "timestamp": time.time(),
            "event": event,
            "emotion": emotion,
            "importance": importance,
        }
        if self.table is not None:
            self.table.add([record])
        else:
            self._mem_fallback.setdefault(agent_id, []).append(record)

    def promote_and_act(self, agent_id: str, role: str, world_context: str, use_llm: bool = True) -> Dict[str, Any]:
        past = self.retrieve_memories(agent_id, limit=4)
        mem_block = "\n".join([f"- [{m['emotion']}] {m['event']}" for m in past]) or "- No prior memories."

        if HAS_MLX_LM and use_llm:
            self._ensure_model_loaded()
            prompt = (
                f"You are {agent_id}, role: {role}, inside an open-world simulation.\n"
                f"Recent Memories:\n{mem_block}\n"
                f"Current Observation: {world_context}\n"
                f"Respond ONLY as valid JSON with keys: dialogue (max 18 words), emotion, next_goal.\n"
                f"JSON:"
            )
            raw = generate(
                self.model,
                self.tokenizer,
                prompt=prompt,
                max_tokens=90,
                temp=0.6,
                verbose=False,
            )
            mx.metal.clear_cache()
            gc.collect()
            try:
                start = raw.find("{")
                end = raw.rfind("}") + 1
                parsed = json.loads(raw[start:end])
            except Exception:
                parsed = {
                    "dialogue": "Perimeter breached—moving to cover now!",
                    "emotion": "alert",
                    "next_goal": "seek_shelter",
                }
        else:
            parsed = {
                "dialogue": f"[{role}] Responding to {world_context}. Securing the perimeter.",
                "emotion": "focused",
                "next_goal": "investigate_crater",
            }

        self.store_memory(
            agent_id=agent_id,
            event=f"Saw: {world_context} | Said: {parsed.get('dialogue', '')}",
            emotion=parsed.get("emotion", "neutral"),
            importance=0.85,
        )
        return {"agent_id": agent_id, "role": role, "mlx_lm_active": HAS_MLX_LM, **parsed}

    def unload_for_blender_render(self):
        self.model = None
        self.tokenizer = None
        if HAS_MLX_LM:
            mx.metal.clear_cache()
        gc.collect()
