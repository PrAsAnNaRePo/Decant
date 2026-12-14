"""The d1 judge over HTTP. The backend scheduler calls it; see README.md for the contract.

    uv run uvicorn server:app --host 127.0.0.1 --port 8100

    POST /grade  {"triggers": [...], "traces": [...]}  ->  [[0.91, 0.04], ...]
    GET  /health                                        ->  {"status": "ok", "model": "..."}
"""

import logging
import os
import threading
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

MODEL = "LiquidAI/d1-2B"
REVISION = "8d1a2371d74692795ed438fef5c425f2978c80f0"  # main as of 2026-12-02

log = logging.getLogger("uvicorn.error")


def frame_user_ass_msg(msg):
    USR_IDX = 0
    for i in range(len(msg)):
        if msg[i]['role'] == 'user':
            USR_IDX = i
            break
    prompt = '\n'.join([f"{i['role']}: {i['content']}" for i in msg[USR_IDX:] if i['role'] != 'tool'])
    return prompt


def grade_batch(model, triggers: list[dict], traces: list[list[dict]]) -> list[list[float]]:
    questions = {
        f"q{i}": {'type': trigger['type'], 'instructions': trigger['instructions']}
        for i, trigger in enumerate(triggers)
    }

    out = model.system_one_batch([(t[0]['content'] if len(t) == 1 else frame_user_ass_msg(t), questions) for t in traces])
    return [[float(o['answers'][f"q{i}"]['noul']) for i in range(len(triggers))] for o in out]


class Message(BaseModel):
    role: str
    content: str


class Trigger(BaseModel):
    type: Literal["noul"]
    instructions: str = Field(min_length=1)


class GradeRequest(BaseModel):
    triggers: list[Trigger] = Field(min_length=1, max_length=15)
    traces: list[list[Message]] = Field(min_length=1, max_length=500)


def load_model():
    import torch
    from transformers import AutoModel

    if torch.cuda.is_available():
        device, dtype = "cuda", torch.bfloat16
    elif torch.backends.mps.is_available():
        device, dtype = "mps", torch.bfloat16
    else:
        device, dtype = "cpu", torch.float32  # bf16 on CPU is slow or unsupported on many machines
    if os.environ.get("JUDGE_THREADS"):
        # Leave cores for the gateway and backend when they share the machine.
        torch.set_num_threads(int(os.environ["JUDGE_THREADS"]))
    log.info("loading %s@%s on %s", MODEL, REVISION[:8], device)
    model = AutoModel.from_pretrained(MODEL, revision=REVISION, trust_remote_code=True, dtype=dtype)
    return model.to(device).eval()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.model = load_model()
    yield


app = FastAPI(title="Decant judge", lifespan=lifespan)
_model_lock = threading.Lock()  # one batch at a time: the model isn't safe to call from two threads


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "model": f"{MODEL}@{REVISION}"}


@app.post("/grade")
def grade(request: GradeRequest) -> list[list[float]]:
    triggers = [t.model_dump() for t in request.triggers]
    traces = [[m.model_dump() for m in trace] for trace in request.traces]
    with _model_lock:
        return grade_batch(app.state.model, triggers, traces)
