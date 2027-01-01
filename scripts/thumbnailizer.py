"""
Thumbnailizer - generate and browse sets of checkpoint thumbnails.
Updated for Forge Classic "neo".

Highlights of this version
  * Uses neo's own checkpoint list: .safetensors / .ckpt / .gguf, including --ckpt-dirs.
  * Per-set Forge settings: scheduler, shift / distilled CFG, clip skip, text encoder & VAE modules.
  * Sets files can limit themselves to model folders ("includePaths"), so sets_flux.json
    only runs on Flux checkpoints without toggling Blocked Paths.
  * Kohya HRFix now really applies (via neo's sampling hook) and only when it helps.
  * Thumbnails are always saved as <model>[.<suffix>].<format> - independent of your
    filename-numbering / image-format settings. Format (png / jpg / webp) and quality are
    set in settings.ini.
  * Seed -1 / wildcards are resolved ONCE per run, so every checkpoint gets the same image recipe.
  * Runs inside WebUI's job queue (no collisions with txt2img) and can be stopped.
"""

import configparser
import gc
import glob
import importlib.util
import json
import os
import random
import shutil
import sys
import threading
import time
import traceback
from contextlib import closing
from pathlib import Path

import gradio as gr

from modules import processing, script_callbacks, sd_models
from modules import shared as webui_shared

TAG = "Thumbnailizer:"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
EXTENSION_DIR = os.path.dirname(SCRIPT_DIR)
MODEL_EXTS = {".safetensors", ".ckpt", ".gguf"}
THUMB_EXTS = (".png", ".jpg", ".jpeg", ".webp")
MISSING_THUMB = os.path.join(SCRIPT_DIR, "card-no-preview.png")

SETS_USER = os.path.join(SCRIPT_DIR, "sets_user.json")
SETS_TEMPLATE = os.path.join(SCRIPT_DIR, "sets_template.json")
BLOCKLIST_USER = os.path.join(SCRIPT_DIR, "blocklist_user.json")
BLOCKLIST_TEMPLATE = os.path.join(SCRIPT_DIR, "blocklist_template.json")
BLOCKED_PATHS_FILE = os.path.join(SCRIPT_DIR, "blocked_paths_user.txt")
OVERRIDE_FILE = os.path.join(SCRIPT_DIR, "override_settings_user.txt")
HRFIX_FILE = os.path.join(SCRIPT_DIR, "hrfix_config.json")
SETTINGS_FILE = os.path.join(SCRIPT_DIR, "settings.ini")


def log(msg):
    print(f"{TAG} {msg}")


# =============================================================================
# Files
# =============================================================================

def ensure_user_files():
    for user, template in ((SETS_USER, SETS_TEMPLATE), (BLOCKLIST_USER, BLOCKLIST_TEMPLATE)):
        if not os.path.exists(user) and os.path.exists(template):
            shutil.copy(template, user)
    if not os.path.exists(OVERRIDE_FILE):
        write_override_template(OVERRIDE_FILE)
    if not os.path.exists(BLOCKED_PATHS_FILE):
        with open(BLOCKED_PATHS_FILE, "w", encoding="utf-8") as f:
            f.write(BLOCKED_PATHS_HEADER)
    ensure_settings_file()


def read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as e:
        log(f"{os.path.basename(path)} is not valid JSON ({e}) - using defaults")
        return default


def list_sets_files():
    return sorted(f for f in os.listdir(SCRIPT_DIR) if f.startswith("sets_") and f.endswith(".json"))


FORMATS = {"png": "png", "jpg": "jpg", "jpeg": "jpg", "webp": "webp"}
SETTINGS_DEFAULTS = {
    "thumbnail_format": ("png", "png, jpg or webp - format of newly generated thumbnails"),
    "thumbnail_quality": ("", "1-100 for jpg / webp (empty = WebUI's JPEG quality setting)"),
}


def ensure_settings_file():
    """Add new settings (with a comment) to an existing settings.ini without touching the rest."""
    cfg = configparser.ConfigParser()
    cfg.optionxform = str
    cfg.read(SETTINGS_FILE, encoding="utf-8")
    missing = [k for k in SETTINGS_DEFAULTS if not cfg.has_option("Settings", k)]
    if not missing:
        return
    try:
        existing = open(SETTINGS_FILE, encoding="utf-8").read() if os.path.exists(SETTINGS_FILE) else ""
        with open(SETTINGS_FILE, "a", encoding="utf-8") as f:
            if not cfg.has_section("Settings"):
                f.write("[Settings]\n")
            elif existing and not existing.endswith("\n"):
                f.write("\n")
            for key in missing:
                value, hint = SETTINGS_DEFAULTS[key]
                f.write(f"# {key}: {hint}\n{key} = {value}\n")
    except OSError as e:
        log(f"could not update settings.ini: {e}")


