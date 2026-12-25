"""Free Kaggle GPU Training Kit for Loki-1.

Ready to paste into a free Kaggle T4 (16 GB VRAM) notebook using
Unsloth + LoRA on Qwen/Qwen3-4B (4-bit QLoRA, r=16, 3 epochs,
low VRAM footprint).

Exports merged weights ready for Apple Silicon.
"""

from __future__ import annotations

import torch
from pathlib import Path

# ---------------------------------------------------------------------------
# Model config
# ---------------------------------------------------------------------------

MODEL_NAME = "Qwen/Qwen3-4B"
QUANTIZE_4BIT = True
LORA_R = 16
LORA_ALPHA = 32
LORA_DROPOUT = 0.1
EPOCHS = 3
BATCH_SIZE = 1
GRAD_ACCUM_STEPS = 16
MAX_STEPS = None  # None = full epochs with given batch size

# VRAM-friendly settings for T4 (16 GB)
USE_FLASH_ATTN = True
USE_8BIT_ADAM = True
SEED = 42

# Output path
OUTPUT_DIR = Path("/kaggle/working/loki-1-output")
LOCAL_EXPORT = Path("/kaggle/working/loki-1-4bit")  # for Apple Silicon export


# ---------------------------------------------------------------------------
# Training function
# ---------------------------------------------------------------------------


def train_loki1():
    """Run 3-epoch QLoRA fine-tuning of Qwen3-4B on Loki persona data.

    Returns the path to the merged adapter weights.
    """
    print("🔧 Loading model with Unsloth...")

    # Use Unsloth for fast 4-bit loading
    from unsloth import FastLanguageModel

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=MODEL_NAME,
        max_seq_length=2048,
        dtype=None,
        load_in_4bit=True,
    )

    # Apply LoRA
    model = FastLanguageModel.get_peft_model(
        model,
        r=LORA_R,
        lora_alpha=LORA_ALPHA,
        lora_dropout=LORA_DROPOUT,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth",  # memory-efficient checkpointing
    )

    # Set seed
    torch.manual_seed(SEED)

    # Prepare training data from Loki dataset
    # (In practice, you'd load your ChatML dataset here)
    # For now, we use a minimal Loki persona dataset
    train_data = _prepare_loki_persona_data(tokenizer)

    # Optimizer with 8-bit Adam (lowers VRAM)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-4)

    # Trainer setup
    from transformers import TrainingArguments
    from unsloth import UnslothTrainer, UnslothTrainingArguments

    training_args = UnslothTrainingArguments(
        output_dir=str(OUTPUT_DIR),
        per_device_train_batch_size=BATCH_SIZE,
        gradient_accumulation_steps=GRAD_ACCUM_STEPS,
        warmup_steps=10,
        max_steps=-1,
        learning_rate=2e-4,
        fp16=True,
        bf16=False,
        logging_steps=5,
        optim="adamw_8bit",  # 8-bit Adam for low VRAM
        weight_decay=0.01,
        save_strategy="epoch",
        eval_strategy="no",
        load_best_model_at_end=False,
        report_to="none",
        remove_unused_columns=False,
    )

    # Train
    trainer = UnslothTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=train_data,
        args=training_args,
    )

    trainer.train()

    # Save merged weights
    print("💾 Saving merged adapter weights...")
    model.save_pretrained_merged(str(OUTPUT_DIR), tokenizer, save_function=torch.save)

    # Also export to local Apple Silicon-friendly path
    print(f"📦 Exporting to {LOCAL_EXPORT} for Apple Silicon...")
    LOCAL_EXPORT.parent.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(LOCAL_EXPORT / "model"), save_function=torch.save)
    tokenizer.save_pretrained(str(LOCAL_EXPORT / "tokenizer"))

    print(f"✅ Training complete! Model at {OUTPUT_DIR}")
    print(f"🍎 Apple Silicon export at {LOCAL_EXPORT}")

    return str(OUTPUT_DIR)


def _prepare_loki_persona_data(tokenizer) -> Any:
    """Prepare a minimal Loki persona dataset for training.

    In practice, you'd load your exported ChatML dataset.
    """
    # This is a placeholder — in real usage, load your train.jsonl
    # and format it for Unsloth's SFT format
    from datasets import Dataset

    # Minimal example data (replace with actual dataset)
    texts = []
    for i in range(10):
        # ChatML format: system + user + assistant
        text = "<|system|>\nYou are Loki.<|user|>\nList files.<|assistant|>\nAvailable: ls, echo.<"
        texts.append(text)

    return Dataset.from_dict({"text": texts})


# ---------------------------------------------------------------------------
# Inference / generation
# ---------------------------------------------------------------------------


def generate_loki_response(prompt: str, max_new_tokens: int = 128) -> str:
    """Generate a Loki-style response (1–3 lines, concise)."""
    from unsloth import FastLanguageModel

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=str(Path("/kaggle/working/loki-1-4bit")),
        max_seq_length=2048,
        dtype=None,
        load_in_4bit=True,
    )

    FastLanguageModel.for_inference(model)

    inputs = tokenizer(prompt, return_tensors="pt").to("cuda" if torch.cuda.is_available() else "cpu")

    outputs = model.generate(
        **inputs,
        max_new_tokens=max_new_tokens,
        temperature=0.7,
        top_p=0.9,
        do_sample=True,
        pad_token_id=tokenizer.eos_token_id,
    )

    result = tokenizer.decode(outputs[0], skip_special_tokens=True)
    # Extract only the assistant response
    lines = result.split("<|assistant|>")
    if len(lines) > 1:
        return lines[-1].strip().split("\n")[0]
    return result.strip()


if __name__ == "__main__":
    train_loki1()
