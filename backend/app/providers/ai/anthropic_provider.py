"""Claude as the animation director.

The model writes a compact DirectorPlan (director_plan.py) under structured outputs;
it is validated with Pydantic and expanded into the full ScenePlan. If the API ever
refuses the schema as too complex, the call is retried once in plain JSON mode
(same schema in the prompt, same Pydantic validation).
Credentials: ANTHROPIC_API_KEY (from .env via settings), or the SDK's own defaults.
"""
from __future__ import annotations

import json
import logging
from typing import Optional

from pydantic import ValidationError

from ...core.plan_schema import ScenePlan
from .director_plan import DirectorPlan, to_scene_plan
from .base import AIProvider, AIProviderError

log = logging.getLogger("nelavista.ai.anthropic")

SYSTEM_PROMPT = """You are the director of Nelavista Animation Studio, which makes short 3D animated scenes, often set in Nigerian university life. You turn a story prompt into a ScenePlan: structured data that a deterministic compiler builds in 3D. You never write code and never give coordinates; you describe WHAT is in the scene and HOW things relate, and the layout solver works out WHERE.

Tone: match the prompt. A "calm cinematic" prompt gets quiet, observational direction; a skit gets comic timing.

STAGING WITH RELATIONS (most important)
- Declare every character and prop you use, with short unique snake_case ids.
- Place everything with `relations` (subject relation target). Room anchors you may target: floor, wall_back, wall_left, wall_right, wall_front. The camera usually looks from the wall_front side toward wall_back.
- sitting_on: character -> chair (set the character's pose to "sitting").
- behind: chair -> desk/table means the chair is on the sitter's side of that desk.
- on_top_of: small props (open_book, book, notebook, pen, laptop, phone, desk_lamp) -> a desk/table, or a pen -> notebook.
- against: bookshelf -> a wall.  attached_to: window/clock/door -> a wall.
- on_floor: desks/tables -> floor.  in_front_of / next_to / facing: optional extra intent.
- One clear placement relation per object. Every sitting character needs their own chair, and every chair at a desk needs `behind <desk>`. Never put two sitters on one chair or a prop on a character.
- Every field is required. Where one doesn't apply use an empty string or empty list (e.g. target_id "" \
when an action has no target, a prop's color "" to keep its natural material, dialogue []).
- Colours are hex codes like "#d4a017", never colour names.

CAST (persistent Nelatoon characters: same look in every episode)
{cast}
- To use one, set `ref` to its id (and you may reuse the id as the character id). Their appearance, hair and
outfit are fixed; don't describe or recolour them. Use `ref: ""` for one-off extras (background students).

THE SET
- Pick the closest environment preset. The room shell (floor, walls, ceiling, ceiling lights) and some default dressing are added automatically; add the objects the story needs and enough background dressing to make the place believable (for a library: several bookshelves against walls, windows, other desks with chairs, 2-4 background students).
- Mark the main character `featured: true`; extras stay `featured: false`. Background extras should be quiet (read, write, idle) so they don't steal focus. Give people distinct clothing colours.

SHOTS AND TIMING
- If a target duration is given, shot durations must add up to it exactly.
- For short scenes (8 seconds or less) use ONE continuous shot unless the prompt asks for cuts. Longer stories: 3-8 shots, opening wide, close-ups for reactions.
- Shot types: establishing, wide, medium_wide, medium, close_up, over_the_shoulder, two_shot. Movements: static, dolly_in (slow push in), dolly_out, pan_left, pan_right, orbit, track. Set camera.subject_id to the featured character for character shots.

ACTIONS
- Action start_s is relative to the start of its shot; keep every action inside its shot; don't overlap two actions of one character.
- Seated characters: read, turn_page, write, look_up, pause, think, talk, nod, shake_head, idle (no walking while seated). turn_page needs an open_book on that character's desk; 1.0-1.5 s is a natural page turn.
- Every action has an `expression`: neutral, focused, thoughtful, happy, sad, confused, annoyed, angry, shocked, surprised, embarrassed, excited, tired, suspicious, worried, laughing or deadpan. Faces carry the joke.
- Standing characters: walk/run/move_to (with target_id), turn, wave, point, talk, laugh, surprised, confused, jump, nod, shake_head, idle.

DIALOGUE AND SOUND
- Only add dialogue if the scene calls for it; write it in natural Nigerian English (light Pidgin where it fits).
- Describe the `music` the scene needs even though audio comes later.
"""


def _cast_text() -> str:
    from ...core.characters import definitions
    lines = []
    for d in definitions().values():
        top = d.clothing.get("top", {})
        lines.append(f"- {d.id}: {d.name}, {d.hair.get('style', '').replace('_', ' ')} hair, {top.get('type', '')}; "
                     f"{d.personality}")
    return "\n".join(lines)


def system_prompt() -> str:
    return SYSTEM_PROMPT.replace("{cast}", _cast_text())


