# Thumbnailizer (Forge Classic neo edition)

Thumbnailizer generates and manages multiple sets of thumbnails for your checkpoints. Switch between sets to see how every checkpoint handles the same prompt. It's like an X/Y/Z-grid for checkpoints that you can easily update and always re-visit.

This is KuroNeko87's fork of [MNeMoNiCuZ/sd-webui-thumbnailizer](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer), rewritten in 0.40 for [Forge Classic neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo). If you use Automatic1111, use the original extension instead.

https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/dd04d7b6-6506-4847-8405-b71925e2e6d9

_The video and screenshots are from the original version, so some buttons and labels look different._

**Contents:** [Installation](#installation) · [Quick start](#quick-start) · [Features](#features) · [Sets files](#sets-files) · [Settings](#settings) · [Kohya HRFix](#kohya-hrfix) · [Troubleshooting](#troubleshooting) · [Changelog](#changelog)

# Installation
In the WebUI, open **Extensions** > **Install from URL**, paste `https://github.com/KuroNeko87/sd-webui-thumbnailizer` and restart the WebUI.

To install manually, place this repository in the WebUI's `extensions` folder. The path should look like this: `extensions\sd-webui-thumbnailizer\scripts\`

Searching for "thumbnailizer" in the built-in extension list installs the original version, not this one. Don't install both.

Optional extensions:
* **kohya-hrfix-neo** - needed for [Kohya HRFix](#kohya-hrfix)
* **sd-dynamic-prompts** - needed for wildcards in prompts

# Quick start
1. Open the **Thumbnailizer** tab and pick a file in **Sets Config File**.
2. Check that `includePaths` in that file matches your model folders ([details](#model-folders-includepaths)).
3. For Flux, Z-Image and Anima, select the right VAE / text encoders in the WebUI, or list them under `modules` in the set.
4. Pick a set in **Set List** and press **Generate Thumbnails**. Progress is shown in the console.
5. Press **Refresh gallery** to see the results.

# Features
## Thumbnail set gallery
Switch between different sets of thumbnails for your checkpoints. The number in front of each model name is its index, which you can use for Start Index and Last Index.

![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/20cf66b0-b2d1-4d8f-805c-268b25cc6df2)

## Generating thumbnails
![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/40930bd2-6232-4e4e-803e-0b1f268731df)

| Control | What it does |
|---|---|
| Generate Thumbnails | Generates the set selected in Set List |
| Generate Thumbnails for All Sets | Generates every set in the current sets file |
| Generate Selected Sets | Generates only the sets picked in "Sets to generate" |
| Stop | Stops the run |
| Refresh gallery | Updates the status, model list and gallery |
| Reload files | Re-reads the sets files, blocklist and blocked paths after you edit them |
| Start Index / Last Index | Limits the run to a range of models. Last Index is included; -1 means all |
| Overwrite Existing Thumbnails | Re-generates thumbnails that already exist. Otherwise they are skipped |

Each checkpoint is loaded once, even when generating several sets. While one model is generating, the next checkpoint is read into memory in the background, which shortens loading from slow drives.

Thumbnails are saved next to the checkpoint as `<model>.<suffix>.<format>`, or `<model>.<format>` for a set with an empty suffix. Your WebUI settings for file numbering and image format don't affect them.

_Overwriting a thumbnail in a new format deletes the old one in the other formats. For example, overwriting `model.png` with `model.jpg` removes `model.png`._

## Override settings
![image](https://github.com/user-attachments/assets/6970f0f7-28be-41d9-8315-5028d7915fb9)

Tick **Use Override Settings** to apply the values in `scripts/override_settings_user.txt` to every set in the run. The file is read when generation starts, so no restart is needed. Leave a value empty to keep the one from the sets file.

Supported keys: `prompt`, `negativePrompt`, `sampler`, `scheduler`, `steps`, `width`, `height`, `cfgScale`, `distilledCfgScale`, `shift`, `clipSkip`, `seed`, `modules` (comma-separated), `prompt_prefix`, `prompt_suffix`, `negative_prompt_prefix`, `negative_prompt_suffix`.

## Model blocklist
Use the **Model Blocklist** drop-down to pick models to ignore, then press **Save Model Blocklist**.

![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/13f5708a-d59f-4191-bd76-3cd61807bdef)

## Blocked paths
![image](https://github.com/user-attachments/assets/cd5a53bd-5dc6-4966-8d8d-35e78bd660c6)

Ignore entire folders. List them in `scripts/blocked_paths_user.txt`, one per line, as `folder,True` (hidden) or `folder,False` (visible). Then tick or untick them in the UI and press **Update Blocked Paths**. See `blocked_paths_template.txt` for an example.

The most specific folder wins, so `SDXL,True` with `SDXL/Keep,False` hides everything in `SDXL` except `SDXL/Keep`. Blocked paths are not used when the sets file has its own `includePaths`.

## Civitai Helper previews
The [Civitai Helper extension](https://github.com/zixaphir/Stable-Diffusion-Webui-Civitai-Helper/) saves its images as `modelname.preview.png`. The **Preview** set shows them. It is view-only (`"generate": false`), so they are never overwritten.

![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/5732cc16-972f-4259-b875-d47da4f190c5)

# Sets files
Sets files are JSON files in the `scripts` folder named `sets_*.json`. Each one holds prompts and settings for one model family:

| File | Folders (`includePaths`) | Prompt style | Sampler defaults |
|---|---|---|---|
| sets_sdxl.json | `sd/SDXL 1.0` | natural language + descriptors | DPM++ 2M Karras, 30 steps, CFG 7 |
| sets_illustrious.json | `sd/Illustrious`, `sd/NoobAI` | `masterpiece, best quality, newest, absurdres` + Danbooru tags | Euler a, 28 steps, CFG 6 |
| sets_pony.json | `sd/Pony` | `score_9, score_8_up, ...` + `source_*` + `rating_safe` | Euler a, 25 steps, CFG 7, clip skip 2, no negative |
| sets_flux.json | `sd/Flux.1 D` | long natural language, no negative | Euler Beta, 28 steps, CFG 1, distilled CFG 3.5 |
| sets_zit.json | `sd/ZImageTurbo` | long natural language, no negative | Euler Beta, 9 steps, CFG 1, shift 9 |
| sets_anima.json | `sd/Anima` | `masterpiece, best quality, score_7, safe,` + tags + a sentence | ER SDE Beta, 32 steps, CFG 4.5, shift 3 |
| sets_sd15.json | `sd/SD 1.5` | the original Thumbnailizer sets | varies per set |
| sets_template.json | all models | general SDXL-style starting point | DPM++ 2M Karras, 30 steps, CFG 7 |

`sets_user.json` is created from `sets_template.json` on first launch and is the file selected by default. Updates never change it. To get the newest template, delete it and restart the WebUI.

## Model folders (includePaths)
`includePaths` limits a sets file to certain folders, relative to your checkpoint folder (`models/Stable-diffusion`). **Edit it to match your own folder names**, or the gallery will be empty. If it is empty or missing, all models are used except those in Blocked Paths. The model blocklist always applies.

## Example
```json
{
    "about": "Optional note shown in the UI",
    "includePaths": ["sd/SDXL 1.0"],
    "sets": [
        {
            "displayName": "Cat",
            "suffix": "cat",
            "prompt": "Close-up photo of a fluffy grey cat",
            "negativePrompt": "lowres, blurry",
            "sampler": "DPM++ 2M",
            "scheduler": "Karras",
            "steps": 30,
            "cfgScale": 7.0,
            "width": 1024,
            "height": 1024,
            "seed": 2804137
        }
    ]
}
```

Give every set its own `suffix`. Sets files for different model families can share suffixes, as long as they don't cover the same models.

## Optional keys
* `scheduler` - e.g. `Automatic`, `Karras`, `Beta`, `SGM Uniform`
* `distilledCfgScale` (Flux) or `shift` (Z-Image, Anima, Lumina...)
* `clipSkip` - e.g. `2` for Pony
* `modules` - VAE / text encoder file names, e.g. `["ae.safetensors", "clip_l.safetensors", "t5xxl_fp16.safetensors"]`. Used only if all of them are found; otherwise your current selection in the UI is used
* `hrfix` - a profile name from `hrfix_config.json`, or `false`
* `generate` - `false` makes the set view-only

`seed: -1` picks a random seed once per run, so every model gets the same one. Wildcards like `{red|blue|green}` are also resolved once per run (needs sd-dynamic-prompts).

## Converting prompt lines to JSON
`cli_to_json_gui.py` turns a line like `--prompt "a cat" --steps 30 --cfg_scale 7 --sampler_name "Euler a"` into a set you can paste into a sets file. Run it on its own with `python cli_to_json_gui.py`. Untick "Wrap output in JSON array" when adding to an existing `sets` list.

# Settings
Edit `scripts/settings.ini`:

| Setting | Included value | Description |
|---|---|---|
| `gallery_height` | `1000` | Gallery height in pixels |
| `thumbnail_columns` | `6` | Number of columns |
| `gallery_fit` | `contain` | How images fit their cells |
| `thumbnail_format` | `jpg` | `png`, `jpg` or `webp`, for newly generated thumbnails |
| `thumbnail_quality` | empty | 1-100 for jpg and webp. Empty uses the WebUI's JPEG quality setting |

The format and quality are read when a run starts. The gallery settings need a WebUI restart.

# Kohya HRFix
Install the **kohya-hrfix-neo** extension. In `scripts/hrfix_config.json`, `mode` controls when it is used:
* `auto` - only when the image is clearly larger than the model's native size (512x512 for SD 1.5, 1024x1024 for SDXL)
* `always` - every SD 1.5 / SDXL image
* `off` - never, unless a set asks for a profile

`activeProfile` picks the default profile: `soft`, `balanced` or `aggressive`. A set can force a profile with `"hrfix": "soft"`, or turn it off with `"hrfix": false`. HRFix is always skipped on Flux, Z-Image, Anima and other models without a UNet.

# Troubleshooting
**The gallery is empty.** The `includePaths` in the sets file don't match your folders, or the models are blocked. See [Model folders](#model-folders-includepaths).

**"Nothing to generate".** No models are in the index range, or the set is view-only.

**"modules not found" in the console.** The file names under `modules` don't match yours. Your VAE / text encoder selection in the UI is used instead.

**"Kohya HRFix requested but the kohya-hrfix-neo extension isn't installed".** Install the extension, or set `mode` to `off`. Thumbnails are still generated without it.

**My edited sets don't show up.** Press **Reload files**. If the console says the file is not valid JSON, check for a missing or extra comma.

# Changelog
## 0.40 - Forge Classic neo update
**Added**
* Sets files for SDXL, Illustrious / NoobAI, Pony, Flux, Z-Image Turbo, Anima and SD 1.5, limited to their own folders with `includePaths`
* Distilled CFG, shift, clip skip, VAE / text encoder modules, HRFix profile and view-only option per set, and matching overrides for the first four
* Generate Selected Sets, Stop, Refresh gallery and status text
* Thumbnail format (png, jpg, webp) and quality in `settings.ini`
* `.gguf` checkpoints and folders added with `--ckpt-dirs`
* Background loading of the next checkpoint
* HRFix `auto` / `always` / `off` modes
* `cli_to_json_gui.py`

**Changed**
* Generation uses neo's pipeline and runs in the WebUI's job queue, so it no longer collides with txt2img
* File names no longer depend on the "Add number to filename when saving" setting
* Random seeds and wildcards are resolved once per run, so every model gets the same recipe
* Last Index is now inclusive
* The Civitai preview set is view-only
* New template prompts

**Fixed**
* Overwrite was ignored when generating all sets
* Prompt prefixes and suffixes from the override settings were added twice
* Models with the same file name in different folders were mixed up
* Blocked Paths also matched folders that only started with the same name, and the order of the list mattered
* Kohya HRFix was reset before sampling and had no effect on neo
* Crash when switching checkpoints back to back on neo

## Fork changes before 0.40 (August 2025)
* Sets Config File drop-down and reload button
* `scheduler` in sets and override settings
* Kohya HRFix profiles

## Original releases
* 0.36 - Fixed bugs with . or _ in names and Overwrite setting was ignored for set generation.
* 0.35 - Optimized multi-set generation, fixed bugs with the wrong set being generated.
* 0.34 - Added [Override Settings](#override-settings).
* 0.33 - Added [Blocked Paths](#blocked-paths).
* 0.32 - Generate a blocklist_user.json
* 0.31 - Generate a sets_user.json
* 0.30 - Include metadata in generated thumbnails
* 0.29 - Initial release
