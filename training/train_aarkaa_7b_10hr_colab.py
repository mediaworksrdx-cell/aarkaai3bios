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


def _build_sft_corpus(tokenizer, local_sft_path: Path, max_general: int, max_code: int, max_finance: int, max_reasoning: int, max_math: int, seed: int = 42) -> Dataset:
    """
    Build a strong, balanced multi-domain SFT corpus so AARKAA gives reasonable,
    accurate, well-calibrated answers across reasoning, math, coding, finance, and chat.
    """
    rows: list[dict[str, str]] = []

    def _add(user_text: str, asst_text: str) -> None:
        u = (user_text or "").strip()
        a = (asst_text or "").strip()
        if not u or not a or len(a) > 3200:
            return
        msgs = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": u},
            {"role": "assistant", "content": a},
        ]
        rows.append({"text": tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)})

    # 1. AARKAA custom high-signal examples (upsampled 20x so exact finance/conciseness style sticks)
    if local_sft_path.exists():
        local_ds = load_dataset("json", data_files=str(local_sft_path), split="train")
        for _ in range(20):
            for ex in local_ds:
                msgs = ex["messages"]
                rows.append({"text": tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)})

    # 2. High-Signal Reasoning & Reasonable Explanations (Open-Orca/SlimOrca)
    try:
        orca = load_dataset("Open-Orca/SlimOrca", split=f"train[:{max_reasoning}]")
        added = 0
        for ex in orca:
            convs = ex.get("conversations") or []
            u_txt = next((c.get("value", "") for c in convs if c.get("from") == "human"), "")
            a_txt = next((c.get("value", "") for c in convs if c.get("from") == "gpt"), "")
            if u_txt and a_txt:
                _add(u_txt, a_txt)
                added += 1
        print(f"Loaded Open-Orca/SlimOrca reasoning: {added:,} rows", flush=True)
    except Exception as exc:
        print(f"Warning: SlimOrca skipped ({exc})", flush=True)

    # 3. Multi-Step Math Reasoning (openai/gsm8k)
    try:
        gsm = load_dataset("openai/gsm8k", "main", split=f"train[:{max_math}]")
        for ex in gsm:
            _add(ex.get("question", ""), ex.get("answer", "").replace("####", "\n**Final Answer:**"))
        print(f"Loaded openai/gsm8k math: {len(gsm):,} rows", flush=True)
    except Exception as exc:
        print(f"Warning: gsm8k skipped ({exc})", flush=True)

    # 4. Finance & Investing Q&A (gbharti/finance-alpaca)
    try:
        fin_ds = load_dataset("gbharti/finance-alpaca", split=f"train[:{max_finance}]")
        for ex in fin_ds:
            inp = ex.get("input") or ""
            q = f"{ex.get('instruction', '')}\n{inp}".strip() if inp else ex.get("instruction", "")
            _add(q, ex.get("output", ""))
        print(f"Loaded finance-alpaca: {len(fin_ds):,} rows", flush=True)
    except Exception as exc:
        print(f"Warning: finance-alpaca skipped ({exc})", flush=True)

    # 5. Production Coding (Magicoder-OSS-Instruct + python_code_instructions)
    try:
        mag = load_dataset("ise-uiuc/Magicoder-OSS-Instruct-75K", split=f"train[:{max_code // 2}]")
        for ex in mag:
            _add(ex.get("problem", ""), ex.get("solution", ""))
        print(f"Loaded Magicoder-OSS-Instruct: {len(mag):,} rows", flush=True)
    except Exception as exc:
        print(f"Warning: Magicoder skipped ({exc})", flush=True)

    try:
        code_ds = load_dataset("iamtarun/python_code_instructions_18k_alpaca", split=f"train[:{max_code // 2}]")
        for ex in code_ds:
            inp = ex.get("input") or ""
            q = f"{ex.get('instruction', '')}\n{inp}".strip() if inp else ex.get("instruction", "")
            _add(q, ex.get("output", ""))
        print(f"Loaded python_code_instructions: {len(code_ds):,} rows", flush=True)
    except Exception as exc:
        print(f"Warning: python_code_instructions skipped ({exc})", flush=True)

    # 6. Natural, Helpful Dialogue (HuggingFaceH4/ultrachat_200k)
    try:
        uc = load_dataset("HuggingFaceH4/ultrachat_200k", split=f"train_sft[:{max_general}]")
        added = 0
        for ex in uc:
            msgs = ex.get("messages") or []
            if len(msgs) >= 2 and msgs[0].get("role") == "user" and msgs[1].get("role") == "assistant":
                _add(msgs[0].get("content", ""), msgs[1].get("content", ""))
                added += 1
        print(f"Loaded ultrachat_200k dialogue: {added:,} rows", flush=True)
    except Exception as exc:
        print(f"Warning: ultrachat_200k skipped ({exc})", flush=True)

    ds = Dataset.from_list(rows).shuffle(seed=seed)
    print(f"Total combined SFT dataset: {len(ds):,} examples", flush=True)
    return ds


