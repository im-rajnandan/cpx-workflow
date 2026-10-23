from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
import secrets
import uuid

from .build import compile_source
from .checkers import compare
from .common import CpxError, atomic_write, lock, write_json
from .config import Config
from .process import execute
from .storage import data_dir


def stress(cfg: Config, source: Path, reference: Path, generator: Path, *, iterations: int = 1000,
           seed: int | None = None, timeout: float = 2, reference_timeout: float = 5,
           generator_timeout: float = 5, profile: str = "release", reference_profile: str = "release",
           generator_profile: str = "release", checker: str = "tokens") -> int:
    if not 1 <= iterations <= 1000000:
        raise CpxError("iterations must be 1..1000000")
    if len({source, reference, generator}) != 3:
        raise CpxError("Solution, reference and generator must be distinct source files")
    seed = secrets.randbits(31) if seed is None else seed
    if not 0 <= seed < 2**63 - iterations:
        raise CpxError("seed must be a nonnegative 63-bit integer")
    compare(b"", b"", checker, abs_tol=cfg.abs_tol, rel_tol=cfg.rel_tol)
    with ExitStack() as stack:
        for file in sorted((source, reference, generator)):
            stack.enter_context(lock(data_dir(file) / "operation.lock"))
        binary, _ = compile_source(cfg, source, profile)
        brute, _ = compile_source(cfg, reference, reference_profile)
        gen, _ = compile_source(cfg, generator, generator_profile)
        print(f"Stress: {iterations} iterations; master seed {seed}; generator gets seed + iteration (zero based)")
        for i in range(iterations):
            current = seed + i
            generated = execute([str(gen), str(current)], timeout=generator_timeout, limit=cfg.output_limit)
            results = {"generator": generated}
            failure = ""
            if generated.verdict != "OK":
                failure = f"Generator {generated.verdict}"
            else:
                candidate = execute([str(binary)], generated.stdout, timeout=timeout, limit=cfg.output_limit)
                expected = execute([str(brute)], generated.stdout, timeout=reference_timeout, limit=cfg.output_limit)
                results.update(solution=candidate, reference=expected)
                if expected.verdict != "OK":
                    failure = f"Reference {expected.verdict}; this is not a valid WA comparison"
                elif candidate.verdict != "OK":
                    failure = f"Solution {candidate.verdict}"
                elif not compare(expected.stdout, candidate.stdout, checker, abs_tol=cfg.abs_tol, rel_tol=cfg.rel_tol)[0]:
                    failure = "Output mismatch"
            if failure:
                folder = data_dir(source) / "stress" / f"seed-{current}-{uuid.uuid4().hex[:8]}"
                atomic_write(folder / "failure.in", generated.stdout)
                for name, result in results.items():
                    atomic_write(folder / (name + ".out"), result.stdout)
                    atomic_write(folder / (name + ".err"), result.stderr)
                write_json(folder / "reproduce.json", {"master_seed": seed, "iteration": i, "seed": current,
                           "source": str(source), "reference": str(reference), "generator": str(generator),
                           "profiles": [profile, reference_profile, generator_profile], "timeouts": [timeout, reference_timeout, generator_timeout],
                           "checker": checker, "failure": failure})
                print(f"{failure} at iteration {i + 1}; seed {current}\nSaved: {folder}\nReproduce using --seed {current} --iterations 1")
                return 1
        print(f"{iterations} comparisons passed")
    return 0
