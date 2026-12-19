"""Optional local multimodal planning through Ollama; never executes model text."""
import base64
import json
import re
import struct
import zlib
from dataclasses import replace
from urllib.request import Request, urlopen

import numpy as np

from simvla.language.llm_planner import decode_plan
from simvla.language.batch_parser import UnsupportedWording
from simvla.language.parser import InstructionError
from simvla.planning.phase8_planner import validate_phase8_plan, build_phase8_plan


def png_rgb(rgb):
    """Small lossless RGB encoder; no new dependency."""
    array = np.asarray(rgb)
    if array.ndim != 3 or array.shape[2] != 3 or array.dtype != np.uint8:
        raise ValueError("Expected uint8 RGB frame.")
    h,w,_ = array.shape
    if not 0 < h <= 2048 or not 0 < w <= 2048:
        raise ValueError("Unsupported camera size.")
    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
    raw = b"".join(b"\x00"+row.tobytes() for row in array)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")


def image_plan(instruction, frame, inventory, model, *, opener=urlopen):
    """Send actual camera pixels plus detected inventory to a user-selected local model."""
    model = model.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,100}", model):
        raise InstructionError("Enter a valid installed Ollama vision model name.")
    colors = set(inventory["cube_centers_xyz_m"])
    targets = {e["color"] for e in inventory["entities"]
               if e["category"]=="container" and e["visible"]}
    if not colors or not targets:
        raise InstructionError("No visible cube or destination inventory.")
    rules = ('Use the supplied simulated tabletop image and observed inventory. '
             'Return JSON only: {"steps":[{"object":"red","target":"blue"}],"error":null}. '
             'Only move visible cubes into visible containers, one move per cube. '
             'Respect the requested colors and order; never invent goals. If uncertain return error. '
             'No code, tool calls or robot coordinates.')
    request = {"model":model,"stream":False,"format":"json","options":{"temperature":0},
               "messages":[{"role":"system","content":rules},
                           {"role":"user","content":instruction+"\nObserved inventory: "+json.dumps(inventory),
                            "images":[base64.b64encode(png_rgb(frame.rgb)).decode("ascii")]}]}
    req = Request("http://127.0.0.1:11434/api/chat", data=json.dumps(request).encode(),
                  headers={"Content-Type":"application/json"},method="POST")
    try:
        with opener(req,timeout=600) as response:
            result = json.loads(response.read(1_000_001))
        plan = decode_plan(json.loads(result["message"]["content"]))
        # When deterministic parsing knows the intended plan, demand exact
        # agreement, including order. Other phrasing requires human review.
        try:
            expected = build_phase8_plan(instruction)
        except UnsupportedWording:
            expected = None
        if expected is not None:
            pairs=lambda p: [(s.object_color,s.destination_color) for s in p.steps]
            if pairs(plan)!=pairs(expected):
                raise InstructionError("Vision model disagreed with the deterministic instruction.")
        if any(s.object_color not in colors or s.destination_color not in targets for s in plan.steps):
            raise InstructionError("Vision model selected an unobserved object or container.")
        plan = replace(plan,source_text=instruction.strip())
        validate_phase8_plan(plan)
        return plan
    except InstructionError:
        raise
    except Exception as exc:
        raise InstructionError(f"Local vision model unavailable or invalid: {exc}") from exc
