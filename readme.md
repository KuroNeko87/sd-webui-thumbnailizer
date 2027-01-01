# About Thumbnailizer

Thumbnailizer is an extension for managing and generating multiple sets of thumbnails for checkpoints in Automatic1111.

Easily switch between different sets of thumbnails to see how your checkpoints handle your preset prompts.

It's like an X/Y/Z-grid for checkpoints that you can easily update and always re-visit.

https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/dd04d7b6-6506-4847-8405-b71925e2e6d9


# Forge Classic neo edition (0.40)

This version targets [Forge Classic neo](https://github.com/Haoming02/sd-webui-forge-classic/tree/neo).

## Sets files for each model family
Pick a sets file in the **Sets file** dropdown. Each one holds prompts and sampler settings tuned for one family, and its `includePaths` limits generation to that family's folders (relative to `models/Stable-diffusion`):

| File | Folders (`includePaths`) | Prompt style | Sampler defaults |
|---|---|---|---|
| sets_sdxl.json | `sd/SDXL 1.0` | natural language + descriptors | DPM++ 2M Karras, 30 steps, CFG 7 |
| sets_illustrious.json | `sd/Illustrious`, `sd/NoobAI` | `masterpiece, best quality, newest, absurdres` + Danbooru tags | Euler a, 28 steps, CFG 6 |
| sets_pony.json | `sd/Pony` | `score_9, score_8_up, ...` + `source_*` + `rating_safe` | Euler a, 25 steps, CFG 7, clip skip 2, no negative |
| sets_flux.json | `sd/Flux.1 D` | long natural language, no negative | Euler Beta, 28 steps, CFG 1, distilled CFG 3.5 |
| sets_zit.json | `sd/ZImageTurbo` | long natural language, no negative | Euler Beta, 9 steps, CFG 1, shift 9 |
| sets_anima.json | `sd/Anima` | `masterpiece, best quality, score_7, safe,` + tags + sentences | ER SDE Beta, 32 steps, CFG 4.5, shift 3 |
| sets_sd15.json | `sd/SD 1.5` | your previous SD 1.5 sets | unchanged |
| sets_template.json / sets_user.json | all models | generic | documented examples of every key |

Edit `includePaths` to match your own folder names. An empty list means "all models, minus Blocked Paths". When `includePaths` is set, Blocked Paths is ignored for that file (the model blocklist still applies).

## Per-set keys
Besides the usual `prompt`, `negative_prompt`, `steps`, `cfg_scale`, `sampler_name`, `width`, `height` and `seed`, a set can use:
* `scheduler` - e.g. `Automatic`, `Karras`, `Beta`, `SGM Uniform`
* `distilledCfgScale` (Flux) / `shift` (Z-Image, Anima, Qwen...)
* `clipSkip` - e.g. 2 for Pony
* `modules` - VAE / text encoder file names, e.g. `["ae.safetensors", "clip_l.safetensors", "t5xxl_fp16.safetensors"]`. Used only if all of them are found; otherwise your current UI selection is used.
* `hrfix` - a profile name from `hrfix_config.json`, or `false`
* `generate: false` - a view-only set (the Civitai Helper Preview set)

Wildcards like `{red|blue|green}` are resolved once per run, so every model gets the same prompt. `seed: -1` is also resolved once per run, so the thumbnails can be compared.

## Kohya HRFix
Install the **kohya-hrfix-neo** extension. In `hrfix_config.json`, `mode` controls when it is used:
* `auto` - only for SD 1.5 / SDXL models when the image is larger than the model's native size
* `always`
* `off`

It is skipped on DiT models (Flux, Z-Image, Anima...).

## Other changes
You no longer need to turn off "Add number to filename"; Thumbnailizer forces the right file name, PNG format and overwrite behaviour for its own images only. `.gguf` checkpoints and `--ckpt-dirs` are supported.

# Features
## Thumbnail Set Gallery
Switch between different sets of thumbnails for your checkpoints. Compare how all your checkpoints handle the same prompt.

![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/20cf66b0-b2d1-4d8f-805c-268b25cc6df2)

## Customizable Sets
Easily edit the set list in a .JSON-file format to customize the Set dropdown menu.

![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/58d3c44c-bef0-425a-80fb-860774070559)


## Thumbnail Set Generation
Batch generate thumbnails for each of your models based on the set file. Generation has settings for how many images to generate, and if it's allowed to override existing thumbnails.

![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/40930bd2-6232-4e4e-803e-0b1f268731df)

_Set the [Last Index] to -1 to generate all missing thumbnails for a set, or check the "Overwrite" setting to re-generate all._

## Generate for All Sets
![image](https://github.com/user-attachments/assets/79e3b0dc-245b-47a7-81cb-ef941f488be2)

_Use this button to generate thumbnails for all the possible sets from the Sets-dropdown, instead of just the currently selected one._

## Use Override Settings
![image](https://github.com/user-attachments/assets/6970f0f7-28be-41d9-8315-5028d7915fb9)

_Use this setting to override generation settings from the override_settings_user.txt-file. This will be created during a first launch if it doesn't exist. This is checked when generation starts and does not require a restart of the webui._

This is meant to let you re-use the same set-prompts but change settings like CFG Scale or add some specific triggers as a prefix for the prompts (useful for Pony-models).

## Customizable Blocklist
Use the drop-down model selector to select some models to ignore.

![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/13f5708a-d59f-4191-bd76-3cd61807bdef)
_Use this list disable thumbnail generation for SDXL models if you want to generate them with other settings. You can manually swap between different blocklist files for now._

## Blocked Folders / Paths
![image](https://github.com/user-attachments/assets/cd5a53bd-5dc6-4966-8d8d-35e78bd660c6)
_You can select entire folders that should be ignored by the tool. Useful if you have models that need specific settings, or want to switch between generating thumbnails for SDXL / SD1.5._

## Supports Civitai Helper Thumbnails
If you are already using the [Civitai Helper-extension](https://github.com/zixaphir/Stable-Diffusion-Webui-Civitai-Helper/) (forked from [this one](https://github.com/butaixianran/Stable-Diffusion-Webui-Civitai-Helper)), to download thumbnails and model info, their thumbnails are saved as modelname.preview.png. This is added to the set-list as one of the types, so you can easily switch to the original model thumbnails to view them, even if you are customizing your own sets.

![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/5732cc16-972f-4259-b875-d47da4f190c5)


# Installation

You can use the official extension-list and just search for "thumbnailizer":
![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/7266414e-199a-4276-bea4-880a6ed29ac1)

Alternatively you can go to the Extensions-tab in A1111 and select the "Install from URL" sub-tab, and paste the URL to this extension there `https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer`. Do not forget to restart your A1111 after.

![image](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/assets/60541708/d7c188ef-40c7-415e-a984-191cf52f0c51)

You can manually install the extension by downloading this space and placing it in your /stable-diffusion-webui/extensions-folder. To verify the folder structure afterwards, you should have a path like this: `\stable-diffusion-webui\extensions\sd-webui-thumbnailizer\scripts\`

# Known Issues
>IndexError: list index out of range

The script failed to count the number of images correctly. Make sure that your Start Index and Stop Index matches the available checkpoints.

>AttributeError: 'NoneType' object has no attribute 'get'

Likely an initialization issue. Try force-refreshing your A1111, or restarting the A1111 server completely. Let it finish loading everything before using Thumbnailizer. It's sensitive.

>Thumbnails keep getting numbers added to their names (00001- or 00003 etc).

Make sure you disable the `Add number to filename when saving` option in `Settings` for A1111 as this interferes with the generated thumbnails.


# Changelog
* 0.29 - Initial release
* 0.30 - Include metadata in generated thumbnails
* 0.31 - Generate a sets_user.json
* 0.32 - Generate a blocklist_user.json
* 0.33 - Added [Blocked Paths](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/blob/main/readme.md#blocked-folders--paths).
* 0.34 - Added [Override Settings](https://github.com/MNeMoNiCuZ/sd-webui-thumbnailizer/blob/main/readme.md#use-override-settings).
* 0.35 - Optimized multi-set generation, fixed bugs with the wrong set being generated.
* 0.36 - Fixed bugs with . or _ in names and Overwrite setting was ignored for set generation.
* 0.40 - Forge Classic neo update:
  * Rewrote generation to use neo's pipeline. Runs in the queue, Stop button, and no numbered or JPG/WEBP file names.
  * Kohya HRFix now actually applies (the old patch was reset by neo before sampling); auto/always/off modes.
  * Added scheduler, distilled CFG/shift, clip skip and VAE/text-encoder modules per set; the scheduler override now works.
  * Added sets files for SDXL, Illustrious/NoobAI, Pony, Flux, Z-Image Turbo and Anima with `includePaths`.
  * Fixed Overwrite with Generate All Sets, models with the same name in different folders, `.gguf`/`--ckpt-dirs` models missing, and Last Index now inclusive.
  * Fixed Blocked Paths matching: the most specific folder now wins.
  * The same seed and wildcards are now used for every model.
