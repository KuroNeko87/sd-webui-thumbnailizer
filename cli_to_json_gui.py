#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import json
import shlex
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

FIELD_MAP = {
    "prompt": "prompt",
    "negative_prompt": "negativePrompt",
    "steps": "steps",
    "sampler_name": "sampler",
    "scheduler": "scheduler",
    "cfg_scale": "cfgScale",
    "seed": "seed",
    "width": "width",
    "height": "height",
}

INT_FIELDS = {"steps", "width", "height"}
STR_FIELDS = {"seed", "sampler_name", "prompt", "negative_prompt", "scheduler"}

def parse_cli_line(cli_line: str) -> dict:
    tokens = shlex.split(cli_line, posix=True)
    result = {}
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.startswith("--"):
            key = tok[2:]
            if "=" in key:
                key, value = key.split("=", 1)
            else:
                if i + 1 < len(tokens) and not tokens[i + 1].startswith("--"):
                    value = tokens[i + 1]
                    i += 1
                else:
                    value = ""
            result[key] = value
        i += 1
    return result

def coerce_value(key: str, val: str):
    if key in INT_FIELDS:
        try:
            return int(val)
        except ValueError:
            return val
    if key in STR_FIELDS:
        return str(val)
    if key == "cfg_scale":
        try:
            f = float(val)
            return int(f) if f.is_integer() else f
        except ValueError:
            return val
    return val

def map_fields(raw: dict, display_name: str, suffix: str, scheduler: str) -> dict:
    out = {}
    if display_name:
        out["displayName"] = display_name
    if suffix:
        out["suffix"] = suffix
    if scheduler:
        out["scheduler"] = scheduler

    for k, v in raw.items():
        mapped_key = FIELD_MAP.get(k, None)
        if not mapped_key:
            continue
        out[mapped_key] = coerce_value(k, v)
    return out

def convert_cli_to_json(cli_line: str, display_name: str = "", suffix: str = "", scheduler: str = "Automatic", wrap_in_array: bool = True):
    raw = parse_cli_line(cli_line)
    obj = map_fields(raw, display_name.strip(), suffix.strip(), scheduler.strip() or "Automatic")
    return [obj] if wrap_in_array else obj

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("CLI → JSON Converter (SD Prompt Line)")
        self.geometry("900x700")

        frm_in = ttk.LabelFrame(self, text="Paste 1-line CLI")
        frm_in.pack(fill="x", padx=10, pady=10)
        self.txt_cli = tk.Text(frm_in, height=6, wrap="word")
        self.txt_cli.pack(fill="x", padx=8, pady=8)

        frm_opts = ttk.LabelFrame(self, text="Options")
        frm_opts.pack(fill="x", padx=10, pady=5)

        self.var_display = tk.StringVar(value="")
        self.var_suffix = tk.StringVar(value="")
        self.var_scheduler = tk.StringVar(value="Automatic")
        self.var_wrap = tk.BooleanVar(value=True)

        row = 0
        ttk.Label(frm_opts, text="displayName:").grid(row=row, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(frm_opts, textvariable=self.var_display, width=40).grid(row=row, column=1, sticky="w", padx=6, pady=6)

        row += 1
        ttk.Label(frm_opts, text="suffix:").grid(row=row, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(frm_opts, textvariable=self.var_suffix, width=20).grid(row=row, column=1, sticky="w", padx=6, pady=6)

        row += 1
        ttk.Label(frm_opts, text="scheduler:").grid(row=row, column=0, sticky="e", padx=6, pady=6)
        ttk.Entry(frm_opts, textvariable=self.var_scheduler, width=20).grid(row=row, column=1, sticky="w", padx=6, pady=6)

        row += 1
        ttk.Checkbutton(frm_opts, text="Wrap output in JSON array", variable=self.var_wrap).grid(row=row, column=1, sticky="w", padx=6, pady=6)

        frm_btns = ttk.Frame(self)
        frm_btns.pack(fill="x", padx=10, pady=5)
        ttk.Button(frm_btns, text="Convert", command=self.on_convert).pack(side="left", padx=5)
        ttk.Button(frm_btns, text="Copy", command=self.on_copy).pack(side="left", padx=5)
        ttk.Button(frm_btns, text="Save to file…", command=self.on_save).pack(side="left", padx=5)
        ttk.Button(frm_btns, text="Clear", command=self.on_clear).pack(side="left", padx=5)

        frm_out = ttk.LabelFrame(self, text="JSON Output")
        frm_out.pack(fill="both", expand=True, padx=10, pady=10)
        self.txt_out = tk.Text(frm_out, height=16, wrap="word")
        self.txt_out.pack(fill="both", expand=True, padx=8, pady=8)

        hint = ("Supported flags: --prompt, --negative_prompt, --steps, --sampler_name, "
                "--cfg_scale, --seed, --width, --height.\\n"
                "Quotes are respected. Unknown flags are ignored.\\n"
                "Seed is kept as a string to avoid precision issues in downstream tools.")
        ttk.Label(self, text=hint).pack(fill="x", padx=10, pady=(0,10))

    def on_convert(self):
        cli_line = self.txt_cli.get("1.0", "end").strip()
        if not cli_line:
            messagebox.showwarning("No input", "Please paste your 1-line CLI first.")
            return
        obj_or_arr = convert_cli_to_json(
            cli_line,
            display_name=self.var_display.get(),
            suffix=self.var_suffix.get(),
            scheduler=self.var_scheduler.get() or "Automatic",
            wrap_in_array=self.var_wrap.get(),
        )
        json_text = json.dumps(obj_or_arr, indent=4, ensure_ascii=False)
        self.txt_out.delete("1.0", "end")
        self.txt_out.insert("1.0", json_text)

    def on_copy(self):
        data = self.txt_out.get("1.0", "end").strip()
        if not data:
            messagebox.showinfo("Nothing to copy", "Please Convert first.")
            return
        self.clipboard_clear()
        self.clipboard_append(data)
        messagebox.showinfo("Copied", "JSON copied to clipboard.")

    def on_save(self):
        data = self.txt_out.get("1.0", "end").strip()
        if not data:
            messagebox.showinfo("Nothing to save", "Please Convert first.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialfile="prompt.json",
            title="Save JSON"
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(data)
            messagebox.showinfo("Saved", f"Saved to:\\n{path}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to save:\\n{e}")

    def on_clear(self):
        self.txt_cli.delete("1.0", "end")
        self.txt_out.delete("1.0", "end")

if __name__ == "__main__":
    app = App()
    app.mainloop()
