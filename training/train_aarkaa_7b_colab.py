"""
AARKAA-7B Continued QLoRA (SFT + DPO) Training & Hugging Face Hub Push Script
Designed for Google Colab NVIDIA L4 GPU (22.5 GB VRAM, bf16).

Loads:
  - Base model: Qwen/Qwen2.5-7B-Instruct (4-bit NF4, bf16)
  - Existing adapter: rthshr/aarkaa-7b-adapter (LoRA r=16, alpha=32)

Trains:
  - Stage 1: SFT (concise, grounded finance/coding/general responses)
  - Stage 2: DPO (eliminates verbosity, repetition loops, ReAct/FIFO leaks, stale rates)

Pushes:
  - Updated LoRA adapter directly back to Hugging Face Hub (--output-repo)
  - Optional: merged 16-bit weights (--push-merged)

Usage on Colab L4:
  export HF_TOKEN="hf_..."   # or set in Colab Secrets
  python training/train_aarkaa_7b_colab.py --output-repo rthshr/aarkaa-7b-adapter-v2
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import torch
from datasets import load_dataset
from huggingface_hub import login
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from trl import DPOConfig, DPOTrainer, SFTConfig, SFTTrainer


def _resolve_hf_token() -> str:
    token = os.getenv("HF_TOKEN") or os.getenv("HUGGING_FACE_HUB_TOKEN") or ""
    if not token:
        try:
            from google.colab import userdata  # type: ignore[import-not-found]
            token = userdata.get("HF_TOKEN") or ""
        except Exception:
            pass
    if not token:
        raise RuntimeError(
            "HF_TOKEN not found. Add HF_TOKEN to Colab Secrets (🔑 sidebar) or run: export HF_TOKEN=hf_..."
        )
    return token


def _load_4bit_base_and_adapter(base_model_id: str, adapter_repo: str, token: str):
    bnb_cfg = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    tokenizer = AutoTokenizer.from_pretrained(adapter_repo, token=token, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    base = AutoModelForCausalLM.from_pretrained(
        base_model_id,
        quantization_config=bnb_cfg,
        device_map="auto",
        torch_dtype=torch.bfloat16,
        token=token,
        trust_remote_code=True,
    )
    base.config.use_cache = False
    model = PeftModel.from_pretrained(base, adapter_repo, is_trainable=True, token=token)
    model.print_trainable_parameters()
    return model, tokenizer


def _sanity_eval(model, tokenizer) -> None:
    model.eval()
    model.config.use_cache = True
    prompts = [
        "What is 25 * 48?",
        "What are Python built-in functions?",
        "Write a FastAPI health endpoint",
        "NVDA current support level\n\n[Live Market Data]\nNVDA: $141.44\n[Technical Analysis & Support/Resistance]\nPivot: $139.17 | S1: $136.62 | R1: $143.77",
        "1 million usd in inr\n\n[Live Market Data]\nUSDINR=X: 92.93",
    ]
    print("\n=== POST-TRAIN SANITY EVAL ===")
    for q in prompts:
        msgs = [
            {"role": "system", "content": "You are AARKAA. Answer the question directly. Match length to the question."},
            {"role": "user", "content": q},
        ]
        text = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(text, return_tensors="pt").to(model.device)
        with torch.no_grad():
            out = model.generate(
                **inputs,
                max_new_tokens=200,
                do_sample=False,
                repetition_penalty=1.08,
                eos_token_id=tokenizer.eos_token_id,
            )
        gen = tokenizer.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        print(f"Q: {q.splitlines()[0]}\nA: {gen[:280]}\n---")


def main() -> int:
    parser = argparse.ArgumentParser(description="Train AARKAA-7B QLoRA (SFT + DPO) on Colab L4 and push to HF Hub")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-7B-Instruct")
    parser.add_argument("--adapter-repo", default="rthshr/aarkaa-7b-adapter")
    parser.add_argument("--output-repo", default="rthshr/aarkaa-7b-adapter-v2", help="Target HF repo to push updated adapter")
    parser.add_argument("--sft-dataset", default="", help="Optional HF dataset repo ID; defaults to local training/data/aarkaa_7b_sft.jsonl")
    parser.add_argument("--dpo-dataset", default="", help="Optional HF dataset repo ID; defaults to local training/data/aarkaa_7b_dpo.jsonl")
    parser.add_argument("--sft-epochs", type=int, default=3)
    parser.add_argument("--dpo-epochs", type=int, default=2)
    parser.add_argument("--sft-lr", type=float, default=5e-5)
    parser.add_argument("--dpo-lr", type=float, default=1e-5)
    parser.add_argument("--push-merged", action="store_true", help="Also merge LoRA into 16-bit weights and push to <output-repo>-merged")
    args = parser.parse_args()

    token = _resolve_hf_token()
    login(token=token, add_to_git_credential=False)

    # Ensure local datasets exist if no HF dataset ID passed
    repo_root = Path(__file__).resolve().parents[1]
    sft_file = repo_root / "training" / "data" / "aarkaa_7b_sft.jsonl"
    dpo_file = repo_root / "training" / "data" / "aarkaa_7b_dpo.jsonl"
    if (not args.sft_dataset and not sft_file.exists()) or (not args.dpo_dataset and not dpo_file.exists()):
        sys.path.insert(0, str(repo_root))
        from training.build_aarkaa_7b_dataset import main as build_ds
        build_ds()

    print(f"Loading {args.base_model} (4-bit bf16) + adapter {args.adapter_repo} ...")
    model, tokenizer = _load_4bit_base_and_adapter(args.base_model, args.adapter_repo, token)

    # ── Stage 1: SFT ─────────────────────────────────────────────────────────
    sft_ds = (
        load_dataset(args.sft_dataset, split="train", token=token)
        if args.sft_dataset
        else load_dataset("json", data_files=str(sft_file), split="train")
    )

    def _fmt_chat(row):
        return {"text": tokenizer.apply_chat_template(row["messages"], tokenize=False, add_generation_prompt=False)}

    if "messages" in sft_ds.column_names:
        sft_ds = sft_ds.map(_fmt_chat)

    sft_out = Path("/content/aarkaa_7b_sft_ckpt")
    sft_cfg = SFTConfig(
        output_dir=str(sft_out),
        num_train_epochs=args.sft_epochs,
        per_device_train_batch_size=2,
        gradient_accumulation_steps=4,
        learning_rate=args.sft_lr,
        lr_scheduler_type="cosine",
        warmup_ratio=0.1,
        bf16=True,
        gradient_checkpointing=True,
        logging_steps=5,
        save_strategy="epoch",
        max_length=2048,
        dataset_text_field="text",
        report_to="none",
    )
    print(f"\n=== STAGE 1: SFT ({len(sft_ds)} examples, {args.sft_epochs} epochs) ===")
    sft_trainer = SFTTrainer(model=model, processing_class=tokenizer, train_dataset=sft_ds, args=sft_cfg)
    sft_trainer.train()

    # ── Stage 2: DPO (Anti-Repetition & Conciseness Alignment) ───────────────
    dpo_ds = (
        load_dataset(args.dpo_dataset, split="train", token=token)
        if args.dpo_dataset
        else load_dataset("json", data_files=str(dpo_file), split="train")
    )
    dpo_out = Path("/content/aarkaa_7b_dpo_ckpt")
    dpo_cfg = DPOConfig(
        output_dir=str(dpo_out),
        num_train_epochs=args.dpo_epochs,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        learning_rate=args.dpo_lr,
        beta=0.1,
        bf16=True,
        gradient_checkpointing=True,
        logging_steps=2,
        save_strategy="no",
        max_length=1536,
        max_prompt_length=512,
        report_to="none",
    )
    print(f"\n=== STAGE 2: DPO ({len(dpo_ds)} pairs, {args.dpo_epochs} epochs) ===")
    dpo_trainer = DPOTrainer(
        model=model,
        ref_model=None,  # PEFT implicit reference (saves VRAM on 22.5 GB L4)
        processing_class=tokenizer,
        train_dataset=dpo_ds,
        args=dpo_cfg,
    )
    dpo_trainer.train()

    # ── Sanity Eval ──────────────────────────────────────────────────────────
    _sanity_eval(model, tokenizer)

    # ── Push Updated Adapter to Hugging Face Hub ─────────────────────────────
    print(f"\nPushing updated LoRA adapter to https://huggingface.co/{args.output_repo} ...")
    model.push_to_hub(args.output_repo, token=token)
    tokenizer.push_to_hub(args.output_repo, token=token)
    print(f"SUCCESS: Adapter pushed to {args.output_repo}")

    if args.push_merged:
        merged_repo = f"{args.output_repo}-merged"
        print(f"Merging LoRA into 16-bit base weights and pushing to {merged_repo} ...")
        base_fp16 = AutoModelForCausalLM.from_pretrained(
            args.base_model,
            torch_dtype=torch.bfloat16,
            device_map="cpu",
            token=token,
            trust_remote_code=True,
        )
        merged = PeftModel.from_pretrained(base_fp16, args.output_repo, token=token).merge_and_unload()
        merged.push_to_hub(merged_repo, token=token)
        tokenizer.push_to_hub(merged_repo, token=token)
        print(f"SUCCESS: Merged 16-bit model pushed to {merged_repo}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