def load_settings():
    cfg = configparser.ConfigParser()
    cfg.optionxform = str
    cfg.read(SETTINGS_FILE, encoding="utf-8")
    fmt = cfg.get("Settings", "thumbnail_format", fallback="png").strip().lower().lstrip(".")
    if fmt not in FORMATS:
        log(f"thumbnail_format '{fmt}' isn't supported (png, jpg, webp) - using png")
        fmt = "png"
    quality = cfg.get("Settings", "thumbnail_quality", fallback="").strip()
    try:
        quality = max(1, min(100, int(quality))) if quality else None
    except ValueError:
        log(f"thumbnail_quality '{quality}' isn't a number - using WebUI's setting")
        quality = None
    return {
        "gallery_height": cfg.getint("Settings", "gallery_height", fallback=1000),
        "thumbnail_columns": cfg.getint("Settings", "thumbnail_columns", fallback=6),
        "gallery_fit": cfg.get("Settings", "gallery_fit", fallback="contain"),
        "thumbnail_format": FORMATS[fmt],
        "thumbnail_quality": quality,
    }


# ---------------------------------------------------------------------------
# Override settings (override_settings_user.txt)
# ---------------------------------------------------------------------------
OVERRIDE_KEYS = [
    ("prompt", "replace the prompt"),
    ("negativePrompt", "replace the negative prompt"),
    ("sampler", "e.g. Euler a"),
    ("scheduler", "e.g. Automatic, Karras, Beta, Simple"),
    ("steps", ""),
    ("width", ""),
    ("height", ""),
    ("cfgScale", ""),
    ("distilledCfgScale", "Flux distilled CFG"),
    ("shift", "Z-Image / Anima / Lumina shift"),
    ("clipSkip", "1 = off, 2 = skip one layer"),
    ("seed", ""),
    ("modules", "comma-separated text encoder / VAE files, e.g. ae.safetensors, clip_l.safetensors"),
    ("prompt_prefix", "added before the prompt"),
    ("prompt_suffix", "added after the prompt"),
    ("negative_prompt_prefix", ""),
    ("negative_prompt_suffix", ""),
]


def write_override_template(path):
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Override settings for Thumbnailizer (used when 'Use Override Settings' is ticked)\n")
        f.write("# Leave a value empty to keep the value from the sets file.\n")
        for key, hint in OVERRIDE_KEYS:
            if hint:
                f.write(f"# {key}: {hint}\n")
            f.write(f"{key}=\n")


