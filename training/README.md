# Loki-1 Training Kit

Ready-to-paste Kaggle T4 (16 GB VRAM) notebook for fine-tuning Loki-1 using
**Unsloth** + **LoRA** on `Qwen/Qwen3-4B` (4-bit QLoRA).

---

## 🚀 Quick Start — One Notebook Paste

1. **Create a new Kaggle Notebook** with T4 GPU (16 GB VRAM).
2. **Paste the entire contents** of `training/train_loki1_kaggle.py` into a notebook cell.
3. **Run the cell** — Unsloth will install, the model will load in 4-bit, and training will begin.

---

## 📋 Notebook Setup Cells (run before the training cell)

```python
# Install Unsloth and deps
!pip install -q unsloth[torch]==2024.11.1  # installs torch + xformers

# Accept terms & load model
import torch
from unsloth import FastLanguageModel

MAX_SEQ_LENGTH = 2048
DTYPE = None  # auto fp16
load_in_4bit = True

model, tokenizer = FastLanguageModel.from_pretrained(
    model_name="Qwen/Qwen3-4B",
    max_seq_length=MAX_SEQ_LENGTH,
    dtype=DTYPE,
    load_in_4bit=load_in_4bit,
)

# Apply LoRA
model = FastLanguageModel.get_peft_model(
    model,
    r=16,  # LORA_R
    lora_alpha=32,  # LORA_ALPHA
    lora_dropout=0.1,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    use_gradient_checkpointing="unsloth",
)

# Set to training mode
model.train()

# Move to device
device = "cuda" if torch.cuda.is_available() else "cpu"
model.to(device)
```

---

## 🎯 Training Configuration

| Parameter | Value | Purpose |
|-----------|-------|---------|
| **LORA_R** | 16 | LoRA rank — smaller = less VRAM, faster |
| **LORA_ALPHA** | 32 | LoRA alpha — scaling factor |
| **EPOCHS** | 3 | Full passes over dataset |
| **BATCH_SIZE** | 1 | Per-device batch on T4 |
| **GRAD_ACCUM_STEPS** | 16 | Simulate batch=16 without OOM |
| **MAX_STEPS** | None | Full epochs; override if needed |
| **LEARNING_RATE** | 2e-4 | Standard for QLoRA |
| **USE_8BIT_ADAM** | True | 8-bit Adam optimizer (~50% VRAM) |
| **USE_FLASH_ATTN** | True | Flash attention for T4 |

---

## 📊 Expected VRAM Footprint

| Stage | VRAM Used | Notes |
|-------|-----------|-------|
| 4-bit model load | ~8 GB | Qwen3-4B in 4-bit |
| LoRA adapters | +100 MB | Trainable params only |
| Optimizer (8-bit Adam) | +1 GB | `use_8bit_adam=True` |
| **Total** | **~9–9.5 GB** | Fits comfortably on T4 (16 GB) |

---

## 🍎 Local Mac Import (2-Step)

After training on Kaggle, you can import the merged weights to your M5 Mac:

### Step 1: Convert/quantize to 4-bit MLX

```bash
# From your Kaggle output directory
python -c "
from transformers import AutoModelForCausalLM, AutoTokenizer
import mlx
import mlx.optimizers
import mlx.core as mx

model_name = '/kaggle/working/loki-1-output'
 tokenizer = AutoTokenizer.from_pretrained(model_name)
 model = AutoModelForCausalLM.from_pretrained(model_name)

# Convert to MLX
mlx_model = mlx.from_transformers(model, tokenizer)

# Save quantized to ~2.5 GB
save_path = '/Users/<you>/.loki/models/loki-1-4bit'
mlx.save_model(mlx_model, save_path)
print(f'Saved MLX model to {save_path} (~2.5 GB on M5 16 GB)')
"
```

### Step 2: Set `LOKI_LOCAL_MODEL` in `~/.loki/.env`

```bash
echo 'LOKI_LOCAL_MODEL=~/.loki/models/loki-1-4bit' >> ~/.loki/.env
```

Now Loki will automatically prioritize your custom `Loki-1` weights for
private/offline and fast reflex calls.

---

## 📝 Training Output

After 3 epochs on a T4, you'll see:
- **Loss curve**: decreasing across epochs
- **Merged adapter weights** at `/kaggle/working/loki-1-output/`
- **Apple Silicon export** at `/kaggle/working/loki-1-4bit/`
- **Ready for import** via the 2-step process above

---

## 🛠 Troubleshooting

| Issue | Fix |
|-------|-----|
| **CUDA OOM** | Reduce `GRAD_ACCUM_STEPS` to 8, or lower `BATCH_SIZE` to 0.5 |
| **Training slow** | Enable `USE_FLASH_ATTN=True`, ensure latest Unsloth version |
| **Model not improving** | Check your ChatML dataset quality; add more diverse Loki interactions |
| **Import fails on Mac** | Ensure `mlx` is installed: `pip install mlx mlx-lm` |

---

## 📦 What This Exports

- `loki-1-output/`: merged LoRA adapter + tokenizer (Kaggle working dir)
- `loki-1-4bit/`: converted MLX model (~2.5 GB, Apple Silicon compatible)
- Merged weights ready for `LOKI_LOCAL_MODEL` lane in `router.py`