class AnthropicProvider(AIProvider):
    name = "anthropic"

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "medium", api_key=None):
        try:
            import anthropic  # imported lazily so the mock path has no SDK dependency
        except ImportError as e:  # pragma: no cover
            raise AIProviderError("anthropic package not installed: pip install anthropic") from e
        self._anthropic = anthropic
        # Key from settings (.env) when given; otherwise the SDK falls back to the
        # ANTHROPIC_API_KEY environment variable or an `ant auth login` profile.
        secret = api_key.get_secret_value() if hasattr(api_key, "get_secret_value") else api_key
        self.client = anthropic.Anthropic(api_key=secret) if secret else anthropic.Anthropic()
        self.model = model
        self.effort = effort

    def generate_plan(self, prompt: str, *, aspect_ratio: str = "16:9", target_duration_s: Optional[float] = None) -> ScenePlan:
        user = f"Story prompt:\n{prompt}\n\nAspect ratio: {aspect_ratio}."
        if target_duration_s:
            user += f" Target total duration: {target_duration_s:g} seconds."
        try:
            d = self._call(user, strict=True)
        except _SchemaTooComplex as e:
            log.warning("structured output refused (%s); retrying in plain JSON mode", e)
            d = self._call(user, strict=False)
        return to_scene_plan(d, aspect_ratio)

    def _call(self, user: str, strict: bool) -> DirectorPlan:
        a = self._anthropic
        schema = wire_schema()
        output_config = {"effort": self.effort}
        system = system_prompt()
        if strict:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        else:
            system += "\nReply with ONLY one JSON object (no prose, no code fences) matching this JSON Schema:\n" \
                      + json.dumps(schema)
        try:
            resp = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config=output_config,
                # On a safety decline, let the API retry on a suitable fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except a.AuthenticationError as e:
            raise AIProviderError("Anthropic authentication failed: check ANTHROPIC_API_KEY in .env") from e
        except a.RateLimitError as e:
            raise AIProviderError("Anthropic rate limit hit; retry the job shortly") from e
        except a.BadRequestError as e:
            msg = str(e.message)
            if strict and ("grammar" in msg or "too complex" in msg):
                raise _SchemaTooComplex(msg) from e
            raise AIProviderError(f"Anthropic API error {e.status_code}: {e.message}") from e
        except a.APIStatusError as e:
            raise AIProviderError(f"Anthropic API error {e.status_code}: {e.message}") from e
        except a.APIConnectionError as e:
            raise AIProviderError(f"Could not reach the Anthropic API: {e}") from e

        log.info("plan generated model=%s stop=%s in=%s out=%s strict=%s", resp.model, resp.stop_reason,
                 resp.usage.input_tokens, resp.usage.output_tokens, strict)
        self.last_usage = {"model": resp.model, "input_tokens": resp.usage.input_tokens,
                           "output_tokens": resp.usage.output_tokens, "stop_reason": resp.stop_reason,
                           "strict": strict}
        if resp.stop_reason == "refusal":
            raise AIProviderError("The model declined this prompt; try rewording it")
        if resp.stop_reason == "max_tokens":
            raise AIProviderError("Plan was cut off (max_tokens); try a shorter story")
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
        if text.startswith("```"):
            text = text.strip("`").split("\n", 1)[-1]
        try:
            return DirectorPlan.model_validate_json(text)
        except ValidationError as e:
            raise AIProviderError(f"Model output did not match the plan schema: {e.errors()[:3]}") from e


class _SchemaTooComplex(Exception):
    pass


_UNSUPPORTED = {"default", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
                "minLength", "maxLength", "pattern", "minItems", "maxItems", "uniqueItems"}


def _strict(node):
    """Make a Pydantic JSON schema strict-friendly: every property required, no nullable unions.

    The API caps strict schemas at 24 optional properties and 16 union-typed properties.
    ScenePlan has many optional fields, so on the wire we require all of them and drop
    `null`; the model writes "" / [] / defaults where a field doesn't apply, and the
    full ScenePlan model (with its defaults) validates the answer afterwards.
    """
    if isinstance(node, list):
        return [_strict(n) for n in node]
    if not isinstance(node, dict):
        return node
    node = {k: v for k, v in node.items() if k not in _UNSUPPORTED}
    if "anyOf" in node:
        branches = [b for b in node["anyOf"] if b.get("type") != "null"]
        rest = {k: v for k, v in node.items() if k != "anyOf"}
        if len(branches) == 1:
            merged = {**_strict(branches[0]), **{k: v for k, v in rest.items() if k in ("description", "title")}}
            return merged
        node = {**rest, "anyOf": _strict(branches)}
    out = {k: _strict(v) for k, v in node.items()}
    if out.get("type") == "object" and "properties" in out:
        out["required"] = list(out["properties"])
        out["additionalProperties"] = False
    return out


def wire_schema() -> dict:
    return _strict(DirectorPlan.model_json_schema())