def load_override_settings():
    out = {}
    if not os.path.exists(OVERRIDE_FILE):
        write_override_template(OVERRIDE_FILE)
        return out
    with open(OVERRIDE_FILE, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if value.strip():
                out[key.strip()] = value.strip()
    return out


def apply_override_settings(gen, overrides):
    gen = dict(gen)
    for key, value in overrides.items():
        try:
            if key in ("prompt", "negativePrompt", "sampler", "scheduler"):
                gen[key] = value
            elif key in ("steps", "width", "height", "seed", "clipSkip"):
                gen[key] = int(float(value))
            elif key in ("cfgScale", "distilledCfgScale", "shift"):
                gen[key] = float(value)
            elif key == "modules":
                gen[key] = [m.strip() for m in value.split(",") if m.strip()]
            elif key in ("prompt_prefix", "prompt_suffix", "negative_prompt_prefix", "negative_prompt_suffix"):
                base = "negativePrompt" if key.startswith("negative") else "prompt"
                current = gen.get(base, "") or ""
                gen[base] = f"{value} {current}".strip() if key.endswith("_prefix") else f"{current} {value}".strip()
            else:
                log(f"unknown override '{key}' ignored")
        except ValueError:
            log(f"override '{key}={value}' is not a valid number - ignored")
    return gen


# =============================================================================
# Models
# =============================================================================

def norm_rel(path):
    return str(path).replace("\\", "/").strip("/").lower()


def resolve_ckpt_dir():
    path = getattr(sd_models, "model_path", None)
    if path:
        return path
    try:
        from modules import paths
        return os.path.join(paths.models_path, "Stable-diffusion")
    except Exception:
        return os.path.join(os.getcwd(), "models", "Stable-diffusion")


CKPT_DIR = resolve_ckpt_dir()


def list_checkpoints():
    """[(rel_name, abs_path, title)] from neo's checkpoint list (falls back to scanning the folder)."""
    infos = list(getattr(sd_models, "checkpoints_list", {}).values())
    if not infos:
        try:
            sd_models.list_models()
            infos = list(sd_models.checkpoints_list.values())
        except Exception:
            infos = []
    if infos:
        out = [(i.name, i.filename, i.title) for i in infos]
    else:
        out = []
        for f in glob.glob(os.path.join(CKPT_DIR, "**", "*"), recursive=True):
            if os.path.splitext(f)[1].lower() in MODEL_EXTS:
                rel = os.path.relpath(f, CKPT_DIR)
                out.append((rel, f, rel))
    out.sort(key=lambda x: norm_rel(x[0]))
    return out


BLOCKED_PATHS_HEADER = ("# List your folder paths to block here, one per line\n"
                        "# True means this folder is hidden\n# False means it will be visible\n")


def load_blocked_paths():
    paths = []
    if not os.path.exists(BLOCKED_PATHS_FILE):
        return paths
    with open(BLOCKED_PATHS_FILE, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            path, _, flag = line.rpartition(",")
            if not path:
                path, flag = line, "false"
            paths.append((path.strip(), flag.strip().lower() == "true"))
    return paths


def save_blocked_paths(paths):
    with open(BLOCKED_PATHS_FILE, "w", encoding="utf-8") as f:
        f.write(BLOCKED_PATHS_HEADER)
        for path, enabled in paths:
            f.write(f"{path},{enabled}\n")


def in_folder(rel, folder):
    rel, folder = norm_rel(rel), norm_rel(folder)
    return rel == folder or rel.startswith(folder + "/")


def path_is_blocked(rel, blocked_paths):
    """Most specific matching folder decides (so 'SDXL,True' + 'SDXL/Keep,False' works)."""
    best, blocked = -1, False
    for path, enabled in blocked_paths:
        if in_folder(rel, path) and len(norm_rel(path)) > best:
            best, blocked = len(norm_rel(path)), enabled
    return blocked


# =============================================================================
# State
# =============================================================================

class State:
    sets_file = "sets_user.json"
    sets_doc = {"sets": []}
    set_name = ""
    blocklist = []
    blocked_paths = []
    all_models = []         # [(rel, abs, title)]
    models = []             # filtered
    filter_note = ""
    running = False
    stop_requested = False
    status = "Idle."


S = State()


def load_sets_file(name=None):
    if name:
        S.sets_file = name
    path = os.path.join(SCRIPT_DIR, S.sets_file)
    S.sets_doc = read_json(path, {"sets": []})
    if not isinstance(S.sets_doc, dict) or not isinstance(S.sets_doc.get("sets"), list):
        log(f"{S.sets_file} has no 'sets' list")
        S.sets_doc = {"sets": []}
    names = set_names()
    if S.set_name not in names:
        S.set_name = names[0] if names else ""


def set_names():
    return [s.get("displayName", "?") for s in S.sets_doc["sets"]]


def generatable_set_names():
    """Sets that can be generated (view-only sets with "generate": false are left out)."""
    return [s.get("displayName", "?") for s in S.sets_doc["sets"] if s.get("generate", True)]


def get_set(name):
    return next((s for s in S.sets_doc["sets"] if s.get("displayName") == name), None)


def suffix_of(set_item):
    sfx = (set_item or {}).get("suffix") or ""
    return f".{sfx}" if sfx else ""


def refresh_models():
    S.blocklist = read_json(BLOCKLIST_USER, [])
    if not isinstance(S.blocklist, list):
        S.blocklist = []
    S.blocked_paths = load_blocked_paths()
    S.all_models = list_checkpoints()

    blocked_names = {norm_rel(b) for b in S.blocklist}
    include = [p for p in (S.sets_doc.get("includePaths") or []) if p]
    out = []
    for rel, abs_path, title in S.all_models:
        if norm_rel(rel) in blocked_names:
            continue
        if include:
            if not any(in_folder(rel, p) for p in include):
                continue
        elif path_is_blocked(rel, S.blocked_paths):
            continue
        out.append((rel, abs_path, title))
    S.models = out
    S.filter_note = (f"Model folders from **{S.sets_file}**: " + ", ".join(f"`{p}`" for p in include)
                     + " (Blocked Paths are not used for this sets file)") if include else \
        "Models filtered by **Blocked Paths** below."


def thumbnail_for(abs_path, suffix, prefer=None):
    """Existing thumbnail for this model/set; the configured format is checked first."""
    stem = os.path.splitext(abs_path)[0]
    exts = THUMB_EXTS
    if prefer:
        exts = (f".{prefer}",) + tuple(e for e in THUMB_EXTS if e != f".{prefer}")
    for ext in exts:
        cand = f"{stem}{suffix}{ext}"
        if os.path.exists(cand):
            return cand
    return None


def remove_other_formats(out_base, keep_ext):
    """After an overwrite in a new format, delete the old thumbnail in the other formats,
    so the gallery doesn't keep showing the old picture."""
    for ext in THUMB_EXTS:
        if ext in (f".{keep_ext}", ".jpeg" if keep_ext == "jpg" else None):
            continue
        old = out_base + ext
        if os.path.exists(old):
            try:
                os.remove(old)
            except OSError as e:
                log(f"could not remove old thumbnail {old}: {e}")


def gallery_items():
    item = get_set(S.set_name)
    suffix = suffix_of(item)
    prefer = load_settings()["thumbnail_format"]
    return [(thumbnail_for(abs_path, suffix, prefer) or MISSING_THUMB, f"{i}: {os.path.basename(rel)}")
            for i, (rel, abs_path, _t) in enumerate(S.models)]


# =============================================================================
# Kohya HRFix (via the kohya-hrfix-neo extension)
# =============================================================================
_hrfix_module = None
_hrfix_warned = set()


def warn_once(key, msg):
    if key not in _hrfix_warned:
        _hrfix_warned.add(key)
        log(msg)


def find_hrfix_module():
    """Load kohya_hrfix.py from the kohya-hrfix-neo extension (or an old Forge copy)."""
    global _hrfix_module
    if _hrfix_module is not None:
        return _hrfix_module or None
    candidates = []
    try:
        from modules import paths
        for base in (getattr(paths, "extensions_dir", None), getattr(paths, "extensions_builtin_dir", None)):
            if base:
                candidates += glob.glob(os.path.join(base, "*", "scripts", "kohya_hrfix.py"))
    except Exception:
        pass
    for path in candidates:
        try:
            spec = importlib.util.spec_from_file_location("thumbnailizer_kohya_hrfix", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            if hasattr(module, "patch_unet") or hasattr(module, "opPatchModelAddDownscale"):
                _hrfix_module = module
                log(f"using Kohya HRFix from {path}")
                return module
        except Exception as e:
            log(f"could not load {path}: {e}")
    _hrfix_module = False
    return None


def hrfix_profile_for(set_item):
    cfg = read_json(HRFIX_FILE, {"enabled": False})
    mode = str(cfg.get("mode", "auto" if cfg.get("enabled", False) else "off")).lower()
    if not cfg.get("enabled", False):
        mode = "off"
    choice = set_item.get("hrfix", None)
    if choice is False or str(choice).lower() == "off":
        return None, None
    if mode == "off" and choice in (None, True):
        return None, None
    name = choice if isinstance(choice, str) else cfg.get("activeProfile", "balanced")
    profile = (cfg.get("profiles") or {}).get(name)
    if not profile:
        warn_once(f"profile-{name}", f"HRFix profile '{name}' not found in hrfix_config.json")
        return None, None
    return name, dict(profile, _mode=("always" if isinstance(choice, str) else mode))


def make_hrfix_hook(profile_name, profile):
    """Returns a function neo calls right before sampling (after it has restored a clean model)."""
    def hook(p):
        if getattr(p, "is_hr_pass", False):
            return
        unet = p.sd_model.forge_objects.unet
        diffusion = getattr(getattr(unet, "model", None), "diffusion_model", None)
        blocks = getattr(diffusion, "input_blocks", None)
        if blocks is None:
            return  # Flux / Z-Image / Anima ... deep shrink doesn't apply
        n_blocks = len(blocks)
        if profile["_mode"] == "auto":
            native = 512 * 512 if n_blocks >= 12 else 1024 * 1024
            if p.width * p.height <= native * 1.1:
                return  # at native size deep shrink only hurts
        module = find_hrfix_module()
        if module is None:
            warn_once("missing", "Kohya HRFix requested but the kohya-hrfix-neo extension isn't installed - skipped")
            return
        block = min(int(profile.get("blockNumber", 3)), n_blocks - 1)
        args = (block, float(profile.get("downscaleFactor", 2.0)), float(profile.get("startPercent", 0.0)),
                float(profile.get("endPercent", 0.35)), bool(profile.get("downscaleAfterSkip", True)),
                profile.get("downscaleMethod", "bicubic"), profile.get("upscaleMethod", "bicubic"))
        if hasattr(module, "patch_unet"):
            p.sd_model.forge_objects.unet = module.patch_unet(unet, *args)
        else:
            p.sd_model.forge_objects.unet = module.opPatchModelAddDownscale.patch(unet, *args)[0]
        p.extra_generation_params.update(kohya_hrfix_enabled=True, kohya_hrfix_profile=profile_name,
                                         kohya_hrfix_block_number=block, kohya_hrfix_downscale_factor=args[1],
                                         kohya_hrfix_start_percent=args[2], kohya_hrfix_end_percent=args[3])
    return hook


def _noop(*args, **kwargs):
    return None


class HookRunner:
    """Minimal stand-in for WebUI's ScriptRunner: neo only calls methods on p.scripts,
    so every hook is a no-op except process_before_every_sampling."""

    def __init__(self, before_sampling=None, on_sampling=None):
        self._before_sampling = before_sampling
        self._on_sampling = on_sampling

    def process_before_every_sampling(self, p, *args, **kwargs):
        if self._on_sampling:
            try:
                self._on_sampling()
            except Exception as e:
                log(f"prefetch could not start: {e}")
        if self._before_sampling:
            try:
                self._before_sampling(p)
            except Exception as e:
                log(f"Kohya HRFix failed, generating without it: {e}")

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return _noop


# =============================================================================
# Generation
# =============================================================================

def expand_dynamic_prompt(text, seed):
    """Expand {a|b} / __wildcards__ with sd-dynamic-prompts if it's installed."""
    if not text or ("{" not in text and "__" not in text):
        return text
    try:
        from dynamicprompts.wildcards import WildcardManager
        from sd_dynamic_prompts.generator_builder import GeneratorBuilder
        from sd_dynamic_prompts.helpers import generate_prompts
        from sd_dynamic_prompts.paths import get_wildcard_dir

        generator = GeneratorBuilder(WildcardManager(get_wildcard_dir())).set_seed(seed).create_generator()
        prompts, _ = generate_prompts(prompt_generator=generator, negative_prompt_generator=generator,
                                      prompt=text, negative_prompt="", num_prompts=1, seeds=[seed])
        return prompts[0] if prompts else text
    except Exception as e:
        log(f"dynamic prompt expansion unavailable, using the prompt as written ({e})")
        return text


def resolve_recipe(set_item, use_overrides):
    """Apply overrides and fix the random parts ONCE, so every model gets the same image recipe."""
    gen = dict(set_item)
    if use_overrides:
        gen = apply_override_settings(gen, load_override_settings())
    seed = int(gen.get("seed", -1))
    if seed == -1:
        seed = random.randint(0, 2**32 - 1)
    gen["seed"] = seed
    gen["prompt"] = expand_dynamic_prompt(gen.get("prompt", ""), seed)
    gen["negativePrompt"] = expand_dynamic_prompt(gen.get("negativePrompt", ""), seed)
    return gen


def option_exists(key):
    return key in getattr(webui_shared.opts, "data_labels", {})


def build_processing(gen, model, suffix, fmt="png", quality=None):
    rel, abs_path, title = model
    out_dir = os.path.dirname(abs_path)
    out_name = os.path.splitext(os.path.basename(abs_path))[0] + suffix

    p = processing.StableDiffusionProcessingTxt2Img(
        sd_model=webui_shared.sd_model,
        prompt=gen.get("prompt", ""),
        negative_prompt=gen.get("negativePrompt", ""),
        steps=int(gen.get("steps", 25)),
        cfg_scale=float(gen.get("cfgScale", 6.0)),
        sampler_name=gen.get("sampler", "Euler a"),
        width=int(gen.get("width", 832)),
        height=int(gen.get("height", 1216)),
        seed=int(gen["seed"]),
        override_settings={"sd_model_checkpoint": title},
        outpath_samples=out_dir,
        do_not_save_grid=True,
    )

    scheduler = gen.get("scheduler") or gen.get("scheduleType") or gen.get("schedule")
    if scheduler:
        p.scheduler = scheduler

    # neo uses the same field for Flux "Distilled CFG" and for "Shift" (Z-Image, Anima, Lumina...)
    for key in ("distilledCfgScale", "shift"):
        if gen.get(key) not in (None, ""):
            p.distilled_cfg_scale = float(gen[key])

    wanted = {
        "samples_filename_pattern": out_name,   # exact thumbnail name...
        "save_images_add_number": False,         # ...without "00001-"
        "save_images_replace_action": "Override",
        "save_to_dirs": False,
        "samples_format": fmt,                   # png / jpg / webp from settings.ini
    }
    if fmt == "webp":
        wanted["webp_lossless"] = False          # lossless WebP is bigger than PNG
    if quality and fmt in ("jpg", "webp"):
        wanted["jpeg_quality"] = int(quality)    # WebUI uses this for JPG and WebP
    if gen.get("clipSkip"):
        wanted["CLIP_stop_at_last_layers"] = int(gen["clipSkip"])
    for key, value in wanted.items():
        if option_exists(key):
            p.override_settings[key] = value
    modules = resolve_modules(gen.get("modules"))
    if modules:
        p.override_settings["forge_additional_modules"] = modules

    return p, os.path.join(out_dir, out_name)


_module_warned = set()


def resolve_modules(wanted):
    """Text encoder / VAE files for this set. All-or-nothing: if any listed file isn't known to
    neo (different file name on your PC), the VAE / Text Encoder selection in the UI is used instead,
    rather than loading the model with half its modules."""
    if not wanted:
        return None
    try:
        from modules_forge import main_entry
        known = getattr(main_entry, "module_list", None) or {}
    except Exception:
        known = {}
    names = [os.path.basename(m) for m in wanted]
    missing = [n for n in names if known and n not in known]
    if missing:
        key = tuple(names)
        if key not in _module_warned:
            _module_warned.add(key)
            log(f"modules not found: {', '.join(missing)} - using your VAE / Text Encoder selection instead. "
                "Edit \"modules\" in the sets file to match your file names.")
        return None
    return names


def patch_forge_is_dead():
    """Work around a neo bug: an unloaded LoadedModel keeps sitting in current_loaded_models with
    real_model = None, and cleanup_models_gc() then calls is_dead() -> self.real_model() ->
    "'NoneType' object is not callable". Switching checkpoints back to back (what we do) hits it.
    Treat such entries as not-dead so the GC pass skips them instead of crashing."""
    try:
        from backend import memory_management as mm
    except Exception:
        return
    cls = getattr(mm, "LoadedModel", None)
    original = getattr(cls, "is_dead", None)
    if original is None or getattr(original, "_thumbnailizer_safe", False):
        return

    def is_dead(self):
        if getattr(self, "real_model", None) is None:
            return False
        return original(self)

    is_dead._thumbnailizer_safe = True
    cls.is_dead = is_dead
    log("patched LoadedModel.is_dead to skip already-unloaded models")


patch_forge_is_dead()


def prune_unloaded_models():
    """Drop the already-unloaded entries (real_model = None) that the is_dead patch skips, so they
    don't pile up in current_loaded_models over a long run. Call only while holding queue_lock."""
    try:
        from backend import memory_management as mm
    except Exception:
        return
    loaded = getattr(mm, "current_loaded_models", None)
    if not isinstance(loaded, list):
        return
    stale = [m for m in loaded if hasattr(m, "real_model") and m.real_model is None]
    for m in stale:
        loaded.remove(m)


def run_one(p):
    """Generate one image inside WebUI's job queue, like a normal txt2img request."""
    try:
        from modules.call_queue import queue_lock
    except Exception:
        queue_lock = threading.Lock()
    with queue_lock:
        state = webui_shared.state
        try:
            state.begin(job="thumbnailizer")
        except TypeError:
            state.begin()
        try:
            prune_unloaded_models()
            with closing(p):
                return processing.process_images(p)
        finally:
            state.end()


class Prefetcher:
    """Reads the NEXT checkpoint start to finish into the OS file cache while the current one is
    sampling. neo maps checkpoints lazily and only really reads them when moving weights to the GPU,
    in scattered pieces - slow on a hard drive. A single sequential read that overlaps generation
    means the next load comes from RAM. It starts as soon as the current model is fully cached,
    so the two never fight over the disk and the read also overlaps the current model's load."""

    CHUNK = 64 * 1024 * 1024

    def __init__(self):
        self._thread = None
        self._path = None
        self._cancel = threading.Event()

    def start(self, path):
        if not path or path == self._path:
            return
        self.cancel()
        self._path = path
        self._cancel = threading.Event()
        self._thread = threading.Thread(target=self._read, args=(path, self._cancel), daemon=True)
        self._thread.start()

    def _read(self, path, cancel):
        started, total = time.time(), 0
        try:
            buf = memoryview(bytearray(self.CHUNK))
            with open(path, "rb", buffering=0) as f:
                while not cancel.is_set():
                    n = f.readinto(buf)
                    if not n:
                        break
                    total += n
        except OSError as e:
            log(f"prefetch failed for {os.path.basename(path)}: {e}")
            return
        if not cancel.is_set():
            secs = max(time.time() - started, 0.001)
            log(f"prefetched {os.path.basename(path)} ({total / 1e9:.1f} GB in {secs:.0f}s, "
                f"{total / 1e6 / secs:.0f} MB/s)")

    def wait(self, path, should_stop):
        """Block until the prefetch of `path` is done, so neo loads it from RAM."""
        if path != self._path or self._thread is None:
            return
        while self._thread.is_alive():
            if should_stop():
                self.cancel()
                return
            self._thread.join(0.5)

    def cancel(self):
        if self._thread is not None and self._thread.is_alive():
            self._cancel.set()
            self._thread.join()
        self._thread, self._path = None, None


def generate(set_items, start_index, last_index, overwrite, use_overrides):
    """Generate thumbnails for several sets; loops models first so each checkpoint loads once."""
    S.running, S.stop_requested = True, False
    try:
        models = S.models[start_index:] if last_index < 0 else S.models[start_index:last_index + 1]
        set_items = [s for s in set_items if s.get("generate", True)]
        if not models or not set_items:
            S.status = "Nothing to generate (no models in range, or the set is view-only)."
            return
        recipes = [(s, resolve_recipe(s, use_overrides)) for s in set_items]
        hooks = {}
        for s, _gen in recipes:
            name, profile = hrfix_profile_for(s)
            hooks[s.get("displayName")] = make_hrfix_hook(name, profile) if profile else None

        settings = load_settings()
        fmt, quality = settings["thumbnail_format"], settings["thumbnail_quality"]
        total, done, skipped, failed = len(models) * len(recipes), 0, 0, 0
        log(f"generating {total} thumbnail(s): {len(models)} model(s) x {len(recipes)} set(s) "
            f"from {S.sets_file} as .{fmt}" + (f" (quality {quality})" if quality else ""))

        # Work out up front what really needs generating, so the prefetcher knows the next model.
        plan = []
        for model in models:
            todo = [(s, g) for s, g in recipes if overwrite or not thumbnail_for(model[1], suffix_of(s))]
            skipped += len(recipes) - len(todo)
            if todo:
                plan.append((model, todo))
        if skipped:
            log(f"{skipped} thumbnail(s) already exist - {len(plan)} model(s) left to load")

        prefetcher = Prefetcher()
        if plan:
            prefetcher.start(plan[0][0][1])
        stopped = lambda: S.stop_requested  # noqa: E731
        try:
            for idx, (model, todo) in enumerate(plan):
                next_path = plan[idx + 1][0][1] if idx + 1 < len(plan) else None
                start_next = lambda path=next_path: prefetcher.start(path)  # noqa: E731
                if S.stop_requested:
                    break
                prefetcher.wait(model[1], stopped)
                # this model is now fully in the file cache, so its load won't touch the disk:
                # start reading the next one right away instead of waiting for sampling
                start_next()
                for set_item, gen in todo:
                    if S.stop_requested:
                        break
                    suffix = suffix_of(set_item)
                    label = f"{os.path.basename(model[0])} / {set_item.get('displayName')}"
                    S.status = f"Generating {done + skipped + failed + 1}/{total}: {label}"
                    log(S.status)
                    try:
                        p, out_base = build_processing(gen, model, suffix, fmt, quality)
                        # the model is on the GPU once sampling starts: read the next one meanwhile
                        p.scripts = HookRunner(hooks.get(set_item.get("displayName")), on_sampling=start_next)
                        p.script_args = []
                        processed = run_one(p)
                        if processed and processed.images and os.path.exists(f"{out_base}.{fmt}"):
                            done += 1
                            remove_other_formats(out_base, fmt)
                        else:
                            failed += 1
                            log(f"no thumbnail was written for {label} (expected {out_base}.{fmt})")
                    except Exception as e:
                        failed += 1
                        log(f"error for {label}: {e}")
                        traceback.print_exc()
                    finally:
                        # don't carry the last image / processing object into the next checkpoint load
                        p = processed = None
                start_next()  # in case sampling never started (error) - no-op if already running
                gc.collect()
        finally:
            prefetcher.cancel()

        if S.stop_requested:
            S.status = f"Stopped. {done} generated, {skipped} skipped, {failed} failed."
        else:
            S.status = (f"Finished: {done} generated, {skipped} already existed, {failed} failed. "
                        "Press Refresh to see them.")
        log(S.status)
    finally:
        S.running = False


def start_generation(set_items, start_index, last_index, overwrite, use_overrides):
    if S.running:
        return "Already generating - press Stop first."
    S.running = True  # set here, not in the thread, so a double-click can't start two runs
    threading.Thread(target=generate, daemon=True,
                     args=(set_items, int(start_index), int(last_index), bool(overwrite), bool(use_overrides))).start()
    return "Started - see the console for progress, then press Refresh."


# =============================================================================
# UI
# =============================================================================

def on_ui_tabs():
    ensure_user_files()
    settings = load_settings()
    load_sets_file()
    refresh_models()

    def file_note():
        return f"Edit this sets file with a text editor: `{os.path.join(SCRIPT_DIR, S.sets_file)}`"

    def about_note():
        about = S.sets_doc.get("about")
        return f"_{about}_" if about else ""

    with gr.Blocks(analytics_enabled=False) as ui:
        with gr.Group():
            with gr.Row():
                sets_file_dd = gr.Dropdown(label="Sets Config File", choices=list_sets_files(), value=S.sets_file)
                set_dd = gr.Dropdown(label="Set List", choices=set_names(), value=S.set_name)
                reload_btn = gr.Button("🔄 Reload files")
            about_md = gr.Markdown(about_note())
            file_md = gr.Markdown(file_note())
            filter_md = gr.Markdown(S.filter_note)

        with gr.Group():
            with gr.Row():
                start_in = gr.Number(label="Start Index", value=0, precision=0)
                last_in = gr.Number(label="Last Index (inclusive, -1 = all)", value=-1, precision=0)
                overwrite_cb = gr.Checkbox(label="Overwrite Existing Thumbnails", value=False)
                override_cb = gr.Checkbox(label="Use Override Settings (override_settings_user.txt)", value=False)
            with gr.Row():
                gen_btn = gr.Button("Generate Thumbnails", variant="primary")
                gen_all_btn = gr.Button("Generate Thumbnails for All Sets")
                gen_sel_btn = gr.Button("Generate Selected Sets")
                stop_btn = gr.Button("Stop")
                refresh_btn = gr.Button("🔄 Refresh gallery")
            with gr.Row():
                sets_pick = gr.Dropdown(label="Sets to generate (for \"Generate Selected Sets\")",
                                        choices=generatable_set_names(), value=[], multiselect=True, scale=4)
                pick_all_btn = gr.Button("Select all", scale=0, min_width=100)
                pick_none_btn = gr.Button("Clear", scale=0, min_width=100)
            status_md = gr.Markdown(S.status)

        gallery = gr.Gallery(value=gallery_items(), columns=settings["thumbnail_columns"],
                             height=settings["gallery_height"], object_fit=settings["gallery_fit"],
                             allow_preview=True)

        with gr.Group():
            model_dd = gr.Dropdown(label="Model Blocklist", choices=[m[0] for m in S.all_models],
                                   multiselect=True, value=[b for b in S.blocklist if b in {m[0] for m in S.all_models}])
            save_block_btn = gr.Button("Save Model Blocklist")
            block_md = gr.Markdown()

        with gr.Group():
            gr.Markdown("### Blocked Paths")
            gr.Markdown(f"Edit the list of folders in `{BLOCKED_PATHS_FILE}`. "
                        "Not used when the selected sets file has its own model folders (includePaths).")
            paths_cb = gr.CheckboxGroup(label="Blocked folders", choices=[p for p, _ in S.blocked_paths],
                                        value=[p for p, on in S.blocked_paths if on])
            save_paths_btn = gr.Button("Update Blocked Paths")
            paths_md = gr.Markdown()

        # ---- handlers ----
        def pick_update(current=None):
            names = generatable_set_names()
            return gr.update(choices=names, value=[n for n in (current or []) if n in names])

        def on_sets_file(name):
            load_sets_file(name)
            refresh_models()
            return (gr.update(choices=set_names(), value=S.set_name), about_note(), file_note(),
                    S.filter_note, gallery_items(), pick_update())

        def on_reload(picked):
            load_sets_file()
            refresh_models()
            return (pick_update(picked),gr.update(choices=list_sets_files(), value=S.sets_file),
                    gr.update(choices=set_names(), value=S.set_name), about_note(), S.filter_note, gallery_items(),
                    gr.update(choices=[m[0] for m in S.all_models]),
                    gr.update(choices=[p for p, _ in S.blocked_paths], value=[p for p, on in S.blocked_paths if on]))

        def on_set(name):
            S.set_name = name
            return gallery_items()

        def on_generate(name, start, last, overwrite, overrides):
            item = get_set(name)
            if not item:
                return "Select a set first."
            if not item.get("generate", True):
                return f"'{name}' is view-only (\"generate\": false) - it shows existing images such as Civitai previews."
            return start_generation([item], start, last, overwrite, overrides)

        def on_generate_all(start, last, overwrite, overrides):
            return start_generation(list(S.sets_doc["sets"]), start, last, overwrite, overrides)

        def on_generate_selected(picked, start, last, overwrite, overrides):
            items = [get_set(n) for n in (picked or [])]
            items = [i for i in items if i and i.get("generate", True)]
            if not items:
                return "Pick at least one set in \"Sets to generate\" first."
            return start_generation(items, start, last, overwrite, overrides)

        def on_stop():
            if not S.running:
                return "Not generating."
            S.stop_requested = True
            try:
                webui_shared.state.interrupt()
            except Exception:
                pass
            return "Stopping after the current image..."

        def on_refresh():
            refresh_models()
            return S.status, gallery_items()

        def on_save_blocklist(selected):
            with open(BLOCKLIST_USER, "w", encoding="utf-8") as f:
                json.dump(selected or [], f, indent=1)
            refresh_models()
            return f"Blocklist saved ({len(selected or [])} model(s)).", gallery_items()

        def on_save_paths(checked):
            save_blocked_paths([(p, p in (checked or [])) for p, _ in S.blocked_paths])
            refresh_models()
            return "Blocked paths updated.", gallery_items()

        sets_file_dd.change(on_sets_file, [sets_file_dd], [set_dd, about_md, file_md, filter_md, gallery, sets_pick])
        reload_btn.click(on_reload, [sets_pick],
                         [sets_pick, sets_file_dd, set_dd, about_md, filter_md, gallery, model_dd, paths_cb])
        set_dd.change(on_set, [set_dd], [gallery])
        gen_btn.click(on_generate, [set_dd, start_in, last_in, overwrite_cb, override_cb], [status_md])
        gen_all_btn.click(on_generate_all, [start_in, last_in, overwrite_cb, override_cb], [status_md])
        gen_sel_btn.click(on_generate_selected, [sets_pick, start_in, last_in, overwrite_cb, override_cb], [status_md])
        pick_all_btn.click(lambda: gr.update(value=generatable_set_names()), [], [sets_pick])
        pick_none_btn.click(lambda: gr.update(value=[]), [], [sets_pick])
        stop_btn.click(on_stop, [], [status_md])
        refresh_btn.click(on_refresh, [], [status_md, gallery])
        save_block_btn.click(on_save_blocklist, [model_dd], [block_md, gallery])
        save_paths_btn.click(on_save_paths, [paths_cb], [paths_md, gallery])

    return [(ui, "Thumbnailizer", "thumbnailizer_tab")]


ensure_user_files()
script_callbacks.on_ui_tabs(on_ui_tabs)
log("initialized")
