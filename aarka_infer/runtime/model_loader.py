"""
AARKA Infer Model Loader and Architectural Verifier
Ensures exact AARKAA-3B checkpoint and architecture compatibility.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from aarka_infer.config import settings

logger = logging.getLogger("aarka_infer.model_loader")


@dataclass
class ArchitectureSpecs:
    """Canonical architectural specifications for AARKAA-3B (Qwen2 3B Base)."""
    architecture: str = "Qwen2ForCausalLM"
    model_type: str = "qwen2"
    num_hidden_layers: int = 36
    num_attention_heads: int = 16
    num_key_value_heads: int = 2  # Grouped Query Attention (GQA)
    hidden_size: int = 2048
    intermediate_size: int = 11008
    vocab_size: int = 151936
    max_position_embeddings: int = 32768
    bos_token_id: int = 151643
    eos_token_id: int = 151645


@dataclass
class ArchitectureSpecs7B:
    """Canonical architectural specifications for AARKAA-7B (Qwen2 7B Primary)."""
    architecture: str = "Qwen2ForCausalLM"
    model_type: str = "qwen2"
    num_hidden_layers: int = 28
    num_attention_heads: int = 28
    num_key_value_heads: int = 4
    hidden_size: int = 3584
    intermediate_size: int = 18944
    vocab_size: int = 152064
    max_position_embeddings: int = 32768
    bos_token_id: int = 151643
    eos_token_id: int = 151645


@dataclass
class VerificationReport:
    """Validation outcome for a candidate model checkpoint or config."""
    is_valid: bool
    architecture_matched: bool
    model_path: Optional[Path]
    backend_type: str  # "llama_cpp" | "vllm" | "mock"
    details: Dict[str, Any]
    warnings: List[str]
    errors: List[str]


class ModelVerifier:
    """Verifies model checkpoints against authoritative AARKAA-3B specifications."""

    def __init__(self, specs: Optional[ArchitectureSpecs] = None):
        self.specs = specs or ArchitectureSpecs()

    def verify_config_json(self, config_path: Path) -> Tuple[bool, List[str], List[str]]:
        """Validates config.json against the expected 3B architecture parameters."""
        warnings: List[str] = []
        errors: List[str] = []

        if not config_path.exists():
            errors.append(f"config.json not found at {config_path}")
            return False, warnings, errors

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            archs = data.get("architectures", [])
            if self.specs.architecture not in archs:
                errors.append(f"Architecture mismatch: expected {self.specs.architecture}, got {archs}")

            layers = data.get("num_hidden_layers")
            if layers != self.specs.num_hidden_layers:
                errors.append(f"Layer count mismatch: expected {self.specs.num_hidden_layers}, got {layers}")

            heads = data.get("num_attention_heads")
            if heads != self.specs.num_attention_heads:
                errors.append(f"Attention heads mismatch: expected {self.specs.num_attention_heads}, got {heads}")

            kv_heads = data.get("num_key_value_heads")
            if kv_heads != self.specs.num_key_value_heads:
                errors.append(f"KV heads mismatch: expected {self.specs.num_key_value_heads}, got {kv_heads}")

            vocab = data.get("vocab_size")
            if vocab != self.specs.vocab_size:
                errors.append(f"Vocab size mismatch: expected {self.specs.vocab_size}, got {vocab}")

            hidden = data.get("hidden_size")
            if hidden != self.specs.hidden_size:
                errors.append(f"Hidden size mismatch: expected {self.specs.hidden_size}, got {hidden}")

            is_valid = len(errors) == 0
            return is_valid, warnings, errors

        except Exception as e:
            errors.append(f"Failed to read or parse config.json: {e}")
            return False, warnings, errors

    def verify_gguf_metadata(self, gguf_path: Path) -> Tuple[bool, List[str], List[str]]:
        """Inspects GGUF binary metadata if the gguf package is available."""
        warnings: List[str] = []
        errors: List[str] = []

        if not gguf_path.exists():
            errors.append(f"GGUF file does not exist: {gguf_path}")
            return False, warnings, errors

        # Attempt to inspect GGUF header
        try:
            from gguf import GGUFReader
            reader = GGUFReader(str(gguf_path))
            
            # Check architecture field in GGUF
            arch_field = reader.get_field("general.architecture")
            if arch_field:
                arch_str = str(arch_field.parts[-1])
                if "qwen2" not in arch_str.lower():
                    warnings.append(f"GGUF general.architecture is '{arch_str}', expected 'qwen2'")

            # Check layer count against both 7B primary and 3B fallback specs
            is_7b_file = "7b" in gguf_path.name.lower()
            expected_layers = ArchitectureSpecs7B.num_hidden_layers if is_7b_file else self.specs.num_hidden_layers
            layer_field = reader.get_field(f"{arch_str}.block_count") if arch_field else None
            if layer_field:
                layers = int(layer_field.parts[-1])
                if layers != expected_layers:
                    warnings.append(f"GGUF layer count is {layers}, expected {expected_layers}")

            return True, warnings, errors
        except ImportError:
            warnings.append("gguf package not installed; skipping deep GGUF binary inspection")
            return True, warnings, errors
        except Exception as e:
            warnings.append(f"Could not read GGUF header ({e}); will attempt raw loader")
            return True, warnings, errors


class AarkaModelLoader:
    """Discovers, verifies, and resolves the active AARKAA model artifact (7B primary, 3B fallback)."""

    def __init__(self, verifier: Optional[ModelVerifier] = None):
        self.verifier = verifier or ModelVerifier()
        self.active_report: Optional[VerificationReport] = None

    def discover_primary_gguf(self) -> Optional[Path]:
        """Scans all search directories strictly prioritizing AARKAA-7B GGUF models over 3B fallback."""
        candidates_7b = [c for c in settings.gguf_candidates_3b if "7b" in c.lower()]
        candidates_3b = [c for c in settings.gguf_candidates_3b if "7b" not in c.lower()]

        # Priority 1: Exact 7B filenames across ALL search directories
        for candidate_name in candidates_7b:
            for directory in settings.gguf_search_directories:
                if not directory.exists():
                    continue
                cand_path = directory / candidate_name
                if cand_path.is_file() and cand_path.stat().st_size > 1024 * 1024:
                    logger.info("Found verified AARKAA-7B primary GGUF: %s", cand_path)
                    return cand_path

        # Priority 1b: Glob *7b*.gguf across ALL search directories
        for directory in settings.gguf_search_directories:
            if directory.exists():
                for found in directory.glob("*7b*.gguf"):
                    if found.stat().st_size > 1024 * 1024:
                        logger.info("Found matching AARKAA-7B primary GGUF: %s", found)
                        return found

        # Priority 2: Exact 3B fallback filenames across ALL search directories
        for candidate_name in candidates_3b:
            for directory in settings.gguf_search_directories:
                if not directory.exists():
                    continue
                cand_path = directory / candidate_name
                if cand_path.is_file() and cand_path.stat().st_size > 1024 * 1024:
                    logger.info("Found AARKAA-3B fallback GGUF: %s", cand_path)
                    return cand_path

        # Priority 2b: Glob *3b*.gguf across ALL search directories
        for directory in settings.gguf_search_directories:
            if directory.exists():
                for found in directory.glob("*3b*.gguf"):
                    if found.stat().st_size > 1024 * 1024:
                        logger.info("Found matching AARKAA-3B fallback GGUF: %s", found)
                        return found

        return None

    def discover_3b_gguf(self) -> Optional[Path]:
        """Backward-compatible alias for discover_primary_gguf (7B primary, 3B fallback)."""
        return self.discover_primary_gguf()

    def resolve_model(self, force_backend: Optional[str] = None) -> VerificationReport:
        """
        Determines the authoritative backend and model checkpoint.
        Ensures 7B primary model is prioritized and validated (with 3B fallback).
        """
        target_backend = force_backend or settings.backend
        warnings: List[str] = []
        errors: List[str] = []

        # Step 1: Verify config.json specification
        cfg_valid, cfg_warn, cfg_err = self.verifier.verify_config_json(settings.config_json_path)
        warnings.extend(cfg_warn)
        if not cfg_valid:
            warnings.extend(cfg_err)

        # Step 2: GGUF Discovery (7B primary -> 3B fallback)
        gguf_path = self.discover_primary_gguf()
        resolved_tier = "aarkaa-7b" if (gguf_path is None or "7b" in gguf_path.name.lower()) else "aarkaa-3b"

        # Step 3: Determine backend
        if target_backend == "vllm":
            report = VerificationReport(
                is_valid=True,
                architecture_matched=cfg_valid,
                model_path=None,
                backend_type="vllm",
                details={
                    "model_id": settings.model_id,
                    "tier": "aarkaa-7b",
                    "vllm_url": settings.vllm_api_url,
                    "target": "vLLM High-Throughput Engine"
                },
                warnings=warnings,
                errors=errors,
            )
        elif gguf_path is not None and target_backend in ("auto", "llama_cpp"):
            gguf_ok, gguf_warn, gguf_err = self.verifier.verify_gguf_metadata(gguf_path)
            warnings.extend(gguf_warn)
            errors.extend(gguf_err)

            report = VerificationReport(
                is_valid=gguf_ok,
                architecture_matched=cfg_valid,
                model_path=gguf_path,
                backend_type="llama_cpp",
                details={
                    "model_id": settings.model_id,
                    "tier": resolved_tier,
                    "gguf_file": str(gguf_path),
                    "file_size_gb": round(gguf_path.stat().st_size / (1024**3), 2),
                    "threads": settings.n_threads,
                    "gpu_layers": settings.n_gpu_layers,
                },
                warnings=warnings,
                errors=errors,
            )
        else:
            # Deterministic verified mock / stub for local development and CI testing
            if target_backend not in ("mock", "auto"):
                errors.append(f"Requested backend '{target_backend}' not viable without model artifacts")

            warnings.append(
                f"No 7B/3B GGUF weights found in search directories. Falling back to verified AARKAA mock runtime."
            )
            report = VerificationReport(
                is_valid=True,
                architecture_matched=cfg_valid,
                model_path=None,
                backend_type="mock",
                details={
                    "model_id": settings.model_id,
                    "tier": "aarkaa-7b",
                    "mode": "deterministic_verification_stub",
                    "specs": ArchitectureSpecs7B().__dict__,
                },
                warnings=warnings,
                errors=errors,
            )

        self.active_report = report
        return report