def _build_dpo_corpus(local_dpo_path: Path, max_pairs: int, seed: int = 42) -> Dataset:
    """Combine UltraFeedback + Intel Orca Reasoning DPO + AARKAA anti-repetition pairs."""
    rows: list[dict[str, str]] = []

    if local_dpo_path.exists():
        local_ds = load_dataset("json", data_files=str(local_dpo_path), split="train")
        for _ in range(30):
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
        print(f"Loaded ultrafeedback_binarized DPO: {len(rows):,} cumulative pairs", flush=True)
    except Exception as exc:
        print(f"Warning: ultrafeedback_binarized skipped ({exc})", flush=True)

    try:
        orca_dpo = load_dataset("argilla/distilabel-intel-orca-dpo-pairs", split=f"train[:{max_pairs // 2}]")
        for ex in orca_dpo:
            p = (ex.get("input") or "").strip()
            ch = (ex.get("chosen") or "").strip()
            rj = (ex.get("rejected") or "").strip()
            if p and ch and rj and len(ch) <= 2000 and len(rj) <= 2500:
                rows.append({
                    "prompt": f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n<|im_start|>user\n{p}<|im_end|>\n<|im_start|>assistant\n",
                    "chosen": ch + "<|im_end|>",
                    "rejected": rj + "<|im_end|>",
                })
        print(f"Loaded intel-orca-dpo-pairs: {len(rows):,} total pairs", flush=True)
    except Exception as exc:
        print(f"Warning: intel-orca-dpo-pairs skipped ({exc})", flush=True)

    return Dataset.from_list(rows).shuffle(seed=seed)


def main() -> int:
    parser = argparse.ArgumentParser(description="12-Hour Continuous Strong Multi-Domain AARKAA-7B QLoRA (10h SFT + 2h DPO)")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-7B-Instruct")
    parser.add_argument("--adapter-repo", default="rthshr/aarkaa-7b-adapter")
    parser.add_argument("--output-repo", default="rthshr/aarkaa-7b-adapter-v2")
    parser.add_argument("--target-hours", type=float, default=12.0, help="Total continuous hours (default 12h = 10h SFT + 2h DPO)")
    parser.add_argument("--sft-hours", type=float, default=10.0, help="Hours allocated to Stage 1 SFT")
    parser.add_argument("--dpo-hours", type=float, default=2.0, help="Hours allocated to Stage 2 DPO alignment")
    parser.add_argument("--sft-lr", type=float, default=6e-5, help="Stage 1 SFT learning rate")
    parser.add_argument("--dpo-lr", type=float, default=5e-6, help="Stage 2 DPO learning rate")
    parser.add_argument("--seed", type=int, default=42, help="Dataset shuffle seed (vary per 12h session for fresh slices)")
    parser.add_argument("--max-reasoning", type=int, default=18000)
    parser.add_argument("--max-math", type=int, default=7500)
    parser.add_argument("--max-finance", type=int, default=20000)
    parser.add_argument("--max-code", type=int, default=20000)
    parser.add_argument("--max-general", type=int, default=18000)
    parser.add_argument("--max-dpo", type=int, default=15000)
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

    now = time.time()
    sft_deadline = now + args.sft_hours * 3600.0
    dpo_deadline = sft_deadline + max(0.2, args.dpo_hours - 0.1) * 3600.0

    # ── Stage 1: 10-Hour Strong Multi-Domain SFT ─────────────────────────────
    sft_ds = _build_sft_corpus(
        tokenizer, sft_local, args.max_general, args.max_code,
        args.max_finance, args.max_reasoning, args.max_math, seed=args.seed,
    )
    sft_cfg = SFTConfig(
        output_dir="/content/aarkaa_7b_12hr_sft",
        num_train_epochs=3,
        per_device_train_batch_size=2,
        gradient_accumulation_steps=8,
        learning_rate=args.sft_lr,
        lr_scheduler_type="cosine",
        warmup_steps=60,
        seed=args.seed,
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
    print(f"\n=== STAGE 1: {args.sft_hours}h Strong SFT ({len(sft_ds):,} examples -> {args.output_repo}) ===", flush=True)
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

    # ── Stage 2: 2-Hour Reasoning + Anti-Repetition DPO Alignment ────────────
    dpo_ds = _build_dpo_corpus(dpo_local, args.max_dpo, seed=args.seed)
    dpo_cfg = DPOConfig(
        output_dir="/content/aarkaa_7b_12hr_dpo",
        num_train_epochs=2,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=args.dpo_lr,
        lr_scheduler_type="cosine",
        warmup_steps=25,
        seed=args.seed,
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
    print(f"\n=== STAGE 2: {args.dpo_hours}h DPO Alignment ({len(dpo_ds):,} pairs -> {args.output_repo}) ===", flush=True)
    dpo_trainer = DPOTrainer(
        model=model,
        ref_model=None,
        processing_class=tokenizer,
        train_dataset=dpo_ds,
        args=dpo_cfg,
        callbacks=[TimeBudgetCallback(dpo_deadline, "DPO")],
    )
    dpo_trainer.train()

    print(f"\nPushing final 12-hour trained adapter to https://huggingface.co/{args.output_repo} ...", flush=True)
    model.push_to_hub(args.output_repo, token=token)
    tokenizer.push_to_hub(args.output_repo, token=token)
    print(f"SUCCESS: 12-hour training complete (10h SFT + 2h DPO) & pushed to {args.output_repo}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
