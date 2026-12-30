"""
AARKAA-7B — 10-Hour Continuous Multi-Domain QLoRA (SFT + DPO) Training on Colab L4
Pulls public multi-domain datasets + AARKAA custom finance/coding/conciseness data
from Hugging Face Hub, trains continuously with periodic HF Hub checkpointing,
and pushes the final adapter directly to Hugging Face Hub.

Estimated Colab L4 cost: ~10 hrs × 2.73 units/hr ≈ 27.3 compute units (out of 199.99).
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import torch
from datasets import Dataset, concatenate_datasets, load_dataset
from huggingface_hub import login
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, TrainerCallback
from trl import DPOConfig, DPOTrainer, SFTConfig, SFTTrainer

SYSTEM_PROMPT = (
    "You are AARKAA. Answer the question directly. Match length to the question. "
    "No headings or lists unless they help. If unsure, say so."
)


class TimeBudgetCallback(TrainerCallback):
    """Gracefully stops training once the allocated wall-clock budget is reached."""

    def __init__(self, deadline_ts: float, stage_name: str):
        self.deadline_ts = deadline_ts
        self.stage_name = stage_name

    def on_step_end(self, args, state, control, **kwargs):
        if time.time() >= self.deadline_ts:
            print(f"\n[{self.stage_name}] Reached time budget at step {state.global_step}; saving and finishing cleanly.", flush=True)
            control.should_save = True
            control.should_training_stop = True
        return control


def _resolve_hf_token() -> str:
    token = os.getenv("HF_TOKEN") or os.getenv("HUGGING_FACE_HUB_TOKEN") or ""
    if not token:
        try:
            from google.colab import userdata  # type: ignore[import-not-found]
            token = userdata.get("HF_TOKEN") or ""
        except Exception:
            pass
    if not token:
        raise RuntimeError("HF_TOKEN not found. Set HF_TOKEN in Colab Secrets or env.")
    return token


def _build_sft_corpus(tokenizer, local_sft_path: Path, max_general: int, max_code: int, max_finance: int) -> Dataset:
    """Combine Finance + Python Coding + General Instruction + AARKAA custom SFT into ChatML."""
    rows: list[dict[str, str]] = []

    def _add(user_text: str, asst_text: str) -> None:
        u = (user_text or "").strip()
        a = (asst_text or "").strip()
        if not u or not a or len(a) > 3500:
            return
        msgs = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": u},
            {"role": "assistant", "content": a},
        ]
        rows.append({"text": tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)})

    # 1. AARKAA custom high-signal examples (upsampled 15x so exact finance/conciseness style sticks)
    if local_sft_path.exists():
        local_ds = load_dataset("json", data_files=str(local_sft_path), split="train")
        for _ in range(15):
            for ex in local_ds:
                msgs = ex["messages"]
                rows.append({"text": tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)})

    # 2. Finance Q&A (gbharti/finance-alpaca)
    try:
        fin_ds = load_dataset("gbharti/finance-alpaca", split=f"train[:{max_finance}]")
        for ex in fin_ds:
            inp = ex.get("input") or ""
            q = f"{ex.get('instruction', '')}\n{inp}".strip() if inp else ex.get("instruction", "")
            _add(q, ex.get("output", ""))
        print(f"Loaded finance-alpaca: {len(fin_ds)} raw rows", flush=True)
    except Exception as exc:
        print(f"Warning: finance-alpaca skipped ({exc})", flush=True)

    # 3. Coding Instructions (iamtarun/python_code_instructions_18k_alpaca)
    try:
        code_ds = load_dataset("iamtarun/python_code_instructions_18k_alpaca", split=f"train[:{max_code}]")
        for ex in code_ds:
            inp = ex.get("input") or ""
            q = f"{ex.get('instruction', '')}\n{inp}".strip() if inp else ex.get("instruction", "")
            _add(q, ex.get("output", ""))
        print(f"Loaded python_code_instructions: {len(code_ds)} raw rows", flush=True)
    except Exception as exc:
        print(f"Warning: python_code_instructions skipped ({exc})", flush=True)

    # 4. General Instruction Following (tatsu-lab/alpaca)
    try:
        gen_ds = load_dataset("tatsu-lab/alpaca", split=f"train[:{max_general}]")
        for ex in gen_ds:
            inp = ex.get("input") or ""
            q = f"{ex.get('instruction', '')}\n{inp}".strip() if inp else ex.get("instruction", "")
            _add(q, ex.get("output", ""))
        print(f"Loaded alpaca general: {len(gen_ds)} raw rows", flush=True)
    except Exception as exc:
        print(f"Warning: alpaca skipped ({exc})", flush=True)

    ds = Dataset.from_list(rows).shuffle(seed=42)
    print(f"Total combined SFT dataset: {len(ds):,} examples", flush=True)
    return ds


def _build_dpo_corpus(local_dpo_path: Path, max_pairs: int) -> Dataset:
    """Combine HuggingFaceH4/ultrafeedback_binarized + AARKAA custom anti-repetition DPO pairs."""
    rows: list[dict[str, str]] = []

    if local_dpo_path.exists():
        local_ds = load_dataset("json", data_files=str(local_dpo_path), split="train")
        for _ in range(25):
            for ex in local_ds:
                rows.append({"prompt": ex["prompt"], "chosen": ex["chosen"], "rejected": ex["rejected"]})

    try:
        uf = load_dataset("HuggingFaceH4/ultrafeedback_binarized", split=f"train_prefs[:{max_pairs}]")
        for ex in uf:
            p = (ex.get("prompt") or "").strip()
            ch_msgs = ex.get("chosen") or []
            rj_msgs = ex.get("rejected") or []
            ch = ch_msgs[-1].get("content", "").strip() if ch_msgs and isinstance(ch_msgs[-1], dict) else ""
            rj = rj_msgs[-1].get("content", "").strip() if rj_msgs and isinstance(rj_msgs[-1], dict) else ""
            if p and ch and rj and len(ch) <= 2000 and len(rj) <= 2500:
                rows.append({
                    "prompt": f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n<|im_start|>user\n{p}<|im_end|>\n<|im_start|>assistant\n",
                    "chosen": ch + "<|im_end|>",
                    "rejected": rj + "<|im_end|>",
                })
        print(f"Loaded ultrafeedback_binarized DPO pairs: {len(rows):,} total", flush=True)
    except Exception as exc:
        print(f"Warning: ultrafeedback_binarized skipped ({exc})", flush=True)

    return Dataset.from_list(rows).shuffle(seed=42)


def main() -> int:
    parser = argparse.ArgumentParser(description="10-Hour Continuous AARKAA-7B QLoRA SFT+DPO Training on Colab L4")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-7B-Instruct")
    parser.add_argument("--adapter-repo", default="rthshr/aarkaa-7b-adapter")
    parser.add_argument("--output-repo", default="rthshr/aarkaa-7b-adapter-v2")
    parser.add_argument("--target-hours", type=float, default=10.0, help="Total continuous training hours (70% SFT, 30% DPO)")
    parser.add_argument("--max-finance", type=int, default=20000)
    parser.add_argument("--max-code", type=int, default=18000)
    parser.add_argument("--max-general", type=int, default=25000)
    parser.add_argument("--max-dpo", type=int, default=12000)
    args = parser.parse_args()

    token = _resolve_hf_token()
    login(token=token, add_to_git_credential=False)

    repo_root = Path(__file__).resolve().parents[1]
    sft_local = repo_root / "training" / "data" / "aarkaa_7b_sft.jsonl"
    dpo_local = repo_root / "training" / "data" / "aarkaa_7b_dpo.jsonl"

    bnb_cfg = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    tokenizer = AutoTokenizer.from_pretrained(args.adapter_repo, token=token, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    base = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        quantization_config=bnb_cfg,
        device_map="auto",
        dtype=torch.bfloat16,
        token=token,
        trust_remote_code=True,
    )
    base.config.use_cache = False
    model = PeftModel.from_pretrained(base, args.adapter_repo, is_trainable=True, token=token)
    model.print_trainable_parameters()

    total_sec = args.target_hours * 3600.0
    sft_deadline = time.time() + total_sec * 0.70
    dpo_deadline = time.time() + total_sec * 0.98  # leave 2% buffer for final push

    # ── Stage 1: Multi-Domain SFT (~7 hours) ─────────────────────────────────
    sft_ds = _build_sft_corpus(tokenizer, sft_local, args.max_general, args.max_code, args.max_finance)
    sft_cfg = SFTConfig(
        output_dir="/content/aarkaa_7b_10hr_sft",
        num_train_epochs=3,
        per_device_train_batch_size=2,
        gradient_accumulation_steps=8,
        learning_rate=8e-5,
        lr_scheduler_type="cosine",
        warmup_steps=50,
        bf16=True,
        gradient_checkpointing=True,
        neftune_noise_alpha=5.0,
        logging_steps=25,
        save_strategy="steps",
        save_steps=250,
        save_total_limit=3,
        push_to_hub=True,
        hub_model_id=args.output_repo,
        hub_strategy="every_save",
        hub_token=token,
        max_length=1536,
        dataset_text_field="text",
        report_to="none",
    )
    print(f"\n=== STAGE 1: 7h SFT ({len(sft_ds):,} examples, auto-pushing to {args.output_repo} every 250 steps) ===", flush=True)
    sft_trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=sft_ds,
        args=sft_cfg,
        callbacks=[TimeBudgetCallback(sft_deadline, "SFT")],
    )
    sft_trainer.train()
    model.push_to_hub(args.output_repo, token=token)
    tokenizer.push_to_hub(args.output_repo, token=token)

    # ── Stage 2: DPO Anti-Repetition & Conciseness (~3 hours) ────────────────
    dpo_ds = _build_dpo_corpus(dpo_local, args.max_dpo)
    dpo_cfg = DPOConfig(
        output_dir="/content/aarkaa_7b_10hr_dpo",
        num_train_epochs=2,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=5e-6,
        lr_scheduler_type="cosine",
        warmup_steps=20,
        beta=0.1,
        bf16=True,
        gradient_checkpointing=True,
        logging_steps=20,
        save_strategy="steps",
        save_steps=200,
        save_total_limit=2,
        push_to_hub=True,
        hub_model_id=args.output_repo,
        hub_strategy="every_save",
        hub_token=token,
        max_length=1536,
        report_to="none",
    )
    print(f"\n=== STAGE 2: 3h DPO ({len(dpo_ds):,} pairs, auto-pushing to {args.output_repo} every 200 steps) ===", flush=True)
    dpo_trainer = DPOTrainer(
        model=model,
        ref_model=None,
        processing_class=tokenizer,
        train_dataset=dpo_ds,
        args=dpo_cfg,
        callbacks=[TimeBudgetCallback(dpo_deadline, "DPO")],
    )
    dpo_trainer.train()

    print(f"\nPushing final 10-hour trained adapter to https://huggingface.co/{args.output_repo} ...", flush=True)
    model.push_to_hub(args.output_repo, token=token)
    tokenizer.push_to_hub(args.output_repo, token=token)
    print(f"SUCCESS: 10-hour training complete & pushed to {args.output_repo}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
